"""Explicit standard top-down flat RGB8 PSB v2 exact ordinary raster profile.

Existing PSB v2 legacy and nested profiles, and PSD v1 ordinary wire, stay
unchanged. The native ordinaryExact geometry is container-independent.
"""
import hashlib
import json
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
from psd_normal_matte import decode
from psb_layers import composite_rows,MAX_DECODED_BYTES

LIMIT=ordinary.LIMIT
MAX_PIXELS=ordinary.MAX_PIXELS
MAX_LAYERS=ordinary.MAX_LAYERS
ERROR='Requires 3–5 visible ordinary top-down RGB8 sRGB PSB layers, exact source bounds, supported compression and exact RGB composite.'
GATE=threading.BoundedSemaphore(1)


def require(ok):
    if not ok:raise ValueError(ERROR)


def dimensions(w,h,n):
    require(type(w) is int and type(h) is int and 1<=w*h<=MAX_PIXELS and 0<min(w,h)<=max(w,h)<=8192
            and type(n) is int and 3<=n<=MAX_LAYERS and w*h*(4*n+3)<=MAX_DECODED_BYTES)


def read(data,capacity,geometry):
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
        implicit_base=nc==3 and index==n-1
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
    rows=list(reversed(records))
    validate_pixels(rows,w,h)
    for stored,actual in zip(ordinary.rasters(root,w,h,3,version=2),composite_rows(rows,w,h),strict=True):require(stored==actual)
    require(not root.remaining())
    return w,h,rows


def dispatch_import(handler,store_media,media):
    if not GATE.acquire(blocking=False):return handler.payload(429,{'error':ERROR})
    try:
        try:
            body=handler.data(LIMIT)
            require(handler.headers.get('X-PSD-Include-Hidden') is None and handler.headers.get('X-PSD-Standard-Layer-Order') is None)
            w,h,rows=read(body,int(handler.headers.get('X-PSD-Max-Layers','0')),
                         tuple(handler.headers.get('X-PSD-Project-'+k) for k in ('Width','Height')))
            digest=hashlib.sha256(body).hexdigest();consent=handler.headers.get('X-PSD-Confirm-Loss');require(consent in (None,'1'))
            if consent is None:
                return handler.payload(409,{'digest':digest,'report':{'format':'PSB','width':w,'height':h,'mode':'RGB','depth':8,
                    'layerCount':len(rows),'iccProfile':{'state':'srgb'},'issues':[{'code':'psb_ordinary_exact_ready','level':'notice'}]}})
            require(handler.headers.get('X-PSB-Ordinary-Exact-Digest')==digest)
            result=registration(w,h,rows,store_media,media,ordinary_exact=True)
            return handler.payload(201,{'layers':result,'mode':'psb-ordinary-exact'})
        except (ValueError,OSError,TypeError,KeyError):
            return handler.payload(422,{'error':ERROR,'report':{'issues':[{'code':'psb_ordinary_exact_block','level':'block'}]}})
    finally:GATE.release()


def write(out,w,h,rows):
    dimensions(w,h,len(rows))
    ordinary.visibility(rows,False);validate_pixels(rows,w,h)
    require(all(not r['folderPath'] and ordinary.label_ok(r['name']) for r in rows))
    profile=psd_icc.srgb();require(profile)
    def record(row):
        l,t,sw,sh=row['bounds'];extra=bytes(8)+label_bytes(row['name'])
        return (struct.pack('>iiiiH',t,l,t+sh,l+sw,4)+
                b''.join(struct.pack('>hQ',k,sw*sh+2) for k in (0,1,2,-1))+
                b'8BIMnorm'+bytes((row['opacity'],0,0,0))+ordinary.section(extra))
    info=struct.pack('>h',len(rows))+b''.join(record(row) for row in reversed(rows))
    size=len(info)+sum(8+sum(map(len,row['channels'].values())) for row in rows);pad=(-size)%4
    out.write(HEADER.pack(b'8BPS',2,bytes(6),3,h,w,8,3)+bytes(4)+ordinary.section(psd_icc.resource_bytes(profile)))
    out.write(struct.pack('>QQ',size+pad+12,size+pad)+info)
    for row in reversed(rows):
        for k in (0,1,2,-1):out.write(bytes(2)+bytes(row['channels'][k]))
    out.write(bytes(pad+4+2))
    for rgb in composite_rows(rows,w,h):out.write(rgb)
    require(out.tell()<=LIMIT)


def dispatch_export(handler,validate,read_asset):
    req=json.loads(handler.data(2*1024**2));require(type(req) is dict and req.keys()=={'project','frame'})
    w,h,stack=ordinary.plan(validate(req['project']),req['frame']);dimensions(w,h,len(stack))
    require(GATE.acquire(blocking=False))
    try:
        rows=[]
        for name,aid,op,rect,visible in stack:
            require(visible is True)
            rgba=cut(decode(*read_asset(aid),w,h),w,h,rect)
            rows.append({'name':name,'bounds':rect,'opacity':op,'folderPath':[],'visible':True,
                         'channels':{k:rgba[i::4] for i,k in enumerate((0,1,2,-1))}})
        with tempfile.TemporaryFile(prefix='cut-psb-ordinary-exact-') as out:
            write(out,w,h,rows);size=out.tell();out.seek(0)
            handler.send_response(200);handler.safety();handler.send_header('Content-Type',PSD_MIME)
            handler.send_header('Content-Disposition','attachment; filename="cut-studio-ordinary-exact.psb"')
            handler.send_header('Content-Length',str(size));handler.end_headers();shutil.copyfileobj(out,handler.wfile,length=1024**2)
    finally:GATE.release()
