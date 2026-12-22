"""Portable RAW PSB v2 writer for one or two ordinary editable RGB8 layers."""
import json
import shutil
import struct
import tempfile
import threading

import psb_layers
import psd_icc
import psd_matte_export
from psd_export_layers import label_bytes
from psd_io import HEADER, PSD_MIME
from srgb_still import NEUTRAL, UNSUPPORTED

ERROR=('Editable PSB export requires one opaque full-canvas RGBA PNG and optionally one ordinary '
       'full-canvas RGBA PNG overlay, without effects, masks, blends or transforms.')
LOCK=threading.BoundedSemaphore(1)


def plan(project,frame):
    w,h,fps=(project[k] for k in ('width','height','fps'))
    if (type(frame) is not int or frame<0 or not 1<=w*h<=psb_layers.MAX_PIXELS or
        project.get('trackAdjustment') or project.get('trackColorAdjustment') or
        any(c.get('transition') for c in project['clips'])):
        raise ValueError(ERROR)
    order={t['id']:i for i,t in enumerate(project['tracks']) if not t['muted']}
    clips=sorted((c for c in project['clips'] if c['trackId'] in order and
                  round(c['start']*fps)<=frame<round((c['start']+c['duration'])*fps)),
                 key=lambda c:order[c['trackId']])
    if not 1<=len(clips)<=2 or len({c['trackId'] for c in clips})!=len(clips) or clips[0]['opacity']!=1:
        raise ValueError(ERROR)
    result=[]
    for c in clips:
        if (c['kind']!='image' or (c['x'],c['y'])!=(.5,.5) or any(c.get(k,v)!=v for k,v in NEUTRAL.items() if k!='opacity')
            or any(c.get(k) for k in UNSUPPORTED) or c.get('freezeAt') is not None):
            raise ValueError(ERROR)
        name=project['tracks'][order[c['trackId']]]['name']
        result.append((name,c['assetId'],int(c['opacity']*255+.5)))
    return w,h,result


def encode(f,w,h,layers,profile):
    """Rows use their document raster coordinates. No Adobe companion data."""
    pixel=w*h
    if (not 1<=pixel<=psb_layers.MAX_PIXELS or not 1<=len(layers)<=2 or not profile or profile!=psd_icc.srgb()
        or any(len(raw)!=pixel*4 or type(op) is not int or not 0<=op<=255 for _,raw,op in layers)
        or layers[0][2]!=255 or any(x!=255 for x in layers[0][1][3::4])):
        raise ValueError(ERROR)
    profile_data=psd_icc.resource_bytes(profile)
    records=[]
    for name,_,opacity in layers:
        extra=bytes(8)+label_bytes(name)
        geometry=struct.pack('>iiiiH',0,0,h,w,4)
        planes=b''.join(struct.pack('>hQ',c,pixel+2) for c in (0,1,2,-1))
        records.append(geometry+planes+b'8BIMnorm'+bytes((opacity,0,0,0))+struct.pack('>I',len(extra))+extra)
    size=2+sum(map(len,records))+4*len(layers)*(pixel+2)
    pad=(-size)%4
    # PSB outer section, layer-info section and channel lengths are 64-bit.
    f.write(HEADER.pack(b'8BPS',2,bytes(6),3,h,w,8,3))
    f.write(bytes(4)+struct.pack('>I',len(profile_data))+profile_data)
    f.write(struct.pack('>QQh',8+size+pad+4,size+pad,len(records)))
    for record in records:
        f.write(record)
    for _,rgba,_ in layers:
        for k in range(4):
            f.write(bytes(2))
            f.write(rgba[k::4])
    f.write(bytes(pad+4))
    f.write(bytes(2))
    base=layers[0][1]
    if len(layers)==1:
        for k in range(3):
            f.write(base[k::4])
    else:
        _,above,op=layers[1]
        alpha=above[3::4]
        for k in range(3):
            f.write(bytes((dst*65025+(src-dst)*a*op+32512)//65025 for dst,src,a in zip(base[k::4],above[k::4],alpha)))


def dispatch(handler,validate,read_asset,ffmpeg):
    data=json.loads(handler.data(2*1024**2))
    if not isinstance(data,dict):
        raise ValueError(ERROR)
    w,h,plan_rows=plan(validate(data.get('project')),data.get('frame'))
    profile=psd_icc.srgb()
    if not profile or not LOCK.acquire(blocking=False):
        raise ValueError(ERROR)
    try:
        try:
            layers=[(name,psd_matte_export.decode(*read_asset(asset),ffmpeg,w,h,profile),op)
                    for name,asset,op in plan_rows]
        except ValueError as e:
            raise ValueError(ERROR) from e
        with tempfile.TemporaryFile(prefix='cut-editable-psb-') as target:
            encode(target,w,h,layers,profile)
            size=target.tell();target.seek(0)
            handler.send_response(200)
            handler.send_header('Content-Type',PSD_MIME)
            handler.send_header('Content-Disposition','attachment; filename="cut-studio-layers.psb"')
            handler.send_header('Cache-Control','no-store')
            handler.send_header('X-Content-Type-Options','nosniff')
            handler.send_header('Content-Length',str(size))
            handler.end_headers()
            shutil.copyfileobj(target,handler.wfile,length=1024*1024)
    finally:
        LOCK.release()
