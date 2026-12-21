"""Bounded FFmpeg audio waveform envelopes for existing local media."""
from collections import OrderedDict
from concurrent.futures import Future, TimeoutError as FutureTimeout
import math
import re
import subprocess
from threading import Lock, BoundedSemaphore

RATE = 16000
MAX_RANGE = 1800
BINS = 320
TIMEOUT = 20
CACHE_SIZE = 144
_LOCK = Lock()
_SLOTS = BoundedSemaphore(2)
_CACHE = OrderedDict()
_INFLIGHT = {}
_NUMBER = rb'([+-]?[0-9]+(?:\.[0-9]*)?(?:[eE][+-]?[0-9]+)?)'
_MIN = re.compile(rb'^lavfi\.astats\.Overall\.Min_level=' + _NUMBER + rb'\s*$')
_MAX = re.compile(rb'^lavfi\.astats\.Overall\.Max_level=' + _NUMBER + rb'\s*$')


def _number(query, key, default):
    values = query.get(key)
    if not values:
        return default
    if len(values) != 1 or len(values[0]) > 18:
        raise ValueError('Invalid waveform range.')
    try:
        result = float(values[0])
    except (TypeError, ValueError):
        raise ValueError('Invalid waveform range.') from None
    if not math.isfinite(result):
        raise ValueError('Invalid waveform range.')
    return result


def _peak(val):
    return round(max(-1, min(1, val)) * 1000)


def _decode(path, ffmpeg, input_args, start, duration, bins):
    block = max(1, math.ceil(duration * RATE / bins))
    audio_filter = (
        f'atrim=duration={duration:.6f},aresample={RATE},aformat=sample_fmts=flt,'
        f'asetpts=N/SR/TB,asetnsamples=n={block}:p=0,'
        'astats=metadata=1:reset=1:measure_perchannel=none:measure_overall=Min_level+Max_level,'
        'ametadata=mode=print:file=-'
    )
    args = [ffmpeg, '-v','error','-nostdin','-threads','1','-filter_threads','1',
            '-ss', f'{start:.6f}', *input_args, '-i', str(path), '-map','0:a:0',
            '-vn','-sn','-dn','-af', audio_filter,
            '-t', f'{duration+.1:.6f}', '-f','null','-']
    try:
        run = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        raise ValueError('Waveform analysis timed out.') from None
    if run.returncode:
        raise ValueError('The waveform could not be read.')
    pairs=[]
    min_level=None
    for line in run.stdout.splitlines():
        if line.startswith(b'frame:'):
            min_level=None
        elif (m := _MIN.fullmatch(line)):
            min_level=_peak(float(m[1]))
        elif (m := _MAX.fullmatch(line)) and min_level is not None:
            pairs.append((min_level,_peak(float(m[1]))))
            min_level=None
            if len(pairs) >= bins:
                break
    return {'state':'complete','step':block/RATE,'duration':duration,'peaks':pairs}


def waveform(asset, path, ffmpeg, input_args, query):
    """Read first audio stream; no user-controlled path and no mutation of source files."""
    if not asset.get('hasAudio') or asset.get('type') not in ('video','audio'):
        return {'state':'complete','step':0,'duration':0,'peaks':[]}
    extent=float(asset['duration'])
    start=round(_number(query, 'start', 0), 3)
    if start < 0 or start >= extent:
        raise ValueError('Invalid waveform start.')
    duration=round(min(_number(query, 'duration', MAX_RANGE),extent-start), 6)
    if not 0 < duration <= MAX_RANGE:
        raise ValueError('Invalid waveform duration.')
    # Clip ranges are bounded, and resizing the timeline does not recompute the audio.
    stat=path.stat()
    key=(str(path), stat.st_mtime_ns, stat.st_size, start, duration)
    with _LOCK:
        if key in _CACHE:
            _CACHE.move_to_end(key)
            return _CACHE[key]
        future=_INFLIGHT.get(key)
        creator=future is None
        if creator:
            if not _SLOTS.acquire(blocking=False):
                return {'state':'busy'}
            future=_INFLIGHT[key]=Future()
    if not creator:
        try:
            return future.result(timeout=TIMEOUT+1)
        except FutureTimeout:
            return {'state':'busy'}
    try:
        result=_decode(path,ffmpeg,input_args,start,duration,BINS)
        with _LOCK:
            _CACHE[key]=result
            _CACHE.move_to_end(key)
            while len(_CACHE)>CACHE_SIZE:
                _CACHE.popitem(last=False)
        future.set_result(result)
        return result
    except Exception as exc:
        future.set_exception(exc)
        raise
    finally:
        with _LOCK:
            _INFLIGHT.pop(key,None)
            _SLOTS.release()
