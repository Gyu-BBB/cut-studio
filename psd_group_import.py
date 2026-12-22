"""Opt-in RGB8 Pass Through folder membership and editable raster tracks."""
import tempfile
import uuid
from pathlib import Path

import psd_icc
from psd_io import HEADER, MAX_PSD, inspect_psd
from psd_layers import Reader, DEFAULT_RANGE, MAX_RENDERED_PIXELS, clean_name, decode_channel, image

ERROR='Only visible full-opacity pass-through PSD folders and ordinary raster layers on one level are supported.'
LABELS={b'lnsr',b'lyid',b'lclr',b'fxrp'}


def record(info,w,h):
    t,l,b,r,n=info.unpack('iiiiH')
    if not 0<=n<=4:
        raise ValueError(ERROR)
    planes=[info.unpack('hI') for _ in range(n)]
    sig,blend,opacity,clipping,flags,pad=info.unpack('4s4sBBBB')
    if (sig!=b'8BIM' or clipping or pad or not 0<=flags<=31
        or flags&~(8|16) or flags&16 and not flags&8):
        raise ValueError(ERROR)
    ext=info.section()
    if ext.section().remaining():
        raise ValueError(ERROR)
    ranges=ext.section().d
    if ranges and (len(ranges)>40 or bytes(ranges)!=DEFAULT_RANGE*(len(ranges)//8)):
        raise ValueError(ERROR)
    size=ext.n('B')
    name=bytes(ext.take(size)).decode('mac_roman','replace')
    ext.take((-(size+1))%4)
    seen=set();divider=None
    while ext.remaining():
        if len(seen)>8:
            raise ValueError(ERROR)
        sig,key,size=ext.unpack('4s4sI')
        if sig!=b'8BIM' or key in seen or key not in LABELS|{b'lsct',b'luni'}:
            raise ValueError(ERROR)
        seen.add(key)
        payload=ext.take(size);ext.take(size%2)
        if key==b'luni':
            u=Reader(payload);length=u.n('I')
            if length>80 or u.remaining()!=2*length:
                raise ValueError(ERROR)
            name=bytes(u.take(length*2)).decode('utf-16-be','strict')
        elif key==b'lsct':
            divider=bytes(payload)
        elif dict(lnsr=4,lyid=4,lclr=8,fxrp=16)[key.decode('ascii')]!=size:
            raise ValueError(ERROR)
    ids={k for k,_ in planes}
    if len(ids)!=n or ids not in ({0,1,2},{-1,0,1,2}):
        raise ValueError(ERROR)
    if divider is None:
        if (blend!=b'norm' or flags&16 or not (0<=l<r<=w and 0<=t<b<=h)):
            raise ValueError(ERROR)
        return {'name':clean_name(name,'Pixel layer'),'bounds':(l,t,r-l,b-t),'opacity':opacity,'planes':planes}
    if (t,l,b,r)!=(0,0,0,0) or opacity!=255 or any(size!=2 for _,size in planes):
        raise ValueError(ERROR)
    if divider==b'\0\0\0\3' and blend==b'norm':
        return {'marker':'boundary','planes':planes}
    if divider[:4] in (b'\0\0\0\1',b'\0\0\0\2') and divider[4:] in (b'8BIMpass',b'8BIMpass\0\0\0\0') and blend in (b'norm',b'pass'):
        return {'marker':'folder','planes':planes,'name':clean_name(name,'Folder'),'closed':divider[3]==2}
    raise ValueError(ERROR)


def read(data,capacity,geometry):
    w,h=inspect_psd(data)
    doc=Reader(data)
    _,version,_,count,_,_,depth,color=HEADER.unpack(doc.take(HEADER.size))
    if (version,count,depth,color)!=(1,3,8,3) or (str(w),str(h))!=geometry or w*h>4_000_000:
        raise ValueError(ERROR)
    if doc.section().remaining():
        raise ValueError(ERROR)
    profile=psd_icc.srgb()
    resources=doc.section()
    if resources.remaining() and (profile is None or bytes(resources.d)!=psd_icc.resource_bytes(profile)):
        raise ValueError(ERROR)
    if not resources.remaining():
        profile=None
    layers=doc.section()
    info=layers.section()
    n=abs(info.n('h'))
    if not 3<=n<=3*min(16,capacity):
        raise ValueError(ERROR)
    if layers.n('I') or layers.remaining():
        raise ValueError(ERROR)
    records=[record(info,w,h) for _ in range(n)]
    # Serialized order is bottom-to-top; each folder boundary comes before
    # its children and its closing record. Keep loose layers in that order.
    layers_out=[]
    folders=0
    child_start=None
    for r in records:
        marker=r.get('marker')
        if marker=='boundary':
            if child_start is not None:
                raise ValueError(ERROR)
            child_start=len(layers_out)
        elif marker=='folder':
            if child_start is None or child_start==len(layers_out):
                raise ValueError(ERROR)
            spec={'name':r['name'],'closed':r['closed'],'id':str(folders)}
            for child in layers_out[child_start:]:
                child['folder']=spec
            child_start=None
            folders+=1
        else:
            layers_out.append(r)
    if (child_start is not None or not folders or len(layers_out)>min(16,capacity)
        or len(layers_out)*w*h>MAX_RENDERED_PIXELS):
        raise ValueError(ERROR)
    for r in records:
        if 'marker' in r:
            if any(info.n('H')!=0 for _ in r['planes']):
                raise ValueError(ERROR)
        else:
            _,_,rw,rh=r['bounds']
            r['channels']={k:decode_channel(info.take(size),rw,rh) for k,size in r['planes']}
    if info.remaining()>1 or any(info.take(info.remaining())):
        raise ValueError(ERROR)
    return w,h,profile,layers_out


def dispatch(handler,store_media):
    geometry=tuple(handler.headers.get('X-PSD-Project-'+k) for k in ('Width','Height'))
    try:
        w,h,profile,records=read(handler.data(MAX_PSD),int(handler.headers.get('X-PSD-Max-Layers','0')),geometry)
    except (ValueError, UnicodeError):
        return handler.payload(422,{'error':ERROR,'report':{'issues':[{'code':'folder_unsupported','level':'block'}]}})
    if handler.headers.get('X-PSD-Confirm-Loss')!='1':
        return handler.payload(409,{'report':{'width':w,'height':h,'depth':8,'mode':'RGB','layerCount':len(records),
          'issues':[{'code':'folder_keep_hierarchy','level':'notice'}]}})
    with tempfile.TemporaryDirectory(prefix='cut-psd-folder-') as tmp:
        result=[]
        for i,r in enumerate(records):
            png=Path(tmp)/f'layer-{i}.png'
            image(png,w,h,{**r,'opacity':255},r['channels'],profile)
            asset=store_media(png,uuid.uuid4().hex,r['name']+'.png')
            result.append({'name':r['name'],'visible':True,'opacity':r['opacity']/255,'asset':asset,
                           'psdRaster':{'bounds':r['bounds'],'folder':r.get('folder')}})
    return handler.payload(201,{'layers':result,'mode':'folder-children'})
