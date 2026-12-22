"""Editable one-layer PSD Invert import for a bounded, exact SDR subset."""
import tempfile
import uuid
from pathlib import Path

import psd_icc
from psd_io import HEADER, inspect_psd
from psd_layers import Reader, clean_name, decode_channel, image
from psd_group_import import record

LIMIT = 8 * 1024**2
ERROR = 'Requires a normal opaque RGB8 backdrop and one unmasked full-opacity Invert or Posterize adjustment with a matching RAW composite.'


def values(enabled, levels):
    if not enabled:
        return bytes(range(256))
    if levels is None:
        return bytes(range(255,-1,-1))
    return bytes((v*levels//256)*255//(levels-1) for v in range(256))


def read(data, geometry, *, allow_posterize=False):
    w, h = inspect_psd(data)
    root = Reader(data)
    _, _, _, channels, _, _, depth, mode = HEADER.unpack(root.take(HEADER.size))
    if ((str(w), str(h)) != geometry or (channels, depth, mode) != (3, 8, 3)
            or min(w,h)<2 or max(w,h)>1280 or w*h>921600 or root.section().remaining()):
        raise ValueError(ERROR)
    profile = psd_icc.srgb()
    resources = root.section()
    if not resources.remaining():
        profile = None
    elif profile is None or bytes(resources.d) != psd_icc.resource_bytes(profile):
        raise ValueError(ERROR)
    layers = root.section()
    info = layers.section()
    if info.n('h') != 2 or layers.n('I') or layers.remaining():
        raise ValueError(ERROR)
    base = record(info, w, h)
    if base.get('bounds') != (0,0,w,h) or base.get('opacity') != 255:
        raise ValueError(ERROR)

    t,l,b,r,n = info.unpack('iiiiH')
    if (t,l,b,r,n) != (0,0,0,0,4):
        raise ValueError(ERROR)
    channels = [info.unpack('hI') for _ in range(4)]
    if set(channels) != {(0,2),(1,2),(2,2),(-1,2)}:
        raise ValueError(ERROR)
    sig, mode, op, clip, flags, pad = info.unpack('4s4sBBBB')
    if (sig, mode, op, clip, pad)!=(b'8BIM',b'norm',255,0,0) or flags not in (24,26):
        raise ValueError(ERROR)
    extra = info.section()
    if extra.section().remaining() or extra.section().remaining():
        raise ValueError(ERROR)
    n = extra.n('B')
    name = bytes(extra.take(n)).decode('mac_roman')
    extra.take((-(n+1))%4)
    seen=set();levels=None
    while extra.remaining():
        sig, tag, count = extra.unpack('4s4sI')
        if sig!=b'8BIM' or tag not in ({b'nvrt',b'post',b'luni'} if allow_posterize else {b'nvrt',b'luni'}) or tag in seen:
            raise ValueError(ERROR)
        seen.add(tag)
        payload=Reader(extra.take(count))
        extra.take(count%2)
        if tag==b'nvrt' and count:
            raise ValueError(ERROR)
        if tag==b'post':
            if count!=4:
                raise ValueError(ERROR)
            levels,pad=payload.unpack('HH')
            if not 2<=levels<=255 or pad:
                raise ValueError(ERROR)
        if tag==b'luni':
            n=payload.n('I')
            if n>80 or payload.remaining()!=n*2:
                raise ValueError(ERROR)
            name=bytes(payload.take(n*2)).decode('utf-16-be')
    if len(seen&{b'nvrt',b'post'})!=1:
        raise ValueError(ERROR)
    name=clean_name(name,'Invert')

    base['channels'] = {k:decode_channel(info.take(size),w,h) for k,size in base['planes']}
    if -1 in base['channels'] and base['channels'][-1] != b'\xff'*(w*h):
        raise ValueError(ERROR)
    if any(info.n('H') for _ in range(4)) or info.remaining()>1 or any(info.take(info.remaining())):
        raise ValueError(ERROR)
    if root.n('H') != 0 or root.remaining() != 3*w*h:
        raise ValueError(ERROR)
    enabled = not bool(flags&2)
    complement = values(enabled, levels)
    if any(bytes(root.take(w*h)) != bytes(base['channels'][i]).translate(complement) for i in range(3)):
        raise ValueError(ERROR)
    result=w,h,profile,base,name,enabled
    return (*result,levels) if allow_posterize else result


def dispatch(handler, store_media):
    geom = tuple(handler.headers.get('X-PSD-Project-'+k) for k in ('Width','Height'))
    try:
        if int(handler.headers.get('X-PSD-Max-Layers','0'))<2:
            raise ValueError(ERROR)
        w,h,profile,base,name,enabled,levels = read(handler.data(LIMIT),geom,allow_posterize=True)
    except (ValueError, UnicodeError):
        return handler.payload(422,{'error':ERROR,'report':{'issues':[{'code':'invert_unsupported','level':'block'}]}})
    if handler.headers.get('X-PSD-Confirm-Loss')!='1':
        return handler.payload(409,{'report':{'width':w,'height':h,'depth':8,'mode':'RGB','layerCount':2,
            'issues':[{'code':'invert_editable','level':'notice'}]}})
    with tempfile.TemporaryDirectory(prefix='cut-psd-invert-') as tmp:
        png = Path(tmp)/'raster.png'
        image(png,w,h,base,base['channels'],profile)
        asset = store_media(png,uuid.uuid4().hex,base['name']+'.png')
    return handler.payload(201,{'layers':[{'name':base['name'],'visible':True,'opacity':1,'asset':asset,'adjustmentName':name,'adjustmentEnabled':enabled,'adjustmentLevels':levels}]})
