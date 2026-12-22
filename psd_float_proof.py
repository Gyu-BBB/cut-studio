"""Strict read-only PSD v1 Lr32 layer samples, exported as IEEEFP TIFF."""
import hashlib
import math
from pathlib import Path
import struct
import tempfile
import threading
import zlib

import psd_icc
import psb_layers
from psd_io import HEADER
from psd_layers import Reader, packbits

MAX_BYTES=8*1024**2
MAX_PIXELS=262144
MAX_EDGE=1024
MAX_LAYERS=4
ACTIVE=threading.BoundedSemaphore(1)
ERROR='This PSD does not match the bounded float32 raster proof subset.'
# Pinned independently published 32bit5x5.psd profile. Only exact matching
# bytes or Apple's local sRGB profile are sent through as opaque ICC data.
LINEAR_ICC='79bd351c9cda51cb01a2f2feb7a2bfe042aa3ae58904d3d3d1b1ae7317ccea3c'


def read(body):
    if not HEADER.size<=len(body)<=MAX_BYTES:
        raise ValueError(ERROR)
    sig,ver,res,channels,h,w,depth,mode=HEADER.unpack_from(body)
    if (sig,ver,res,channels,depth,mode)!=(b'8BPS',1,bytes(6),3,32,3) or not (
       1<=w<=MAX_EDGE and 1<=h<=MAX_EDGE and w*h<=MAX_PIXELS):
        raise ValueError(ERROR)
    r=Reader(body)
    r.take(HEADER.size)
    color=r.section().d
    if color and (len(color)>4096 or bytes(color[:4])!=b'hdrt'):
        raise ValueError(ERROR)
    s=r.section()
    profile=None
    count=0
    if s.remaining()>2*1024**2:raise ValueError(ERROR)
    while s.remaining():
        count+=1
        sign,key,n=s.unpack('4sHB')
        if sign!=b'8BIM' or count>128:raise ValueError(ERROR)
        s.take(n+(n+1)%2)
        size=s.n('I'); data=s.take(size);s.take(size%2)
        if key==1039:
            if profile or not 128<=size<=psd_icc.MAX_PROFILE:raise ValueError(ERROR)
            profile=bytes(data)
    if not profile or profile!=psd_icc.srgb() and hashlib.sha256(profile).hexdigest()!=LINEAR_ICC:
        raise ValueError(ERROR)
    layers=r.section()
    if layers.section().remaining() or layers.section().remaining() or layers.unpack('4s4s')!=(b'8BIM',b'Lr32'):
        raise ValueError(ERROR)
    info=layers.section()
    tail=layers.d[len(layers.d)-layers.remaining():]
    # Adobe's fixture has 4-byte aligning zeros and these three otherwise
    # unused descriptor types. Never interpret their contents/paths.
    if len(tail)>=2 and bytes(tail[:2])==bytes(2):layers.take(2)
    global_seen=set()
    while layers.remaining():
        if layers.remaining()<=3:
            if any(layers.take(layers.remaining())):raise ValueError(ERROR)
            break
        sig,tag,n=layers.unpack('4s4sI')
        if sig!=b'8BIM' or (tag,n) not in ((b'LMsk',14),(b'Pat3',0),(b'FMsk',12)) or tag in global_seen:raise ValueError(ERROR)
        global_seen.add(tag);layers.take(n);layers.take((-n)%4)
    if r.n('H')!=0 or r.remaining()!=w*h*12:  # container presence only; never decode the composite
        raise ValueError(ERROR)
    n=info.n('h')
    if not 1<=n<=MAX_LAYERS:raise ValueError(ERROR)
    rows=[]
    for i in range(n):
        t,l,b,rr,nc=info.unpack('iiiiH')
        if not (0<=l<rr<=w and 0<=t<b<=h and nc in (3,4)):raise ValueError(ERROR)
        parts=[info.unpack('hI') for _ in range(nc)]
        if {k for k,_ in parts}!=({0,1,2} if nc==3 else {-1,0,1,2}):raise ValueError(ERROR)
        sign,mode,opacity,clip,flags,pad=info.unpack('4s4sBBBB')
        if (sign,mode,clip,pad)!=(b'8BIM',b'norm',0,0) or flags&~11:raise ValueError(ERROR)
        extra=info.section()
        if extra.section().remaining():raise ValueError(ERROR) # no layer mask
        name=psb_layers.layer_name(extra,f'Pixel layer {i+1}')
        rows.append({'name':name,'bounds':(l,t,rr-l,b-t),'opacity':opacity,'visible':not flags&2,'parts':parts})
    for row in rows:
        row['channels']={k:info.take(size) for k,size in row.pop('parts')}
    if info.remaining()>3 or any(info.take(info.remaining())):raise ValueError(ERROR)
    return w,h,profile,rows


def plane_rows(data,w,h):
    r=Reader(data)
    compression=r.n('H')
    size=4*w*h
    if compression==0 and r.remaining()==size:
        b=r.take(size)
        return lambda y:b[4*w*y:4*w*(y+1)]
    if compression==1:
        lengths=[n for n, in struct.iter_unpack('>H',r.take(2*h))]
        offsets=[0]
        for n in lengths:
            if not 1<=n<=8*w+16:raise ValueError(ERROR)
            offsets.append(offsets[-1]+n)
        if r.remaining()!=offsets[-1]:raise ValueError(ERROR)
        b=r.take(offsets[-1])
        return lambda y:packbits(b[offsets[y]:offsets[y+1]],4*w)
    if compression not in (2,3):raise ValueError(ERROR)
    d=zlib.decompressobj()
    try: plain=d.decompress(r.take(r.remaining()),size+1)
    except zlib.error as e:raise ValueError(ERROR) from e
    if len(plain)!=size or not d.eof or d.unconsumed_tail or d.unused_data:raise ValueError(ERROR)
    def row(y):
        v=plain[4*w*y:4*w*(y+1)]
        if compression==2:return v
        acc=0; planes=bytearray(4*w); order=bytearray(4*w)
        for i,delta in enumerate(v):
            acc=(acc+delta)&255;planes[i]=acc
        for i in range(4):order[i::4]=planes[w*i:w*(i+1)]
        return order
    return row


def write(target,w,h,profile,record,*,description=None):
    l,t,sw,sh=record['bounds']
    planes={key:plane_rows(block,sw,sh) for key,block in record['channels'].items()}
    # Big-endian uncompressed, one bounded strip, chunky RGBA IEEEFP, straight alpha.
    def shorts(*values):return struct.pack(f'>{len(values)}H',*values)
    def long(value):return struct.pack('>I',value)
    desc=description or (f'Unedited PSD source layer; rectangle {l},{t},{sw},{sh} on {w}x{h}; '
                         f'opacity {record["opacity"]}/255 unbaked; visible {int(record["visible"])}.')
    description=desc.encode('ascii')+b'\0'
    tags={
        256:(4,1,long(sw)),257:(4,1,long(sh)),258:(3,4,shorts(*([32]*4))),
        259:(3,1,shorts(1)),262:(3,1,shorts(2)),270:(2,len(description),description),
        273:(4,1,bytes(4)),277:(3,1,shorts(4)),278:(4,1,long(sh)),
        279:(4,1,long(sw*sh*16)),284:(3,1,shorts(1)),338:(3,1,shorts(2)),
        339:(3,4,shorts(*([3]*4))),34675:(7,len(profile),profile),
    }
    offset=8+2+12*len(tags)+4
    metadata=bytearray()
    directory={}
    for tag,(kind,n,value) in sorted(tags.items()):
        entry=shorts(tag,kind)+long(n)
        if len(value)>4:
            directory[tag]=entry+long(offset+len(metadata))
            metadata.extend(value)
            if len(metadata)%2:metadata.append(0)
        else:
            directory[tag]=entry+value.ljust(4,b'\0')
    directory[273]=shorts(273,4)+long(1)+long(offset+len(metadata))
    with target.open('xb') as f:
        f.write(b'MM'+shorts(42)+long(8)+shorts(len(tags))+b''.join(directory.values())+bytes(4)+metadata)
        row=bytearray(16*sw)
        opaque=struct.pack('>f',1)*sw
        for y in range(sh):
            for k,key in enumerate((0,1,2,-1)):
                values=planes[key](y) if key in planes else opaque
                if any(not math.isfinite(x) or (key==-1 and not 0<=x<=1) for x, in struct.iter_unpack('>f',values)):
                    raise ValueError(ERROR)
                for i in range(4):row[4*k+i::16]=values[i::4]
            f.write(row)


def dispatch(handler):
    if not ACTIVE.acquire(blocking=False):return handler.payload(429,{'error':ERROR})
    try:
        body=handler.data(MAX_BYTES)
        digest=hashlib.sha256(body).hexdigest()
        with tempfile.TemporaryDirectory(prefix='cut-psd-float-proof-') as d:
            try:
                w,h,profile,rows=read(body)
                index=handler.headers.get('X-PSD-Float-Layer')
                if index is None:
                    return handler.payload(200,{'width':w,'height':h,'digest':digest,'layers':[
                        {k:r[k] for k in ('name','bounds','opacity','visible')} for r in rows]})
                if len(index)!=1 or not index.isascii() or not index.isdecimal() or handler.headers.get('Range'):
                    raise ValueError(ERROR)
                index=int(index)
                if not 0<=index<len(rows) or handler.headers.get('X-PSD-Float-Digest')!=digest:
                    raise ValueError(ERROR)
                target=Path(d)/'cut-studio-original-float32-layer.tiff'
                write(target,w,h,profile,rows[index])
            except (ValueError,struct.error,OSError):
                return handler.payload(422,{'error':ERROR})
            return handler.file(target,downloadable=True)
    finally:
        ACTIVE.release()
