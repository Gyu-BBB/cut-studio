"""Opt-in trusted RGB16 PSD v1 Lr16 to separate editable sRGB8 layers."""

from pathlib import Path
import os
import struct
import tempfile
from threading import Lock
import uuid

import colorsync_rgb16
import psd_icc
import psd_rgb16_source
from psd_io import HEADER, inspect_psd
from psd_layers import Reader, decode_name, image, packbits

MAX_BYTES = 24 * 1024**2
MAX_PIXELS = 2_000_000
MAX_LAYERS = 3
ACTIVE = Lock()
DENIED = 'Only matching-canvas RGB16 PSDs with a trusted local sRGB or Display P3 profile and basic raw or PackBits Lr16 layers are supported.'
# Round independent, unsigned straight RGB and alpha samples, not composited
# pixels. The ICC is unchanged because there is no change of RGB space.
U16_TO_U8 = bytes((x + 128) // 257 for x in range(65536))


def words(data, w, h):
    r = Reader(data)
    compression = r.n('H')
    if compression == 0:
        raw = r.take(2*w*h)
    elif compression == 1:
        lengths = r.unpack(f'{h}H')
        raw = bytearray(2*w*h)
        for y, n in enumerate(lengths):
            raw[y*2*w:(y+1)*2*w] = packbits(r.take(n), 2*w)
    else:
        raise ValueError(DENIED)
    if r.remaining():
        raise ValueError(DENIED)
    return raw


def quantize(raw):
    return bytes(U16_TO_U8[p] for p, in struct.iter_unpack('>H', raw))


def channel(data,w,h):
    return quantize(words(data,w,h))


def converted_channels(raw_planes,w,h):
    # ColorSync sees only straight color, never the layer alpha samples.
    rgb=bytearray(w*h*6)
    for k in range(3):
        vals=raw_planes[k]
        rgb[2*k::6]=vals[::2]
        rgb[2*k+1::6]=vals[1::2]
    converted=colorsync_rgb16.to_srgb(rgb,w,h)
    packed=quantize(converted)
    result={k:packed[k::3] for k in range(3)}
    if -1 in raw_planes:result[-1]=quantize(raw_planes[-1])
    return result


def read(body, capacity, canvas, *, original_layer=None):
    if len(body) > MAX_BYTES:
        raise ValueError(DENIED)
    w,h = inspect_psd(body)
    _,_,_,channels,_,_,depth,mode = HEADER.unpack_from(body)
    if (w,h) != canvas or w*h > MAX_PIXELS or (channels,depth,mode) != (3,16,3):
        raise ValueError(DENIED)
    r = Reader(body)
    r.take(HEADER.size)
    if r.section().remaining():
        raise ValueError(DENIED)
    profile = psd_icc.srgb()
    resources = r.section()
    wide=colorsync_rgb16.p3()
    is_p3=bool(wide and resources.d==psd_icc.resource_bytes(wide))
    if not profile or (not is_p3 and resources.d != psd_icc.resource_bytes(profile)):
        raise ValueError(DENIED)
    layer_mask = r.section()
    if layer_mask.section().remaining() or layer_mask.section().remaining():
        raise ValueError(DENIED)
    # PSD v1: global additional layer data. Lr16 begins directly at the
    # Layer Info signed layer count, after its own tagged block length.
    if layer_mask.unpack('4s4s') != (b'8BIM',b'Lr16'):
        raise ValueError(DENIED)
    info = layer_mask.section()
    if layer_mask.remaining() > 3 or any(layer_mask.take(layer_mask.remaining())):
        raise ValueError(DENIED)
    n = info.n('h')
    if not 1 <= n <= min(capacity,MAX_LAYERS):
        raise ValueError(DENIED)
    layers = []
    for i in range(n):
        t,l,b,rr,nc = info.unpack('iiiiH')
        if not (0<=l<rr<=w and 0<=t<b<=h and nc in (3,4)):
            raise ValueError(DENIED)
        parts = [info.unpack('hI') for _ in range(nc)]
        if {x[0] for x in parts} != ({-1,0,1,2} if nc==4 else {0,1,2}):
            raise ValueError(DENIED)
        sig,blend,opacity,clipping,flags,pad = info.unpack('4s4sBBBB')
        if (sig,clipping,pad) != (b'8BIM',0,0) or blend not in (b'norm',b'mul ') or flags & ~10:
            raise ValueError(DENIED)
        extra = info.section()
        if extra.section().remaining():
            raise ValueError(DENIED)
        name = decode_name(extra,f'Pixel layer {i+1}',only_name=True)
        layers.append({'name':name,'bounds':(l,t,rr-l,b-t),'opacity':opacity,
                       'visible':not flags & 2,'parts':parts,'blendMode':'multiply' if blend==b'mul ' else 'normal'})
    if original_layer is not None and (type(original_layer) is not int or not 0<=original_layer<n):
        raise ValueError(DENIED)
    has_multiply=any(l['blendMode']=='multiply' for l in layers)
    if has_multiply and (w*h>1_000_000 or is_p3 or layers[-1]['blendMode']!='normal' or sum(l['blendMode']=='multiply' for l in layers)!=1):
        raise ValueError(DENIED)
    raw_layers=[]
    for index,layer in enumerate(layers):
        _,_,lw,lh = layer['bounds']
        if original_layer is not None:
            blocks={k:info.take(size) for k,size in layer['parts']}
            if index==n-1-original_layer:
                source={**layer,'channels':blocks}
            continue
        if is_p3:
            planes={k:words(info.take(size),lw,lh) for k,size in layer['parts']}
            layer['channels']=converted_channels(planes,lw,lh)
        else:
            blocks={k:info.take(size) for k,size in layer['parts']}
            if has_multiply:raw_layers.append({**layer,'channels':blocks})
            layer['channels']={k:channel(block,lw,lh) for k,block in blocks.items()}
        layer['sourceProfile']='p3_to_srgb' if is_p3 else 'srgb'
    if info.remaining() > 3 or any(info.take(info.remaining())):
        raise ValueError(DENIED)
    if original_layer is not None:
        return w,h,wide if is_p3 else profile,source
    if has_multiply:
        from psd_rgb16_composite import composed_rows
        if r.n('H')!=0 or r.remaining()!=6*w*h or any(
                row!=r.take(2*w) for _,row in composed_rows(w,h,profile,list(reversed(raw_layers)))):
            raise ValueError(DENIED)
    return w,h,profile,list(reversed(layers))


def dispatch(handler,store_media,media_dir):
    body = handler.data(MAX_BYTES)
    if not ACTIVE.acquire(blocking=False):
        raise ValueError('Another RGB16 PSD copy inspection is running.')
    try:
        try:
            capacity = int(handler.headers.get('X-PSD-Max-Layers','0'))
            canvas = tuple(int(handler.headers.get('X-PSD-Project-'+axis,'0')) for axis in ('Width','Height'))
            pid = handler.headers.get('X-PSD-Project-Id','')
            fps = int(handler.headers.get('X-PSD-Project-Fps','0'))
            if not psd_rgb16_source.PROJECT_ID.fullmatch(pid) or fps not in (24,25,30,50,60):
                raise ValueError(DENIED)
            w,h,profile,records = read(body,capacity,canvas)
        except ValueError:
            return handler.payload(422,{'error':DENIED,'report':{'issues':[{'code':'rgb16_copy_block','level':'block'}]}})
        if handler.headers.get('X-PSD-Confirm-Loss') != '1':
            return handler.payload(409,{'report':{'mode':'RGB','depth':16,'width':w,'height':h,
                 'layerCount':len(records),'iccProfile':{'state':records[0]['sourceProfile']},'issues':[
                     {'code':'rgb16_copy_notice','level':'notice'},
                     *([{'code':'rgb16_blend_notice','level':'notice'}] if any(r['blendMode']=='multiply' for r in records) else []),
                     *([{'code':'rgb16_p3_notice','level':'notice'}] if records[0]['sourceProfile']=='p3_to_srgb' else [])]}})
        with tempfile.TemporaryDirectory(prefix='cut-psd-rgb16-copy-',dir=media_dir.parent) as tmp:
            stage = Path(tmp) / 'stage'
            stage.mkdir()
            layers=[]
            publish=[]
            for i,record in enumerate(records):
                png=Path(tmp)/f'layer-{i}.png'
                image(png,w,h,{**record,'opacity':255},record['channels'],profile)
                ident=uuid.uuid4().hex
                asset=store_media(png,ident,record['name']+'.png',media_dir=stage)
                layers.append({'name':record['name'],'visible':record['visible'],
                               'opacity':record['opacity']/255,'asset':asset,'blendMode':record['blendMode']})
                publish.extend((ident+'.png',ident+'.json'))
            archive_staged=Path(tmp)/'original.source'
            archive=psd_rgb16_source.stage(body,archive_staged,media_dir.parent/psd_rgb16_source.DIR,pid,fps,w,h,layers)
            linked=[]
            try:
                os.link(archive_staged,archive)
                linked.append(archive)
                for name in publish:
                    target=media_dir/name
                    os.link(stage/name,target)
                    linked.append(target)
            except OSError:
                for target in linked:
                    target.unlink(missing_ok=True)
                raise ValueError('Could not register the separate PSD copy layers.') from None
        return handler.payload(201,{'layers':layers,'mode':'rgb16-copy'})
    finally:
        ACTIVE.release()
