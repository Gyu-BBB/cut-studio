"""Bounded frame-exact alignment of local non-drop MOV/MXF start timecodes."""
from fractions import Fraction
import json
import re
import subprocess
import threading

MAX_SECONDS = 180
RATES = {24, 25, 30, 50, 60}
ID = re.compile(r'[A-Za-z0-9_-]{1,64}')
TC = re.compile(r'([0-9]{2}):([0-5][0-9]):([0-5][0-9])([:;])([0-9]{2})')
GATE = threading.BoundedSemaphore(1)


def start_frame(raw, fps):
    match = TC.fullmatch(raw) if isinstance(raw, str) else None
    if match is None:
        return None
    h, m, s, separator, f = match.groups()
    if separator != ':' or int(h) >= 24 or int(f) >= fps:
        return None
    return ((int(h)*60 + int(m))*60 + int(s))*fps + int(f)


def contiguous_frames(info, fps):
    streams = info.get('streams')
    if not isinstance(streams, list) or len(streams) != 1:
        return None
    stream = streams[0]
    if (str(stream.get('start_pts')) != '0'
            or Fraction(stream['avg_frame_rate']) != fps
            or Fraction(stream['r_frame_rate']) != fps):
        return None
    tick = Fraction(1, fps) / Fraction(stream['time_base'])
    packets = info.get('packets')
    if tick.denominator != 1 or tick <= 0 or not isinstance(packets, list) or not 1 <= len(packets) <= MAX_SECONDS * fps:
        return None
    # Decode order can differ from presentation order (B frames); gaps and
    # duplicate presentation times cannot be silently treated as CFR.
    pts = []
    for packet in packets:
        p, duration = packet.get('pts'), packet.get('duration')
        if type(p) is not int or type(duration) is not int or duration != tick:
            return None
        pts.append(p)
    return len(pts) if all(p == i*tick for i,p in enumerate(sorted(pts))) else None


def inspect(path, ffprobe, file_input, fps):
    result = subprocess.run([ffprobe,'-v','error',*file_input(path.suffix.lower()),
        '-read_intervals',f'%+{MAX_SECONDS + 1}', '-select_streams','V:0',
        '-show_packets','-show_streams','-show_entries',
        'stream=start_pts,avg_frame_rate,r_frame_rate,time_base:packet=pts,duration',
        '-of','json',str(path)], capture_output=True,check=True,timeout=10)
    if len(result.stdout)>2*1024**2 or result.stderr:
        return None
    return contiguous_frames(json.loads(result.stdout),fps)


def alignment(starts, lengths, fps):
    common = max(starts)
    # Do not guess whether sources are intended to wrap past midnight.
    if any(start+count > 24*3600*fps for start,count in zip(starts,lengths)):
        return {'ok':False,'reason':'tcUnsupported'}
    if min(start+count for start,count in zip(starts,lengths)) <= common:
        return {'ok':False,'reason':'tcNoOverlap'}
    return {'ok':True,'offsetFrames':[common-start for start in starts],
            'sourceEndFrames': lengths, 'commonStartFrame':common}


def suggest(payload, read_asset, ffprobe, file_input):
    if not isinstance(payload,dict) or set(payload) != {'assetIds','fps'}:
        return {'ok':False,'reason':'tcUnsupported'}
    ids, fps = payload['assetIds'], payload['fps']
    if (type(fps) is not int or fps not in RATES or not isinstance(ids,list) or not 2<=len(ids)<=4
        or not all(isinstance(x,str) and ID.fullmatch(x) for x in ids)
        or len(set(ids)) != len(ids)):
        return {'ok':False,'reason':'tcUnsupported'}
    if not GATE.acquire(blocking=False):
        return {'ok':False,'reason':'busy'}
    try:
        assets=[read_asset(id_) for id_ in ids]
        starts = []
        for a,p in assets:
            if a.get('type')!='video' or p.suffix.lower() not in {'.mov','.mxf'} or not 0<a['duration']<=MAX_SECONDS:
                return {'ok':False,'reason':'tcUnsupported'}
            timecode=a.get('sourceMetadata',{}).get('timecode')
            if not timecode:
                return {'ok':False,'reason':'tcMissing'}
            start=start_frame(timecode,fps)
            if start is None:
                return {'ok':False,'reason':'tcUnsupported'}
            starts.append(start)
        lengths=[inspect(p,ffprobe,file_input,fps) for _,p in assets]
        if any(count is None for count in lengths):
            return {'ok':False,'reason':'tcUnsupported'}
        return alignment(starts,lengths,fps)
    except (OSError,subprocess.SubprocessError,ValueError,TypeError,KeyError,ZeroDivisionError):
        return {'ok':False,'reason':'tcUnsupported'}
    finally:
        GATE.release()
