"""Bounded positive clip speed and silent single-frame video holds."""
from math import floor, isfinite
import re

RATES = (50, 75, 100, 125, 150, 200)
INVALID = '이 클립의 속도 또는 정지 프레임 설정을 사용할 수 없어요.'
REVERSE_LIMIT = '역재생은 시퀀스와 같은 정수 프레임률로 가져온 호환 MP4/M4V 영상의 짧은 구간만 지원해요.'
MAX_REVERSE_PIXELS=90_000_000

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

def validate_reverse(asset,fps,source,length):
    info=asset.get('reverseSource') or {}
    if (info.get('fps')!=fps or source+length>info.get('frames',0) or length>3*fps
        or asset['width']*asset['height']*length>MAX_REVERSE_PIXELS):
        raise ValueError(REVERSE_LIMIT)

RANGE = '이 속도로 재생할 원본 프레임이 부족해요.'

def spec(clip, kind):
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
        kind not in ('audio', 'video') or clip.get('avPeerId') or clip.get('audioDetached') or clip.get('maskKeys') or clip.get('maskFrameEdits') or (reverse and clip.get('maskSimilarity'))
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

def validate_explicit(raw, fps, start, source, source_cap, kind, max_frame, length):
    rate, freeze = spec(raw, kind)
    if rate == 100 and freeze is None and not raw.get('reverseVideo'):
        return None
    if start + length > max_frame:
        raise ValueError(RANGE)
    if raw.get('reverseVideo'):
        if source+length>source_cap:raise ValueError(RANGE)
        return length, {'reverseVideo':True}
    if freeze is not None:
        hold = floor(freeze * fps + .5 + 1e-8)
        if not 0 <= hold < source_cap or source + length > source_cap:
            raise ValueError(RANGE)
        return length, {'freezeAt': hold / fps}
    if source + source_frames(length, rate) > source_cap:
        raise ValueError(RANGE)
    return length, {'ratePercent': rate}

def video_filters(src, clip, fps):
    duration, start = clip['duration'], clip['start']
    if clip.get('freezeAt') is not None:
        # Repeat the first decoded frame before the normal alpha/color/transform pipeline.
        init = f'{src}trim=end_frame=1,loop=loop=-1:size=1:start=0'
        return [init, f'trim=end_frame={round(duration*fps)}', f'settb=1/{fps}', f'setpts=N+{round(start*fps)}']
    if clip.get('reverseVideo'):
        return [f'{src}setpts=PTS-STARTPTS',f'fps={fps}:start_time=0:round=near',
                f'trim=end_frame={round(duration*fps)}','reverse',f'settb=1/{fps}',f'setpts=N+{round(start*fps)}']
    rate = clip['ratePercent']
    # Compensate for <=1 microsecond of input timebase rounding at 0.5x.
    # Otherwise a frame mathematically on a boundary can slip one position.
    return [f'{src}settb=AVTB', f'setpts=(PTS-STARTPTS)*100/{rate}-2',
            f'fps={fps}:start_time=0:round=up', f'trim=end_frame={round(duration*fps)}',
            f'settb=1/{fps}', f'setpts=N+{round(start*fps)}']
