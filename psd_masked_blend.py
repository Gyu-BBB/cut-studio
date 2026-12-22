"""One direct full-canvas raster mask on a normal opaque base + Multiply/Screen PSD pair."""
import json
import os
from pathlib import Path
import shutil
import struct
import tempfile
import threading
import uuid

import psd_export_layers
import psd_icc
import psd_layers
import psd_matte_export
from psd_io import HEADER, PSD_MIME
from srgb_still import NEUTRAL, UNSUPPORTED

MAX_BYTES=16*1024**2
MAX_PIXELS=1_000_000
ACTIVE=threading.BoundedSemaphore(1)
DENIED='Requires one opaque whole-canvas RGB8 sRGB base and an ordinary Multiply/Screen overlay with a full-canvas raster alpha mask.'
MODES={'multiply':b'mul ','screen':b'scrn'}


def composite_row(back,front,opacity,mode,y,w):
    a=y*w
    b=a+w
    mask=front[-2][a:b]
    alpha=front[-1][a:b]
    weights=[m*al*opacity for m,al in zip(mask,alpha,strict=True)]
    denominator=255**4
    for k in range(3):
        out=bytearray()
        for low,high,weight in zip(back[k][a:b],front[k][a:b],weights,strict=True):
            blend=low*high if mode=='multiply' else (low+high)*255-low*high
            out.append(low+((blend-255*low)*weight+denominator//2)//denominator)
        yield out


def read(body,capacity,geometry):
    if len(body)>MAX_BYTES or capacity<3:raise ValueError(DENIED)
    w,h=psd_layers.inspect_psd(body)
    if not 1<=w*h<=MAX_PIXELS or (str(w),str(h))!=geometry:
        raise ValueError(DENIED)
    _,_,rows,reader,root=psd_layers.metadata(body,3,True,blend_pair=True)
    for i,row in enumerate(rows):
        if set(k for k,_ in row['channels'])!=({-2,-1,0,1,2} if i==0 else {-1,0,1,2}):
            raise ValueError(DENIED)
        planes={}
        for k,n in row['channels']:
            if n!=w*h+2 or reader.n('H')!=0:raise ValueError(DENIED)
            planes[k]=reader.take(w*h)
        row['planes']=planes
    if reader.remaining()>1 or any(reader.take(reader.remaining())) or root.n('H')!=0 or root.remaining()!=3*w*h:
        raise ValueError(DENIED)
    upper,base=rows
    if any(a!=255 for a in base['planes'][-1]):raise ValueError(DENIED)
    merged=[root.take(w*h) for k in range(3)]
    for y in range(h):
        for k,rgb in enumerate(composite_row(base['planes'],upper['planes'],upper['opacity'],upper['blendMode'],y,w)):
            if any(abs(old-new)>1 for old,new in zip(merged[k][y*w:(y+1)*w],rgb,strict=True)):
                raise ValueError(DENIED)
    return w,h,base,upper


def encode(f,w,h,names,base,upper,matte,op,mode,profile):
    pixels=w*h
    if (not 1<=pixels<=MAX_PIXELS or any(len(r)!=pixels*4 for r in (base,upper))
        or len(matte)!=pixels or any(a!=255 for a in memoryview(base)[3::4])
        or not 0<=op<=255 or mode not in MODES or profile!=psd_icc.srgb()):
        raise ValueError(DENIED)
    def record(name,channels,kind,opacity):
        extra=(struct.pack('>IiiiiBBH',20,0,0,h,w,0,0,0) if -2 in channels else bytes(4))
        extra+=bytes(4)+psd_export_layers.label_bytes(name)
        return (struct.pack('>iiiiH',0,0,h,w,len(channels))+
                b''.join(struct.pack('>hI',c,pixels+2) for c in channels)+
                b'8BIM'+kind+bytes((opacity,0,0,0))+struct.pack('>I',len(extra))+extra)
    records=struct.pack('>h',2)+record(names[1],(0,1,2,-1,-2),MODES[mode],op)+record(names[0],(0,1,2,-1),b'norm',255)
    n=len(records)+9*(pixels+2)
    pad=n%2
    profile_data=psd_icc.resource_bytes(profile)
    f.write(HEADER.pack(b'8BPS',1,bytes(6),3,h,w,8,3))
    f.write(bytes(4)+struct.pack('>I',len(profile_data))+profile_data)
    f.write(struct.pack('>II',n+pad+8,n+pad)+records)
    for rgba,has_mask in ((upper,True),(base,False)):
        for k in range(4):
            f.write(bytes(2))
            for y in range(h):f.write(rgba[4*y*w+k:4*(y+1)*w:4])
        if has_mask:f.write(bytes(2)+matte)
    f.write(bytes(pad+4)+bytes(2))
    b={k:memoryview(base)[i::4] for i,k in enumerate((0,1,2,-1))}
    u={k:memoryview(upper)[i::4] for i,k in enumerate((0,1,2,-1))}
    u[-2]=matte
    # PSD merged RGB is planar. Reserve the three output planes on disk and
    # generate each scanline once without retaining an extra full canvas.
    start=f.tell()
    for y in range(h):
        for k,row in enumerate(composite_row(b,u,op,mode,y,w)):
            f.seek(start+k*pixels+y*w)
            f.write(row)
    f.seek(start+pixels*3)


def plan(project,frame):
    w,h,fps=(project[k] for k in ('width','height','fps'))
    if (type(frame) is not int or frame<0 or not 1<=w*h<=MAX_PIXELS or project.get('trackAdjustment')
        or project.get('trackColorAdjustment') or any(c.get('transition') for c in project['clips'])):
        raise ValueError(DENIED)
    tracks={t['id']:t for t in project['tracks']}
    def current(c):return round(c['start']*fps)<=frame<round((c['start']+c['duration'])*fps)
    active=[c for t in project['tracks'] if not t['muted'] for c in project['clips'] if c['trackId']==t['id'] and current(c)]
    if len(active)!=2 or len({c['trackId'] for c in active})!=2:
        raise ValueError(DENIED)
    base,upper=active
    mode=upper.get('blendMode')
    if mode not in MODES or upper.get('trackMatte',{}).get('mode')!='alpha':
        raise ValueError(DENIED)
    matte_id=upper['trackMatte']['track']
    choices=[c for c in project['clips'] if c['trackId']==matte_id]
    if len(choices)!=1 or not tracks[matte_id]['muted'] or not current(choices[0]):
        raise ValueError(DENIED)
    matte=choices[0]
    for layer in (base,upper,matte):
        ignore={'trackMatte','blendMode'} if layer is upper else set()
        if (layer['kind']!='image' or (layer.get('x'),layer.get('y'))!=(.5,.5)
            or any(layer.get(k,v)!=v for k,v in NEUTRAL.items() if k!='opacity' or layer is not upper)
            or any(layer.get(k) for k in UNSUPPORTED if k not in ignore) or layer.get('freezeAt') is not None):
            raise ValueError(DENIED)
    op=round(upper['opacity']*255)
    if abs(op/255-upper['opacity'])>1e-10:raise ValueError(DENIED)
    return w,h,[tracks[c['trackId']]['name'] for c in active],[c['assetId'] for c in (base,upper,matte)],op,mode


def dispatch_import(handler,store_media,media):
    if not ACTIVE.acquire(blocking=False):return handler.payload(429,{'error':DENIED})
    try:
        body=handler.data(MAX_BYTES)
        geometry=tuple(handler.headers.get('X-PSD-Project-'+k) for k in ('Width','Height'))
        try:
            w,h,base,upper=read(body,int(handler.headers.get('X-PSD-Max-Layers','0')),geometry)
        except ValueError:return handler.payload(422,{'error':DENIED,'report':{'issues':[{'code':'masked_blend_block','level':'block'}]}})
        if handler.headers.get('X-PSD-Confirm-Loss')!='1':
            return handler.payload(409,{'report':{'mode':'RGB','depth':8,'width':w,'height':h,'layerCount':2,
                'issues':[{'code':'masked_blend_ready','level':'notice','tag':upper['blendMode']}]}})
        with tempfile.TemporaryDirectory(prefix='cut-psd-masked-blend-',dir=media.parent) as temp:
            stage=Path(temp)/'stage';stage.mkdir();rows=[]
            publish=[]
            for index,record in enumerate((base,upper)):
                p=Path(temp)/f'{index}.png'
                planes=record['planes'];profile=psd_icc.srgb()
                psd_layers.image(p,w,h,{**record,'opacity':255},planes,profile)
                ident=uuid.uuid4().hex
                asset=store_media(p,ident,record['name']+'.png',media_dir=stage)
                publish.extend((ident+'.json',ident+'.png'))
                row={'asset':asset,'name':record['name'],'opacity':record['opacity']/255,'visible':True,'blendMode':record['blendMode']}
                if index==1:
                    path=Path(temp)/'matte.png';zeros=bytes(w*h)
                    psd_layers.image(path,w,h,{**record,'opacity':255},{0:zeros,1:zeros,2:zeros,-1:planes[-2]},profile)
                    ident=uuid.uuid4().hex
                    row['matteAsset']=store_media(path,ident,record['name']+' matte.png',media_dir=stage)
                    publish.extend((ident+'.json',ident+'.png'))
                rows.append(row)
            linked=[]
            try:
                for name in publish:
                    out=media/name
                    os.link(stage/name,out)
                    linked.append(out)
            except OSError as exc:
                for path in linked:path.unlink(missing_ok=True)
                raise ValueError(DENIED) from exc
        return handler.payload(201,{'layers':rows,'mode':'masked-blend'})
    finally:ACTIVE.release()


def dispatch_export(handler,validate,read_asset,ffmpeg):
    req=json.loads(handler.data(2*1024**2))
    if type(req) is not dict or req.keys()!={'project','frame'}:raise ValueError(DENIED)
    w,h,names,ids,op,mode=plan(validate(req['project']),req['frame'])
    profile=psd_icc.srgb()
    if not profile or not ACTIVE.acquire(blocking=False):raise ValueError(DENIED)
    try:
        base,upper,matte=(psd_matte_export.decode(*read_asset(ident),ffmpeg,w,h,profile) for ident in ids)
        with tempfile.TemporaryFile(prefix='cut-psd-masked-blend-') as out:
            encode(out,w,h,names,base,upper,matte[3::4],op,mode,profile)
            size=out.tell();out.seek(0)
            handler.send_response(200);handler.safety()
            handler.send_header('Content-Type',PSD_MIME)
            handler.send_header('Content-Disposition','attachment; filename="cut-studio-masked-blend.psd"')
            handler.send_header('Content-Length',str(size));handler.end_headers()
            shutil.copyfileobj(out,handler.wfile,length=1024**2)
    finally:ACTIVE.release()
