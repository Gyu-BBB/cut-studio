"""Bounded 48 kHz stereo pitch-following resampling for continuous ramps."""
from array import array
from functools import lru_cache
from math import cos, isfinite, pi, sin
from pathlib import Path
from sys import byteorder
from threading import BoundedSemaphore

RATE=48_000
PHASES=128
RADIUS=12
MAX_CLIP_SAMPLES=3*RATE
MAX_RENDER_SAMPLES=12*RATE
AUDITION_GATE=BoundedSemaphore(1)
BUSY='다른 곡선 소리 미리보기를 준비 중이에요.'
ERROR='정지 구간과 오디오 효과가 없는 검증된 48 kHz 스테레오 원본만 속도 곡선 소리를 내보낼 수 있어요.'


@lru_cache(maxsize=8)
def _coefficients(start_percent):
    # A conservative common cutoff prevents aliasing at the fastest point.
    cutoff=.46*100/max(start_percent,200-start_percent)
    offsets=tuple(range(-RADIUS+1,RADIUS+1))
    phases=[]
    for i in range(PHASES):
        x=i/PHASES
        taps=[]
        for offset in offsets:
            delta=offset-x
            sinc=2*cutoff if not delta else sin(2*pi*cutoff*delta)/(pi*delta)
            taps.append(sinc*(.5+.5*cos(pi*delta/RADIUS)))
        total=sum(taps)
        phases.append(tuple(v/total for v in taps))
    return tuple(phases)


def pitch_follow(raw, n, start_percent, running=lambda:True):
    if (type(n) is not int or not 1<=n<=MAX_CLIP_SAMPLES or len(raw)!=n*8
            or type(start_percent) is not int or not 25<=start_percent<=175):
        raise ValueError(ERROR)
    source=array('f');source.frombytes(raw)
    if byteorder!='little':source.byteswap()
    if not all(isfinite(v) and abs(v)<=16 for v in source):raise ValueError(ERROR)
    # Extend the endpoints by the sample values, without reading outside the cut.
    source=array('f',source[:2]*RADIUS+source+source[-2:]*RADIUS)
    result=array('f')
    bank=_coefficients(start_percent)
    den=100*n
    slope=100-start_percent
    rate=n*start_percent
    append=result.append
    for j in range(n):
        if j%4096==0 and not running():return None
        whole,rem=divmod(j*(rate+slope*j),den)
        offset=(whole+1)*2
        taps=bank[rem*PHASES//den]
        l=r=0.0
        for weight in taps:
            l+=source[offset]*weight
            r+=source[offset+1]*weight
            offset+=2
        append(l);append(r)
    if byteorder!='little':result.byteswap()
    return result.tobytes()


def decoder_args(ffmpeg, source, options, begin, n):
    end=begin+n
    return [ffmpeg,'-v','error','-nostdin',*options,
        '-enable_drefs','0','-use_absolute_path','0','-vn','-t',f'{end/RATE+.05:.6f}','-i',str(source),
        '-map','0:a:0','-af',f'atrim=start_sample={begin}:end_sample={end}',
        '-ar',str(RATE),'-ac','2','-c:a','pcm_f32le','-f','f32le','-']


def render(ffmpeg, source, options, out, begin, n, rate, running, read):
    if not running():return False
    raw=read(decoder_args(ffmpeg,source,options,begin,n))
    if raw is None:return False
    output=pitch_follow(raw,n,rate,running)
    if output is None or not running():return False
    Path(out).write_bytes(output)
    return True
