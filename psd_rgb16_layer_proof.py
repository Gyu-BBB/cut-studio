"""Download one preserved RGB16 source-layer raster, never an edited 16-bit claim."""
from array import array
import json
from pathlib import Path
import struct
import tempfile
import threading
import zlib

import psd_icc
import psd_rgb16_copy
import psd_rgb16_source
from psd_layers import Reader, chunk, packbits

DENIED='The chosen layer must be part of the unedited local RGB16 PSD copy.'
ACTIVE=threading.BoundedSemaphore(1)


def row_reader(block,w,h):
    r=Reader(block)
    compression=r.n('H')
    if compression==0:
        packed=r.take(2*w*h)
        if r.remaining():raise ValueError(DENIED)
        return lambda y:packed[2*w*y:2*w*(y+1)]
    if compression!=1:raise ValueError(DENIED)
    offsets=array('I',[0])
    for length, in struct.iter_unpack('>H',r.take(h*2)):
        if not 1<=length<=4*w+16:raise ValueError(DENIED)
        offsets.append(offsets[-1]+length)
    packed=r.take(offsets[-1])
    if r.remaining():raise ValueError(DENIED)
    return lambda y:packbits(packed[offsets[y]:offsets[y+1]],2*w)


def write(target,w,h,profile,record):
    l,t,sw,sh=record['bounds']
    planes={key:row_reader(block,sw,sh) for key,block in record['channels'].items()}
    with target.open('xb') as file:
        file.write(b'\x89PNG\r\n\x1a\n')
        chunk(file,b'IHDR',struct.pack('>IIBBBBB',sw,sh,16,6,0,0,0))
        chunk(file,b'iCCP',psd_icc.png_profile_payload(profile))
        chunk(file,b'tEXt',b'PSDSourceRectangle\x00'+f'{l},{t},{sw},{sh};{w},{h}'.encode('ascii'))
        chunk(file,b'tEXt',b'PSDSourceLayerOpacity\x00'+f'{record["opacity"]}/255'.encode('ascii'))
        chunk(file,b'tEXt',b'PSDSourceLayerVisible\x00'+(b'yes' if record['visible'] else b'no'))
        pack=zlib.compressobj(3)
        row=bytearray(sw*8+1)
        solid=bytes([255])*(sw*2)
        for y in range(sh):
            for k in range(4):
                key=k if k<3 else -1
                samples=planes[key](y) if key in planes else solid
                row[1+2*k::8]=samples[::2]
                row[2+2*k::8]=samples[1::2]
            data=pack.compress(row)
            if data:chunk(file,b'IDAT',data)
        chunk(file,b'IDAT',pack.flush())
        chunk(file,b'IEND',b'')


def dispatch(handler,normalize,read_asset,media):
    if not ACTIVE.acquire(blocking=False):
        return handler.payload(429,{'error':DENIED})
    try:
        with tempfile.TemporaryDirectory(prefix='cut-original-rgb16-layer-') as tmp:
            try:
                req=json.loads(handler.data(3*1024**2))
                if type(req) is not dict or set(req)!={'project','clipId'} or handler.headers.get('Range'):
                    raise ValueError(DENIED)
                actual=normalize(req['project'])
                original=psd_rgb16_source.original_for(actual,normalize,read_asset,media)
                by_track={c['trackId']:c for c in actual['clips']}
                ordered=[by_track[t['id']] for t in actual['tracks'] if t['id'] in by_track]
                index=next(i for i,c in enumerate(ordered) if c['id']==req['clipId'])
                w,h,profile,layer=psd_rgb16_copy.read(original,3,(actual['width'],actual['height']),original_layer=index)
                proof=Path(tmp)/'cut-studio-original-rgb16-layer.png'
                write(proof,w,h,profile,layer)
            except (KeyError,TypeError,ValueError,OSError,struct.error,StopIteration):
                return handler.payload(422,{'error':DENIED})
            return handler.file(proof,downloadable=True)
    finally:
        ACTIVE.release()
