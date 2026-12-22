"""Standalone Lr32 name/visibility editing; never quantize through the timeline."""
import hashlib
import json
import math
from pathlib import Path
import struct
import tempfile
import threading

import psd_float_proof as proof
from psd_export_layers import label_bytes
from psd_icc import resource_bytes
from psd_io import HEADER
from psd_layers import Reader

ACTIVE=threading.BoundedSemaphore(1)
ERROR='Requires a local ordinary float32 PSD with an unchanged opaque base and one exact normal raster overlay.'
MAX_EDIT=2048
ONE=struct.pack('>f',1.0)


def safe_name(name):
    return (type(name) is str and bool(name) and name.strip()==name and all(c.isprintable() for c in name)
            and len(name.encode('utf-16-be'))<=160)


def inspect(body):
    w,h,profile,rows=proof.read(body)
    src=Reader(memoryview(body)[HEADER.size:])
    if src.section().remaining() or src.section().d!=resource_bytes(profile):
        raise ValueError(ERROR)
    layers=src.section()
    if layers.section().remaining() or layers.section().remaining() or layers.unpack('4s4s')!=(b'8BIM',b'Lr32'):
        raise ValueError(ERROR)
    layers.section()
    # No global layer masks, optional HDR settings, external links or metadata.
    if layers.remaining()>3 or any(layers.take(layers.remaining())):
        raise ValueError(ERROR)
    if len(rows)!=2 or not rows[1]['visible'] or rows[1]['opacity']!=255 or rows[1]['bounds']!=(0,0,w,h):
        raise ValueError(ERROR)
    for row in rows:
        if not safe_name(row['name']):
            raise ValueError(ERROR)
        _,_,rw,rh=row['bounds']
        row['decoded']={}
        for channel,block in row['channels'].items():
            reader=proof.plane_rows(block,rw,rh)
            packed=b''.join(reader(y) for y in range(rh))
            for v, in struct.iter_unpack('>f',packed):
                if not math.isfinite(v) or channel==-1 and not 0<=v<=1:
                    raise ValueError(ERROR)
            row['decoded'][channel]=packed
    base=rows[1]['decoded']
    if -1 in base and base[-1]!=ONE*(w*h):
        raise ValueError(ERROR)
    original=src.take(src.remaining())
    if original[:2]!=bytes(2) or original[2:]!=b''.join(composite(w,h,rows)):
        raise ValueError(ERROR)
    return w,h,profile,rows


def composite(w,h,rows):
    over,base=rows
    x,t,ow,oh=over['bounds']
    for k in range(3):
        packed=base['decoded'][k]
        if not over['visible'] or not over['opacity']:
            yield packed
            continue
        image=bytearray(packed)
        upper=over['decoded'][k];alpha=over['decoded'].get(-1)
        for y in range(oh):
            for u in range(ow):
                a=struct.unpack_from('>f',alpha,(y*ow+u)*4)[0] if alpha is not None else 1.0
                if a==0:
                    continue
                i=4*(y*ow+u);j=4*((y+t)*w+x+u)
                if a==1 and over['opacity']==255:
                    image[j:j+4]=upper[i:i+4]
                else:
                    src=struct.unpack_from('>f',upper,i)[0];back=struct.unpack_from('>f',packed,j)[0]
                    struct.pack_into('>f',image,j,back+(src-back)*(a*over['opacity']/255))
        yield image


def edit(rows,changes):
    if (type(changes) is not list or len(changes)!=2 or any(type(op) is not dict or op.keys()!={'name','visible'}
            or not safe_name(op['name']) or type(op['visible']) is not bool for op in changes)
            or not changes[1]['visible']):
        raise ValueError(ERROR)
    return [{**row,**change} for row,change in zip(rows,changes,strict=True)]


def section(data):
    return struct.pack('>I',len(data))+data


def write(target,w,h,profile,rows):
    def record(row):
        x,y,rw,rh=row['bounds']
        return (struct.pack('>iiiiH',y,x,y+rh,x+rw,len(row['channels']))+
                b''.join(struct.pack('>hI',key,len(channel)) for key,channel in row['channels'].items())+
                b'8BIMnorm'+bytes((row['opacity'],0,0 if row['visible'] else 2,0))+
                section(bytes(8)+label_bytes(row['name'])))
    hdr=struct.pack('>h',len(rows))+b''.join(record(row) for row in rows)
    length=len(hdr)+sum(len(channel) for row in rows for channel in row['channels'].values())
    pad=(-length)%4
    with target.open('xb') as out:
        out.write(HEADER.pack(b'8BPS',1,bytes(6),3,h,w,32,3)+bytes(4)+section(resource_bytes(profile)))
        out.write(struct.pack('>I',20+length+pad)+bytes(8)+b'8BIMLr32'+struct.pack('>I',length+pad)+hdr)
        for row in rows:
            for channel in row['channels'].values():
                out.write(channel)
        out.write(bytes(pad+2))
        for plane in composite(w,h,rows):
            out.write(plane)
        if out.tell()>proof.MAX_BYTES:
            raise ValueError(ERROR)


def dispatch(handler):
    if not ACTIVE.acquire(blocking=False):
        return handler.payload(429,{'error':ERROR})
    try:
        with tempfile.TemporaryDirectory(prefix='cut-psd-float-edit-') as temp:
            try:
                if handler.headers.get('Range'):
                    raise ValueError(ERROR)
                request=Reader(handler.data(proof.MAX_BYTES+MAX_EDIT+4))
                size=request.n('I')
                if not 1<=size<=MAX_EDIT:
                    raise ValueError(ERROR)
                options=json.loads(bytes(request.take(size)))
                body=request.take(request.remaining())
                if len(body)>proof.MAX_BYTES:raise ValueError(ERROR)
                digest=hashlib.sha256(body).hexdigest()
                w,h,profile,rows=inspect(body)
                if options=={'operation':'inspect'}:
                    return handler.payload(200,{'width':w,'height':h,'digest':digest,'layers':[
                        {k:r[k] for k in ('name','bounds','opacity','visible')} for r in rows]})
                if (type(options) is not dict or options.keys()!={'operation','digest','edits'}
                    or options['digest']!=digest or options['operation'] not in ('psd','tiff')):
                    raise ValueError(ERROR)
                edited=edit(rows,options['edits'])
                if options['operation']=='psd':
                    target=Path(temp)/'cut-studio-edited-float32.psd'
                    write(target,w,h,profile,edited)
                else:
                    target=Path(temp)/'cut-studio-float32-composite.tiff'
                    fused={'bounds':(0,0,w,h),'name':'Composite','opacity':255,'visible':True,
                           'channels':{k:bytes(2)+v for k,v in enumerate(composite(w,h,edited))}}
                    proof.write(target,w,h,profile,fused,description='Rendered float32 composite; full opacity. ICC preserved.')
            except (ValueError,TypeError,KeyError,UnicodeError,struct.error,OSError,OverflowError):
                return handler.payload(422,{'error':ERROR})
            return handler.file(target,downloadable=True)
    finally:
        ACTIVE.release()
