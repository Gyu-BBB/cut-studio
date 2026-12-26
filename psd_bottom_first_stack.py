"""Explicit flat bottom-first PSD raster stack export; no legacy reinterpretation."""
import hashlib
import json
import os
import re
import stat
import struct

import psd_bottom_first_pair as pair
import psd_smart_exact as smart
from psd_io import PSD_MIME

PROFILE='bottom-first-raster-stack-v1'
MIN_LAYERS=2
MAX_LAYERS=8
MAX_LAYER_PIXELS=1_048_576  # sum across all full-canvas layers
MAX_ENCODED_BYTES=8*1024**2
FILENAME='cut-studio-bottom-first-raster-stack.psd'
require=smart.require


def limits(w,h,count):
    require(smart.size_ok(w,h) and type(count) is int and MIN_LAYERS<=count<=MAX_LAYERS and w*h*count<=MAX_LAYER_PIXELS)


def names_ok(names):
    require(all(smart.exact_label(n) for n in names) and len(set(names))==len(names))


def compose(w,h,layers):
    limits(w,h,len(layers));names_ok([name for name,_ in layers])
    # Every layer is full-canvas, visible, opacity 255, normal blend;
    # alpha is opaque or exact 0/255 with RGB zero under 0. No fractional
    # rounding, hidden layer, empty upper, group or smart object conversion.
    require(smart.alpha_profile(layers[0][1],w,h)==3)
    result=bytearray(layers[0][1])
    for _,raw in layers[1:]:
        smart.alpha_profile(raw,w,h)
        for i in range(0,len(raw),4):
            if raw[i+3]==255:result[i:i+4]=raw[i:i+4]
    return bytes(result)


def write(w,h,layers):
    composite=compose(w,h,layers)
    info=struct.pack('>h',len(layers))+b''.join(pair.pixel_record(w,h,name) for name,_ in layers)
    info+=b''.join(pair.pixels(raw) for _,raw in layers)
    return pair.document(w,h,info,b'',composite)


def read(data):
    # Narrow internal readback only; no project import or legacy guessing.
    w,h,n,info,global_data,preview=pair.envelope(data)
    require(n==3 and not global_data);count=info.n('h');limits(w,h,count)
    names=[]
    for _ in range(count):
        name,_,is_smart=pair.record(info,w,h);require(not is_smart);names.append(name)
    names_ok(names)
    layers=[(name,pair.read_pixels(info,w,h)) for name in names]
    require(info.remaining()<=1 and not any(info.take(info.remaining())))
    require(preview==pair.planar(compose(w,h,layers),3))
    return w,h,layers


def selection(req):
    require(type(req) is dict and req.keys() in ({'profile','layers'},{'profile','layers','confirmationDigest'}) and req['profile']==PROFILE)
    rows=req['layers'];require(type(rows) is list and MIN_LAYERS<=len(rows)<=MAX_LAYERS)
    for r in rows:
        require(type(r) is dict and r.keys()=={'assetId','name'} and type(r['assetId']) is str and re.fullmatch('[0-9a-f]{32}',r['assetId']) is not None and smart.exact_label(r['name']))
    require(len({r['assetId'] for r in rows})==len(rows));names_ok([r['name'] for r in rows])
    if 'confirmationDigest' in req:require(type(req['confirmationDigest']) is str and re.fullmatch('[0-9a-f]{64}',req['confirmationDigest']) is not None)
    return req


def metadata_digest(path,expected_stamp):
    # Full registration bytes, not a normalized subset, are bound across
    # preview and confirmation. Do not expose an individual metadata hash.
    cap=2*1024**2
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
        current=os.fstat(f.fileno())
        require(pair.stamp(current)==expected_stamp and stat.S_ISREG(current.st_mode) and
                current.st_uid==os.geteuid() and not current.st_mode&0o022 and 0<current.st_size<=cap)
        raw=f.read(cap+1)
        require(len(raw)==current.st_size and pair.stamp(os.fstat(f.fileno()))==expected_stamp==pair.stamp(path.lstat()))
        return hashlib.sha256(raw).hexdigest()


def snapshot(rows,read_metadata,media):
    # Inventory and byte budgets are checked before any PNG decoding. Bind
    # every source and metadata registration, and recheck the entire set after
    # capturing (no source substitution between layers). Reuse reviewed
    # nonblocking nofollow exact PNG reader, never accept paths from clients.
    owner=media.lstat();require(stat.S_ISDIR(owner.st_mode) and owner.st_uid==os.geteuid() and not owner.st_mode&0o022)
    before=[];sizes=0;dims=None
    for r in rows:
        ident=r['assetId'];meta_path=media/(ident+'.json');ms=meta_path.lstat()
        require(stat.S_ISREG(ms.st_mode) and ms.st_uid==os.geteuid() and not ms.st_mode&0o022 and 0<ms.st_size<=2*1024**2)
        meta_stamp=pair.stamp(ms);meta_sha=metadata_digest(meta_path,meta_stamp)
        meta=read_metadata(ident);require(pair.stamp(meta_path.lstat())==meta_stamp and type(meta) is dict and meta.get('id')==ident and meta.get('filename')==ident+'.png')
        w,h=meta.get('width'),meta.get('height');limits(w,h,len(rows))
        if dims is None:dims=(w,h)
        require(dims==(w,h))
        path=media/(ident+'.png');s=path.lstat();require(stat.S_ISREG(s.st_mode) and s.st_uid==os.geteuid() and not s.st_mode&0o022 and 0<s.st_size<=smart.PNG_CAP)
        sizes+=s.st_size;require(sizes<=MAX_ENCODED_BYTES)
        before.append((r,meta,path,pair.stamp(s),meta_path,meta_stamp,meta_sha))
    layers=[];bindings=[]
    for r,meta,path,stamp,meta_path,meta_stamp,meta_sha in before:
        require(pair.stamp(path.lstat())==stamp and pair.stamp(meta_path.lstat())==meta_stamp and read_metadata(r['assetId'])==meta and pair.stamp(meta_path.lstat())==meta_stamp and metadata_digest(meta_path,meta_stamp)==meta_sha)
        w,h,raw,png=pair.source(r,read_metadata,media);require((w,h)==dims and pair.stamp(path.lstat())==stamp)
        layers.append((r['name'],raw));bindings.append({**r,'sha256':hashlib.sha256(png).hexdigest(),'metadataSha256':meta_sha})
    def unchanged():
        require(pair.stamp(media.lstat())==pair.stamp(owner))
        for r,meta,path,stamp,meta_path,meta_stamp,meta_sha in before:
            require(pair.stamp(path.lstat())==stamp and pair.stamp(meta_path.lstat())==meta_stamp and read_metadata(r['assetId'])==meta and pair.stamp(meta_path.lstat())==meta_stamp and metadata_digest(meta_path,meta_stamp)==meta_sha)
    unchanged();return dims[0],dims[1],layers,bindings,unchanged


def dispatch_export(handler,read_metadata,media):
    def unique(rows):
        value=dict(rows);require(len(value)==len(rows));return value
    try:req=selection(json.loads(handler.data(4096),object_pairs_hook=unique,parse_constant=lambda _: (_ for _ in ()).throw(ValueError(PROFILE))))
    except (RecursionError,TypeError):raise ValueError(PROFILE) from None
    require(not handler.headers.get('Range') and smart.GATE.acquire(blocking=False))
    try:
        w,h,layers,bindings,unchanged=snapshot(req['layers'],read_metadata,media)
        compose(w,h,layers)
        binding={'profile':PROFILE,'width':w,'height':h,'layers':bindings}
        digest=hashlib.sha256(json.dumps(binding,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        report={'profile':PROFILE,'width':w,'height':h,'layerCount':len(layers),'wireOrder':'bottom-to-top','visible':True,'opacity':255,'normalBlend':True,'binaryAlphaOnly':True}
        unchanged()
        if 'confirmationDigest' not in req:return handler.payload(409,{'digest':digest,'report':report})
        require(req['confirmationDigest']==digest)
        data=write(w,h,layers);require(read(data)==(w,h,layers));unchanged()
        handler.send_response(200);handler.safety();handler.send_header('Content-Type',PSD_MIME)
        handler.send_header('Content-Disposition','attachment; filename="'+FILENAME+'"');handler.send_header('Content-Length',str(len(data)));handler.end_headers();handler.wfile.write(data)
    finally:smart.GATE.release()
