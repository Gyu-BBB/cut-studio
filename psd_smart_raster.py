"""Strictly local PSD v1 identity-placed embedded PNG, never linked externals."""
import math
from pathlib import Path
import re
import tempfile
import threading
import uuid

import psb_layers
from psd_icc import srgb
from psd_io import HEADER,inspect_psd
from psd_layers import Reader,DEFAULT_RANGE,clean_name,decode_channel
from psd_matte_export import decode

LIMIT=8*1024**2
ACTIVE=threading.BoundedSemaphore(1)
ERROR='Requires one plain embedded RGBA PNG with confirmed identity placement and byte-exact cached layer pixels. External or alias links, smart filters, warps and other transforms are unsupported.'
ID=re.compile(rb'[0-9a-fA-F-]{36}')
KNOWN_OPEN={'name':'','class':b'null','data':{b'compInfo':{'name':'','class':b'null','data':{b'compID':-1,b'originalCompID':-1}}}}


def ascii_id(r):
    n=r.n('B')
    ident=bytes(r.take(n))
    if not ID.fullmatch(ident):
        raise ValueError(ERROR)
    return ident


def text(r,limit=128,*,exact=False):
    n=r.n('I')
    if n>limit:raise ValueError(ERROR)
    value=bytes(r.take(n*2)).decode('utf-16-be')
    if exact:
        # A semantic descriptor name or ID must not become valid only
        # after dropping an authored NUL. Legacy source-copy behavior stays.
        if '\0' in value:raise ValueError(ERROR)
        return value
    return value.rstrip('\0')


def key(r):
    n=r.n('I') or 4
    if n>64:raise ValueError(ERROR)
    return bytes(r.take(n))


def atom(r,depth,*,exact=False):
    tag=bytes(r.take(4))
    if tag==b'Objc':return descriptor(r,depth+1,exact=exact)
    if tag==b'TEXT':return text(r,exact=exact)
    if tag==b'enum':return key(r),key(r)
    if tag==b'long':return r.n('i')
    if tag==b'VlLs':
        n=r.n('I')
        if n>16 or depth>=4:raise ValueError(ERROR)
        return [atom(r,depth+1,exact=exact) for _ in range(n)]
    if tag in (b'doub',b'UntF'):
        unit=bytes(r.take(4)) if tag==b'UntF' else None
        v=r.n('d')
        if not math.isfinite(v):raise ValueError(ERROR)
        return (unit,v) if unit is not None else v
    raise ValueError(ERROR)


def descriptor(r,depth=0,*,exact=False):
    if depth>=4:raise ValueError(ERROR)
    name=text(r,exact=exact); kind=key(r); n=r.n('I')
    if n>24:raise ValueError(ERROR)
    values={}
    for _ in range(n):
        ident=key(r)
        if ident in values:raise ValueError(ERROR)
        values[ident]=atom(r,depth,exact=exact)
    return {'name':name,'class':kind,'data':values}


def obj(kind,data):
    return {'name':'','class':kind,'data':data}


def same_value(actual,expected,*,exact=False):
    # The known wire grammar distinguishes integer (long), double (doub)
    # and unit-float values. Python compares 1 == 1.0 recursively, allowing
    # a different authored descriptor OSType to vanish on exact re-export.
    if not exact:return actual==expected
    if type(actual) is not type(expected):return False
    if type(expected) is dict:
        return actual.keys()==expected.keys() and all(
            same_value(actual[k],v,exact=True) for k,v in expected.items())
    if type(expected) in (list,tuple):
        return len(actual)==len(expected) and all(
            same_value(a,b,exact=True) for a,b in zip(actual,expected,strict=True))
    return actual==expected


def known_identity(w,h,placed,sold,*,exact=False):
    r=Reader(placed)
    if r.unpack('4sI')!=(b'plcL',3):raise ValueError(ERROR)
    ident=ascii_id(r)
    points=(0.,0.,float(w),0.,float(w),float(h),0.,float(h))
    if r.unpack('IIII8dII')!=(1,1,16,2,*points,0,16):raise ValueError(ERROR)
    warp=obj(b'warp',{b'warpStyle':(b'warpStyle',b'warpNone'),b'warpValue':0.,b'warpPerspective':0.,
        b'warpPerspectiveOther':0.,b'warpRotate':(b'Ornt',b'Hrzn'),b'bounds':obj(b'Rctn',{
            b'Top ':(b'#Pxl',0.),b'Left':(b'#Pxl',0.),b'Btom':(b'#Pxl',float(h)),b'Rght':(b'#Pxl',float(w))}),
        b'uOrder':4,b'vOrder':4})
    if not same_value(descriptor(r,exact=exact),warp,exact=exact) or r.remaining()>3 or any(r.take(r.remaining())):raise ValueError(ERROR)
    s=Reader(sold)
    if s.unpack('4sII')!=(b'soLD',4,16):raise ValueError(ERROR)
    desc=descriptor(s,exact=exact)
    if s.remaining()>3 or any(s.take(s.remaining())) or desc['name'] or desc['class']!=b'null':
        raise ValueError(ERROR)
    timings=obj(b'null',{b'numerator':0,b'denominator':600})
    values=desc['data']
    instance=values.get(b'placed')
    if type(instance) is not str or not ID.fullmatch(instance.encode('ascii')):
        raise ValueError(ERROR)
    expected={b'Idnt':ident.decode('ascii'),b'placed':instance,b'PgNm':1,b'totalPages':1,b'Crop':1,
                b'frameStep':timings,b'duration':timings,b'frameCount':1,b'Annt':16,b'Type':2,
                b'Trnf':list(points),b'nonAffineTransform':list(points),b'warp':warp,
                b'Sz  ':obj(b'Pnt ',{b'Wdth':float(w),b'Hght':float(h)}),
                b'Rslt':(b'#Rsl',72.),b'comp':-1,b'compInfo':KNOWN_OPEN['data'][b'compInfo']}
    if not same_value(values,expected,exact=exact):raise ValueError(ERROR)
    return ident


def embedded(block,expected,*,exact=False):
    r=Reader(block)
    length=r.n('Q')
    item=Reader(r.take(length))
    if r.remaining()>3 or any(r.take(r.remaining())):raise ValueError(ERROR)
    kind,version=item.unpack('4sI')
    if kind!=b'liFD' or version!=7 or ascii_id(item)!=expected:
        raise ValueError(ERROR)
    text(item) # no embedded filenames are used for storage or surfaced publicly
    mime,creator,size,has_open=item.unpack('4s4sQB')
    if mime!=b'png ' or creator!=bytes(4) or not 32<=size<=2*1024**2 or has_open not in (0,1):
        raise ValueError(ERROR)
    if has_open and (item.n('I')!=16 or not same_value(descriptor(item,exact=exact),KNOWN_OPEN,exact=exact)):
        raise ValueError(ERROR)
    png=bytes(item.take(size))
    if text(item,exact=exact) or item.n('d')!=0. or item.n('B')!=0 or item.remaining():
        raise ValueError(ERROR)
    return png


def read(data,*,exact=False,allow_binary_alpha=False):
    # New profile is opt-in to the strict exact-source caller only. Legacy
    # identity source-copy semantics remain byte-for-byte unchanged.
    if allow_binary_alpha is not False and (allow_binary_alpha is not True or exact is not True):raise ValueError(ERROR)
    w,h=inspect_psd(data)
    if not 1<=min(w,h)<=max(w,h)<=512 or w*h>262144:raise ValueError(ERROR)
    root=Reader(data);_,_,_,n,_,_,depth,mode=HEADER.unpack(root.take(HEADER.size))
    merged_channels=n
    if (depth,mode)!=(8,3) or n not in ((3,4) if allow_binary_alpha else (3,)) or root.section().remaining():raise ValueError(ERROR)
    resources=root.section()
    if exact:
        from psd_icc import resource_bytes
        if not srgb() or bytes(resources.d)!=resource_bytes(srgb()):raise ValueError(ERROR)
    profile=psb_layers.profile_for(resources)
    layers=root.section();info=layers.section()
    if not profile or info.n('h')!=(-1 if merged_channels==4 else 1) or layers.section().remaining():raise ValueError(ERROR)
    t,l,b,r,n=info.unpack('iiiiH')
    if not (0<=t<b<=h and 0<=l<r<=w and n==4):raise ValueError(ERROR)
    parts=[info.unpack('hI') for _ in range(n)]
    if {k for k,_ in parts}!={-1,0,1,2} or info.unpack('4s4sBBBB')!=(b'8BIM',b'norm',255,0,8,0):
        raise ValueError(ERROR)
    e=info.section()
    if e.section().remaining():raise ValueError(ERROR)
    ranges=e.section().d
    if ranges and (exact or len(ranges)>40 or bytes(ranges)!=DEFAULT_RANGE*(len(ranges)//8)):
        raise ValueError(ERROR)
    n=e.n('B');pascal=bytes(e.take(n));name=pascal.decode('mac_roman','replace');pad=e.take((-(n+1))%4)
    if exact and any(pad):raise ValueError(ERROR)
    data_tags={}
    while e.remaining()>0:
        sig,tag,size=e.unpack('4s4sI')
        if sig!=b'8BIM' or tag in data_tags or tag not in psb_layers.ANNOTATION_SIZES.keys()|{b'luni',b'shmd',b'PlLd',b'SoLd'}:
            raise ValueError(ERROR)
        payload=e.take(size);pad=e.take(size%2);data_tags[tag]=payload
        if exact and any(pad):raise ValueError(ERROR)
        if tag==b'luni':
            if exact:
                # Exact mode consumes the complete Unicode label rather
                # than stripping NULs or ignoring an opaque trailing payload.
                label=Reader(payload);count=label.n('I')
                if not 1<=count<=65 or label.remaining()!=2*count:raise ValueError(ERROR)
                name=bytes(label.take(2*count)).decode('utf-16-be','strict')
                if '\0' in name or pascal!=name.encode('mac_roman','replace'):raise ValueError(ERROR)
            else:
                name=text(Reader(payload),80)
        elif tag==b'shmd' and (size!=72 or bytes(payload[:len(psb_layers.TIME_PREFIX)])!=psb_layers.TIME_PREFIX or payload[-1]):
            raise ValueError(ERROR)
        elif tag in psb_layers.ANNOTATION_SIZES and size!=psb_layers.ANNOTATION_SIZES[tag]:
            raise ValueError(ERROR)
        if tag in (b'infx',b'knko',b'lspf') and any(payload):raise ValueError(ERROR)
    if exact and (set(data_tags) not in ({b'PlLd',b'SoLd'},{b'PlLd',b'SoLd',b'luni'}) or (l,t,r,b)!=(0,0,w,h)
        or name!=clean_name(name,'Embedded PNG') or len(name)>65 or name.strip(' .')!=name
        or any(c in name for c in '/\\:')):
        raise ValueError(ERROR)
    ident=known_identity(w,h,data_tags[b'PlLd'],data_tags[b'SoLd'],exact=exact)
    channels={k:decode_channel(info.take(size),r-l,b-t) for k,size in parts}
    if info.remaining()>1 or any(info.take(info.remaining())):raise ValueError(ERROR)
    tagged={}
    while layers.remaining():
        sign,tag,size=layers.unpack('4s4sI')
        allowed={b'Patt':0,b'lnkE':0,b'FMsk':12,b'cinf':368}
        if sign!=b'8BIM' or tag in tagged or tag!=b'lnk2' and (tag not in allowed or size!=allowed[tag]):
            raise ValueError(ERROR)
        tagged[tag]=layers.take(size);pad=layers.take(size%2)
        if exact and any(pad):raise ValueError(ERROR)
    result=w,h,clean_name(name,'Embedded PNG'),(l,t,r,b),channels,embedded(tagged[b'lnk2'],ident,exact=exact),profile
    if exact:
        if set(tagged)!={b'lnk2'} or root.n('H')!=0 or root.remaining()!=merged_channels*w*h:raise ValueError(ERROR)
        result=(*result,bytes(root.take(root.remaining())))
    return result


def prove(raw,w,h,bounds,channels):
    l,t,r,b=bounds
    for y in range(h):
        for x in range(w):
            p=(y*w+x)*4
            if l<=x<r and t<=y<b:
                offset=(y-t)*(r-l)+x-l
                if any(raw[p+i]!=channels[k][offset] for i,k in enumerate((0,1,2,-1))):
                    raise ValueError(ERROR)
            elif raw[p+3]:
                raise ValueError(ERROR)


def dispatch(handler,store_media,ffmpeg):
    if not ACTIVE.acquire(blocking=False):
        return handler.payload(429,{'error':ERROR})
    try:
        with tempfile.TemporaryDirectory(prefix='cut-embedded-psd-') as tmp:
            try:
                if int(handler.headers.get('X-PSD-Max-Layers','0'))<1 or handler.headers.get('Range'):
                    raise ValueError(ERROR)
                w,h,name,bounds,channels,png,profile=read(handler.data(LIMIT))
                src=Path(tmp)/'embedded.png';src.write_bytes(png)
                raw=decode({'type':'image','width':w,'height':h},src,ffmpeg,w,h,profile)
                prove(raw,w,h,bounds,channels)
            except (ValueError,TypeError,KeyError,UnicodeError,OSError):
                return handler.payload(422,{'error':ERROR,'report':{'issues':[{'code':'smart_raster_block','level':'block'}]}})
            if handler.headers.get('X-PSD-Confirm-Loss')!='1':
                return handler.payload(409,{'report':{'mode':'RGB','depth':8,'width':w,'height':h,'layerCount':1,
                    'issues':[{'code':'smart_raster_confirm','level':'notice'}]}})
            asset=store_media(src,uuid.uuid4().hex,name+'.png')
            return handler.payload(201,{'layers':[{'name':name,'asset':asset,'visible':True,'opacity':1}],'mode':'smart-raster'})
    finally:
        ACTIVE.release()
