"""Short, sample-placed audio chunks for scrubbing the timeline.

GET /api/x/audio-scrub/<asset id>?part=N returns the original sound from ``N * PART``
seconds as 48 kHz 16-bit stereo PCM without a header.  Chunks overlap by ``TAIL``, so a
snippet never needs two of them.  Silence is kept where a stream starts late or has a gap:
frame ``n`` of a chunk is always source time ``N * PART + n / RATE``.
"""
from __future__ import annotations
from collections import OrderedDict
import subprocess
from threading import BoundedSemaphore, Lock

PART=4
TAIL=.25
RATE=48000
SIZE=int((PART+TAIL)*RATE)*4
MAX_PART=43200//PART
TIMEOUT=20
KEEP=16
FAILED='이 소스의 소리를 읽지 못했어요.'
_CACHE=OrderedDict()
_LOCK=Lock()
_SLOTS=BoundedSemaphore(2)


def command(ffmpeg,input_args,path,part):
    length=PART+TAIL
    return [ffmpeg,'-v','error','-nostdin','-threads','1','-ss',str(part*PART),*input_args,'-i',str(path),
            '-map','0:a:0','-vn','-sn','-dn',
            '-af',f'aresample={RATE}:async=1:first_pts=0,apad=whole_dur={length},atrim=duration={length}',
            '-ac','2','-c:a','pcm_s16le','-f','s16le','-']


def chunk(ffmpeg,input_args,path,part):
    info=path.stat();key=(str(path),info.st_mtime_ns,info.st_size,part)
    with _LOCK:
        if key in _CACHE:
            _CACHE.move_to_end(key);return _CACHE[key]
    if not _SLOTS.acquire(timeout=TIMEOUT):raise ValueError(FAILED)
    try:
        run=subprocess.run(command(ffmpeg,input_args,path,part),stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        raise ValueError(FAILED) from None
    finally:_SLOTS.release()
    if run.returncode or len(run.stdout)!=SIZE:raise ValueError(FAILED)
    with _LOCK:
        _CACHE[key]=run.stdout
        while len(_CACHE)>KEEP:_CACHE.popitem(last=False)
    return run.stdout


def serve(request):
    value=request.arg('part','')
    if set(request.query)!={'part'} or not value.isascii() or not value.isdigit() or len(value)>5 or int(value)>MAX_PART:
        raise ValueError('소리 구간이 올바르지 않아요.')
    app=request.app
    asset,path=app.read_asset(request.tail)
    if asset['type'] not in ('audio','video') or not asset.get('hasAudio') or int(value)*PART>=asset['duration']:
        raise ValueError('이 구간에는 소리가 없어요.')
    body=chunk(app.FFMPEG,app.file_input(path.suffix.lower()),path,int(value))
    handler=request.handler
    handler.send_response(200);handler.safety()
    handler.send_header('Content-Type','application/octet-stream');handler.send_header('Content-Length',str(len(body)));handler.end_headers()
    handler.wfile.write(body)


def register(registry):
    registry.get('audio-scrub/*',serve)
