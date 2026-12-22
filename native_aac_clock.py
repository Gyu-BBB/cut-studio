"""Conservative 48-kHz MOV-family AAC sample-zero certification."""

import json
import subprocess
from fractions import Fraction

EXTENSIONS = {'.mov', '.mp4', '.m4v', '.m4a'}
MAX_SECONDS = 30


def eligible(info, ext):
    if ext not in EXTENSIONS:
        return False
    try:
        fmt = info['format']
        streams = info['streams']
        audio = [s for s in streams if s['codec_type'] == 'audio']
        if len(audio) != 1 or not {'mov', 'mp4'} <= set(fmt['format_name'].split(',')):
            return False
        a = audio[0]
        return (0 < Fraction(fmt['duration']) <= MAX_SECONDS
                and Fraction(fmt['start_time']) == 0
                and a['codec_name'] == 'aac' and a['profile'] == 'LC'
                and a['sample_rate'] == '48000' and a['time_base'] == '1/48000'
                and a['start_pts'] == 0 and a['channels'] in (1, 2)
                and a.get('codec_tag_string') == 'mp4a'
                and 0 < a['duration_ts'] <= MAX_SECONDS * 48000)
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return False


def contiguous(frames, duration):
    # AAC-LC's final frame may include encoder padding beyond the declared
    # sample count. The render separately stops at the declared audio end.
    if not 1 <= len(frames) <= 3000:
        return False
    count = 0
    for f in frames:
        if f.get('best_effort_timestamp') != count or not 1 <= f['nb_samples'] <= 1024:
            return False
        count += f['nb_samples']
    return duration <= count <= duration + 1023


def verify(path, info, ffprobe, demux_opts):
    try:
        r = subprocess.run([ffprobe, '-v', 'error', '-threads', '1', *demux_opts,
                            '-enable_drefs', '0', '-use_absolute_path', '0',
                            '-select_streams', 'a:0', '-show_frames',
                            '-show_entries', 'frame=best_effort_timestamp,nb_samples',
                            '-of', 'json', str(path)],
                           capture_output=True, check=True, timeout=5)
        if r.stderr.strip() or len(r.stdout) > 500_000:
            return None
        duration = next(s['duration_ts'] for s in info['streams'] if s['codec_type'] == 'audio')
        return duration if contiguous(json.loads(r.stdout)['frames'], duration) else None
    except (OSError, subprocess.SubprocessError, KeyError, StopIteration, TypeError, ValueError):
        return None
