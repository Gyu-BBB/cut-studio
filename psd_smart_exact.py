"""Canonical embedded-PNG smart object source roundtrip, never external links.

A selected linked still uses its current local PNG as a new identity-placed
document, not a timeline snapshot. The local restore source stays untouched.
"""
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import threading
import uuid

import psd_icc
from psd_export_layers import label_bytes
from psd_io import HEADER, PSD_MIME
from psd_normal_matte import decode
from psd_smart_raster import obj, KNOWN_OPEN, read, prove
from srgb_still import NEUTRAL, UNSUPPORTED

LIMIT=8*1024**2
PNG_CAP=2*1024**2
GATE=threading.BoundedSemaphore(1)
ERROR='Requires one exact opaque or binary-alpha locally embedded sRGB PNG smart source, zero RGB under transparent pixels, identity placement and no external links, effects or unsupported descriptors.'


def require(ok):
    if not ok:raise ValueError(ERROR)


def block(value):return struct.pack('>I',len(value))+value


def tag(key,value):
    # Smart descriptor padding belongs inside the declared block length.
    # An odd length followed by a separate zero makes external readers
    # see an invalid signature instead of the following SoLd record.
    return b'8BIM'+key+block(value+bytes((-len(value))%4))


def key(value):
    return struct.pack('>I',0 if len(value)==4 else len(value))+value


def text(value):
    raw=value.encode('utf-16-be');return struct.pack('>I',len(raw)//2)+raw


def pascal_id(value):
    raw=value.encode('ascii')
    require(len(raw)==36)
    return bytes((len(raw),))+raw


def atom(value):
    if type(value) is dict:return b'Objc'+descriptor(value)
    if type(value) is str:return b'TEXT'+text(value)
    if type(value) is int:return b'long'+struct.pack('>i',value)
    if type(value) is float:return b'doub'+struct.pack('>d',value)
    if type(value) is list:return b'VlLs'+struct.pack('>I',len(value))+b''.join(atom(v) for v in value)
    if type(value) is tuple:
        if type(value[1]) is float:return b'UntF'+value[0]+struct.pack('>d',value[1])
        return b'enum'+key(value[0])+key(value[1])
    raise ValueError(ERROR)


def descriptor(value):
    data=value['data']
    return text(value['name'])+key(value['class'])+struct.pack('>I',len(data))+b''.join(key(k)+atom(v) for k,v in data.items())


def exact_label(name):
    return (type(name) is str and 1<=len(name)<=65 and name.strip(' .')==name
        and all(c.isprintable() and c not in '/\\:' for c in name) and len(name.encode('utf-16-be'))<=130)


def size_ok(w,h):
    return type(w) is int and type(h) is int and 1<=w<=512 and 1<=h<=512 and w*h<=262144


def alpha_profile(rgba,w,h):
    # Full opaque retains the original three-channel positive-count profile.
    # Binary transparency has no partially associated RGB ambiguity. Do not
    # disclose, restore or infer RGB hidden under transparent source pixels.
    require(size_ok(w,h) and len(rgba)==4*w*h)
    alpha=rgba[3::4]
    if alpha==b"\xff"*(w*h):return 3
    require(set(alpha)=={0,255})
    require(not any(any(rgba[i:i+3]) for i in range(0,len(rgba),4) if rgba[i+3]==0))
    return 4

def verify_png(asset,path,w,h):
    require(size_ok(w,h))
    rgba,encoded=decode(asset,path,w,h,with_encoded=True)
    require(32<=len(encoded)<=PNG_CAP);alpha_profile(rgba,w,h)
    return rgba,encoded


def write(w,h,name,png,rgba):
    require(size_ok(w,h) and exact_label(name) and 32<=len(png)<=PNG_CAP)
    merged_channels=alpha_profile(rgba,w,h)
    profile=psd_icc.srgb();require(profile)
    ident=str(uuid.uuid4());instance=str(uuid.uuid4())
    points=(0.,0.,float(w),0.,float(w),float(h),0.,float(h))
    warp=obj(b'warp',{b'warpStyle':(b'warpStyle',b'warpNone'),b'warpValue':0.,
        b'warpPerspective':0.,b'warpPerspectiveOther':0.,b'warpRotate':(b'Ornt',b'Hrzn'),
        b'bounds':obj(b'Rctn',{b'Top ':(b'#Pxl',0.),b'Left':(b'#Pxl',0.),
            b'Btom':(b'#Pxl',float(h)),b'Rght':(b'#Pxl',float(w))}),b'uOrder':4,b'vOrder':4})
    placed=b'plcL'+struct.pack('>I',3)+pascal_id(ident)+struct.pack('>IIII8dII',1,1,16,2,*points,0,16)+descriptor(warp)
    timing=obj(b'null',{b'numerator':0,b'denominator':600})
    sold=b'soLD'+struct.pack('>II',4,16)+descriptor(obj(b'null',{
        b'Idnt':ident,b'placed':instance,b'PgNm':1,b'totalPages':1,b'Crop':1,
        b'frameStep':timing,b'duration':timing,b'frameCount':1,b'Annt':16,b'Type':2,
        b'Trnf':list(points),b'nonAffineTransform':list(points),b'warp':warp,
        b'Sz  ':obj(b'Pnt ',{b'Wdth':float(w),b'Hght':float(h)}),
        b'Rslt':(b'#Rsl',72.),b'comp':-1,b'compInfo':KNOWN_OPEN['data'][b'compInfo']}))
    # Only embedded PNG link record; fixed non-path ASCII display filename,
    # no open descriptor, no external/alias target or executable data.
    item=b'liFD'+struct.pack('>I',7)+pascal_id(ident)+text('Embedded.png')
    item+=struct.pack('>4s4sQB',b'png ',bytes(4),len(png),0)+png+text('')+struct.pack('>dB',0.,0)
    # The linked item keeps its raw 64-bit size; each item's alignment
    # lives inside the enclosing lnk2 payload, never in the item bytes.
    linked=struct.pack('>Q',len(item))+item+bytes((-len(item))%4)
    extra=bytes(8)+label_bytes(name)+tag(b'PlLd',placed)+tag(b'SoLd',sold)
    info=(struct.pack('>hiiiiH',-1 if merged_channels==4 else 1,0,0,h,w,4)+
        b''.join(struct.pack('>hI',k,w*h+2) for k in (0,1,2,-1))+
        b'8BIMnorm'+bytes((255,0,8,0))+block(extra)+b''.join(bytes(2)+rgba[i::4] for i in range(4)))
    info+=bytes(len(info)%2)
    layers=block(info)+bytes(4)+tag(b'lnk2',linked)
    result=(HEADER.pack(b'8BPS',1,bytes(6),merged_channels,h,w,8,3)+bytes(4)+block(psd_icc.resource_bytes(profile))+
            block(layers)+bytes(2)+b''.join(rgba[i::4] for i in range(merged_channels)))
    require(len(result)<=LIMIT);return result


def verify_document(body,src):
    require(type(body) is bytes and 0<len(body)<=LIMIT)
    w,h,name,bounds,channels,png,profile,merged=read(body,exact=True,allow_binary_alpha=True)
    require(size_ok(w,h) and exact_label(name) and bounds==(0,0,w,h) and profile==psd_icc.srgb())
    merged_channels=HEADER.unpack_from(body)[3]
    # Match the claimed merge layout to cached layer first; verify against
    # the independently decoded exact PNG before registration.
    cached=bytes(v for pixel in zip(*(channels[k] for k in (0,1,2,-1)),strict=True) for v in pixel)
    require(alpha_profile(cached,w,h)==merged_channels and merged==b''.join(cached[i::4] for i in range(merged_channels)))
    src.write_bytes(png)
    rgba,encoded=verify_png({'type':'image','width':w,'height':h,'hasAudio':False},src,w,h)
    require(encoded==png)
    prove(rgba,w,h,bounds,channels)
    require(alpha_profile(rgba,w,h)==merged_channels and merged==b''.join(rgba[i::4] for i in range(merged_channels)))
    return w,h,name


def register(src,w,h,name,store_media,media,stage):
    ident=uuid.uuid4().hex
    asset=store_media(src,ident,name+'.png',media_dir=stage,source_ext='.png',
                      private_png_import=True,preview_timeout=8)
    png,meta=stage/(ident+'.png'),stage/(ident+'.json')
    require(type(asset) is dict and asset.get('id')==ident and asset.get('type')=='image' and asset.get('hasAudio') is False
        and asset.get('name')==name+'.png' and (asset.get('width'),asset.get('height'))==(w,h)
        and asset.get('url')=='/media/'+ident and not set(asset)&{'previewFilename','previewUrl'}
        and png.is_file() and not png.is_symlink() and meta.is_file() and not meta.is_symlink()
        and png.stat().st_size==src.stat().st_size and png.read_bytes()==src.read_bytes()
        and 0<meta.stat().st_size<=64*1024)
    saved=json.loads(meta.read_text())
    require(type(saved) is dict and saved.get('filename')==png.name
        and all(saved.get(k)==asset.get(k) for k in ('id','name','type','hasAudio','width','height','url'))
        and not set(saved)&{'previewFilename','previewUrl'} and {p.name for p in stage.iterdir()}=={png.name,meta.name})
    linked=[]
    try:
        for path in (png,meta):
            out=media/path.name;os.link(path,out);linked.append(out)
    except OSError:
        for p in linked:p.unlink(missing_ok=True)
        raise ValueError(ERROR) from None
    return asset


def dispatch_import(handler,store_media,media):
    if not GATE.acquire(blocking=False):return handler.payload(429,{'error':ERROR})
    try:
        try:
            require(int(handler.headers.get('X-PSD-Max-Layers','0'))>=1 and not handler.headers.get('Range'))
            body=handler.data(LIMIT);digest=hashlib.sha256(body).hexdigest()
            consent=handler.headers.get('X-PSD-Confirm-Loss');require(consent in (None,'1'))
            with tempfile.TemporaryDirectory(prefix='cut-psd-smart-exact-',dir=media.parent) as temp:
                folder=Path(temp);src=folder/'embedded.png'
                w,h,name=verify_document(body,src)
                if not consent:
                    return handler.payload(409,{'digest':digest,'report':{'width':w,'height':h,'mode':'RGB','depth':8,'layerCount':1,
                        'iccProfile':{'state':'srgb'},'issues':[{'code':'smart_exact_ready','level':'notice'}]}})
                require(handler.headers.get('X-PSD-Smart-Exact-Digest')==digest)
                stage=folder/'stage';stage.mkdir(mode=0o700)
                asset=register(src,w,h,name,store_media,media,stage)
            return handler.payload(201,{'layers':[{'name':name,'asset':asset,'visible':True,'opacity':1}],'mode':'smart-exact'})
        except (ValueError,OSError,TypeError,KeyError):
            return handler.payload(422,{'error':ERROR,'report':{'issues':[{'code':'smart_exact_block','level':'block'}]}})
    finally:GATE.release()


def plan(project,clip_id):
    require(type(clip_id) is str and not project.get('trackAdjustment') and not project.get('trackColorAdjustment')
        and not project.get('stillWorkingColor'))
    matches=[c for c in project['clips'] if c['id']==clip_id];require(len(matches)==1)
    c=matches[0];tracks={t['id']:t for t in project['tracks']};t=tracks[c['trackId']]
    linked=c.get('linkedSource')
    require(type(linked) is dict and linked.keys()=={'version','originalId'} and type(linked['version']) is int and linked['version']==1 and
        t['type']=='visual' and not t.get('role') and not t['muted'] and not t.get('psdRaster')
        and exact_label(t['name']) and c['kind']=='image' and (c.get('x'),c.get('y'))==(.5,.5)
        and not c.get('sourceIn',0) and not c.get('maskPath') and c.get('freezeAt') is None
        and c.get('blendMode','normal') in (None,'normal')
        and all(c.get(k,v)==v for k,v in NEUTRAL.items())
        and not any(c.get(k) for k in UNSUPPORTED if k not in ('linkedSource','blendMode')))
    assets={a['id']:a for a in project['assets']}
    current=assets.get(c['assetId']);original=assets.get(linked['originalId'])
    require(current and original and current.get('type')==original.get('type')=='image')
    w,h=current.get('width'),current.get('height')
    require(size_ok(w,h) and (original.get('width'),original.get('height'))==(w,h))
    return w,h,t['name'],c['assetId'],linked['originalId']


def selected_label(project,clip_id):
    # Check the requested *raw draft* label before native normalization.
    # Ordinary track slug would otherwise silently change a display name.
    require(type(project) is dict and type(clip_id) is str)
    tracks=project.get('tracks');clips=project.get('clips')
    require(type(tracks) is list and 1<=len(tracks)<=16 and all(type(t) is dict for t in tracks)
        and type(clips) is list and 1<=len(clips)<=180 and all(type(c) is dict for c in clips))
    matches=[c for c in clips if c.get('id')==clip_id];require(len(matches)==1)
    tid=matches[0].get('trackId');require(type(tid) is str and tid)
    matches=[t for t in tracks if t.get('id')==tid];require(len(matches)==1)
    name=matches[0].get('name');require(exact_label(name))
    return tid,name


def dispatch_export(handler,validate,read_asset):
    req=json.loads(handler.data(2*1024**2));require(type(req) is dict and req.keys()=={'project','clipId'})
    selected=selected_label(req['project'],req['clipId'])
    checked=validate(req['project'])
    require(selected_label(checked,req['clipId'])==selected)
    w,h,name,aid,original=plan(checked,req['clipId'])
    require(name==selected[1])
    require(GATE.acquire(blocking=False))
    try:
        if aid!=original:verify_png(*read_asset(original),w,h)
        rgba,png=verify_png(*read_asset(aid),w,h)
        data=write(w,h,name,png,rgba)
        handler.send_response(200);handler.safety()
        handler.send_header('Content-Type',PSD_MIME)
        handler.send_header('Content-Disposition','attachment; filename="cut-studio-embedded-smart-source.psd"')
        handler.send_header('Content-Length',str(len(data)));handler.end_headers();handler.wfile.write(data)
    finally:GATE.release()
