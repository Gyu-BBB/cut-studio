"""Explicit bottom-first normal raster source stack with hidden upper layers."""
import hashlib
import json
import re
import struct

import psd_bottom_first_pair as pair
import psd_bottom_first_stack as stack
import psd_bottom_first_stack_opacity as opacity
import psd_bottom_first_stack_import as importer
import psd_smart_exact as smart
from psd_io import PSD_MIME
from psd_layers import Reader

PROFILE='bottom-first-raster-stack-visibility-v1'
IMPORT_PROFILE='bottom-first-raster-stack-visibility-import-v1'
FILENAME='cut-studio-bottom-first-raster-stack-visibility.psd'
ERROR='Unsupported exact bottom-first visibility stack.'
require=smart.require
FLAG_OFFSET=52 # Adobe layer record flag bit 1 (0x02): hidden.


def compose(w,h,layers):
    stack.limits(w,h,len(layers));stack.names_ok([n for n,_,_,_ in layers])
    require(all(type(v)is bool and opacity.op_ok(o) for _,_,o,v in layers)
            and layers[0][2:]==(255,True) and any(not v for _,_,_,v in layers[1:]))
    # Validate even hidden pixels; hiding is not an alpha/format bypass.
    for _,raw,_,_ in layers:smart.alpha_profile(raw,w,h)
    require(smart.alpha_profile(layers[0][1],w,h)==3)
    visible=[(n,raw,o if v else 0) for n,raw,o,v in layers]
    return opacity.compose(w,h,visible)


def record(w,h,name,op,visible):
    require(type(visible)is bool)
    raw=opacity.record(w,h,name,op)
    require(raw[FLAG_OFFSET-2:FLAG_OFFSET+2]==bytes((op,0,0,0)))
    return raw[:FLAG_OFFSET]+bytes((0 if visible else 2,))+raw[FLAG_OFFSET+1:]


def write(w,h,layers):
    composite=compose(w,h,layers)
    info=struct.pack('>h',len(layers))+b''.join(record(w,h,n,o,v) for n,_,o,v in layers)
    info+=b''.join(pair.pixels(raw) for _,raw,_,_ in layers)
    return pair.document(w,h,info,b'',composite)


def read(data):
    w,h,n,info,global_data,preview=pair.envelope(data)
    require(n==3 and not global_data);count=info.n('h');stack.limits(w,h,count)
    rows=[]
    for _ in range(count):
        head=bytes(info.take(58));op,flag=head[50],head[FLAG_OFFSET]
        require(flag in (0,2));size=struct.unpack_from('>I',head,54)[0];require(0<size<=512)
        raw=head+bytes(info.take(size))
        neutral=Reader(raw[:50]+bytes((255,0,0,0))+raw[54:])
        name,_,is_smart=pair.record(neutral,w,h)
        require(not is_smart and not neutral.remaining() and raw==record(w,h,name,op,flag==0))
        rows.append((name,op,flag==0))
    layers=[(name,pair.read_pixels(info,w,h),op,v) for name,op,v in rows]
    require(info.remaining()<=1 and not any(info.take(info.remaining())))
    require(preview==pair.planar(compose(w,h,layers),3))
    require(write(w,h,layers)==data)
    return w,h,layers


def selection(req):
    require(type(req)is dict and req.keys() in ({'profile','layers'},{'profile','layers','confirmationDigest'}) and req['profile']==PROFILE)
    rows=req['layers'];require(type(rows)is list and 2<=len(rows)<=8)
    for r in rows:
        require(type(r)is dict and r.keys()=={'assetId','name','opacityByte','visible'} and opacity.op_ok(r['opacityByte'])
                and type(r['visible'])is bool and type(r['assetId'])is str and re.fullmatch('[0-9a-f]{32}',r['assetId'])
                and smart.exact_label(r['name']))
    require(rows[0]['opacityByte']==255 and rows[0]['visible'] is True and any(not r['visible'] for r in rows[1:]))
    require(len({r['assetId'] for r in rows})==len(rows));stack.names_ok([r['name'] for r in rows])
    if 'confirmationDigest' in req:require(type(req['confirmationDigest'])is str and re.fullmatch('[0-9a-f]{64}',req['confirmationDigest']))
    return req


def report(w,h,layers):
    return {'profile':PROFILE,'width':w,'height':h,'layerCount':len(layers),'wireOrder':'bottom-to-top',
            'opacityBytes':[o for _,_,o,_ in layers],'visibilities':[v for _,_,_,v in layers],
            'normalBlend':True,'binaryAlphaOnly':True,'previewRounding':'exact-rational-nearest-byte'}


def dispatch_export(handler,read_metadata,media):
    def unique(rows):
        value=dict(rows);require(len(value)==len(rows));return value
    try:req=selection(json.loads(handler.data(4096),object_pairs_hook=unique,parse_constant=lambda _: (_ for _ in ()).throw(ValueError(PROFILE))))
    except (RecursionError,TypeError):raise ValueError(PROFILE) from None
    require(not handler.headers.get('Range') and smart.GATE.acquire(blocking=False))
    try:
        w,h,sources,bindings,unchanged=stack.snapshot(req['layers'],read_metadata,media)
        layers=[(n,raw,r['opacityByte'],r['visible']) for (n,raw),r in zip(sources,req['layers'],strict=True)]
        compose(w,h,layers)
        digest=hashlib.sha256(json.dumps({'profile':PROFILE,'width':w,'height':h,'layers':bindings},ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        unchanged()
        if 'confirmationDigest' not in req:return handler.payload(409,{'digest':digest,'report':report(w,h,layers)})
        require(req['confirmationDigest']==digest)
        data=write(w,h,layers);require(read(data)==(w,h,layers));unchanged()
        handler.send_response(200);handler.safety();handler.send_header('Content-Type',PSD_MIME)
        handler.send_header('Content-Disposition','attachment; filename="'+FILENAME+'"');handler.send_header('Content-Length',str(len(data)));handler.end_headers();handler.wfile.write(data)
    finally:smart.GATE.release()


def dispatch_import(handler,media):
    if not smart.GATE.acquire(blocking=False):return handler.payload(429,{'error':ERROR})
    progress=[False]
    try:
        try:
            require(handler.headers.get(importer.HEADER)==IMPORT_PROFILE and not handler.headers.get('Range'))
            cap=handler.headers.get('X-PSD-Max-Layers');require(type(cap)is str and re.fullmatch('[2-8]',cap))
            consent=handler.headers.get('X-PSD-Confirm-Loss');supplied=handler.headers.get(importer.DIGEST)
            require((consent,supplied)==(None,None) or consent=='1' and type(supplied)is str and re.fullmatch('[0-9a-f]{64}',supplied))
            body=handler.data(smart.LIMIT);w,h,layers=read(body);require(len(layers)<=int(cap))
            summary=report(w,h,layers);summary['profile']=IMPORT_PROFILE;summary['sourceProfile']=PROFILE
            summary['names']=[n for n,_,_,_ in layers]
            digest=hashlib.sha256(body).hexdigest()
            if not consent:return handler.payload(409,{'digest':digest,'report':summary})
            require(supplied==digest)
            rows,files=importer.prepared(w,h,[(n,raw,o) for n,raw,o,_ in layers])
            for row,(_,_,_,v) in zip(rows,layers,strict=True):row['visible']=v
            importer.publish(media,files,progress)
            return handler.payload(201,{'mode':IMPORT_PROFILE,'report':summary,'digest':digest,'layers':rows})
        except (ValueError,OSError,TypeError,KeyError,RecursionError,ArithmeticError):
            if progress[0]:return handler.payload(500,{'error':'Stack asset publication uncertain; inspect media before retrying.','publicationUncertain':True})
            return handler.payload(422,{'error':ERROR,'publicationUncertain':False})
    finally:smart.GATE.release()
