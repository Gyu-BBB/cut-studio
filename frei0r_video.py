"""A derived, verified short BT.709 video via the single pinned invert0r."""
from collections import OrderedDict
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import json
import stat
import subprocess
import tempfile
import threading
import re
import frei0r_seatbelt

from clip_retime import reverse_audio_proof
from frei0r_local import checked,try_worker,verified_result
from multicam_timecode import contiguous_frames
from native_tone import GATE,ToneError

MAX_FILE=8*1024**2
MAX_RAW=24*1024**2
RATES=(24,25,30,50,60)
READ=['-protocol_whitelist','file,pipe','-f','mov','-enable_drefs','0','-use_absolute_path','0']
ENV={'PATH':'/opt/homebrew/bin:/usr/bin:/bin','LC_ALL':'C'}

@dataclass(frozen=True)
class Timing:
    width: int
    height: int
    fps: int
    frames: int
    timebase: int
    audio_samples: int


def _run(executable,args,*,input_data=None,size_limit=MAX_RAW,timeout=12):
    try:
        r=subprocess.run([executable,'-v','error',*args],input=input_data,capture_output=True,timeout=timeout,check=False,env=ENV)
    except (OSError,subprocess.TimeoutExpired) as e:raise ToneError('engine') from e
    if r.returncode or r.stderr or len(r.stdout)>size_limit:raise ToneError('engine')
    return r.stdout


def proof(path,ffprobe):
    st=path.stat(follow_symlinks=False)
    if not stat.S_ISREG(st.st_mode) or not 0<st.st_size<=MAX_FILE or path.suffix.lower() not in ('.mp4','.m4v'):
        raise ToneError('externalVideo')
    try:
        info=json.loads(_run(ffprobe,[*READ,'-show_streams','-of','json',str(path)],size_limit=32*1024))
        video=[i for i in info['streams'] if i.get('codec_type')=='video']
        audio=[i for i in info['streams'] if i.get('codec_type')=='audio']
        if len(video)!=1 or len(audio)>1 or len(info['streams'])!=len(video)+len(audio):raise ToneError('externalVideo')
        v=video[0]
        w,h=int(v['width']),int(v['height'])
        fps=Fraction(v['avg_frame_rate'])
        t=Fraction(v['time_base'])
        n=int(v.get('nb_frames',0))
        if (fps.denominator!=1 or fps not in RATES or t.numerator!=1 or not 1<=t.denominator<=1_000_000
            or v.get('codec_name')!='h264' or v.get('pix_fmt')!='yuv420p'
            or v.get('field_order')!='progressive' or v.get('sample_aspect_ratio')!='1:1'
            or v.get('side_data_list') or v.get('disposition',{}).get('attached_pic')
            or any(v.get(key)!=value for key,value in zip(('color_range','color_space','color_transfer','color_primaries'),
                                                         ('tv','bt709','bt709','bt709')))
            or not (2<=n<=2*fps and all(8<=d<=512 and d%8==0 for d in (w,h)) and n*w*h*4<=MAX_RAW)):
            raise ToneError('externalVideo')
        fps=int(fps)
        packets=json.loads(_run(ffprobe,[*READ,'-read_intervals',f'%+#{n+1}','-select_streams','v:0',
                     '-show_packets','-show_streams','-show_entries',
                     'stream=avg_frame_rate,r_frame_rate,time_base,start_pts:packet=pts,duration','-of','json',str(path)],size_limit=64*1024))
        if contiguous_frames(packets,fps)!=n or int(v['duration_ts'])*t!=Fraction(n,fps):
            raise ToneError('externalVideo')
        audio_samples=0
        if audio:
            audio_samples=reverse_audio_proof(path,audio[0],{'frames':n,'fps':fps},ffprobe,lambda _:READ)
            if audio_samples!=n*48000//fps:raise ToneError('externalVideo')
        return Timing(w,h,fps,n,t.denominator,audio_samples)
    except ToneError:raise
    except (ValueError,TypeError,KeyError,ZeroDivisionError) as e:raise ToneError('externalVideo') from e


def _pcm(path,ffmpeg):
    return _run(ffmpeg,['-nostdin',*READ,'-i',str(path),'-map','0:a:0','-c:a','pcm_f32le','-f','f32le','pipe:1'],size_limit=1024**2)


def derive(source,dst,root,ffprobe,ffmpeg):
    if not GATE.acquire(blocking=False):raise ToneError('busy')
    try:
        checked()
        t=proof(source,ffprobe)
        raw=_run(ffmpeg,['-nostdin','-threads','1',*READ,'-i',str(source),'-map','0:v:0',
            '-vf','scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgba',
            '-frames:v',str(t.frames),'-fps_mode','passthrough','-threads','1','-pix_fmt','rgba','-f','rawvideo','pipe:1'])
        if len(raw)!=t.width*t.height*t.frames*4 or not all(a==255 for a in raw[3::4]):raise ToneError('engine')
        effect=verified_result(raw,try_worker(t.width,t.height,raw,root,frames=t.frames,fps=t.fps))
        del raw
        audio=['-map','1:a:0','-c:a','copy'] if t.audio_samples else ['-an']
        inputs=[*READ,'-i',str(source)] if t.audio_samples else []
        _run(ffmpeg,['-nostdin','-f','rawvideo','-pix_fmt','rgba','-s',f'{t.width}x{t.height}','-r',str(t.fps),'-i','pipe:0',
            *inputs,'-map','0:v:0',*audio,'-map_metadata','-1','-map_chapters','-1',
            '-vf','scale=out_color_matrix=bt709:in_range=pc:out_range=tv,setsar=1,format=yuv420p,setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709',
            '-c:v','libx264','-preset','fast','-crf','10','-threads','1','-pix_fmt','yuv420p',
            '-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709:fullrange=off',
            '-colorspace','bt709','-color_trc','bt709','-color_primaries','bt709','-color_range','tv',
            '-video_track_timescale',str(t.timebase),'-movflags','+faststart','-n',str(dst)],input_data=effect,size_limit=8192)
        if proof(dst,ffprobe)!=t:raise ToneError('engine')
        if t.audio_samples:
            source_pcm=_pcm(source,ffmpeg)
            if len(source_pcm)<t.audio_samples*8 or _pcm(dst,ffmpeg)!=source_pcm:raise ToneError('engine')
        return t
    finally:
        GATE.release()

TIMELINE_LIMIT='Frei0r 동영상은 프로젝트와 같은 프레임률의 짧은 일반 SDR MP4/M4V 클립에서만 지원해요.'
# Process-local only: no public asset and no stale derivative after a restart.
_TIMELINE_CACHE=OrderedDict()
_TIMELINE_LOCK=threading.Lock()

def timeline_clip(c):
    return (c.get('kind')=='video' and c.get('ratePercent',100)==100 and c.get('freezeAt') is None
            and c.get('maskShape') in (None,'none') and c.get('blendMode') in (None,'normal')
            and not any(c.get(k) for k in ('reverseVideo','reverseAudio','speedCurve','frameInterpolation',
                'transition','effects','lutId','maskCompound','maskKeys','transformKeys','motionKeys',
                'trackMatte','stabilization','linkedSource','angleGroup','multicamGroup','fadeIn','fadeOut',
                'layerShadow','layerOutline','layerGloss','adjustmentMode','audioDetached')))

def timeline_asset(a):
    return (a.get('type')=='video' and not a.get('proxyUrl') and
            str(a.get('filename',a.get('name',''))).lower().endswith(('.mp4','.m4v'))
            and all(type(a.get(k)) is int and 8<=a[k]<=512 and a[k]%8==0 for k in ('width','height')))

def normalize_inversion(clip):
    """A strict effect is an indivisible record, never a legacy true flag."""
    value=clip.get('frei0rVideoInvert',False)
    old=clip.get('frei0rSeatbeltSourceSha256')
    has_old='frei0rSeatbeltSourceSha256' in clip
    if type(value) is bool and not has_old:
        return True if value else None
    if type(value) is bool and has_old:
        value={'enabled':value,'requiredSourceSha256':old}
    if (type(value) is not dict or set(value)!={'enabled','requiredSourceSha256'}
        or type(value['enabled']) is not bool or not isinstance(value['requiredSourceSha256'],str)
        or not re.fullmatch(r'[a-f0-9]{64}',value['requiredSourceSha256'])
        or has_old and old!=value['requiredSourceSha256']):
        raise ValueError(TIMELINE_LIMIT)
    return dict(value)


def inversion_active(clip):
    value=normalize_inversion(clip)
    return value is True or type(value) is dict and value['enabled']


def strict_source_digest(clip):
    value=normalize_inversion(clip)
    return value['requiredSourceSha256'] if type(value) is dict else None


def require_strict():
    if not frei0r_seatbelt.required() or not frei0r_seatbelt.available():
        raise ToneError('externalUnavailable')


def timeline_bytes(asset_id,source,root,ffprobe,ffmpeg,fps,*,required_digest=None):
    if not _TIMELINE_LOCK.acquire(timeout=10):raise ToneError('busy')
    try:
        def registration():
            try:checked()
            except ToneError:
                _TIMELINE_CACHE.clear()
                raise
        registration()
        if required_digest is not None:
            require_strict()
            if not isinstance(required_digest,str) or not re.fullmatch(r'[a-f0-9]{64}',required_digest):
                raise ToneError('externalUnavailable')
        if type(fps) is not int or fps not in RATES:raise ToneError('externalVideo')
        # Invalidate only from the exact opened bytes, never size/mtime alone.
        try:
            with source.open('rb') as f:body=f.read(MAX_FILE+1)
            if not 0<len(body)<=MAX_FILE or source.suffix.lower() not in ('.mp4','.m4v'):
                raise ToneError('externalVideo')
        except (ToneError,OSError):
            _TIMELINE_CACHE.pop(asset_id,None)
            raise
        digest=sha256(body)
        if required_digest is not None and digest.hexdigest()!=required_digest:
            _TIMELINE_CACHE.pop(asset_id,None)
            raise ToneError('externalUnavailable')
        stamp=(digest.digest(),fps,frei0r_seatbelt.required())
        prior=_TIMELINE_CACHE.pop(asset_id,None)
        if prior and prior[0]==stamp:
            registration()
            _TIMELINE_CACHE[asset_id]=prior
            return prior[1]
        with tempfile.TemporaryDirectory(prefix='.invert-video-timeline-',dir=root) as d:
            src=Path(d)/'input.mp4';dst=Path(d)/'output.mp4'
            src.write_bytes(body)
            if proof(src,ffprobe).fps!=fps:raise ToneError('externalVideo')
            derive(src,dst,root,ffprobe,ffmpeg)
            if dst.stat().st_size>MAX_FILE:raise ToneError('engine')
            result=dst.read_bytes()
        registration()
        _TIMELINE_CACHE[asset_id]=(stamp,result)
        if len(_TIMELINE_CACHE)>3:_TIMELINE_CACHE.popitem(last=False)
        return result
    finally:_TIMELINE_LOCK.release()
