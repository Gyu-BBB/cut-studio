"""Bounded straight alpha sRGB Multiply or normal source-over of RGB16 planes."""
import struct

from psd_icc import srgb
from psd_rgb16_layer_proof import row_reader

DENIED='RGB16 needs an opaque full-canvas normal backdrop and at most one Multiply overlay in trusted sRGB.'
LIMIT=1_000_000
MAX=65535


def composed_rows(w,h,profile,layers):
    if not 1<=w*h<=LIMIT or not 1<=len(layers)<=3:
        raise ValueError(DENIED)
    base=layers[0]
    modes=[layer.get('blendMode','normal') for layer in layers]
    if (base['bounds']!=(0,0,w,h) or not base['visible'] or base['opacity']!=255 or modes[0]!='normal' or
        any(mode not in ('normal','multiply') for mode in modes) or modes.count('multiply')>1 or
        ('multiply' in modes and profile!=srgb())):
        raise ValueError(DENIED)
    rows=[]
    for layer in layers:
        x,y,lw,lh=layer['bounds']
        rows.append({k:row_reader(block,lw,lh) for k,block in layer['channels'].items()})
    if -1 in rows[0] and any(rows[0][-1](y)!=b'\xff'*(2*w) for y in range(h)):
        raise ValueError(DENIED)

    present=[(layer,readers) for layer,readers in zip(layers[1:],rows[1:]) if layer['visible'] and layer['opacity']]
    for c in range(3):
        for y in range(h):
            low=rows[0][c](y)
            hit=[(layer,rd) for layer,rd in present if layer['bounds'][1]<=y<layer['bounds'][1]+layer['bounds'][3]]
            if not hit:
                yield c,low
                continue
            row=bytearray(low)
            for layer,rd in hit:
                x,t,lw,_=layer['bounds']
                alpha=rd[-1](y-t) if -1 in rd else b'\xff'*(2*lw)
                upper=rd[c](y-t)
                values=zip(struct.iter_unpack('>H',upper),struct.iter_unpack('>H',alpha),strict=True)
                multiply=layer.get('blendMode')=='multiply'
                denom=255*MAX*(MAX if multiply else 1)
                for i,((front,),(a,)) in enumerate(values):
                    pos=2*(x+i)
                    back=(row[pos]<<8)|row[pos+1]
                    distance=back*(front-MAX) if multiply else front-back
                    delta=distance*a*layer['opacity']
                    sample=back+(delta+denom//2)//denom
                    row[pos]=sample>>8;row[pos+1]=sample&255
            yield c,row
