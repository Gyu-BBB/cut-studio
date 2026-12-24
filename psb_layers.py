"""Editable PSB v2 subset: opaque RGB8 base with up to seven cropped Full HD or QHD overlays."""
import os
import struct
from array import array
import tempfile
import threading
import uuid
from pathlib import Path

import psb_composite
import psd_icc
from psd_layers import Reader, DEFAULT_RANGE, clean_name, image, packbits
from psd_io import HEADER

MAX_BYTES=24*1024**2
QHD_BYTES=32*1024**2
QHD=(2560,1440)
QHD_DECODED_BYTES=30_000_000
MAX_PIXELS=2_000_000
DENSE_MAX_LAYERS=3
MAX_LAYERS=8
SPARSE_CANVASES={(1920,1080),QHD}
HD_CROP=(1280,720) # exact cropped native placement within the existing dense budget
MAX_DECODED_BYTES=22_000_000
ACTIVE=threading.BoundedSemaphore(1)
ERROR='This PSB does not match the verified RGB8 raster subset (up to three dense layers or eight cropped Full HD/QHD layers).'
# Known inert layer metadata only; never dispatch a descriptor or read its references.
ANNOTATION_SIZES={b'lyid':4,b'lnsr':4,b'lclr':8,b'fxrp':16,b'lspf':4,
                  b'clbl':4,b'infx':4,b'knko':4}
TIME_PREFIX=bytes.fromhex('000000013842494d63757374000000000000003400000010000000010000000000086d6574616461746100000001000000096c6179657254696d65646f7562')


class MemoryBudget(ValueError):
    def __init__(self,w,h,layers,estimate=None):
        super().__init__(ERROR)
        self.estimate=w*h*(4*layers+3) if estimate is None else estimate
        self.limit=raster_limit(w,h)


def raster_limit(w,h):
    return QHD_DECODED_BYTES if (w,h)==QHD else MAX_DECODED_BYTES


def upload_limit(w,h):
    return QHD_BYTES if (w,h)==QHD else MAX_BYTES


class PackedPlane:
    """Retain packed rows backed by the upload; expand at most one row per read."""
    def __init__(self, image, sizes, width):
        self.width=width
        self.image=image
        self.bounds=array('I',[0])
        for (n,) in struct.iter_unpack('>I',sizes):
            end=self.bounds[-1]+n
            if not 1<=n<=2*width+16 or end>len(image):
                raise ValueError(ERROR)
            self.bounds.append(end)
        if self.bounds[-1]!=len(image):
            raise ValueError(ERROR)
        # Prevalidate every row, including alpha/zero-opacity color planes that
        # the current composite might not consume, before publishing any asset.
        for y in range(len(self.bounds)-1):
            self.row(y)

    def row(self, y):
        return packbits(self.image[self.bounds[y]:self.bounds[y+1]],self.width)

    def __iter__(self):
        for y in range(len(self.bounds)-1):
            yield from self.row(y)

    def __getitem__(self, region):
        if (not isinstance(region,slice) or region.step is not None or type(region.start) is not int
                or type(region.stop) is not int or not 0<=region.start<region.stop<=self.width*(len(self.bounds)-1)):
            raise ValueError(ERROR)
        first,left=divmod(region.start,self.width)
        last= (region.stop-1)//self.width
        if first!=last:
            raise ValueError(ERROR)
        return self.row(first)[left:left+region.stop-region.start]


def section64(r):
    return Reader(r.take(r.n('Q')))


def profile_for(resources):
    profiles=[];untagged=False;count=0
    while resources.remaining():
        count+=1
        sig,key,n=resources.unpack('4sHB')
        if sig!=b'8BIM' or count>256:
            raise ValueError(ERROR)
        resources.take(n+(n+1)%2)
        k=resources.n('I');payload=resources.take(k);resources.take(k%2)
        if key==1039:
            if profiles or k>psd_icc.MAX_PROFILE:
                raise ValueError(ERROR)
            profiles.append(bytes(payload))
        if key==1041:
            if k!=1:
                raise ValueError(ERROR)
            untagged=payload[0]!=0
    if profiles:
        if untagged or profiles[0]!=psd_icc.srgb():
            raise ValueError(ERROR)
        return profiles[0]
    return None


def layer_name(extra, fallback):
    ranges=extra.section().d
    if ranges and (len(ranges)>40 or bytes(ranges)!=DEFAULT_RANGE*(len(ranges)//8)):
        raise ValueError(ERROR)
    n=extra.n('B');name=bytes(extra.take(n)).decode('mac_roman','replace')
    extra.take((-(n+1))%4)
    keys=set()
    while extra.remaining():
        if extra.remaining()<12 and not any(extra.take(extra.remaining())):
            break
        sig,key,size=extra.unpack('4s4sI')
        if sig!=b'8BIM' or key in keys or len(keys)>=16 or key not in ANNOTATION_SIZES.keys()|{b'luni',b'shmd'}:
            raise ValueError(ERROR)
        keys.add(key)
        payload=extra.take(size);extra.take(size%2)
        if key==b'luni':
            s=Reader(payload);n=s.n('I')
            if n>80 or not 0<=s.remaining()-n*2<=3:
                raise ValueError(ERROR)
            name=bytes(s.take(n*2)).decode('utf-16-be','strict').rstrip('\0')
            if any(s.take(s.remaining())):raise ValueError(ERROR)
        elif key==b'shmd':
            # The pinned external file has one private timestamp-shaped
            # annotation. Do not interpret its value or other 'shmd' variants.
            if size!=72 or bytes(payload[:len(TIME_PREFIX)])!=TIME_PREFIX or payload[-1]:
                raise ValueError(ERROR)
        elif size!=ANNOTATION_SIZES[key]:
            raise ValueError(ERROR)
        elif key in (b'infx',b'knko') and any(payload):
            raise ValueError(ERROR)
        elif key==b'clbl' and bytes(payload) not in (bytes(4),b'\x01\0\0\0'):
            raise ValueError(ERROR)
    return clean_name(name,fallback,80)


def decode(desc,w,h):
    r=Reader(desc)
    compression=r.n('H')
    if compression==0 and r.remaining()==w*h:
        return r.take(w*h)
    if compression!=1:
        raise ValueError(ERROR)
    sizes=r.take(4*h)
    return PackedPlane(r.take(r.remaining()),sizes,w)


def budget(w,h,layer_count):
    # Bound full-canvas RGBA equivalents, including cropped layers, and
    # the RGB merged image. Preserve the previous 2-layer memory ceiling.
    return (1<=layer_count<=DENSE_MAX_LAYERS and 1<=w*h<=MAX_PIXELS and
            w*h*(4*layer_count+3)<=MAX_DECODED_BYTES)


def composite_rows(records,w,h):
    base=records[0]['channels']
    for k in range(3):
        for y in range(h):
            start=y*w
            actual=bytearray(base[k][start:start+w])
            for overlay in records[1:]:
                l,t,sw,sh=overlay['bounds']
                if not t<=y<t+sh or not overlay['opacity']:
                    continue
                src=(y-t)*sw
                plane=overlay['channels']
                layer_alpha=plane[-1][src:src+sw] if -1 in plane else bytes([255])*sw
                op=overlay['opacity']
                for x,(color,alpha) in enumerate(zip(plane[k][src:src+sw],layer_alpha,strict=True)):
                    a=alpha*op
                    dst=actual[l+x]
                    actual[l+x]=(dst*65025+(color-dst)*a+32512)//65025
            yield actual


def prove_composite(records,merged):
    w,h=merged.width,merged.height
    exact=True
    for row,actual in enumerate(composite_rows(records,w,h)):
        if merged.compression:
            expected=packbits(merged.image[merged.offsets[row]:merged.offsets[row+1]],w)
        else:
            expected=merged.image[row*w:(row+1)*w]
        if actual!=expected:
            exact=False
            if any(abs(a-b)>1 for a,b in zip(actual,expected)):
                raise ValueError(ERROR)
    return exact


def read(body, capacity, matching_canvas=None):
    if len(body)>QHD_BYTES:
        raise ValueError(ERROR)
    merged=psb_composite.inspect(body)
    w,h=merged.width,merged.height
    if len(body)>upload_limit(w,h):
        raise ValueError(ERROR)
    r=Reader(body);r.take(HEADER.size)
    if r.section().remaining():
        raise ValueError(ERROR)
    resources=r.section()
    if resources.remaining()>2*1024**2:
        raise ValueError(ERROR)
    profile=profile_for(resources)
    layers=section64(r); info=section64(layers)
    n=info.n('h')
    if not 1<=n<=MAX_LAYERS or not n<=capacity or layers.n('I'):
        raise ValueError(ERROR)
    sparse=not budget(w,h,n) and (w,h) in SPARSE_CANVASES and matching_canvas==(w,h)
    if not budget(w,h,n) and not sparse:
        raise MemoryBudget(w,h,n)
    seen=set()
    # No alternate layer metadata, real patterns or filter data. These
    # bounded document annotations are not used for any rendering decision.
    while layers.remaining():
        sig,key=layers.unpack('4s4s')
        if key in seen or (sig,key) not in ((b'8BIM',b'Patt'),(b'8B64',b'FMsk')):
            raise ValueError(ERROR)
        seen.add(key)
        length=layers.n('Q' if key==b'FMsk' else 'I')
        if (key,length) not in ((b'Patt',0),(b'FMsk',12)):
            raise ValueError(ERROR)
        layers.take(length)
    records=[]
    for i in range(n):
        t,l,b,rr,nc=info.unpack('iiiiH')
        if not(0<=l<rr<=w and 0<=t<b<=h and 3<=nc<=4):
            raise ValueError(ERROR)
        parts=[info.unpack('hQ') for _ in range(nc)]
        ids={k for k,_ in parts}
        if len(ids)!=nc or ids not in ({0,1,2},{-1,0,1,2}):
            raise ValueError(ERROR)
        sig,mode,opacity,clip,flags,pad=info.unpack('4s4sBBBB')
        if (sig,mode,clip,pad)!=(b'8BIM',b'norm',0,0) or flags&~9:
            raise ValueError(ERROR)
        if i==0 and ((l,t,rr,b)!=(0,0,w,h) or opacity!=255):
            raise ValueError(ERROR)
        extra=info.section()
        if extra.section().remaining():
            raise ValueError(ERROR)
        records.append({'name':layer_name(extra,f'Pixel layer {i+1}'),'bounds':(l,t,rr-l,b-t),
                        'opacity':opacity,'parts':parts})
    def exact_placement(row):
        return not any(v%2 for v in row['bounds']) and max(row['bounds'][2]/w,row['bounds'][3]/h)>=.05
    # 720p formerly expanded every cropped layer to document size. Use
    # the existing native tight placement only when all geometry is exact,
    # the canvas matches, the trusted sRGB tag can roundtrip, and the original
    # dense count/byte ceiling holds.
    hd_crop=((w,h)==HD_CROP and matching_canvas==HD_CROP and profile is not None and budget(w,h,n)
             and any(row['bounds']!=(0,0,w,h) for row in records)
             and all(exact_placement(row) for row in records))
    if sparse:
        if not all(exact_placement(row) for row in records):
            raise ValueError(ERROR)
        total=w*h*3+4*sum(sw*sh for _,_,sw,sh in (row['bounds'] for row in records))
        if total>raster_limit(w,h):
            raise MemoryBudget(w,h,n,total)
        for row in records:
            row['nativeRect']=row['bounds']
    for rec in records:
        _,_,rw,rh=rec['bounds']
        rec['channels']={key:decode(info.take(n),rw,rh) for key,n in rec['parts']}
    if info.remaining()>3 or any(info.take(info.remaining())) or any(x!=255 for x in records[0]['channels'].get(-1,())):
        raise ValueError(ERROR)
    exact=prove_composite(records,merged)
    # Legacy tolerated one-unit merged differences continue through the
    # prior padded path, not the new exact tight native 720p route.
    if hd_crop and exact:
        for row in records:row['nativeRect']=row['bounds']
    return w,h,profile,records


def dispatch(handler,store_media,media):
    if not ACTIVE.acquire(blocking=False):
        raise ValueError('Another PSB layer inspection is running.')
    try:
        return confirmed(handler,store_media,handler.data(QHD_BYTES),media)
    finally:
        ACTIVE.release()


def confirmed(handler,store_media,body,media):
    try:
        canvas=tuple(int(handler.headers.get(f'X-PSD-Project-{side}','0')) for side in ('Width','Height'))
        w,h,profile,records=read(body,int(handler.headers.get('X-PSD-Max-Layers','0')),canvas)
    except MemoryBudget as e:
        return handler.payload(422,{'error':ERROR,'report':{
            'format':'PSB','editableRasterBytes':e.estimate,'editableRasterLimit':e.limit,
            'issues':[{'code':'psb_editable_memory','level':'block'}]}})
    except ValueError:
        return handler.payload(422,{'error':ERROR,'report':{'issues':[{'code':'psb_editable_block','level':'block'}]}})
    sparse=bool(records[0].get('nativeRect'))
    estimated=w*h*3+4*sum(r['bounds'][2]*r['bounds'][3] if sparse else w*h for r in records)
    if handler.headers.get('X-PSD-Confirm-Loss')!='1':
        return handler.payload(409,{'report':{'format':'PSB','mode':'RGB','width':w,'height':h,'depth':8,
          'layerCount':len(records),'editableRasterBytes':estimated,'editableRasterLimit':raster_limit(w,h),
          'issues':[{'code':'psb_editable_sparse' if sparse else 'psb_editable_confirm','level':'notice'}]}})
    with tempfile.TemporaryDirectory(prefix='cut-psb-layers-',dir=media.parent) as tmp:
        stage=Path(tmp)/'stage';stage.mkdir()
        out=[];publish=[]
        for i,record in enumerate(records):
            png=Path(tmp)/f'layer-{i}.png'
            placement=record.get('nativeRect')
            if placement:
                sw,sh=placement[2:]
                image(png,sw,sh,{'bounds':(0,0,sw,sh),'opacity':255},record['channels'],profile)
            else:
                image(png,w,h,{**record,'opacity':255},record['channels'],profile)
            ident=uuid.uuid4().hex
            asset=store_media(png,ident,record['name']+'.png',media_dir=stage)
            publish.extend((ident+'.json',ident+'.png'))
            out.append({'asset':asset,'name':record['name'],'opacity':record['opacity']/255,'visible':True,
                        **({'nativeRect':placement} if placement else {})})
        linked=[]
        try:
            for name in publish:
                path=media/name
                os.link(stage/name,path);linked.append(path)
        except OSError as exc:
            for name in linked:
                name.unlink(missing_ok=True)
            raise ValueError('Could not register the separate PSB raster layers.') from exc
    return handler.payload(201,{'layers':out,'mode':'psb-layers'})
