"""Bounded positive clip speed and silent single-frame video holds."""
from math import floor

RATES = (50, 75, 100, 125, 150, 200)
INVALID = '이 클립의 속도 또는 정지 프레임 설정을 사용할 수 없어요.'
RANGE = '이 속도로 재생할 원본 프레임이 부족해요.'

def spec(clip, kind):
    rate = clip.get('ratePercent', 100)
    freeze = clip.get('freezeAt')
    if isinstance(rate, bool) or not isinstance(rate, (int, float)) or rate not in RATES:
        raise ValueError(INVALID)
    if freeze is not None and (isinstance(freeze, bool) or not isinstance(freeze, (int, float)) or not 0 <= freeze < 1800):
        raise ValueError(INVALID)
    if (rate != 100 or freeze is not None) and (
        kind not in ('audio', 'video') or clip.get('avPeerId') or clip.get('audioDetached') or clip.get('maskKeys') or clip.get('maskFrameEdits')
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
    if rate == 100 and freeze is None:
        return None
    if start + length > max_frame:
        raise ValueError(RANGE)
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
    rate = clip['ratePercent']
    # Compensate for <=1 microsecond of input timebase rounding at 0.5x.
    # Otherwise a frame mathematically on a boundary can slip one position.
    return [f'{src}settb=AVTB', f'setpts=(PTS-STARTPTS)*100/{rate}-2',
            f'fps={fps}:start_time=0:round=up', f'trim=end_frame={round(duration*fps)}', f'setpts=PTS-STARTPTS+{start:.6f}/TB']
