"""Exact standard top-down ordinary RGB8 PSD layers, RAW, PackBits or bounded ZIP input.

Import keeps authored raster rectangles, including transparent-zero padding.
Canonical native output is raw PSD; compression is not project semantics.
"""
import hashlib
import json
import shutil
import struct
import tempfile
import threading

import psd_icc
from psd_export_layers import label_bytes
from psd_folder_spec import name_ok, normalize, validate_nested_tracks
from psd_group_export import cut
from psd_io import HEADER, PSD_MIME
from psd_layers import Reader, decode_channel, packbits
from psd_nested_folders import extra_name, registration, validate_pixels
from psd_normal_matte import decode
from psb_layers import composite_rows
from srgb_still import NEUTRAL, UNSUPPORTED

LIMIT=24*1024**2
MAX_PIXELS=1_000_000
MAX_LAYERS=5
ERROR='Requires 3–5 exact ordinary RGB8 sRGB raster layers with an opaque visible base, RAW, PackBits or ZIP input and matching embedded composite; one hidden upper layer requires explicit opt-in.'
GATE=threading.BoundedSemaphore(1)


def require(ok):
    if not ok:raise ValueError(ERROR)


def section(data):return struct.pack('>I',len(data))+data


def label_ok(name):
    # Exact validated document labels are preserved by native project save;
    # filesystem-facing registered PNG display names remain separate.
    return name_ok(name)


def row_lengths(reader,w,count,*,version=1):
    require(1<=w and 1<=count and type(version) is int and version in (1,2))
    # PSB v2 uses unsigned 32-bit lengths, PSD v1 unsigned 16-bit.
    # Keep the same decoded row bound independently of the wire field.
    sizes=reader.unpack(f'{count}' + ('H' if version==1 else 'I'))
    require(all(1<=n<=min(65535 if version==1 else 2**32-1,2*w+16) for n in sizes) and sum(sizes)==reader.remaining())
    return sizes


def rasters(reader,w,h,ch=1,*,version=1):
    """One exact standard PSD v1 or PSB v2 planar stream.

    RLE tables store a big-endian uint16 (PSD) or uint32 (PSB) length per
    plane scanline, all lengths before the row bytes. ZIP is a single exact-size
    zlib stream per layer plane, or one stream for all planar merged rows.
    Prediction uses the existing RGB8 per-scanline horizontal decoder;
    no concatenated streams, trailing bytes or global fallback.
    """
    require(1<=w and 1<=h and w*h<=MAX_PIXELS and ch in (1,3) and type(version) is int and version in (1,2))
    code=reader.n('H')
    if code==0:
        require(reader.remaining()==w*h*ch)
        for _ in range(h*ch):yield reader.take(w)
    elif code==1:
        for length in row_lengths(reader,w,h*ch,version=version):
            yield packbits(reader.take(length),w)
    elif code in (2,3):
        # The existing bounded decoder requires one complete zlib member,
        # exact output size and no unused/unconsumed input. The admission
        # limit above bounds merged output to at most three million bytes.
        # For 8-bit prediction every row (including each plane boundary)
        # starts independently.
        decoded=decode_channel(struct.pack('>H',code)+reader.take(reader.remaining()),w,h*ch)
        for offset in range(0,w*h*ch,w):
            yield decoded[offset:offset+w]
    else:raise ValueError(ERROR)
    require(not reader.remaining())


def visibility(rows,include_hidden):
    # The existing visible-only profile is the default. Separate explicit
    # opt-in admits exactly one hidden *upper* raster; no hidden/transparent
    # background, no hidden RGB underneath zero alpha, unchanged pixel checks.
    require(type(include_hidden) is bool and rows and all(type(r.get('visible',True)) is bool for r in rows))
    require(rows[0].get('visible',True) and sum(not r.get('visible',True) for r in rows)==int(include_hidden))
    return [r for r in rows if r.get('visible',True)]


def read(data,capacity,geometry,*,include_hidden=False):
    require(type(data) is bytes and 0<len(data)<=LIMIT and type(capacity) is int and capacity>=3)
    w,h=map(int,geometry);require(geometry==(str(w),str(h)) and 1<=w*h<=MAX_PIXELS and 0<min(w,h)<=max(w,h)<=8192)
    require(type(include_hidden) is bool)
    root=Reader(data);profile=psd_icc.srgb();require(profile)
    require(HEADER.unpack(root.take(HEADER.size))==(b'8BPS',1,bytes(6),3,h,w,8,3))
    require(not root.section().remaining() and bytes(root.section().d)==psd_icc.resource_bytes(profile))
    lm=root.section();info=lm.section();require(lm.n('I')==0 and not lm.remaining())
    n=info.n('h');require(3<=n<=min(MAX_LAYERS,capacity))
    records=[]
    for index in range(n):
        t,l,b,r,nc=info.unpack('iiiiH');sw,sh=r-l,b-t
        implicit_base=nc==3 and index==n-1
        require((nc==4 or implicit_base) and 0<=l<r<=w and 0<=t<b<=h)
        layout=[info.unpack('hI') for _ in range(nc)]
        max_bytes=2+2*sh+sh*(2*sw+16)
        require({k for k,_ in layout}==({0,1,2} if implicit_base else {0,1,2,-1})
                and all(2<len_<=max_bytes for _,len_ in layout))
        sig,blend,op,clip,flags,pad=info.unpack('4s4sBBBB')
        require((sig,blend,clip,pad)==(b'8BIM',b'norm',0,0) and flags in ((0,8,2,10) if include_hidden else (0,8)) and 1<=op<=255)
        # A standard RGB-only bottom background has implicit opaque
        # coverage. Refuse any cropped/fractional alternative before
        # constructing its native RGBA plane, no upper layer widening.
        require(not implicit_base or ((l,t,r,b)==(0,0,w,h) and op==255))
        name,divider=extra_name(info.section())
        require(divider is None and label_ok(name))
        records.append({'name':name,'bounds':(l,t,sw,sh),'opacity':op,'layout':layout,'folderPath':[],'visible':not bool(flags&2)})
    # Standard PSD layer records are top-down; editor tracks paint bottom-up.
    for row in records:
        _,_,sw,sh=row['bounds'];planes={}
        for key,len_ in row['layout']:
            plane=Reader(info.take(len_))
            planes[key]=b''.join(rasters(plane,sw,sh))
        if -1 not in planes:
            # Canonical output has an explicit all-255 alpha plane; this
            # is equivalent to the authored absent transparency channel.
            planes[-1]=b'\xff'*(sw*sh)
        row['channels']=planes
    require(info.remaining()<=1 and not any(info.take(info.remaining())))
    rows=list(reversed(records))
    visible=visibility(rows,include_hidden)
    validate_pixels(rows,w,h)
    for stored,actual in zip(rasters(root,w,h,3),composite_rows(visible,w,h),strict=True):require(stored==actual)
    require(not root.remaining())
    return w,h,rows


def dispatch_import(handler,store_media,media):
    if not GATE.acquire(blocking=False):return handler.payload(429,{'error':ERROR})
    try:
        try:
            body=handler.data(LIMIT)
            hidden=handler.headers.get('X-PSD-Include-Hidden')
            require(hidden in (None,'1'))
            include_hidden=hidden=='1'
            w,h,rows=read(body,int(handler.headers.get('X-PSD-Max-Layers','0')),
                tuple(handler.headers.get('X-PSD-Project-'+k) for k in ('Width','Height')),include_hidden=include_hidden)
            digest=hashlib.sha256(body).hexdigest()
            consent=handler.headers.get('X-PSD-Confirm-Loss')
            require(consent in (None,'1'))
            if not consent:
                return handler.payload(409,{'digest':digest,'report':{'width':w,'height':h,'mode':'RGB','depth':8,
                    'layerCount':len(rows),'iccProfile':{'state':'srgb'},'issues':[{'code':'ordinary_hidden_exact_ready' if include_hidden else 'ordinary_exact_ready','level':'notice'}]}})
            require(handler.headers.get('X-PSD-Ordinary-Exact-Digest')==digest)
            result=registration(w,h,rows,store_media,media,ordinary_exact=True)
            return handler.payload(201,{'layers':result,'mode':'ordinary-exact'})
        except (ValueError,OSError,TypeError,KeyError):
            return handler.payload(422,{'error':ERROR,'report':{'issues':[{'code':'ordinary_exact_block','level':'block'}]}})
    finally:GATE.release()


def plan(project,frame,*,include_hidden=False):
    require(type(include_hidden) is bool)
    w,h,fps=(project[k] for k in ('width','height','fps'))
    require(type(frame) is int and frame>=0 and 1<=w*h<=MAX_PIXELS and not project.get('stillWorkingColor')
        and not project.get('trackAdjustment') and not project.get('trackColorAdjustment'))
    tracks=project['tracks'];validate_nested_tracks(tracks)
    result=[]
    for t in tracks:
        clips=[c for c in project['clips'] if c['trackId']==t['id']]
        if not clips:
            require(not t.get('psdRaster'));continue
        require(len(clips)==1 and type(t['muted']) is bool and (include_hidden or not t['muted']) and t['type']=='visual' and not t.get('role') and label_ok(t['name'])
            and t.get('psdRaster',{}).get('ordinaryExact') is True)
        c=clips[0];rect=normalize(t['psdRaster'],w,h)['bounds']
        require(round(c['start']*fps)<=frame<round((c['start']+c['duration'])*fps) and c['kind']=='image'
            and (c.get('x'),c.get('y'))==(.5,.5) and not c.get('sourceIn',0) and not c.get('maskPath')
            and c.get('blendMode','normal') in (None,'normal') and c.get('freezeAt') is None
            and all(c.get(k,v)==v for k,v in NEUTRAL.items() if k!='opacity')
            and not any(c.get(k) for k in UNSUPPORTED if k!='blendMode'))
        op=round(c['opacity']*255);require(1<=op<=255 and abs(op/255-c['opacity'])<=1e-10)
        result.append((t['name'],c['assetId'],op,tuple(rect),not t['muted']))
    require(3<=len(result)<=MAX_LAYERS and len(result)==len(project['clips']) and len({r[1] for r in result})==len(result))
    visibility([{'visible':r[4]} for r in result],include_hidden)
    return w,h,result


def write(out,w,h,rows,*,include_hidden=False):
    require(type(w) is int and type(h) is int and 1<=w*h<=MAX_PIXELS and 0<min(w,h)<=max(w,h)<=8192)
    visible=visibility(rows,include_hidden)
    validate_pixels(rows,w,h)
    require(all(not r['folderPath'] and label_ok(r['name']) for r in rows))
    profile=psd_icc.srgb();require(profile)
    def record(r):
        l,t,sw,sh=r['bounds'];extra=bytes(8)+label_bytes(r['name'])
        return (struct.pack('>iiiiH',t,l,t+sh,l+sw,4)+
            b''.join(struct.pack('>hI',k,sw*sh+2) for k in (0,1,2,-1))+
            b'8BIMnorm'+bytes((r['opacity'],0,0 if r.get('visible',True) else 2,0))+section(extra))
    info=struct.pack('>h',len(rows))+b''.join(record(r) for r in reversed(rows))
    size=len(info)+sum(8+sum(map(len,r['channels'].values())) for r in rows);pad=size%2
    out.write(HEADER.pack(b'8BPS',1,bytes(6),3,h,w,8,3)+bytes(4)+section(psd_icc.resource_bytes(profile)))
    out.write(struct.pack('>II',size+pad+8,size+pad)+info)
    for row in reversed(rows):
        for k in (0,1,2,-1):out.write(bytes(2)+bytes(row['channels'][k]))
    out.write(bytes(pad+4+2))
    for rgb in composite_rows(visible,w,h):out.write(rgb)
    require(out.tell()<=LIMIT)


def dispatch_export(handler,validate,read_asset):
    req=json.loads(handler.data(2*1024**2));require(type(req) is dict and req.keys() in ({'project','frame'},{'project','frame','includeHidden'}))
    include_hidden='includeHidden' in req
    require(not include_hidden or req['includeHidden'] is True)
    w,h,stack=plan(validate(req['project']),req['frame'],include_hidden=include_hidden)
    require(GATE.acquire(blocking=False))
    try:
        rows=[]
        for name,aid,op,rect,visible in stack:
            rgba=cut(decode(*read_asset(aid),w,h),w,h,rect)
            rows.append({'name':name,'bounds':rect,'opacity':op,'folderPath':[],'visible':visible,
                         'channels':{k:rgba[i::4] for i,k in enumerate((0,1,2,-1))}})
        with tempfile.TemporaryFile(prefix='cut-psd-ordinary-exact-') as out:
            write(out,w,h,rows,include_hidden=include_hidden)
            size=out.tell();out.seek(0)
            handler.send_response(200);handler.safety()
            handler.send_header('Content-Type',PSD_MIME)
            filename='cut-studio-ordinary-exact-includes-hidden.psd' if include_hidden else 'cut-studio-ordinary-exact.psd'
            handler.send_header('Content-Disposition',f'attachment; filename="{filename}"')
            handler.send_header('Content-Length',str(size));handler.end_headers()
            shutil.copyfileobj(out,handler.wfile,length=1024**2)
    finally:GATE.release()
