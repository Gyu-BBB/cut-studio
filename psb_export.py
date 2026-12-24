"""Portable RAW PSB v2 writer for ordinary RGB8 layers, or up to eight sparse Full HD or QHD layers."""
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

ERROR=('Editable PSB export requires an opaque full-canvas RGBA PNG base and ordinary '
       'RGBA PNG overlays within the dense/sparse raster budget, with exact native placement and no effects, masks, rotation or scaling.')
LOCK=threading.BoundedSemaphore(1)


def _rect_ok(bounds,w,h):
    l,t,sw,sh=bounds
    return (all(type(v) is int and v>=0 and v%2==0 for v in bounds)
            and sw>0 and sh>0 and l+sw<=w and t+sh<=h
            and max(sw/w,sh/h)>=.05)


def _bounds_ok(w,h,rects):
    full=(0,0,w,h)
    return bool(rects and rects[0]==full and (psb_layers.budget(w,h,len(rects)) and (all(r==full for r in rects)
        or (w,h)==psb_layers.HD_CROP and all(_rect_ok(r,w,h) for r in rects))
        or (w,h) in psb_layers.SPARSE_CANVASES and 1<=len(rects)<=psb_layers.MAX_LAYERS
        and all(_rect_ok(r,w,h) for r in rects)
        and w*h*3+4*sum(sw*sh for _,_,sw,sh in rects)<=psb_layers.raster_limit(w,h)))


def plan(project,frame):
    w,h,fps=(project[k] for k in ('width','height','fps'))
    if (type(frame) is not int or frame<0 or not (1<=w*h<=psb_layers.MAX_PIXELS or (w,h) in psb_layers.SPARSE_CANVASES) or
        project.get('trackAdjustment') or project.get('trackColorAdjustment') or
        any(c.get('transition') for c in project['clips'])):
        raise ValueError(ERROR)
    order={t['id']:i for i,t in enumerate(project['tracks']) if not t['muted']}
    clips=sorted((c for c in project['clips'] if c['trackId'] in order and
                  round(c['start']*fps)<=frame<round((c['start']+c['duration'])*fps)),
                 key=lambda c:order[c['trackId']])
    if (not 1<=len(clips)<=psb_layers.MAX_LAYERS or len({c['trackId'] for c in clips})!=len(clips)
            or clips[0]['opacity']!=1):
        raise ValueError(ERROR)
    assets={a['id']:a for a in project['assets']}
    result=[]
    for c in clips:
        if (c['kind']!='image' or any(c.get(k,v)!=v for k,v in NEUTRAL.items() if k not in ('opacity','scale'))
            or any(c.get(k) for k in UNSUPPORTED) or c.get('freezeAt') is not None):
            raise ValueError(ERROR)
        asset=assets.get(c['assetId'])
        if not asset or any(type(n) is not int or n<1 for n in (asset.get('width'),asset.get('height'))):
            raise ValueError(ERROR)
        sw,sh=asset['width'],asset['height']
        op=int(c['opacity']*255+.5)
        if (sw,sh)==(w,h) and (c['x'],c['y'],c['scale'])==(.5,.5,1):
            r=(0,0,w,h)
        else:
            left=c['x']*w-sw/2; top=c['y']*h-sh/2
            l,t=round(left),round(top)
            r=(l,t,sw,sh)
            if ((w,h) not in psb_layers.SPARSE_CANVASES|{psb_layers.HD_CROP} or not _rect_ok(r,w,h)
                    or abs(left-l)>1e-8 or abs(top-t)>1e-8 or abs(c['scale']-max(sw/w,sh/h))>1e-10
                    or abs(c['opacity']-op/255)>1e-10):
                raise ValueError(ERROR)
        name=project['tracks'][order[c['trackId']]]['name']
        result.append((name,c['assetId'],op,r))
    if ((w,h)==psb_layers.HD_CROP and any(row[3]!=(0,0,w,h) for row in result)
            and any(abs(c['opacity']-row[2]/255)>1e-10 for c,row in zip(clips,result))):
        raise ValueError(ERROR)
    if not _bounds_ok(w,h,[row[3] for row in result]):
        raise ValueError(ERROR)
    return w,h,result


def encode(f,w,h,layers,profile):
    """Rows use exact document raster coordinates. No Adobe companion data."""
    rows=[(*r,(0,0,w,h)) if len(r)==3 else r for r in layers]
    if (not _bounds_ok(w,h,[r[3] for r in rows]) or not profile or profile!=psd_icc.srgb()
        or any(len(raw)!=bounds[2]*bounds[3]*4 or type(op) is not int or not 0<=op<=255 for _,raw,op,bounds in rows)
        or rows[0][2]!=255 or any(x!=255 for x in memoryview(rows[0][1])[3::4])):
        raise ValueError(ERROR)
    profile_data=psd_icc.resource_bytes(profile)
    records=[]
    for name,_,opacity,(l,t,sw,sh) in rows:
        extra=bytes(8)+label_bytes(name)
        geometry=struct.pack('>iiiiH',t,l,t+sh,l+sw,4)
        planes=b''.join(struct.pack('>hQ',c,sw*sh+2) for c in (0,1,2,-1))
        records.append(geometry+planes+b'8BIMnorm'+bytes((opacity,0,0,0))+struct.pack('>I',len(extra))+extra)
    size=2+sum(map(len,records))+sum(4*(sw*sh+2) for _,_,_,(_,_,sw,sh) in rows)
    pad=(-size)%4
    # PSB outer section, layer-info section and channel lengths are 64-bit.
    f.write(HEADER.pack(b'8BPS',2,bytes(6),3,h,w,8,3))
    f.write(bytes(4)+struct.pack('>I',len(profile_data))+profile_data)
    f.write(struct.pack('>QQh',8+size+pad+4,size+pad,len(records)))
    for record in records:
        f.write(record)
    for _,rgba,_,(_,_,sw,sh) in rows:
        for k in range(4):
            f.write(bytes(2))
            for y in range(sh):
                f.write(rgba[4*y*sw+k:4*(y+1)*sw:4])
    f.write(bytes(pad+4))
    f.write(bytes(2))
    for row in psb_layers.composite_rows(
            [{'bounds':bounds,'channels':{c:memoryview(raw)[i::4] for i,c in enumerate((0,1,2,-1))},
              'opacity':op} for _,raw,op,bounds in rows],w,h):
        f.write(row)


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
            layers=[(name,psd_matte_export.decode(*read_asset(asset),ffmpeg,bounds[2],bounds[3],profile),op,bounds)
                    for name,asset,op,bounds in plan_rows]
        except ValueError as e:
            raise ValueError(ERROR) from e
        with tempfile.TemporaryFile(prefix='cut-editable-psb-') as target:
            encode(target,w,h,layers,profile)
            size=target.tell()
            if size>psb_layers.upload_limit(w,h):raise ValueError(ERROR)
            target.seek(0)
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
