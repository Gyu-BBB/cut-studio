"""A derived, verified short BT.709 video via the single pinned invert0r."""
from dataclasses import dataclass
from fractions import Fraction
import json
import stat
import subprocess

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
