"""Bounded positive clip speed and silent single-frame video holds."""
from math import floor, isfinite, ceil
from functools import lru_cache
import subprocess
import json

from multicam_timecode import contiguous_frames
import re
import curve_audio

RATES = (50, 75, 100, 125, 150, 200)
INVALID = '이 클립의 속도 또는 정지 프레임 설정을 사용할 수 없어요.'
REVERSE_LIMIT = '역재생은 시퀀스와 같은 정수 프레임률로 가져온 호환 MP4/M4V 영상의 짧은 구간만 지원해요.'
MAX_REVERSE_PIXELS=90_000_000
LINEAR_CURVE = 'linear-150-50'
ASCENDING_CURVE = 'linear-50-150'
CURVES=(LINEAR_CURVE,ASCENDING_CURVE)
_CUSTOM_CURVE=re.compile(r'linear-custom-([1-9][0-9]{1,2})')

def curve_start(mode):
    if mode==LINEAR_CURVE:return 150
    if mode==ASCENDING_CURVE:return 50
    if type(mode) is str:
        m=_CUSTOM_CURVE.fullmatch(mode)
        if m:
            start=int(m[1])
            if 25<=start<=175 and start!=100:return start
    return None
CURVE_LIMIT = '속도 곡선은 시퀀스와 같은 프레임률의 3초 이하 호환 MP4/M4V 영상만 지원해요.'
CURVE_CONFLICT = '이 속도 곡선은 기존 사각형·타원형 위치 추적만 지원해요. 다른 추적·마스크·효과나 미디어 연결은 먼저 해제하세요.'
CURVE_MASK_PIXELS = 90_000_000
HOLD_LIMIT = '정지 시작은 첫 프레임 이후로 지정하세요. 정지 길이는 2–12프레임이며 뒤에 최소 그 세 배의 프레임이 남아야 해요.'
HOLD_MASK = '정지 구간을 넣으려면 기존 마스크 추적을 먼저 해제하세요.'

def validate_curve_hold(raw, length):
    if 'curveHold' not in raw:
        return None
    h=raw['curveHold']
    if (type(h) is not dict or set(h)!={'frame','frames'}
        or type(h['frame']) is not int or type(h['frames']) is not int
        or not 1<=h['frame']<length or not 2<=h['frames']<=12
        or length-h['frame']<3*h['frames']):
        raise ValueError(HOLD_LIMIT)
    if raw.get('maskKeys'):
        raise ValueError(HOLD_MASK)
    return {'frame':h['frame'],'frames':h['frames']}


def curve_mask(clip):
    keys=clip.get('maskKeys')
    if (clip.get('maskShape') not in ('rectangle','ellipse') or clip.get('maskFeather') or clip.get('maskInvert')
        or any(clip.get(k) for k in ('cropLeft','cropRight','cropTop','cropBottom'))
        or not isinstance(keys,list) or not 2<=len(keys)<=16):
        return False
    last=-1
    for k in keys:
        if (not isinstance(k,dict) or k.get('ease','linear')!='linear' or
            any(type(k.get(name)) not in (int,float) or not 0<=k[name]<=1 for name in ('t','x','y')) or k['t']<=last):
            return False
        last=k['t']
    return True

def curve_mask_cost(asset, width, height, scale, length):
    fit=min(width/asset['width'],height/asset['height'])*scale
    return max(2,ceil(asset['width']*fit/2)*2)*max(2,ceil(asset['height']*fit/2)*2)*length

def curve_source_clock(clip, fps):
    # T is the timeline PTS of the exact retimed video frame from video_filters().
    start=round(clip['start']*fps)
    length=round(clip['duration']*fps)
    j=f'clip(floor(T*{fps}-{start}+0.5),0,{length-1})'
    rate=curve_start(clip['speedCurve'])
    num=f'{rate}*{length}*({j})+({100-rate})*({j})*({j})'
    return f'(({start}+floor(({num})/{100*length}))/{fps})'


def curve_conflict(clip):
    return (any(clip.get(k) for k in ('transition','audioCrossfade','audioFX',
        'maskFrameEdits','maskSimilarity','maskCompound','stabilization','motionKeys','transformKeys','volumeKeys',
        'multicamGroup','trackMatte','effects','lutId','avPeerId','audioDetached','audioFromVideo',
        'fadeIn','fadeOut','audioFadeIn','audioFadeOut')) or
        (((clip.get('maskShape') or 'none')!='none' or clip.get('maskKeys')) and not curve_mask(clip)) or clip.get('blendMode') not in (None,'normal') or any(clip.get(k) is not None for k in ('endX','endY')))

def validate_curve(raw, asset, fps, start, source, limit, kind, max_frame, length):
    if curve_start(raw.get('speedCurve')) is None or raw.get('frameInterpolation') or kind!='video' or raw.get('ratePercent',100)!=100 or raw.get('reverseVideo') or raw.get('freezeAt') is not None:
        raise ValueError(INVALID)
    if curve_conflict(raw):
        raise ValueError(CURVE_CONFLICT)
    info=(asset or {}).get('reverseSource') or {}
    if (info.get('fps')!=fps or not 8<=length<=3*fps or start+length>max_frame
        or source+length>min(limit,info.get('frames',0))
        or asset['width']*asset['height']*(length+source%fps)>MAX_REVERSE_PIXELS):
        raise ValueError(CURVE_LIMIT)
    hold=validate_curve_hold(raw,length)
    patch={'speedCurve':raw['speedCurve']}
    if hold is not None:patch['curveHold']=hold
    if 'curveAudio' in raw:
        samples=(asset or {}).get('reverseAudioSamples')
        if (raw['curveAudio'] is not True or hold is not None or curve_audio.RATE%fps
            or type(samples) is not int or not (source+length)*(curve_audio.RATE//fps)<=samples<=curve_audio.RATE*REVERSE_AUDIO_MAX_INPUT_SECONDS):
            raise ValueError(curve_audio.ERROR)
        patch['curveAudio']=True
    return length,patch

TRACKED_STEP_LIMIT = '추적이 있는 두 단계 배속은 같은 프레임률의 3초 이하 영상에서 사각형·타원의 기존 직선 위치 추적만 지원해요.'
TRACKED_STEP_LOCKED = '이 배속이나 마스크를 바꾸려면 현재 추적을 끄거나 두 단계 배속을 실행 취소하세요.'

def validate_step_mask(raw, asset, fps, source, limit, length):
    span=raw.get('maskSourceSpan')
    if (not isinstance(span,dict) or set(span)!={'assetId','fps','startFrame','frames'}
        or span['assetId']!=raw.get('assetId') or not asset or span['assetId']!=asset['id']
        or type(span['fps']) is not int or span['fps']!=fps
        or type(span['startFrame']) is not int or type(span['frames']) is not int
        or raw.get('kind')!='video' or curve_conflict(raw) or not curve_mask(raw)
        or raw.get('frameInterpolation') or raw.get('speedCurve') or raw.get('reverseVideo')
        or raw.get('curveHold') or raw.get('freezeAt') is not None):
        raise ValueError(TRACKED_STEP_LIMIT)
    first,total=span['startFrame'],span['frames']
    profile=asset.get('reverseSource') or {}
    if (profile.get('fps')!=fps or first<0 or not 18<=total<=3*fps or total%3
        or first+total>min(limit,profile.get('frames',0))):
        raise ValueError(TRACKED_STEP_LIMIT)
    allowed=((200,first,total//3),(50,first+2*total//3,2*total//3))
    if (raw.get('ratePercent'),source,length) not in allowed:
        raise ValueError(TRACKED_STEP_LIMIT)
    return dict(span)

def step_mask_clock(clip, fps):
    # Convert the sampled source frame back into the authored track's
    # normalized domain. Map that progress onto overlay_position's virtual
    # timeline clock; the underlying key positions/times remain untouched.
    span=clip['maskSourceSpan']
    start=round(clip['start']*fps)
    length=round(clip['duration']*fps)
    off=round(clip['sourceIn']*fps)-span['startFrame']
    j=f'clip(floor(T*{fps}-{start}+0.5),0,{length-1})'
    return f'(({start}+{length}*({off}+floor(({j})*{clip["ratePercent"]}/100))/{span["frames"]})/{fps})'


def curve_input(clip, fps):
    # Seek to a whole second, then trim exact decoded frames in the bounded filter.
    source=round(clip['sourceIn']*fps)
    length=round(clip['duration']*fps)
    whole,offset=divmod(source,fps)
    return whole,(length+offset)/fps+.12,offset


MOTION_INTERPOLATION='motion'
INTERPOLATION_LIMIT='모션 보간은 같은 프레임률의 짧은 0.5× 또는 0.75× 호환 MP4/M4V 영상에서만 사용할 수 있어요.'
INTERPOLATION_ENGINE='이 FFmpeg에는 모션 보간 필터가 없어요. 일반 배속으로 바꾸거나 FFmpeg를 업데이트하세요.'
INTERPOLATION_FORMATS=frozenset(('mp4','prores422'))
INTERPOLATION_OUTPUT='모션 보간은 시퀀스 프레임률의 H.264 MP4 또는 ProRes 422 MOV 내보내기만 지원해요.'
INTERPOLATION_BUDGET=30_000_000

@lru_cache(maxsize=4)
def have_motion_interpolation(ffmpeg):
    try:
        probe=subprocess.run([ffmpeg,'-hide_banner','-h','filter=minterpolate'],capture_output=True,text=True,timeout=3)
        return not probe.returncode and any(line.startswith('Filter minterpolate') for line in probe.stdout.splitlines())
    except (OSError, subprocess.TimeoutExpired):
        return False

def validate_interpolation_output(export_format, output_fps, sequence_fps, *, isolated=False):
    if isolated or export_format not in INTERPOLATION_FORMATS or output_fps not in (None,sequence_fps):
        raise ValueError(INTERPOLATION_OUTPUT)


def interpolation_profile(rate):
    # source movement per timeline frame as numerator / denominator;
    # never sample through a fractional boundary at the end of this clip.
    return {50:(1,2,1),75:(3,4,2)}[rate]


def interpolation_cost(clip, fps, width, height):
    numerator,denominator,weight=interpolation_profile(clip.get('ratePercent',50))
    count=round(clip['duration']*fps)*numerator//denominator
    return width*height*(count+round(clip['sourceIn']*fps)%fps)*weight


def validate_interpolation(raw, asset, fps, source, length):
    if (raw.get('frameInterpolation')!=MOTION_INTERPOLATION or raw.get('kind')!='video' or raw.get('ratePercent') not in (50,75)
        or raw.get('speedCurve') or raw.get('reverseVideo') or raw.get('freezeAt') is not None or interpolation_conflict(raw)):
        raise ValueError(INTERPOLATION_LIMIT)
    info=(asset or {}).get('reverseSource') or {}
    w,h=(asset or {}).get('width',0),(asset or {}).get('height',0)
    numerator,denominator,weight=interpolation_profile(raw['ratePercent'])
    count=length*numerator//denominator
    if (info.get('fps')!=fps or not 8<=length<=2*fps or length%denominator or source+count>info.get('frames',0)
        or min(w,h)<64 or min(w,h)>720 or max(w,h)>1280 or w%2 or h%2
        or w*h*(count+source%fps)*weight>INTERPOLATION_BUDGET):
        raise ValueError(INTERPOLATION_LIMIT)

def interpolation_conflict(c):
    return curve_conflict(c) or bool(c.get('maskKeys')) or (c.get('maskShape') or 'none')!='none'

def interpolation_input(clip,fps):
    length=round(clip['duration']*fps)
    whole,offset=divmod(round(clip['sourceIn']*fps),fps)
    numerator,denominator,_=interpolation_profile(clip.get('ratePercent',50))
    return whole,(length*numerator//denominator+offset)/fps+.12,offset

def interpolation_filters(src,clip,fps):
    length=round(clip['duration']*fps)
    _,_,offset=interpolation_input(clip,fps)
    numerator,denominator,_=interpolation_profile(clip.get('ratePercent',50))
    count=length*numerator//denominator
    first=denominator*2
    # Restore exact source clock and pad with in-range edge clones.
    # After discarding padding, every numerator-th interpolated tick corresponds
    # to the requested rational source time. Reindex on the timeline clock.
    return [f'{src}trim=start_frame={offset}:end_frame={offset+count}',
            'format=yuv420p',f'settb=1/{fps}','setpts=N',f'fps={fps}:start_time=0',
            'tpad=start_mode=clone:start=2:stop_mode=clone:stop=4',
            f'minterpolate=fps={fps*denominator}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:mb_size=8:search_param=12:vsbmc=1:scd=fdiff:scd_threshold=10',
            f'settb=1/{denominator*fps}',f'trim=start_pts={first}:end_pts={first+length*numerator}',
            *([f"select='not(mod(n,{numerator}))'"] if numerator>1 else []),
            f'settb=1/{fps}',f'setpts=N+{round(clip["start"]*fps)}']

def reverse_source_info(stream, ext, audio_ok):
    rate=stream.get('r_frame_rate')
    if ext not in {'.mp4','.m4v'} or stream.get('codec_name')!='h264' or stream.get('pix_fmt') not in {'yuv420p','yuvj420p'} or not audio_ok:
        return None
    if not isinstance(rate,str) or not re.fullmatch(r'[1-9][0-9]?/1',rate) or rate!=stream.get('avg_frame_rate'):return None
    fps=int(rate.split('/')[0])
    n=stream.get('nb_frames')
    if not isinstance(n,str) or not re.fullmatch(r'[1-9][0-9]{0,8}',n):return None
    try:
        duration=float(stream.get('duration','0'))
        start=float(stream.get('start_time','0'))
        if not isfinite(duration) or not isfinite(start) or abs(duration*fps-int(n))>.05 or abs(start)>.0001:return None
    except (TypeError, ValueError):
        return None
    return {'fps':fps,'frames':int(n)}

REVERSE_AUDIO_RATE = 48_000
REVERSE_AUDIO_MAX_INPUT_SECONDS = 30
REVERSE_AUDIO_LIMIT = '역재생 소리는 시작점이 0인 48kHz 스테레오 AAC 원본의 길이가 30초 이하인 정속(CFR) 영상만 지원해요. 오디오 효과·페이드·전환은 먼저 제거하세요.'


def reverse_audio_source_info(stream):
    if (stream.get('codec_name')!='aac' or stream.get('profile')!='LC'
        or stream.get('channels')!=2 or stream.get('channel_layout')!='stereo'
        or stream.get('sample_rate')!='48000' or stream.get('time_base')!='1/48000'
        or stream.get('start_pts')!=0):
        return None
    samples=stream.get('duration_ts')
    return samples if type(samples) is int and samples>0 else None


def reverse_audio_packets(packets, samples):
    if not isinstance(packets,list) or len(packets)>REVERSE_AUDIO_RATE*REVERSE_AUDIO_MAX_INPUT_SECONDS//1024+2:
        return False
    position=0
    for i,p in enumerate(packets):
        pts,duration=p.get('pts'),p.get('duration')
        side=p.get('side_data_list',[])
        if type(pts) is not int or type(duration) is not int or not 1<=duration<=1024:
            return False
        if i==0 and pts==-1024 and duration==1024 and side==[
                {'side_data_type':'Skip Samples','skip_samples':1024,'discard_padding':0}]:
            continue
        if pts!=position or side or i<len(packets)-1 and duration!=1024:
            return False
        position+=duration
    return position==samples


def reverse_audio_proof(path, stream, info, ffprobe, file_input):
    samples=reverse_audio_source_info(stream)
    if (not samples or samples>REVERSE_AUDIO_RATE*REVERSE_AUDIO_MAX_INPUT_SECONDS
        or info['frames']>info['fps']*REVERSE_AUDIO_MAX_INPUT_SECONDS or REVERSE_AUDIO_RATE%info['fps']):
        return None
    def probe(select, n, entries):
        r=subprocess.run([ffprobe,'-v','error',*file_input(path.suffix.lower()),'-read_intervals',f'%+#{n}',
            '-select_streams',select,'-show_packets','-show_streams','-show_entries',entries,'-of','json',str(path)],
            check=True,capture_output=True,timeout=3)
        if r.stderr or len(r.stdout)>512*1024:
            raise ValueError('invalid reverse proof')
        return json.loads(r.stdout)
    try:
        video=probe('V:0',info['frames']+1,'stream=start_pts,avg_frame_rate,r_frame_rate,time_base:packet=pts,duration')
        if contiguous_frames(video,info['fps'])!=info['frames']:
            return None
        audio=probe('a:0',samples//1024+3,'packet=pts,duration:packet_side_data=side_data_type,skip_samples,discard_padding')
        return samples if reverse_audio_packets(audio.get('packets'),samples) else None
    except (ValueError,KeyError,TypeError,ZeroDivisionError,OSError,subprocess.SubprocessError):
        return None


def validate_reverse_audio(raw, asset, fps, source, length):
    if ('reverseAudio' not in raw):
        return
    if (raw['reverseAudio'] is not True or raw.get('reverseVideo') is not True
        or REVERSE_AUDIO_RATE%fps
        or (asset or {}).get('width',0)*(asset or {}).get('height',0)*(length+source%fps)>MAX_REVERSE_PIXELS
        or any(raw.get(k) for k in ('audioCrossfade','audioFX','audioFadeIn','audioFadeOut','multicamGroup'))
        or (source+length)*(REVERSE_AUDIO_RATE//fps)>min(
            (asset or {}).get('reverseAudioSamples',0),REVERSE_AUDIO_RATE*REVERSE_AUDIO_MAX_INPUT_SECONDS)):
        raise ValueError(REVERSE_AUDIO_LIMIT)


def reverse_audio_filter(source, length, start, fps):
    step=REVERSE_AUDIO_RATE//fps
    a,b,delay=source*step,(source+length)*step,start*step
    return f'atrim=start_sample={a}:end_sample={b},asetpts=PTS-STARTPTS,areverse,asetpts=N/SR/TB,adelay={delay}S:all=1'


def validate_reverse(asset,fps,source,length):
    info=asset.get('reverseSource') or {}
    if (info.get('fps')!=fps or source+length>info.get('frames',0) or length>3*fps
        or asset['width']*asset['height']*length>MAX_REVERSE_PIXELS):
        raise ValueError(REVERSE_LIMIT)

RANGE = '이 속도로 재생할 원본 프레임이 부족해요.'

def spec(clip, kind, *, allow_step_mask=False):
    rate = clip.get('ratePercent', 100)
    freeze = clip.get('freezeAt')
    reverse = clip.get('reverseVideo',False)
    if type(reverse) is not bool or reverse and (kind!='video' or rate!=100 or freeze is not None):
        raise ValueError(INVALID)
    if isinstance(rate, bool) or not isinstance(rate, (int, float)) or rate not in RATES:
        raise ValueError(INVALID)
    if freeze is not None and (isinstance(freeze, bool) or not isinstance(freeze, (int, float)) or not 0 <= freeze < 1800):
        raise ValueError(INVALID)
    if (rate != 100 or freeze is not None or reverse) and (
        kind not in ('audio', 'video') or clip.get('avPeerId') or clip.get('audioDetached') or (clip.get('maskKeys') and not allow_step_mask) or clip.get('maskFrameEdits') or (reverse and clip.get('maskSimilarity'))
        or clip.get('audioFromVideo') or (freeze is not None and (kind != 'video' or rate != 100))
    ):
        raise ValueError(INVALID)
    return int(rate), freeze

def source_frames(length, rate):
    return (length * rate + 99) // 100

def source_end(clip, fps):
    anchor = clip.get('freezeAt')
    if anchor is not None:
        return anchor + 1 / fps
    length = round(clip['duration'] * fps)
    return clip['sourceIn'] + source_frames(length, clip.get('ratePercent', 100)) / fps

def validate_explicit(raw, fps, start, source, source_cap, kind, max_frame, length, *, allow_step_mask=False):
    rate, freeze = spec(raw, kind, allow_step_mask=allow_step_mask)
    if rate == 100 and freeze is None and not raw.get('reverseVideo'):
        return None
    if start + length > max_frame:
        raise ValueError(RANGE)
    if raw.get('reverseVideo'):
        if source+length>source_cap:raise ValueError(RANGE)
        return length, {'reverseVideo':True, **({'reverseAudio':True} if raw.get('reverseAudio') is True else {})}
    if freeze is not None:
        hold = floor(freeze * fps + .5 + 1e-8)
        if not 0 <= hold < source_cap or source + length > source_cap:
            raise ValueError(RANGE)
        return length, {'freezeAt': hold / fps}
    if source + source_frames(length, rate) > source_cap:
        raise ValueError(RANGE)
    return length, {'ratePercent': rate}

def reverse_input(clip, fps):
    seconds,offset=divmod(round(clip['sourceIn']*fps),fps)
    return seconds,(offset+round(clip['duration']*fps)+2)/fps,offset


def video_filters(src, clip, fps):
    duration, start = clip['duration'], clip['start']
    rate=curve_start(clip.get('speedCurve'))
    if rate is not None:
        length=round(duration*fps)
        _,_,offset=curve_input(clip,fps)
        # Map each input frame k to the earliest output j with S(j)>=k.
        # fps takes the newest frame at equal timestamps and holds across
        # gaps. The exact decoded output sequence is floor(S(j)).
        # Rationalized quadratic root avoids subtracting two nearly equal
        # values for shallow ramps. Both endpoints stay strictly positive.
        root=f'(200*{length}*N/({rate}*{length}+sqrt({rate}*{rate}*{length}*{length}+400*({100-rate})*{length}*N)))'
        if clip.get('curveHold'):
            h=clip['curveHold']
            p,extra=h['frame'],h['frames']
            tail=length-p
            # Invert the virtual clock. Timestamp all original frame anchors
            # through hold start as usual. Move later anchors beyond the
            # extra hold, then compress them to the unchanged exclusive Out.
            inv=(f'st(0,{root});ceil(if(lte(ld(0),{p}+0.00000001),ld(0),'
                 f'{p+extra}+(ld(0)-{p})*{tail-extra}/{tail})-0.00000001)')
        else:
            inv=f'ceil({root}-0.00000001)'
        return [f'{src}trim=start_frame={offset}:end_frame={offset+length}',f'settb=1/{fps}',f"setpts='{inv}'",
                f'fps={fps}:start_time=0:round=near',f'tpad=stop_mode=clone:stop={length}',
                f'trim=end_frame={length}',f'settb=1/{fps}',f'setpts=N+{round(start*fps)}']
    if clip.get('freezeAt') is not None:
        # Repeat the first decoded frame before the normal alpha/color/transform pipeline.
        init = f'{src}trim=end_frame=1,loop=loop=-1:size=1:start=0'
        return [init, f'trim=end_frame={round(duration*fps)}', f'settb=1/{fps}', f'setpts=N+{round(start*fps)}']
    if clip.get('reverseVideo'):
        if clip.get('reverseAudio'):
            _,_,offset=reverse_input(clip,fps)
            prefix=[f'{src}trim=start_frame={offset}:end_frame={offset+round(duration*fps)}']
        else:
            prefix=[f'{src}setpts=PTS-STARTPTS',f'fps={fps}:start_time=0:round=near',f'trim=end_frame={round(duration*fps)}']
        return [*prefix,'reverse',f'settb=1/{fps}',f'setpts=N+{round(start*fps)}']
    rate = clip['ratePercent']
    # Compensate for <=1 microsecond of input timebase rounding at 0.5x.
    # Otherwise a frame mathematically on a boundary can slip one position.
    return [f'{src}settb=AVTB', f'setpts=(PTS-STARTPTS)*100/{rate}-2',
            f'fps={fps}:start_time=0:round=up', f'trim=end_frame={round(duration*fps)}',
            f'settb=1/{fps}', f'setpts=N+{round(start*fps)}']
