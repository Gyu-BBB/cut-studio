"""Exact authored positioned PSD user bitmap mask, original alpha and opacity."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import re
import struct
import tempfile
import threading
import uuid

import psd_icc
import psd_layers
import track_matte
from psd_export_layers import label_bytes
from psd_folder_spec import normalize
from psd_io import HEADER, PSD_MIME
from psd_nested_folders import extra_name
from psd_normal_matte import decode, png_name
from psd_ordinary_exact import label_ok, rasters
from srgb_still import NEUTRAL, UNSUPPORTED

LIMIT=16*1024**2
MAX_PIXELS=1_000_000
ERROR='Requires one exact visible RGB8 sRGB raster and a separate positioned absolute bitmap mask, retaining its authored rectangle and outside default.'
GATE=threading.BoundedSemaphore(1)


def require(ok):
    if not ok:raise ValueError(ERROR)


def section(data):return struct.pack('>I',len(data))+data


def geometry(w,h,rect,default):
    doc=normalize({'bounds':list(rect),'positionedMaskDefault':default},w,h)
    return tuple(doc['bounds']),doc['positionedMaskDefault']


def expand(w,h,rect,default,mask):
    l,t,sw,sh=rect
    require(len(mask)==sw*sh)
    out=bytearray(bytes((default,))*(w*h))
    for y in range(sh):
        start=(t+y)*w+l;out[start:start+sw]=mask[y*sw:(y+1)*sw]
    return bytes(out)


def crop(w,h,rect,default,matte):
    require(len(matte)==w*h*4)
    require(all(not any(matte[i::4]) for i in range(3)))
    mask=matte[3::4];l,t,sw,sh=rect;out=bytearray()
    for y in range(h):
        row=mask[y*w:(y+1)*w]
        if t<=y<t+sh:
            require(row[:l]==bytes((default,))*l and row[l+sw:]==bytes((default,))*(w-l-sw))
            out.extend(row[l:l+sw])
        else:require(row==bytes((default,))*w)
    return bytes(out)


def effective_alpha(planes,mask,opacity):
    # Preserve input alpha and clip opacity independently. No concealed RGB
    # under zero source alpha or under a zero effective mask, even if stored.
    alpha=planes[-1];require(len(alpha)==len(mask) and type(opacity) is int and 1<=opacity<=255)
    effective=bytes((a*m*opacity+32512)//65025 for a,m in zip(alpha,mask,strict=True))
    require(any(effective) and not any(a for a,e in zip(alpha,effective,strict=True) if not e))
    for k in range(3):
        require(not any(v for v,e in zip(planes[k],effective,strict=True) if not e))
    return effective


def merged_planes(planes,mask,opacity):
    a=effective_alpha(planes,mask,opacity)
    for k in range(3):yield bytes((v*alpha+127)//255 for v,alpha in zip(planes[k],a,strict=True))


def read(data,capacity,project_geometry):
    require(type(data) is bytes and 0<len(data)<=LIMIT and type(capacity) is int and capacity>=2)
    w,h=psd_layers.inspect_psd(data);p=w*h;require(1<=p<=MAX_PIXELS and project_geometry==(str(w),str(h)))
    profile=psd_icc.srgb();require(profile)
    root=psd_layers.Reader(data)
    require(HEADER.unpack(root.take(HEADER.size))==(b'8BPS',1,bytes(6),3,h,w,8,3))
    require(not root.section().remaining() and bytes(root.section().d)==psd_icc.resource_bytes(profile))
    lm=root.section();info=lm.section();require(lm.n('I')==0 and not lm.remaining() and info.n('h')==1)
    require(info.unpack('iiiiH')==(0,0,h,w,5))
    layout=[info.unpack('hI') for _ in range(5)];require({k for k,_ in layout}=={0,1,2,-1,-2})
    sig,blend,op,clip,flags,pad=info.unpack('4s4sBBBB')
    require((sig,blend,clip,pad)==(b'8BIM',b'norm',0,0) and flags in (0,8) and 1<=op<=255)
    extra=info.section();mask=extra.section()
    require(mask.remaining()==20)
    t,l,b,r,default,mask_flags,mask_pad=mask.unpack('iiiiBBH')
    require(not mask_flags and not mask_pad)
    rect,d=geometry(w,h,(l,t,r-l,b-t),default)
    require(all(2<=n<=LIMIT for _,n in layout))
    # Reuse strict Unicode name/annotation parser, prepend empty mask block
    # (the original mask metadata has already been checked above).
    tail=bytes(extra.take(extra.remaining()))
    name,divider=extra_name(psd_layers.Reader(bytes(4)+tail))
    label=psd_layers.Reader(tail);require(label.n('I')==0)
    fallback=bytes(label.take(label.n('B')))
    require(divider is None and label_ok(name) and fallback==name.encode('mac_roman','replace'))
    # Each bounded channel has its own complete compression stream. The
    # -2 mask uses its authored rectangle, not the full-canvas dimensions.
    require(sum(n for _,n in layout)<=info.remaining())
    planes={}
    for k,n in layout:
        cw,ch=rect[2:] if k==-2 else (w,h)
        planes[k]=b''.join(rasters(psd_layers.Reader(info.take(n)),cw,ch))
    require(info.remaining()<=1 and not any(info.take(info.remaining())))
    mask_data=planes.pop(-2);coverage=expand(w,h,rect,d,mask_data)
    # The independently decoded merged planar stream must agree everywhere.
    # RGB8 ZIP prediction starts afresh on each row, including plane borders.
    actual=b''.join(rasters(root,w,h,3))
    require(actual==b''.join(merged_planes(planes,coverage,op)))
    return w,h,{'name':name,'opacity':op,'planes':planes,'bounds':rect,'default':d,'mask':mask_data}


def write(out,w,h,name,base,rect,default,mask,op):
    require(type(w) is int and type(h) is int and min(w,h)>0 and 1<=w*h<=MAX_PIXELS and label_ok(name) and len(base)==4*w*h)
    rect,d=geometry(w,h,rect,default);l,t,sw,sh=rect;p=w*h
    coverage=expand(w,h,rect,d,mask)
    planes={k:base[i::4] for i,k in enumerate((0,1,2,-1))}
    merged=list(merged_planes(planes,coverage,op))
    profile=psd_icc.srgb();require(profile)
    extra=section(struct.pack('>iiiiBBH',t,l,t+sh,l+sw,d,0,0))+bytes(4)+label_bytes(name)
    record=(struct.pack('>hiiiiH',1,0,0,h,w,5)+b''.join(struct.pack('>hI',k,(sw*sh if k==-2 else p)+2)
            for k in (0,1,2,-1,-2))+b'8BIMnorm'+bytes((op,0,0,0))+section(extra))
    n=len(record)+4*(p+2)+len(mask)+2;pad=n%2
    out.write(HEADER.pack(b'8BPS',1,bytes(6),3,h,w,8,3)+bytes(4)+section(psd_icc.resource_bytes(profile)))
    out.write(struct.pack('>II',n+pad+8,n+pad)+record)
    for k in (0,1,2,-1):out.write(bytes(2)+planes[k])
    out.write(bytes(2)+mask+bytes(pad+4+2))
    for row in merged:out.write(row)
    require(out.tell()<=LIMIT)


def register(w,h,row,store_media,media):
    profile=psd_icc.srgb();p=w*h
    with tempfile.TemporaryDirectory(prefix='cut-psd-positioned-mask-',dir=media.parent) as temp:
        folder=Path(temp);stage=folder/'stage';stage.mkdir(mode=0o700);files=[]
        def put(index,planes,matte):
            src=folder/f'{index}.png'
            psd_layers.image(src,w,h,{'bounds':(0,0,w,h),'opacity':255},planes,profile)
            ident=uuid.uuid4().hex;suffix=' matte' if matte else ''
            stem=re.sub(r'[/\\:]', '_', row['name']).strip(' .')[:76-len(suffix)].rstrip(' .') or 'Layer'
            name=stem+suffix+'.png'
            asset=store_media(src,ident,name,media_dir=stage,source_ext='.png',private_png_import=True,preview_timeout=8)
            png,meta=stage/(ident+'.png'),stage/(ident+'.json')
            require(type(asset) is dict and asset.get('id')==ident and asset.get('type')=='image' and asset.get('hasAudio') is False
                and asset.get('name')==name and (asset.get('width'),asset.get('height'))==(w,h) and asset.get('url')=='/media/'+ident
                and not set(asset)&{'previewFilename','previewUrl'} and png.is_file() and not png.is_symlink()
                and meta.is_file() and not meta.is_symlink() and png.stat().st_size==src.stat().st_size and png.read_bytes()==src.read_bytes()
                and 0<meta.stat().st_size<=64*1024)
            saved=json.loads(meta.read_text())
            require(type(saved) is dict and saved.get('filename')==png.name
                and all(saved.get(k)==asset.get(k) for k in ('id','name','type','hasAudio','width','height','url'))
                and not set(saved)&{'previewFilename','previewUrl'})
            files.extend((png.name,meta.name));return asset
        base=put(0,row['planes'],False);zeros=bytes(p)
        matte=put(1,{0:zeros,1:zeros,2:zeros,-1:expand(w,h,row['bounds'],row['default'],row['mask'])},True)
        require({p.name for p in stage.iterdir()}==set(files))
        linked=[]
        try:
            for name in files:
                p=media/name;os.link(stage/name,p);linked.append(p)
        except OSError:
            for p in linked:p.unlink(missing_ok=True)
            raise ValueError(ERROR) from None
        return {'name':row['name'],'visible':True,'opacity':row['opacity']/255,'asset':base,'matteAsset':matte,
            'psdMatteOrigin':{'bounds':row['bounds'],'positionedMaskDefault':row['default']}}


def dispatch_import(handler,store_media,media):
    if not GATE.acquire(blocking=False):return handler.payload(429,{'error':ERROR})
    try:
        try:
            data=handler.data(LIMIT)
            w,h,row=read(data,int(handler.headers.get('X-PSD-Max-Layers','0')),
                         tuple(handler.headers.get('X-PSD-Project-'+k) for k in ('Width','Height')))
            digest=hashlib.sha256(data).hexdigest()
            consent=handler.headers.get('X-PSD-Confirm-Loss');require(consent in (None,'1'))
            if not consent:return handler.payload(409,{'digest':digest,'report':{'width':w,'height':h,'mode':'RGB','depth':8,
                'layerCount':1,'iccProfile':{'state':'srgb'},'issues':[{'code':'positioned_mask_ready','level':'notice'}]}})
            require(handler.headers.get('X-PSD-Positioned-Mask-Digest')==digest)
            result=register(w,h,row,store_media,media)
        except (ValueError,OSError,TypeError,KeyError):
            return handler.payload(422,{'error':ERROR,'report':{'issues':[{'code':'positioned_mask_block','level':'block'}]}})
        return handler.payload(201,{'layers':[result],'mode':'positioned-mask'})
    finally:GATE.release()


def exact_label_owner(tracks,clips):
    """Return only the unambiguous base track of a positioned PSD matte.

    The origin belongs to the matte track, not the base. This identifies
    the document label independently of subsequent opacity/trim edits;
    export still enforces its stricter full-span source/coverage contract.
    """
    origins=[t['id'] for t in tracks if 'positionedMaskDefault' in t.get('psdRaster',{})]
    if len(origins)!=1:return None
    origin=origins[0]
    refs=[c for c in clips if c.get('trackMatte',{}).get('track')==origin]
    masks=[c for c in clips if c['trackId']==origin]
    if len(refs)!=1 or len(masks)!=1:return None
    base,mask=refs[0],masks[0]
    if (base['trackId']==origin or base['kind']!='image' or mask['kind']!='image'
        or base['trackMatte']['mode']!='alpha' or mask.get('trackMatte')
        or base['assetId']==mask['assetId']
        or sum(c['trackId']==base['trackId'] for c in clips)!=1):return None
    return base['trackId']


def plan(project,frame):
    w,h,fps=(project[k] for k in ('width','height','fps'))
    require(type(frame) is int and frame>=0 and 1<=w*h<=MAX_PIXELS and not project.get('stillWorkingColor')
        and not project.get('trackAdjustment') and not project.get('trackColorAdjustment') and len(project['clips'])==2)
    tracks={t['id']:t for t in project['tracks']}
    def current(c):return round(c['start']*fps)<=frame<round((c['start']+c['duration'])*fps)
    active=[c for c in project['clips'] if not tracks[c['trackId']]['muted'] and current(c)]
    require(len(active)==1);base=active[0];target=base.get('trackMatte')
    require(type(target) is dict and target.keys()=={'track','mode'} and target['mode']=='alpha' and target['track'] in tracks)
    matte_t=tracks[target['track']];matte=[c for c in project['clips'] if c['trackId']==target['track']]
    require(len(matte)==1 and matte_t['muted'] and current(matte[0]));matte=matte[0]
    require(base['assetId']!=matte['assetId'] and not tracks[base['trackId']].get('psdRaster') and label_ok(tracks[base['trackId']]['name']))
    origin=normalize(matte_t.get('psdRaster'),w,h)
    require('positionedMaskDefault' in origin)
    refs,ids=track_matte.sources(project)
    require(refs=={matte_t['id']} and ids=={base['id']:matte['assetId']})
    for c in (base,matte):
        require(tracks[c['trackId']]['type']=='visual' and not tracks[c['trackId']].get('role') and c['kind']=='image'
            and (c.get('x'),c.get('y'))==(.5,.5) and not c.get('sourceIn',0) and not c.get('maskPath') and c.get('freezeAt') is None
            and c.get('blendMode','normal') in (None,'normal')
            and all(c.get(k,v)==v for k,v in NEUTRAL.items() if k!='opacity' or c is not base)
            and not any(c.get(k) for k in UNSUPPORTED if k!='blendMode' and (k!='trackMatte' or c is not base)))
    op=round(base['opacity']*255);require(1<=op<=255 and abs(op/255-base['opacity'])<=1e-10)
    return w,h,tracks[base['trackId']]['name'],base['assetId'],matte['assetId'],tuple(origin['bounds']),origin['positionedMaskDefault'],op


def dispatch_export(handler,validate,read_asset):
    req=json.loads(handler.data(2*1024**2));require(type(req) is dict and req.keys()=={'project','frame'})
    raw=req['project'];project=validate(raw)
    w,h,name,base_id,mask_id,rect,default,op=plan(project,req['frame'])
    base_track=next(c['trackId'] for c in project['clips'] if c['assetId']==base_id)
    draft=[t for t in raw['tracks'] if t.get('id')==base_track]
    require(len(draft)==1 and draft[0].get('name')==name and label_ok(draft[0]['name']))
    require(GATE.acquire(blocking=False))
    try:
        matte_source=read_asset(mask_id);require(png_name(matte_source[0]))
        base=decode(*read_asset(base_id),w,h);matte=decode(*matte_source,w,h)
        mask=crop(w,h,rect,default,matte)
        with tempfile.TemporaryFile(prefix='cut-psd-positioned-mask-') as out:
            write(out,w,h,name,base,rect,default,mask,op)
            size=out.tell();out.seek(0)
            handler.send_response(200);handler.safety()
            handler.send_header('Content-Type',PSD_MIME)
            handler.send_header('Content-Disposition','attachment; filename="cut-studio-positioned-mask.psd"')
            handler.send_header('Content-Length',str(size));handler.end_headers()
            shutil.copyfileobj(out,handler.wfile,length=1024**2)
    finally:GATE.release()
