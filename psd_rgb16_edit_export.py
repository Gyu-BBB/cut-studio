"""Re-export archival PSD layer pixels with exact edited opacity/visibility/name."""
import json
from pathlib import Path
import struct
import tempfile
import threading

import psd_rgb16_copy
import psd_rgb16_source
from psd_export_layers import label_bytes
from psd_rgb16_layer_proof import row_reader
from psd_io import HEADER
from psd_icc import resource_bytes

DENIED='Editable RGB16 PSD needs an archived 16-bit layer copy, an opaque unchanged full-canvas base, and only layer names, visibility or exact byte opacity edits.'
MAX_PIXELS=1_000_000
ACTIVE=threading.BoundedSemaphore(1)


def sized(data):
    return struct.pack('>I',len(data))+data


def write(path,w,h,profile,layers):
    if not 1<=w*h<=MAX_PIXELS or not 1<=len(layers)<=3:
        raise ValueError(DENIED)
    base=layers[0]
    if base['bounds']!=(0,0,w,h) or not base['visible'] or base['opacity']!=255:
        raise ValueError(DENIED)
    rows=[]
    for layer in layers:
        x,y,lw,lh=layer['bounds']
        rows.append({k:row_reader(block,lw,lh) for k,block in layer['channels'].items()})
    if -1 in rows[0] and any(rows[0][-1](y)!=b'\xff'*(2*w) for y in range(h)):
        raise ValueError(DENIED)

    def record(layer):
        x,y,lw,lh=layer['bounds']
        return (struct.pack('>iiiiH',y,x,y+lh,x+lw,len(layer['channels']))+
                b''.join(struct.pack('>hI',k,len(block)) for k,block in layer['channels'].items())+
                b'8BIMnorm'+bytes((layer['opacity'],0,0 if layer['visible'] else 2,0))+
                sized(bytes(8)+label_bytes(layer['name'])))
    topdown=list(reversed(layers))
    descriptors=struct.pack('>h',len(layers))+b''.join(record(l) for l in topdown)
    length=len(descriptors)+sum(len(block) for layer in layers for block in layer['channels'].values())
    padding=(-length)%4
    resources=resource_bytes(profile)
    # Keep all original layer channel bytes, including PackBits and alpha.
    # Only the layer records and independent RAW composite are regenerated.
    with path.open('xb') as out:
        out.write(HEADER.pack(b'8BPS',1,bytes(6),3,h,w,16,3))
        out.write(bytes(4)+sized(resources)+struct.pack('>I',20+length+padding)+bytes(8)+
                  b'8BIMLr16'+struct.pack('>I',length+padding)+descriptors)
        for layer in topdown:
            for block in layer['channels'].values():
                out.write(block)
        out.write(bytes(padding+2))
        present=[(layer,readers) for layer,readers in zip(layers[1:],rows[1:]) if layer['visible'] and layer['opacity']]
        denom=255*65535
        for c in range(3):
            for y in range(h):
                low=rows[0][c](y)
                hit=[(layer,rd) for layer,rd in present if layer['bounds'][1]<=y<layer['bounds'][1]+layer['bounds'][3]]
                if not hit:
                    out.write(low)
                    continue
                row=bytearray(low)
                for layer,rd in hit:
                    x,t,lw,_=layer['bounds']
                    alpha=rd[-1](y-t) if -1 in rd else b'\xff'*(2*lw)
                    upper=rd[c](y-t)
                    values=zip(struct.iter_unpack('>H',upper),struct.iter_unpack('>H',alpha),strict=True)
                    for i,((front,),(a,)) in enumerate(values):
                        pos=2*(x+i)
                        back=(row[pos]<<8)|row[pos+1]
                        delta=(front-back)*a*layer['opacity']
                        sample=back+(delta+denom//2)//denom
                        row[pos]=sample>>8;row[pos+1]=sample&255
                out.write(row)



def dispatch(handler,normalize,read_asset,media):
    if not ACTIVE.acquire(blocking=False):
        return handler.payload(429,{'error':DENIED})
    try:
        with tempfile.TemporaryDirectory(prefix='cut-edited-rgb16-') as tmp:
            try:
                if handler.headers.get('Range'):
                    raise ValueError(DENIED)
                actual=normalize(json.loads(handler.data(3*1024**2)))
                if not 1<=actual['width']*actual['height']<=MAX_PIXELS:
                    raise ValueError(DENIED)
                original=psd_rgb16_source.original_for(actual,normalize,read_asset,media,layer_edits=True)
                by_track={c['trackId']:c for c in actual['clips']}
                ordered=[t for t in actual['tracks'] if t['id'] in by_track]
                layers=[]
                for i,t in enumerate(ordered):
                    w,h,profile,record=psd_rgb16_copy.read(original,3,(actual['width'],actual['height']),original_layer=i)
                    record.update(name=t['name'],visible=not t['muted'],opacity=round(by_track[t['id']]['opacity']*255))
                    layers.append(record)
                target=Path(tmp)/'cut-studio-edited-rgb16.psd'
                write(target,w,h,profile,layers)
            except (KeyError,TypeError,ValueError,OSError,struct.error,StopIteration):
                return handler.payload(422,{'error':DENIED})
            return handler.file(target,downloadable=True)
    finally:
        ACTIVE.release()
