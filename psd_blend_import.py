"""Read-only validation then opt-in import of native two-raster PSD blends."""
import tempfile
import uuid
from pathlib import Path

import psd_icc
from psd_export_layers import check_blend
from psd_io import MAX_PSD
from psd_layers import metadata, image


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


def dispatch(handler, store_media):
    body=handler.data(MAX_PSD)
    capacity=min(2,int(handler.headers.get('X-PSD-Max-Layers','0')))
    geometry=tuple(handler.headers.get('X-PSD-Project-'+k) for k in ('Width','Height'))
    try:
        w,h,records=read(body,capacity,geometry)
    except ValueError:
        return handler.payload(422,{'error':'Unsupported layered PSD blend pair.',
          'report':{'issues':[{'code':'blend_pair_unsupported','level':'block'}]}})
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
