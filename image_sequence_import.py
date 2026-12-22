"""Bounded numbered image upload. The server generates every local input path."""
from __future__ import annotations

import json
import re
import struct
import subprocess
import tempfile
import threading
from pathlib import Path

FPS = (24, 25, 30, 50, 60)
MAX_FRAMES = 240
MAX_HEADER = 64 * 1024
MAX_FRAME = 16 * 1024**2
MAX_UPLOAD = 96 * 1024**2
MAX_PIXELS = 120_000_000
NAME = re.compile(r"((?:[^\x00-\x1f\x7f/\\]*[^\x00-\x1f\x7f/\\0-9])?)([0-9]{1,8})\.(png|jpe?g)", re.I)
SLOT = threading.BoundedSemaphore(1)

LIMIT = '이미지 시퀀스는 2~240장, 총 96MiB까지 가져올 수 있어요.'
MANIFEST = '번호가 붙은 같은 이름의 PNG 또는 JPEG 파일을 선택하세요.'
INVALID = '이미지 시퀀스 파일을 읽지 못했어요.'
RASTER = '이미지 시퀀스는 해상도가 서로 같은 불투명 8비트 SDR 이미지여야 해요.'
ENCODE = '이미지 시퀀스를 영상으로 만드는 중 오류가 났어요.'
GAP = '이미지 시퀀스에 빠지거나 중복된 프레임 번호가 있어요.'


def read_manifest(request, available):
    if available<1 or available>MAX_UPLOAD+MAX_HEADER+4:
        raise ValueError(LIMIT)
    head=request.read(4)
    if len(head)!=4:raise ValueError(INVALID)
    n=int.from_bytes(head,'big')
    if not 1<=n<=MAX_HEADER or n>available-4:
        raise ValueError(INVALID)
    raw=request.read(n)
    if len(raw)!=n:raise ValueError(INVALID)
    data=json.loads(raw)
    if type(data) is not dict or set(data)!={'fps','frames'} or type(data['fps']) is not int or data['fps'] not in FPS:
        raise ValueError(INVALID)
    frames=data['frames']
    if type(frames) is not list or not 2<=len(frames)<=MAX_FRAMES:
        raise ValueError(LIMIT)
    prefix=codec=None
    rows=[]
    for item in frames:
        if type(item) is not dict or set(item)!={'name','bytes'} or type(item['name']) is not str:
            raise ValueError(MANIFEST)
        name,size=item['name'],item['bytes']
        m=NAME.fullmatch(name) if len(name)<=120 else None
        if not m:raise ValueError(MANIFEST)
        stem,digits,ext=m.groups()
        fmt='png' if ext.lower()=='png' else 'jpeg'
        if prefix is None:prefix,codec=stem,fmt
        if stem!=prefix or fmt!=codec:raise ValueError(MANIFEST)
        if type(size) is not int or not 1<=size<=MAX_FRAME:raise ValueError(LIMIT)
        rows.append((int(digits),size))
    total=sum(size for _,size in rows)
    if total>MAX_UPLOAD:raise ValueError(LIMIT)
    if total!=available-n-4:raise ValueError(INVALID)
    low=min(num for num,_ in rows)
    if sorted(num for num,_ in rows)!=list(range(low,low+len(rows))):
        raise ValueError(GAP)
    return data['fps'], prefix.strip(' -_.') or 'Sequence',codec,[(num-low+1,size) for num,size in rows]


def png_dimensions(path):
    """Allow plain opaque 8-bit gray/RGB; reject PNG transparency and animation."""
    with path.open('rb') as f:
        if f.read(8)!=b'\x89PNG\r\n\x1a\n':raise ValueError(INVALID)
        head=f.read(8)
        if head!=b'\0\0\0\rIHDR':raise ValueError(INVALID)
        raw=f.read(13)
        if len(raw)!=13:raise ValueError(INVALID)
        w,h,depth,kind,*_=struct.unpack('>IIBBBBB',raw)
        if depth!=8 or kind not in (0,2):raise ValueError(RASTER)
        f.seek(4,1)
        size=path.stat().st_size
        while f.tell()+12<=size:
            n,kind=struct.unpack('>I4s',f.read(8))
            if n+4>size-f.tell():raise ValueError(INVALID)
            if kind in (b'tRNS',b'acTL'):raise ValueError(RASTER)
            f.seek(n+4,1)
            if kind==b'IEND':
                if n or f.tell()!=size:raise ValueError(INVALID)
                return w,h
        raise ValueError(INVALID)


def jpeg_dimensions(path, ffprobe):
    with path.open('rb') as f:
        if f.read(2)!=b'\xff\xd8':raise ValueError(INVALID)
    result=subprocess.run([ffprobe,'-v','error','-protocol_whitelist','file','-f','mjpeg',
        '-show_entries','stream=codec_name,width,height,pix_fmt','-of','json',str(path)],
        capture_output=True,timeout=4)
    if result.returncode:raise ValueError(INVALID)
    [video]=json.loads(result.stdout).get('streams',[]) or [{}]
    if video.get('codec_name')!='mjpeg' or video.get('pix_fmt') not in (
        'gray','yuvj420p','yuvj422p','yuvj444p','yuvj440p','yuv420p','yuv422p','yuv444p','yuv440p'):
        raise ValueError(RASTER)
    return video.get('width',0),video.get('height',0)


def encode_sequence(root,ext,codec,fps,frame_count,ffmpeg,ffprobe,*,threads=2,encode_timeout=90):
    """Native encoder shared only with callers that stage canonical local filenames."""
    output=root/'sequence.mov'
    result=subprocess.run([ffmpeg,'-v','error','-nostdin','-xerror','-protocol_whitelist','file',
        '-f','image2','-pattern_type','sequence','-framerate',str(fps),
        '-start_number','1','-start_number_range','1','-err_detect','explode','-c:v',
        'png' if codec=='png' else 'mjpeg','-i',str(root/f'%04d.{ext}'),
        '-map','0:v:0','-map_metadata','-1','-an','-threads',str(threads),'-c:v','qtrle','-pix_fmt','rgb24',str(output)],
        capture_output=True,timeout=encode_timeout)
    if result.returncode or not output.is_file():raise ValueError(ENCODE)
    result=subprocess.run([ffprobe,'-v','error','-protocol_whitelist','file','-f','mov','-select_streams','v:0',
        '-show_entries','stream=nb_frames,avg_frame_rate,duration','-of','json',str(output)],
        capture_output=True,timeout=5)
    rows_out=json.loads(result.stdout or b'{}').get('streams',[])
    if result.returncode or len(rows_out)!=1:raise ValueError(ENCODE)
    row=rows_out[0]
    if row.get('nb_frames')!=str(frame_count) or row.get('avg_frame_rate')!=f'{fps}/1' or abs(float(row.get('duration',0))-frame_count/fps)>1e-5:
        raise ValueError(ENCODE)
    return output


def dispatch(handler, store_media, ffmpeg, ffprobe, media, asset_id):
    count=int(handler.headers.get('Content-Length','0'))
    try:
        fps,label,codec,rows=read_manifest(handler.rfile,count)
    except (UnicodeError, json.JSONDecodeError):
        raise ValueError(INVALID) from None
    if not SLOT.acquire(blocking=False):raise ValueError('다른 이미지 시퀀스를 가져오는 중이에요.')
    try:
        with tempfile.TemporaryDirectory(prefix='cut-image-sequence-') as tmp:
            root=Path(tmp)
            ext='png' if codec=='png' else 'jpg'
            dims=None
            for index,remaining in rows:
                file=root/f'{index:04}.{ext}'
                with file.open('xb') as f:
                    while remaining:
                        chunk=handler.rfile.read(min(1024**2,remaining))
                        if not chunk:raise ValueError(INVALID)
                        f.write(chunk);remaining-=len(chunk)
                current=png_dimensions(file) if codec=='png' else jpeg_dimensions(file,ffprobe)
                w,h=current
                if not 1<=w<=3840 or not 1<=h<=3840 or w*h*len(rows)>MAX_PIXELS or (dims and current!=dims):
                    raise ValueError(RASTER)
                dims=current
            output=encode_sequence(root,ext,codec,fps,len(rows),ffmpeg,ffprobe)
            try:
                asset=store_media(output,asset_id,label+'.mov')
            except (ValueError,OSError,subprocess.SubprocessError):
                for suffix in ('.mov','-preview.mp4','.json'):
                    (media/(asset_id+suffix)).unlink(missing_ok=True)
                raise ValueError(ENCODE) from None
        return handler.payload(201,{'asset':asset,'frames':len(rows),'fps':fps})
    except (subprocess.SubprocessError,OSError):
        raise ValueError(ENCODE) from None
    finally:
        SLOT.release()
