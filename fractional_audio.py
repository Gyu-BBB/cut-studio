"""Bounded sample-exact overlay support for the separate fractional editor."""
from array import array
from decimal import Decimal, localcontext, ROUND_HALF_UP
import json
import subprocess

import native_wav_clock

RATE=48000
MAX_SAMPLES=RATE*12
MAX_BYTES=4*1024*1024
WIDTH=6
SOURCE='오디오 트랙에는 48 kHz 스테레오 PCM16/24 WAV 원본만 사용할 수 있어요.'
ALIGN='오디오 클립은 현재 시퀀스 안에 놓고, 서로 겹치지 않는 정수 샘플 경계를 사용하세요.'
CLIP='오디오 합산 중 클리핑이 발생해 출력하지 않았어요. 트랙 게인을 낮추거나 입력 소리를 줄이세요.'
MIXER='트랙 게인은 −24에서 +12 dB 사이의 정수로 지정하고, 음소거는 켜기 또는 끄기로 지정하세요.'
TRACKS=('embedded','overlay')
Q=1<<24
with localcontext() as context:
    context.prec=60
    GAINS={db:int((Q*Decimal(10)**(Decimal(db)/20)).to_integral_value(rounding=ROUND_HALF_UP))
           for db in range(-24,13)}


def checked_mixer(raw):
    if not isinstance(raw,dict) or set(raw)!=set(TRACKS):raise ValueError(MIXER)
    for state in raw.values():
        if (not isinstance(state,dict) or set(state)!={'gainDb','muted'}
            or type(state['gainDb']) is not int or state['gainDb'] not in GAINS
            or type(state['muted']) is not bool):
            raise ValueError(MIXER)
    return raw


def has_mixer(raw):
    return bool(raw and any(state['gainDb'] or state['muted'] for state in raw.values()))


def _quantize(value, coefficient):
    if coefficient==Q:return value
    n=abs(value)*coefficient
    rounded=(n+(Q>>1))//Q
    return -rounded if value<0 else rounded


def weighted(frames, embedded, overlays, mixer):
    # Keep each quantized lane in wide signed PCM until the program sum.
    # Two +12 dB gains fit in signed 32 bits even before output validation.
    cfg=checked_mixer(mixer)
    if type(frames) is not int or not 0<frames<=MAX_SAMPLES:raise ValueError(ALIGN)
    data=array('i',[0])*(frames*2)
    if data.itemsize<4:raise ValueError(ALIGN)
    def add(pcm, offset, lane):
        if offset<0 or offset*WIDTH+len(pcm)>frames*WIDTH or len(pcm)%WIDTH:raise ValueError(ALIGN)
        state=cfg[lane]
        if state['muted']:return
        factor=GAINS[state['gainDb']]
        for sample, i in enumerate(range(0,len(pcm),3),offset*2):
            value=int.from_bytes(pcm[i:i+3],'little',signed=True)
            data[sample]+=_quantize(value,factor)
    if embedded:
        if len(embedded)!=frames*WIDTH:raise ValueError(ALIGN)
        add(embedded,0,'embedded')
    for at,pcm in overlays:add(pcm,at,'overlay')
    result=bytearray(frames*WIDTH)
    for j,value in enumerate(data):
        if not -(1<<23)<=value<(1<<23):raise ValueError(CLIP)
        result[j*3:j*3+3]=value.to_bytes(3,'little',signed=True)
    return bytes(result)


def probe(aid, read_asset, ffprobe, file_input):
    try:
        asset,path=read_asset(aid)
        if (asset.get('type')!='audio' or path.suffix.lower()!='.wav' or path.is_symlink()
            or not path.is_file() or not 1<=path.stat().st_size<=MAX_BYTES):
            raise ValueError(SOURCE)
        proof=subprocess.run([ffprobe,'-v','error',*file_input('.wav'),'-show_streams',
            '-show_format','-of','json',str(path)],capture_output=True,check=True,timeout=5)
        if proof.stderr or len(proof.stdout)>65536:raise ValueError(SOURCE)
        info=json.loads(proof.stdout)
        count=native_wav_clock.sample_count(info,'.wav')
        a=info['streams'][0]
        if (count is None or not 0<count<=MAX_SAMPLES or a.get('channels')!=2
            or a.get('channel_layout') not in (None,'stereo') or a.get('codec_name') not in ('pcm_s16le','pcm_s24le')):
            raise ValueError(SOURCE)
        return path,count
    except (KeyError,TypeError,ValueError,OSError,subprocess.SubprocessError):
        raise ValueError(SOURCE) from None


def mix(destination, offset, source):
    """Exact signed PCM24 unity sum. Reject overflow rather than limit or clip."""
    start=offset*WIDTH
    end=start+len(source)
    if start<0 or end>len(destination) or len(source)%WIDTH:raise ValueError(ALIGN)
    for s in range(0,len(source),3):
        p=start+s
        value=int.from_bytes(destination[p:p+3],'little',signed=True)+int.from_bytes(source[s:s+3],'little',signed=True)
        if not -(1<<23)<=value<(1<<23):raise ValueError(CLIP)
        destination[p:p+3]=value.to_bytes(3,'little',signed=True)
