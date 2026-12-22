"""Small, read-only allowlist of editorial metadata from an original source probe."""
import re
import unicodedata

_TIMECODE = re.compile(r'[0-9]{2}:[0-5][0-9]:[0-5][0-9][:;][0-9]{2}')
_REEL_KEYS = ('reel_name', 'reel', 'tape_name', 'tape', 'com.apple.quicktime.reel')
_CAMERA_MAKE_KEYS = ('com.apple.quicktime.make', 'camera_make', 'make', 'manufacturer')
_CAMERA_MODEL_KEYS = ('com.apple.quicktime.model', 'camera_model', 'model', 'camera')


def _label(value):
    if not isinstance(value, str):
        return ''
    # Keep values small; don't carry invisible controls or bidi overrides to the UI.
    return ''.join(ch for ch in value[:256] if unicodedata.category(ch) not in {'Cc', 'Cf', 'Cs'}).strip()[:120]


def _tags(obj):
    if not isinstance(obj, dict) or not isinstance(obj.get('tags'), dict):
        return {}
    return {k.lower(): v for k, v in obj['tags'].items()}


def _first(sources, keys, accept=bool):
    for tags in sources:
        for key in keys:
            value = _label(tags.get(key))
            if accept(value):
                return value
    return ''


def from_probe(d, video, suffix):
    streams = d.get('streams', [])
    container = _tags(d.get('format'))
    video_tags = _tags(video)
    sources = (video_tags, container)
    timecode_tracks = tuple(_tags(s) for s in streams if s.get('codec_type') == 'data'
                            and s.get('codec_tag_string') == 'tmcd')
    result = {}
    tc = _first((*sources, *timecode_tracks), ('timecode',), _TIMECODE.fullmatch)
    if tc:
        result['timecode'] = tc
    reel = _first(sources, _REEL_KEYS)
    if reel:
        result['reel'] = reel
    elif suffix == '.mxf':
        # An MXF material package has a label, not necessarily a physical reel.
        material = _first((container,), ('material_package_name',))
        if material:
            result['materialPackage'] = material
    make = _first(sources, _CAMERA_MAKE_KEYS)
    model = _first(sources, _CAMERA_MODEL_KEYS)
    if make:
        result['cameraMake'] = make
    if model:
        result['cameraModel'] = model
    audio = []
    for stream in streams:
        if stream.get('codec_type') != 'audio':
            continue
        n, index = stream.get('channels'), stream.get('index')
        if type(n) is not int or not 1 <= n <= 1024 or type(index) is not int or index < 0:
            continue
        audio.append({'index': index, 'channels': n, 'layout': _label(stream.get('channel_layout')),
                      'codec': _label(stream.get('codec_name'))})
        if len(audio) == 32:
            break
    if audio:
        result['audio'] = audio
    return result


def browser_preview_timing(container, video, suffix):
    """Preserve known zero-based H.264/HEVC MP4/MOV input video presentation clock.

    Do not infer variable cadence from average vs nominal frame rate. Use the
    stream's reported timescale for passthrough when this local format profile
    is known. Other sources keep the legacy browser derivative policy.
    """
    if suffix not in {'.mov','.mp4','.m4v'} or video.get('codec_name') not in {'h264','hevc'}:
        return []
    clock=video.get('time_base')
    if not isinstance(clock,str) or not re.fullmatch(r'1/[1-9][0-9]{0,6}',clock):
        return []
    denominator=int(clock.split('/')[1])
    if not 24<=denominator<=1_000_000:
        return []
    def zero(value):
        return isinstance(value,str) and re.fullmatch(r'0(?:\.0{1,9})?',value) is not None
    if not zero(video.get('start_time')) or not zero(container.get('start_time')):
        return []
    return ['-fps_mode:v','passthrough','-enc_time_base:v',f'1:{denominator}',
            '-video_track_timescale',str(denominator)]
