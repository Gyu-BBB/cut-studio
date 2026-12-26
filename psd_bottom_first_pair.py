"""Explicit bottom-first PSD v1 raster/smart pair, never legacy auto-detection.

Only full-canvas normal opaque base and opaque or binary transparent top.
Original wire indexes are exactly 0=base and 1=top. Exact app sRGB profile.
"""
import hashlib
import json
import os
import re
import stat
import struct
import tempfile
from pathlib import Path
import zlib
import psd_icc
import psd_smart_exact as smart
from psd_export_layers import label_bytes
from psd_io import HEADER, PSD_MIME
from psd_layers import Reader,chunk
from psd_smart_raster import read as read_smart
from psd_normal_matte import check_png_asset,decode_bytes

PROFILE='bottom-first-pair-v1'
require=smart.require
block=smart.block


def merged(base,top,w,h):
    require(smart.alpha_profile(base,w,h)==3)
    smart.alpha_profile(top,w,h)
    # Binary source-over is exact, never multiply/discard fractional alpha.
    return bytes(v for i in range(0,len(base),4) for v in (top[i:i+4] if top[i+3] else base[i:i+4]))


def planar(raw,n=4):return b''.join(raw[k::4] for k in range(n))


def pixel_record(w,h,name):
    require(smart.exact_label(name))
    extra=bytes(8)+label_bytes(name)
    return (struct.pack('>iiiiH',0,0,h,w,4)+b''.join(struct.pack('>hI',k,w*h+2) for k in (0,1,2,-1))+
            b'8BIMnorm'+bytes((255,0,0,0))+block(extra))


def pixels(raw):return b''.join(bytes(2)+raw[k::4] for k in range(4))


def record(info,w,h):
    start=info.i
    require(info.unpack('iiiiH')==(0,0,h,w,4))
    require([info.unpack('hI') for _ in range(4)]==[(k,w*h+2) for k in (0,1,2,-1)])
    sig,blend,op,clip,flag,pad=info.unpack('4s4sBBBB')
    require((sig,blend,op,clip,pad)==(b'8BIM',b'norm',255,0,0) and flag in (0,8))
    extra=info.section();require(not extra.section().remaining() and not extra.section().remaining())
    n=extra.n('B');pascal=bytes(extra.take(n));require(not any(extra.take((-(1+n))%4)))
    require(extra.unpack('4s4s')==(b'8BIM',b'luni'))
    u=extra.section();count=u.n('I');require(1<=count<=65 and u.remaining()==2*count)
    name=bytes(u.take(2*count)).decode('utf-16-be');require(smart.exact_label(name) and pascal==name.encode('mac_roman','replace'))
    raw=bytes(info.d[start:info.i])
    is_smart=flag==8
    if not is_smart:require(not extra.remaining() and raw==pixel_record(w,h,name))
    return name,raw,is_smart


def read_pixels(info,w,h):
    planes=[]
    for _ in range(4):
        require(info.n('H')==0);planes.append(info.take(w*h))
    return bytes(v for p in zip(*planes,strict=True) for v in p)


def document(w,h,info,global_data,raw,channels=3):
    info+=bytes(len(info)%2)
    profile=psd_icc.srgb();require(profile)
    result=(HEADER.pack(b'8BPS',1,bytes(6),channels,h,w,8,3)+bytes(4)+
            block(psd_icc.resource_bytes(profile))+block(block(info)+bytes(4)+global_data)+bytes(2)+planar(raw,channels))
    require(len(result)<=smart.LIMIT);return result


def envelope(data):
    require(type(data) is bytes and HEADER.size<=len(data)<=smart.LIMIT)
    r=Reader(data);signature,version,reserved,n,h,w,depth,mode=HEADER.unpack(r.take(HEADER.size))
    require((signature,version,reserved,depth,mode)==(b'8BPS',1,bytes(6),8,3) and smart.size_ok(w,h) and n in (3,4))
    profile=psd_icc.srgb();require(profile and not r.section().remaining() and bytes(r.section().d)==psd_icc.resource_bytes(profile))
    layer=r.section();info=layer.section();require(not layer.section().remaining())
    require(r.n('H')==0 and r.remaining()==n*w*h)
    return w,h,n,info,bytes(layer.take(layer.remaining())),bytes(r.take(r.remaining()))


def write(w,h,base_name,base,top_name,top,embedded=None):
    require(smart.exact_label(base_name) and smart.exact_label(top_name) and base_name!=top_name)
    composite=merged(base,top,w,h);global_data=b''
    upper=pixel_record(w,h,top_name)
    if embedded is not None:
        solo=smart.write(w,h,top_name,embedded,top)
        _,_,_,info,global_data,_=envelope(solo)
        require(info.n('h')==(-1 if smart.alpha_profile(top,w,h)==4 else 1))
        name,upper,is_smart=record(info,w,h)
        require(is_smart and name==top_name and read_pixels(info,w,h)==top)
        require(info.remaining()<=1 and not any(info.take(info.remaining())))
    return document(w,h,struct.pack('>h',2)+pixel_record(w,h,base_name)+upper+pixels(base)+pixels(top),global_data,composite)


def read(data):
    w,h,n,info,global_data,preview=envelope(data)
    require(n==3 and info.n('h')==2)
    base_name,_,base_smart=record(info,w,h)
    top_name,top_record,top_smart=record(info,w,h)
    require(not base_smart and base_name!=top_name and bool(global_data)==top_smart)
    base,top=read_pixels(info,w,h),read_pixels(info,w,h)
    require(info.remaining()<=1 and not any(info.take(info.remaining())))
    require(preview==planar(merged(base,top,w,h),3))
    embedded=None
    if top_smart:
        n=smart.alpha_profile(top,w,h)
        solo=document(w,h,struct.pack('>h',-1 if n==4 else 1)+top_record+pixels(top),global_data,top,n)
        sw,sh,name,bounds,planes,embedded,_,cached=read_smart(solo,exact=True,allow_binary_alpha=True)
        require((sw,sh,name,bounds)==(w,h,top_name,(0,0,w,h)) and cached==planar(top,n))
        require(all(planes[k]==top[(3 if k==-1 else k)::4] for k in (0,1,2,-1)))
    return w,h,base_name,base,top_name,top,embedded


def png(path,w,h,raw):
    with path.open('xb') as f:
        f.write(b'\x89PNG\r\n\x1a\n')
        chunk(f,b'IHDR',struct.pack('>IIBBBBB',w,h,8,6,0,0,0))
        chunk(f,b'iCCP',psd_icc.png_profile_payload(psd_icc.srgb()))
        chunk(f,b'IDAT',zlib.compress(b''.join(b'\0'+raw[4*y*w:4*(y+1)*w] for y in range(h))))
        chunk(f,b'IEND',b'')


def verified_source(path,w,h,raw,embedded=None):
    if embedded is None:png(path,w,h,raw)
    else:path.write_bytes(embedded)
    rgba,encoded=smart.verify_png({'type':'image','hasAudio':False,'width':w,'height':h},path,w,h)
    require(rgba==raw and (embedded is None or encoded==embedded))


def dispatch_import(handler,store_media,media):
    if not smart.GATE.acquire(blocking=False):return handler.payload(429,{'error':PROFILE})
    try:
        try:
            require(handler.headers.get('X-PSD-Wire-Order')==PROFILE and int(handler.headers.get('X-PSD-Max-Layers','0'))>=2 and not handler.headers.get('Range'))
            body=handler.data(smart.LIMIT);digest=hashlib.sha256(body).hexdigest()
            consent=handler.headers.get('X-PSD-Confirm-Loss');require(consent in (None,'1'))
            w,h,bn,base,tn,top,embedded=read(body)
            with tempfile.TemporaryDirectory(prefix='cut-psd-bottom-first-',dir=media.parent) as tmp:
                root=Path(tmp);base_path=root/'base.png';top_path=root/'top.png'
                verified_source(base_path,w,h,base);verified_source(top_path,w,h,top,embedded)
                report={'profile':PROFILE,'width':w,'height':h,'layerCount':2,'wireOrder':['base','top'],'smartTop':embedded is not None}
                if not consent:return handler.payload(409,{'digest':digest,'report':report})
                require(handler.headers.get('X-PSD-Bottom-First-Digest')==digest)
                rows=[];published=[];pair=root/'pair';pair.mkdir(mode=0o700)
                try:
                    for index,(name,path) in enumerate(((bn,base_path),(tn,top_path))):
                        stage=root/str(index);stage.mkdir(mode=0o700)
                        asset=smart.register(path,w,h,name,store_media,pair,stage)
                        rows.append({'name':name,'asset':asset,'visible':True,'opacity':1,'originalLayerIndex':index,'smartSource':index==1 and embedded is not None})
                    expected={row['asset']['id']+ext for row in rows for ext in ('.png','.json')}
                    require(len(expected)==4 and {p.name for p in pair.iterdir()}==expected)
                    for name in sorted(expected):
                        source=pair/name;target=media/name
                        os.link(source,target);published.append((source,target))
                except (ValueError,OSError,TypeError,KeyError):
                    for source,target in published:
                        # Roll back only the exact inode created by this call.
                        if target.exists() and not target.is_symlink() and os.path.samestat(source.stat(),target.stat()):target.unlink()
                    raise
            return handler.payload(201,{'layers':rows,'mode':PROFILE,'report':report})
        except (ValueError,OSError,TypeError,KeyError):return handler.payload(422,{'error':PROFILE,'report':{'issues':[{'code':'bottom_first_pair_block','level':'block'}]}})
    finally:smart.GATE.release()


def selection(req):
    # Native project canvases deliberately remain unchanged; this explicit
    # two-source exchange is limited to registered same-sized PNG assets.
    require(type(req) is dict and req.keys() in ({'profile','base','top','smartTop'}, {'profile','base','top','smartTop','confirmationDigest'}))
    require(req['profile']==PROFILE and type(req['smartTop']) is bool)
    for key in ('base','top'):
        value=req[key]
        require(type(value) is dict and value.keys()=={'assetId','name'} and type(value['assetId']) is str and
                re.fullmatch('[0-9a-f]{32}',value['assetId']) is not None and smart.exact_label(value['name']))
    require(req['base']['assetId']!=req['top']['assetId'] and req['base']['name']!=req['top']['name'])
    if 'confirmationDigest' in req:
        value=req['confirmationDigest'];require(type(value) is str and re.fullmatch('[0-9a-f]{64}',value) is not None)
    return req


def stamp(s):return (s.st_dev,s.st_ino,s.st_uid,s.st_mode,s.st_size,s.st_mtime_ns,s.st_ctime_ns)


def owned_png(path):
    before=path.lstat()
    require(stat.S_ISREG(before.st_mode) and before.st_uid==os.geteuid() and 0<before.st_size<=smart.PNG_CAP)
    # NONBLOCK prevents an adversarial FIFO substitution between lstat and
    # open from stalling the server. No bytes are read before full fd identity
    # and owner/regular/type/size checks against the initial path stamp.
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
        current=os.fstat(f.fileno());require(stamp(current)==stamp(before))
        require(stat.S_ISREG(current.st_mode) and current.st_uid==os.geteuid() and 0<current.st_size<=smart.PNG_CAP)
        data=f.read(smart.PNG_CAP+1)
        require(len(data)==current.st_size and stamp(current)==stamp(os.fstat(f.fileno()))==stamp(path.lstat()))
    return data


def source(selection,read_metadata,media):
    ident=selection['assetId'];asset=read_metadata(ident)
    # The server's bounded metadata reader verifies owner, regular file,
    # nofollow, duplicate keys and inode/time stability before returning.
    require(type(asset) is dict and asset.get('id')==ident and asset.get('filename')==ident+'.png' and
            asset.get('url')=='/media/'+ident and asset.get('type')=='image' and asset.get('hasAudio') is False)
    w,h=asset.get('width'),asset.get('height');require(smart.size_ok(w,h))
    path=media/(ident+'.png');check_png_asset(asset,path,w,h)
    encoded=owned_png(path);rgba=decode_bytes(encoded,w,h)
    require(32<=len(encoded)<=smart.PNG_CAP);smart.alpha_profile(rgba,w,h)
    # Re-read metadata after verified source bytes; neither metadata nor
    # actual bytes are fetched again during PSD generation.
    require(read_metadata(ident)==asset)
    return w,h,rgba,encoded


def dispatch_export(handler,read_metadata,media):
    def unique(rows):
        result=dict(rows);require(len(result)==len(rows));return result
    req=selection(json.loads(handler.data(4096),object_pairs_hook=unique,parse_constant=lambda _: (_ for _ in ()).throw(ValueError(PROFILE))))
    require(not handler.headers.get('Range'))
    require(smart.GATE.acquire(blocking=False))
    try:
        owner=media.lstat();require(stat.S_ISDIR(owner.st_mode) and owner.st_uid==os.geteuid())
        w,h,base,base_png=source(req['base'],read_metadata,media)
        tw,th,top,top_png=source(req['top'],read_metadata,media)
        require((tw,th)==(w,h));merged(base,top,w,h)
        require(stamp(owner)==stamp(media.lstat()))
        binding={'profile':PROFILE,'width':w,'height':h,'smartTop':req['smartTop'],
                 'base':{**req['base'],'sha256':hashlib.sha256(base_png).hexdigest()},
                 'top':{**req['top'],'sha256':hashlib.sha256(top_png).hexdigest()}}
        digest=hashlib.sha256(json.dumps(binding,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        if 'confirmationDigest' not in req:
            return handler.payload(409,{'digest':digest,'report':{'profile':PROFILE,'width':w,'height':h,'layerCount':2,'wireOrder':['base','top'],'smartTop':req['smartTop']}})
        require(req['confirmationDigest']==digest)
        data=write(w,h,req['base']['name'],base,req['top']['name'],top,top_png if req['smartTop'] else None)
        handler.send_response(200);handler.safety();handler.send_header('Content-Type',PSD_MIME)
        handler.send_header('Content-Disposition','attachment; filename="cut-studio-bottom-first-pair.psd"')
        handler.send_header('Content-Length',str(len(data)));handler.end_headers();handler.wfile.write(data)
    finally:smart.GATE.release()
