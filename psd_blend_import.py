"""Read-only validation then opt-in import of native two-raster PSD blends."""
import tempfile
import hashlib
import json
import os
import threading
import uuid
from pathlib import Path

import psd_icc
from psd_export_layers import check_blend
from psd_io import MAX_PSD
from psd_layers import metadata, image

OVERLAY_ACTIVE=threading.BoundedSemaphore(1)


def read(data, capacity, geometry):
    w,h,records,reader,root = metadata(data,capacity,blend_pair=True)
    if (str(w),str(h))!=geometry:
        raise ValueError('Open an empty timeline matching the PSD dimensions.')
    frames=[]
    for record in records:
        x,y,lw,lh=record['bounds']
        area=lw*lh
        channels={}
        for key,n in record['channels']:
            if n!=area+2 or reader.n('H')!=0:
                raise ValueError('Only native uncompressed raster blend data are supported.')
            channels[key]=reader.take(area)
        rgba=bytearray(w*h*4)
        for dy in range(lh):
            start=(w*(y+dy)+x)*4
            end=start+lw*4
            for c,key in enumerate((0,1,2,-1)):
                rgba[start+c:end:4]=channels[key][dy*lw:(dy+1)*lw]
        frames.append((record,channels,rgba))
    if reader.remaining()>1 or any(reader.take(reader.remaining())) or root.n('H')!=0 or root.remaining()!=3*w*h:
        raise ValueError('Only the native uncompressed merged RGB preview is supported.')
    flat=bytearray(b'\xff'*(w*h*4))
    for c in range(3):
        flat[c::4]=root.take(w*h)
    check_blend(records[0]['blendMode'],w,h,flat,[(r['name'],rgba) for r,_,rgba in reversed(frames)])
    return w,h,[(r,c) for r,c,_ in reversed(frames)]


def register_overlay(w,h,records,store_media,media):
    # New exact Overlay consent is atomic; legacy Multiply/Screen
    # registration stays unchanged. The entire pair is staged privately.
    with tempfile.TemporaryDirectory(prefix='cut-psd-overlay-',dir=media.parent) as temp:
        folder=Path(temp);stage=folder/'stage';stage.mkdir(mode=0o700)
        output=[];files=[]
        for i,(record,channels) in enumerate(records):
            path=folder/f'{i}.png'
            name=record['name']
            image(path,w,h,record,channels,psd_icc.srgb())
            ident=uuid.uuid4().hex
            asset=store_media(path,ident,name+'.png',media_dir=stage,source_ext='.png',
                              private_png_import=True,preview_timeout=8)
            png,meta=stage/(ident+'.png'),stage/(ident+'.json')
            if (type(asset) is not dict or asset.get('id')!=ident or asset.get('type')!='image'
                or asset.get('hasAudio') is not False or (asset.get('width'),asset.get('height'))!=(w,h)
                or asset.get('url')!='/media/'+ident or set(asset)&{'previewFilename','previewUrl'}
                or not png.is_file() or png.is_symlink() or not meta.is_file() or meta.is_symlink()
                or png.read_bytes()!=path.read_bytes() or not 0<meta.stat().st_size<=64*1024):
                raise ValueError('Unverified staged Overlay raster.')
            row=json.loads(meta.read_text())
            if (type(row) is not dict or row.get('filename')!=png.name or
                any(row.get(k)!=asset.get(k) for k in ('id','type','hasAudio','width','height','url')) or
                set(row)&{'previewFilename','previewUrl'}):raise ValueError('Unverified staged Overlay metadata.')
            files.extend((png.name,meta.name))
            output.append({'name':name,'visible':True,'asset':asset,'blendMode':record['blendMode']})
        if {p.name for p in stage.iterdir()}!=set(files):raise ValueError('Unexpected staged Overlay files.')
        linked=[]
        try:
            for name in files:
                destination=media/name;os.link(stage/name,destination);linked.append(destination)
        except OSError:
            for destination in linked:destination.unlink(missing_ok=True)
            raise ValueError('Overlay raster pair publication failed.') from None
    return output


def dispatch(handler, store_media, media=None):
    body=handler.data(MAX_PSD)
    capacity=min(2,int(handler.headers.get('X-PSD-Max-Layers','0')))
    geometry=tuple(handler.headers.get('X-PSD-Project-'+k) for k in ('Width','Height'))
    try:
        w,h,records=read(body,capacity,geometry)
    except ValueError:
        return handler.payload(422,{'error':'Unsupported layered PSD blend pair.',
          'report':{'issues':[{'code':'blend_pair_unsupported','level':'block'}]}})
    overlay=records[1][0]['blendMode']=='overlay'
    supplied=handler.headers.get('X-PSD-Blend-Digest')
    if supplied is not None and not overlay:
        return handler.payload(422,{'error':'Changed Overlay PSD input.',
            'report':{'issues':[{'code':'blend_pair_unsupported','level':'block'}]}})
    if overlay:
        digest=hashlib.sha256(body).hexdigest()
        if handler.headers.get('X-PSD-Confirm-Loss')!='1':
            return handler.payload(409,{'digest':digest,'report':{'width':w,'height':h,'layerCount':2,'mode':'RGB','depth':8,
                'iccProfile':{'state':'srgb'},'issues':[{'code':'blend_pair_overlay_ready','level':'notice','tag':'overlay'}]}})
        if media is None or supplied!=digest:
            return handler.payload(422,{'error':'Changed Overlay PSD input.',
                'report':{'issues':[{'code':'blend_pair_unsupported','level':'block'}]}})
        if not OVERLAY_ACTIVE.acquire(blocking=False):
            return handler.payload(429,{'error':'Overlay import is already running.'})
        try:
            layers=register_overlay(w,h,records,store_media,media)
        except (ValueError,OSError,TypeError,KeyError):
            return handler.payload(422,{'error':'Overlay raster pair was not registered.',
                'report':{'issues':[{'code':'blend_pair_unsupported','level':'block'}]}})
        finally:OVERLAY_ACTIVE.release()
        return handler.payload(201,{'layers':layers,'mode':'blend-pair'})
    if handler.headers.get('X-PSD-Confirm-Loss')!='1':
        return handler.payload(409,{'report':{'width':w,'height':h,'layerCount':2,'mode':'RGB','depth':8,
          'iccProfile':{'state':'srgb'},'issues':[{'code':'blend_pair_ready','level':'notice',
          'tag':records[1][0]['blendMode']}]}})
    with tempfile.TemporaryDirectory(prefix='cut-psd-blend-pair-') as tmp:
        layers=[]
        for i,(record,channels) in enumerate(records):
            path=Path(tmp)/f'layer-{i}.png'
            image(path,w,h,record,channels,psd_icc.srgb())
            asset=store_media(path,uuid.uuid4().hex,record['name']+'.png')
            layers.append({'name':record['name'],'visible':True,'asset':asset,'blendMode':record['blendMode']})
    return handler.payload(201,{'layers':layers,'mode':'blend-pair'})
