"""Explicit flat RGB8 PSB v2 exact ordinary raster profiles (candidate order).

Existing PSB v2 legacy and nested profiles, and PSD v1 ordinary wire, stay
unchanged. The native ordinaryExact geometry is container-independent.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import shutil
import struct
import tempfile
import threading

import psd_icc
import psd_ordinary_exact as ordinary
from psd_export_layers import label_bytes
from psd_group_export import cut
from psd_io import HEADER,PSD_MIME
from psd_layers import Reader
from psd_nested_folders import extra_name,registration,validate_pixels
from psd_normal_matte import check_png_asset,decode_bytes,MAX_PNG
from psb_layers import composite_rows,MAX_DECODED_BYTES

LIMIT=ordinary.LIMIT
MAX_PIXELS=ordinary.MAX_PIXELS
MAX_LAYERS=ordinary.MAX_LAYERS
ERROR='Requires 3–5 visible ordinary top-down RGB8 sRGB PSB layers, exact source bounds, supported compression and exact RGB composite.'
BOTTOM_ERROR=ERROR.replace('top-down','bottom-first')
GATE=threading.BoundedSemaphore(1)


def require(ok):
    if not ok:raise ValueError(ERROR)


def dimensions(w,h,n):
    require(type(w) is int and type(h) is int and 1<=w*h<=MAX_PIXELS and 0<min(w,h)<=max(w,h)<=8192
            and type(n) is int and 3<=n<=MAX_LAYERS and w*h*(4*n+3)<=MAX_DECODED_BYTES)


def read(data,capacity,geometry,*,bottom_first=False):
    require(type(bottom_first) is bool)
    require(type(data) is bytes and 0<len(data)<=LIMIT and type(capacity) is int and capacity>=3)
    w,h=map(int,geometry);require(geometry==(str(w),str(h)))
    dimensions(w,h,3)
    root=Reader(data);profile=psd_icc.srgb();require(profile)
    require(HEADER.unpack(root.take(HEADER.size))==(b'8BPS',2,bytes(6),3,h,w,8,3))
    require(not root.section().remaining() and bytes(root.section().d)==psd_icc.resource_bytes(profile))
    lm=Reader(root.take(root.n('Q')));size=lm.n('Q');require(size%4==0)
    info=Reader(lm.take(size));require(lm.n('I')==0 and not lm.remaining())
    n=info.n('h');dimensions(w,h,n);require(n<=capacity)
    records=[]
    for index in range(n):
        t,l,b,r,nc=info.unpack('iiiiH');sw,sh=r-l,b-t
        implicit_base=nc==3 and index==(0 if bottom_first else n-1)
        require((nc==4 or implicit_base) and 0<=l<r<=w and 0<=t<b<=h)
        layout=[info.unpack('hQ') for _ in range(nc)]
        # PSB RLE row lengths are four bytes, independently bounded by
        # decoded width. ZIP overhead fits this conservative plane cap.
        max_bytes=min(LIMIT,2+4*sh+sh*(2*sw+16))
        require({k for k,_ in layout}==({0,1,2} if implicit_base else {0,1,2,-1})
                and all(2<length<=max_bytes for _,length in layout))
        sig,blend,op,clip,flags,pad=info.unpack('4s4sBBBB')
        require((sig,blend,clip,pad)==(b'8BIM',b'norm',0,0) and flags in (0,8) and 1<=op<=255)
        require(not implicit_base or ((l,t,r,b)==(0,0,w,h) and op==255))
        name,divider=extra_name(info.section(),strict_label=True)
        require(divider is None and ordinary.label_ok(name))
        records.append({'name':name,'bounds':(l,t,sw,sh),'opacity':op,'layout':layout,'folderPath':[],'visible':True})
    require(sum(length for row in records for _,length in row['layout'])<=info.remaining())
    for row in records:
        sw,sh=row['bounds'][2:];planes={}
        for key,length in row['layout']:
            planes[key]=b''.join(ordinary.rasters(Reader(info.take(length)),sw,sh,version=2))
        if -1 not in planes:planes[-1]=b'\xff'*(sw*sh)
        row['channels']=planes
    require(info.remaining()<=3 and not any(info.take(info.remaining())))
    rows=records if bottom_first else list(reversed(records))
    validate_pixels(rows,w,h)
    for stored,actual in zip(ordinary.rasters(root,w,h,3,version=2),composite_rows(rows,w,h),strict=True):require(stored==actual)
    require(not root.remaining())
    return w,h,rows


def dispatch_import(handler,store_media,media,*,bottom_first=False):
    require(type(bottom_first) is bool)
    mode='psb-ordinary-bottom-first' if bottom_first else 'psb-ordinary-exact'
    issue='psb_ordinary_bottom_first' if bottom_first else 'psb_ordinary_exact'
    error=BOTTOM_ERROR if bottom_first else ERROR
    digest_header='X-PSB-Ordinary-Bottom-First-Digest' if bottom_first else 'X-PSB-Ordinary-Exact-Digest'
    other_header='X-PSB-Ordinary-Exact-Digest' if bottom_first else 'X-PSB-Ordinary-Bottom-First-Digest'
    if not GATE.acquire(blocking=False):return handler.payload(429,{'error':error})
    try:
        try:
            body=handler.data(LIMIT)
            require(handler.headers.get('X-PSD-Include-Hidden') is None and handler.headers.get('X-PSD-Standard-Layer-Order') is None and handler.headers.get(other_header) is None)
            w,h,rows=read(body,int(handler.headers.get('X-PSD-Max-Layers','0')),
                         tuple(handler.headers.get('X-PSD-Project-'+k) for k in ('Width','Height')),bottom_first=bottom_first)
            digest=hashlib.sha256(body).hexdigest();consent=handler.headers.get('X-PSD-Confirm-Loss');require(consent in (None,'1'))
            if consent is None:
                return handler.payload(409,{'digest':digest,'report':{'format':'PSB','width':w,'height':h,'mode':'RGB','depth':8,
                    'layerCount':len(rows),'iccProfile':{'state':'srgb'},'issues':[{'code':issue+'_ready','level':'notice'}]}})
            require(handler.headers.get(digest_header)==digest)
            result=registration(w,h,rows,store_media,media,ordinary_exact=True)
            return handler.payload(201,{'layers':result,'mode':mode})
        except (ValueError,OSError,TypeError,KeyError):
            return handler.payload(422,{'error':error,'report':{'issues':[{'code':issue+'_block','level':'block'}]}})
    finally:GATE.release()


def write(out,w,h,rows,*,bottom_first=False):
    require(type(bottom_first) is bool)
    dimensions(w,h,len(rows))
    ordinary.visibility(rows,False);validate_pixels(rows,w,h)
    require(all(not r['folderPath'] and ordinary.label_ok(r['name']) for r in rows))
    profile=psd_icc.srgb();require(profile)
    def record(row):
        l,t,sw,sh=row['bounds'];extra=bytes(8)+label_bytes(row['name'])
        return (struct.pack('>iiiiH',t,l,t+sh,l+sw,4)+
                b''.join(struct.pack('>hQ',k,sw*sh+2) for k in (0,1,2,-1))+
                b'8BIMnorm'+bytes((row['opacity'],0,0,0))+ordinary.section(extra))
    wire=rows if bottom_first else list(reversed(rows))
    info=struct.pack('>h',len(rows))+b''.join(record(row) for row in wire)
    size=len(info)+sum(8+sum(map(len,row['channels'].values())) for row in rows);pad=(-size)%4
    out.write(HEADER.pack(b'8BPS',2,bytes(6),3,h,w,8,3)+bytes(4)+ordinary.section(psd_icc.resource_bytes(profile)))
    out.write(struct.pack('>QQ',size+pad+12,size+pad)+info)
    for row in wire:
        for k in (0,1,2,-1):out.write(bytes(2)+bytes(row['channels'][k]))
    out.write(bytes(pad+4+2))
    for rgb in composite_rows(rows,w,h):out.write(rgb)
    require(out.tell()<=LIMIT)


def stamp(st):
    return (st.st_dev,st.st_ino,st.st_uid,st.st_gid,st.st_mode,st.st_nlink,st.st_size,st.st_mtime_ns,st.st_ctime_ns)


def regular(st,cap):
    return (stat.S_ISREG(st.st_mode) and st.st_uid==os.geteuid() and st.st_nlink==1
            and not st.st_mode&0o022 and 0<st.st_size<=cap)


def owned_bytes(path,cap,expected=None):
    before=path.lstat();require(regular(before,cap) and (expected is None or stamp(before)==expected))
    # A FIFO/name swap must never block and is rejected before reading any
    # bytes. Bind the exact directory entry to the open FD and captured bytes.
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC),'rb') as f:
        current=os.fstat(f.fileno())
        require(regular(current,cap) and stamp(current)==stamp(before))
        raw=f.read(cap+1)
        require(len(raw)==current.st_size and stamp(os.fstat(f.fileno()))==stamp(current)==stamp(path.lstat()))
    return raw,stamp(current)


def unique(rows):
    out=dict(rows);require(len(out)==len(rows));return out


def parse_bytes(raw):
    return json.loads(raw,object_pairs_hook=unique,parse_constant=lambda _:require(False))


def source_snapshot(raw_project,read_metadata,media,validate,frame):
    require(type(raw_project) is dict and type(raw_project.get('assets')) is list and type(raw_project.get('clips')) is list)
    clips=raw_project['clips'];assets=raw_project['assets']
    require(3<=len(clips)<=MAX_LAYERS and len(assets)==len(clips) and all(type(c) is dict and c.get('kind')=='image' for c in clips)
            and all(type(a) is dict for a in assets))
    ids=[a.get('id') for a in assets];clip_ids=[c.get('assetId') for c in clips]
    require(all(type(a) is str and re.fullmatch(r'[0-9a-f]{32}',a) for a in ids+clip_ids)
            and len(set(ids))==len(ids) and set(ids)==set(clip_ids))
    media=Path(media);owner=media.lstat()
    require(media.is_absolute() and media==media.resolve(strict=True) and stat.S_ISDIR(owner.st_mode)
            and owner.st_uid==os.geteuid() and not owner.st_mode&0o022)
    witnesses={};isolated={}
    # Exact registration metadata is captured before native validation; do
    # not invoke legacy validate's blocking read_asset path on these IDs.
    for aid in ids:
        meta_path=media/(aid+'.json');raw,meta_stamp=owned_bytes(meta_path,2*1024**2);meta=parse_bytes(raw)
        require(type(meta) is dict and meta.get('id')==aid and meta.get('filename')==aid+'.png'
                and meta.get('url')=='/media/'+aid and meta==read_metadata(aid) and stamp(meta_path.lstat())==meta_stamp)
        path=media/(aid+'.png');before=path.lstat();require(regular(before,MAX_PNG))
        witnesses[aid]=(meta,meta_path,meta_stamp,hashlib.sha256(raw).digest(),path,stamp(before))
        isolated[aid]=({k:v for k,v in meta.items() if k!='filename'},path)
    normalized=validate(raw_project,isolated_assets=isolated)
    w,h,stack=ordinary.plan(normalized,frame);dimensions(w,h,len(stack))
    require({row[1] for row in stack}==set(ids))
    rows=[];encoded_hashes={};size=0
    for name,aid,op,rect,visible in stack:
        meta,meta_path,meta_stamp,meta_hash,path,png_stamp=witnesses[aid]
        require(visible is True);check_png_asset(meta,path,w,h)
        raw,_=owned_bytes(path,MAX_PNG,png_stamp);size+=len(raw);require(size<=LIMIT)
        encoded_hashes[aid]=hashlib.sha256(raw).digest()
        rgba=cut(decode_bytes(raw,w,h),w,h,rect)
        rows.append({'name':name,'bounds':rect,'opacity':op,'folderPath':[],'visible':True,
                     'channels':{k:rgba[i::4] for i,k in enumerate((0,1,2,-1))}})
    def unchanged():
        require(stamp(media.lstat())==stamp(owner))
        for aid,(meta,meta_path,meta_stamp,meta_hash,path,png_stamp) in witnesses.items():
            encoded,_=owned_bytes(path,MAX_PNG,png_stamp)
            current,_=owned_bytes(meta_path,2*1024**2,meta_stamp)
            require(hashlib.sha256(encoded).digest()==encoded_hashes[aid] and hashlib.sha256(current).digest()==meta_hash
                    and read_metadata(aid)==meta and stamp(meta_path.lstat())==meta_stamp and stamp(path.lstat())==png_stamp)
        require(stamp(media.lstat())==stamp(owner))
    unchanged();return w,h,rows,unchanged


def dispatch_export(handler,validate,read_metadata,media,*,bottom_first=False):
    require(type(bottom_first) is bool)
    req=parse_bytes(handler.data(2*1024**2));require(type(req) is dict and req.keys()=={'project','frame'})
    require(GATE.acquire(blocking=False))
    try:
        w,h,rows,unchanged=source_snapshot(req['project'],read_metadata,media,validate,req['frame'])
        with tempfile.TemporaryFile(prefix='cut-psb-ordinary-exact-') as out:
            if bottom_first:write(out,w,h,rows,bottom_first=True)
            else:write(out,w,h,rows)
            size=out.tell();out.seek(0)
            unchanged()  # rebind exact metadata/source bytes before output
            handler.send_response(200);handler.safety();handler.send_header('Content-Type',PSD_MIME)
            handler.send_header('Content-Disposition','attachment; filename="cut-studio-ordinary-bottom-first.psb"' if bottom_first else 'attachment; filename="cut-studio-ordinary-exact.psb"')
            handler.send_header('Content-Length',str(size));handler.end_headers();shutil.copyfileobj(out,handler.wfile,length=1024**2)
    except ValueError:
        if bottom_first:raise ValueError(BOTTOM_ERROR) from None
        raise
    except (OSError,TypeError,KeyError,RecursionError):raise ValueError(BOTTOM_ERROR if bottom_first else ERROR) from None
    finally:GATE.release()
