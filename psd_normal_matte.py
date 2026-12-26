"""Opt-in exact normal raster pair with independent fractional opacity and alpha matte.

Both RGB layers and their mask contribute everywhere: zero/fully opaque masks,
hidden layers, transparent RGB, and unrelated PSD features are refused.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import struct
import tempfile
import threading
import uuid
import zlib

import psd_icc
import psd_layers
import track_matte
from psd_export_layers import label_bytes
from psd_io import HEADER, PSD_MIME
from srgb_still import NEUTRAL, UNSUPPORTED

MAX_PIXELS=1_000_000
MAX_BYTES=16*1024**2
MAX_PNG=5*1024**2
ERROR='Requires two full-canvas opaque RGB8 sRGB normal layers, fractional upper opacity and an everywhere-partial independent alpha mask.'
GATE=threading.BoundedSemaphore(1)


def require(ok):
    if not ok:raise ValueError(ERROR)


def section(data):return struct.pack('>I',len(data))+data


def composite(base,upper,mask,opacity):
    # A single nearest integer rounding, denominator is odd so no half ties.
    return bytes((b*(65025-m*opacity)+u*m*opacity+32512)//65025
                 for b,u,m in zip(base,upper,mask,strict=True))


def read(data,capacity,geometry):
    require(type(data) is bytes and 0<len(data)<=MAX_BYTES and capacity>=3)
    w,h=psd_layers.inspect_psd(data)
    pixels=w*h
    require(1<=pixels<=MAX_PIXELS and (str(w),str(h))==geometry)
    profile=psd_icc.srgb()
    require(profile)
    root=psd_layers.Reader(data)
    require(HEADER.unpack(root.take(HEADER.size))==(b'8BPS',1,bytes(6),3,h,w,8,3))
    require(not root.section().remaining() and bytes(root.section().d)==psd_icc.resource_bytes(profile))
    lm=root.section();info=lm.section()
    require(lm.n('I')==0 and not lm.remaining() and info.n('h')==2)
    rows=[]
    for i in range(2):
        require(info.unpack('iiiiH')==(0,0,h,w,5 if i==0 else 4))
        channels=[info.unpack('hI') for _ in range(5 if i==0 else 4)]
        require(set(k for k,_ in channels)==({0,1,2,-1,-2} if i==0 else {0,1,2,-1})
                and all(n==pixels+2 for _,n in channels))
        sig,mode,op,clip,flags,pad=info.unpack('4s4sBBBB')
        require((sig,mode,clip,flags,pad)==(b'8BIM',b'norm',0,0,0)
                and (1<=op<=254 if i==0 else op==255))
        extra=info.section();mask=extra.section()
        require((mask.remaining()==20 and mask.unpack('iiiiBBH')==(0,0,h,w,0,0,0)) if i==0 else not mask.remaining())
        name=psd_layers.decode_name(extra,f'Layer {i+1}',only_name=True)
        rows.append({'name':name,'opacity':op,'bounds':(0,0,w,h),'channels':channels,'blendMode':'normal'})
    for row in rows:
        planes={}
        for k,n in row['channels']:
            require(info.n('H')==0)
            planes[k]=bytes(info.take(n-2))
        require(planes[-1]==b'\xff'*pixels)
        row['planes']=planes
    require(info.remaining()<=1 and not any(info.take(info.remaining())) and root.n('H')==0 and root.remaining()==pixels*3)
    upper,base=rows
    mask=upper['planes'][-2]
    require(0 not in mask and 255 not in mask)
    for k in range(3):
        require(root.take(pixels)==composite(base['planes'][k],upper['planes'][k],mask,upper['opacity']))
    return w,h,base,upper


def encode(f,w,h,names,base,upper,mask,opacity,profile):
    pixels=w*h
    require(type(w) is int and type(h) is int and 1<=pixels<=MAX_PIXELS and min(w,h)>0
        and len(names)==2 and all(isinstance(n,str) and 1<=len(n)<=80 for n in names)
        and all(len(r)==4*pixels and r[3::4]==b'\xff'*pixels for r in (base,upper))
        and len(mask)==pixels and 0 not in mask and 255 not in mask
        and type(opacity) is int and 1<=opacity<=254 and profile and profile==psd_icc.srgb())
    def record(name,masked,op):
        keys=(0,1,2,-1,-2) if masked else (0,1,2,-1)
        extra=section(struct.pack('>iiiiBBH',0,0,h,w,0,0,0) if masked else b'')+bytes(4)+label_bytes(name)
        return (struct.pack('>iiiiH',0,0,h,w,len(keys))+b''.join(struct.pack('>hI',k,pixels+2) for k in keys)
                +b'8BIMnorm'+bytes((op,0,0,0))+section(extra))
    records=struct.pack('>h',2)+record(names[1],True,opacity)+record(names[0],False,255)
    n=len(records)+9*(pixels+2);pad=n%2
    f.write(HEADER.pack(b'8BPS',1,bytes(6),3,h,w,8,3)+bytes(4)+section(psd_icc.resource_bytes(profile)))
    f.write(struct.pack('>II',n+pad+8,n+pad)+records)
    for rgba,has_mask in ((upper,True),(base,False)):
        for k in range(4):f.write(bytes(2)+rgba[k::4])
        if has_mask:f.write(bytes(2)+mask)
    f.write(bytes(pad+4)+bytes(2))
    for k in range(3):f.write(composite(base[k::4],upper[k::4],mask,opacity))


def register(w,h,base,upper,store_media,media):
    profile=psd_icc.srgb()
    with tempfile.TemporaryDirectory(prefix='cut-psd-normal-matte-',dir=media.parent) as temp:
        tmp=Path(temp);stage=tmp/'stage';stage.mkdir(mode=0o700);files=[]
        def put(index,name,planes,*,matte=False):
            src=tmp/f'{index}.png'
            psd_layers.image(src,w,h,{'bounds':(0,0,w,h),'opacity':255},planes,profile)
            ident=uuid.uuid4().hex
            # Track labels keep the complete PSD name. Registered asset
            # names must retain the literal .png suffix after server.slug's
            # 80-character limit: the actual timeline matte resolver relies
            # on that suffix, not only on the stored file extension.
            suffix=' matte' if matte else ''
            stem=name.strip(' .')[:76-len(suffix)].rstrip(' .') or 'Layer'
            asset=store_media(src,ident,stem+suffix+'.png',media_dir=stage,source_ext='.png',
                private_png_import=True,preview_timeout=8)
            png,meta=stage/(ident+'.png'),stage/(ident+'.json')
            require(type(asset) is dict and asset.get('id')==ident and asset.get('type')=='image'
                and asset.get('hasAudio') is False and (asset.get('width'),asset.get('height'))==(w,h)
                and asset.get('url')=='/media/'+ident and png_name(asset)
                and not set(asset)&{'previewFilename','previewUrl'}
                and png.is_file() and not png.is_symlink() and meta.is_file() and not meta.is_symlink()
                and png.stat().st_size==src.stat().st_size and png.read_bytes()==src.read_bytes()
                and 0<meta.stat().st_size<=64*1024)
            row=json.loads(meta.read_text())
            require(type(row) is dict and row.get('filename')==png.name
                and all(row.get(k)==asset.get(k) for k in ('id','type','hasAudio','width','height','url','name'))
                and not set(row)&{'previewFilename','previewUrl'})
            files.extend((png.name,meta.name));return asset
        result=[]
        for i,row in enumerate((base,upper)):
            entry={'name':row['name'],'visible':True,'blendMode':'normal',
                   'opacity':row['opacity']/255,'asset':put(i,row['name'],row['planes'])}
            if i:
                zeros=bytes(w*h)
                entry['matteAsset']=put(2,row['name'],{0:zeros,1:zeros,2:zeros,-1:row['planes'][-2]},matte=True)
            result.append(entry)
        require({p.name for p in stage.iterdir()}==set(files))
        linked=[]
        try:
            for name in files:
                out=media/name;os.link(stage/name,out);linked.append(out)
        except OSError:
            for path in linked:path.unlink(missing_ok=True)
            raise ValueError(ERROR) from None
        return result


def dispatch_import(handler,store_media,media):
    if not GATE.acquire(blocking=False):return handler.payload(429,{'error':ERROR})
    try:
        try:
            body=handler.data(MAX_BYTES)
            geometry=tuple(handler.headers.get('X-PSD-Project-'+k) for k in ('Width','Height'))
            w,h,base,upper=read(body,int(handler.headers.get('X-PSD-Max-Layers','0')),geometry)
            digest=hashlib.sha256(body).hexdigest()
            if handler.headers.get('X-PSD-Confirm-Loss')!='1':
                return handler.payload(409,{'digest':digest,'report':{'width':w,'height':h,'layerCount':2,'mode':'RGB','depth':8,
                    'iccProfile':{'state':'srgb'},'issues':[{'code':'normal_matte_ready','level':'notice'}]}})
            require(handler.headers.get('X-PSD-Normal-Matte-Digest')==digest)
            rows=register(w,h,base,upper,store_media,media)
        except (ValueError,OSError,TypeError,KeyError):
            return handler.payload(422,{'error':ERROR,'report':{'issues':[{'code':'normal_matte_block','level':'block'}]}})
        return handler.payload(201,{'layers':rows,'mode':'normal-matte'})
    finally:GATE.release()


def png_name(asset):
    value=asset.get('name')
    return type(value) is str and value.lower().endswith('.png')


def plan(project,frame):
    w,h,fps=(project[k] for k in ('width','height','fps'))
    require(type(frame) is int and frame>=0 and 1<=w*h<=MAX_PIXELS
            and not project.get('trackAdjustment') and not project.get('trackColorAdjustment') and not project.get('stillWorkingColor')
            and not any(c.get('transition') for c in project['clips']))
    tracks={t['id']:t for t in project['tracks']}
    def current(c):return round(c['start']*fps)<=frame<round((c['start']+c['duration'])*fps)
    active=[c for t in project['tracks'] if not t['muted'] for c in project['clips'] if c['trackId']==t['id'] and current(c)]
    require(len(active)==2 and len({c['trackId'] for c in active})==2)
    base,upper=active
    require(upper.get('trackMatte',{}).get('mode')=='alpha')
    matte_id=upper['trackMatte']['track']
    require(matte_id in tracks and tracks[matte_id]['muted'] and tracks[matte_id]['type']=='visual')
    choices=[c for c in project['clips'] if c['trackId']==matte_id]
    require(len(choices)==1 and current(choices[0]))
    matte=choices[0]
    require(len({c['assetId'] for c in (base,upper,matte)})==3
        and len(project['clips'])==3 and upper['trackMatte']=={'track':matte_id,'mode':'alpha'})
    # Use the same registered PNG and entire-target span rules as ordinary
    # timeline preview/render, not merely present-at-export-frame coverage.
    refs,source_ids=track_matte.sources(project)
    require(refs=={matte_id} and source_ids=={upper['id']:matte['assetId']})
    for c in (base,upper,matte):
        require(tracks[c['trackId']]['type']=='visual' and not tracks[c['trackId']].get('role')
            and not tracks[c['trackId']].get('psdRaster') and c['kind']=='image' and (c.get('x'),c.get('y'))==(.5,.5)
            and not c.get('sourceIn',0) and not c.get('maskPath')
            and c.get('blendMode','normal') in (None,'normal') and c.get('freezeAt') is None
            and all(c.get(k,v)==v for k,v in NEUTRAL.items() if k!='opacity' or c is not upper)
            and not any(c.get(k) for k in UNSUPPORTED if k!='blendMode' and (k!='trackMatte' or c is not upper)))
    op=round(upper['opacity']*255)
    require(1<=op<=254 and abs(op/255-upper['opacity'])<=1e-10)
    return w,h,[tracks[c['trackId']]['name'] for c in (base,upper)],[c['assetId'] for c in (base,upper,matte)],op


def check_png_asset(asset,path,w,h):
    # Strict app-shaped PNG: tagged exact sRGB, RGBA8, unfiltered rows
    # (the format produced by psd_layers.image), no external decoder.
    require(asset.get('type')=='image' and asset.get('hasAudio') is False and path.suffix=='.png'
            and (asset.get('width'),asset.get('height'))==(w,h)
            and not set(asset)&{'previewFilename','previewUrl','colorConversion','nativeHdr10'})


def decode(asset,path,w,h,*,with_encoded=False):
    check_png_asset(asset,path,w,h)
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW),'rb') as f:
        st=os.fstat(f.fileno())
        require(stat.S_ISREG(st.st_mode) and 0<st.st_size<=MAX_PNG)
        data=f.read(MAX_PNG+1)
        after=os.fstat(f.fileno())
        now=path.stat(follow_symlinks=False)
        require((now.st_dev,now.st_ino)==(st.st_dev,st.st_ino) and len(data)==st.st_size and (st.st_size,st.st_mtime_ns,st.st_ctime_ns)==(after.st_size,after.st_mtime_ns,after.st_ctime_ns))
    pixels=decode_bytes(data,w,h)
    return (pixels,data) if with_encoded else pixels


def decode_bytes(data,w,h):
    """Decode already captured exact PNG bytes; no file access."""
    require(data.startswith(b'\x89PNG\r\n\x1a\n'))
    r=psd_layers.Reader(data[8:]);chunks=[];profile=False
    for i in range(4096):
        n,key=r.unpack('I4s');p=bytes(r.take(n))
        require(r.n('I')==zlib.crc32(p,zlib.crc32(key)))
        if i==0:
            require(key==b'IHDR' and p==struct.pack('>IIBBBBB',w,h,8,6,0,0,0))
        elif i==1:
            require(key==b'iCCP' and p==psd_icc.png_profile_payload(psd_icc.srgb()));profile=True
        elif key==b'IDAT':chunks.append(p)
        elif key==b'IEND':
            require(profile and not n and chunks and not r.remaining());break
        else:raise ValueError(ERROR)
    else:raise ValueError(ERROR)
    stride=w*4+1;expected=stride*h
    try:
        d=zlib.decompressobj();raw=d.decompress(b''.join(chunks),expected+1)
    except zlib.error:raise ValueError(ERROR) from None
    require(len(raw)==expected and d.eof and not d.unused_data and not d.unconsumed_tail and not any(raw[::stride]))
    pixels=b''.join(raw[y*stride+1:(y+1)*stride] for y in range(h))
    return pixels


def dispatch_export(handler,validate,read_asset):
    req=json.loads(handler.data(2*1024**2))
    require(type(req) is dict and req.keys()=={'project','frame'})
    w,h,names,ids,op=plan(validate(req['project']),req['frame'])
    require(GATE.acquire(blocking=False))
    try:
        sources=[read_asset(i) for i in ids]
        require(png_name(sources[2][0]))
        base,upper,matte=(decode(*source,w,h) for source in sources)
        require(not any(matte[k] for k in range(len(matte)) if k%4!=3))
        with tempfile.TemporaryFile(prefix='cut-psd-normal-matte-') as out:
            encode(out,w,h,names,base,upper,matte[3::4],op,psd_icc.srgb())
            size=out.tell();out.seek(0)
            handler.send_response(200);handler.safety()
            handler.send_header('Content-Type',PSD_MIME)
            handler.send_header('Content-Disposition','attachment; filename="cut-studio-normal-matte.psd"')
            handler.send_header('Content-Length',str(size));handler.end_headers()
            shutil.copyfileobj(out,handler.wfile,length=1024**2)
    finally:GATE.release()
