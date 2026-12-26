"""Explicit normal raster stack with exact independent upper opacity bytes."""
import hashlib
import json
import re
import struct

import psd_bottom_first_pair as pair
import psd_bottom_first_stack as stack
import psd_smart_exact as smart
from psd_io import PSD_MIME
from psd_layers import Reader

PROFILE='bottom-first-raster-stack-opacity-v1'
FILENAME='cut-studio-bottom-first-raster-stack-opacity.psd'
require=smart.require
OPACITY_OFFSET=50  # rectangle/count 18 + four channel descriptors 24 + 8BIMnorm 8


def op_ok(op):return type(op) is int and 0<=op<=255


def compose(w,h,layers):
    stack.limits(w,h,len(layers));stack.names_ok([name for name,_,_ in layers])
    require(all(op_ok(op) for _,_,op in layers) and layers[0][2]==255)
    require(smart.alpha_profile(layers[0][1],w,h)==3)
    for _,raw,_ in layers[1:]:smart.alpha_profile(raw,w,h)
    # Normal source-over on a fully opaque backdrop in encoded RGB sample
    # space. Binary pixel alpha gates the independent 0..255 layer op.
    # Maintain the exact integer numerator/denominator through every layer;
    # only quantize once to nearest byte (odd denominator => no half ties).
    # This defines the cached preview, not a claim about host rounding.
    result=bytearray(layers[0][1]);uppers=layers[1:]
    for i in range(0,len(result),4):
        r,g,b=result[i:i+3];den=1
        for _,raw,op in uppers:
            if not op or not raw[i+3]:continue
            if op==255:r,g,b=raw[i:i+3];den=1;continue
            remain=255-op;weight=op*den
            r=r*remain+raw[i]*weight;g=g*remain+raw[i+1]*weight;b=b*remain+raw[i+2]*weight
            den*=255
        half=den//2
        result[i:i+3]=bytes(((r+half)//den,(g+half)//den,(b+half)//den))
    return bytes(result)


def record(w,h,name,op):
    require(op_ok(op))
    raw=pair.pixel_record(w,h,name)
    require(raw[OPACITY_OFFSET-8:OPACITY_OFFSET+4]==b'8BIMnorm\xff\0\0\0')
    return raw[:OPACITY_OFFSET]+bytes((op,))+raw[OPACITY_OFFSET+1:]


def write(w,h,layers):
    composite=compose(w,h,layers)
    info=struct.pack('>h',len(layers))+b''.join(record(w,h,name,op) for name,_,op in layers)
    info+=b''.join(pair.pixels(raw) for _,raw,_ in layers)
    return pair.document(w,h,info,b'',composite)


def read(data):
    w,h,n,info,global_data,preview=pair.envelope(data)
    require(n==3 and not global_data);count=info.n('h');stack.limits(w,h,count)
    rows=[]
    for _ in range(count):
        # Exact canonical existing ordinary record, with only the one
        # declared opacity byte changed. Never accept unknown extra tags.
        head=bytes(info.take(58));op=head[OPACITY_OFFSET]
        size=struct.unpack_from('>I',head,54)[0];require(0<size<=512)
        raw=head+bytes(info.take(size))
        neutral=Reader(raw[:OPACITY_OFFSET]+b'\xff'+raw[OPACITY_OFFSET+1:])
        name,_,is_smart=pair.record(neutral,w,h)
        require(not is_smart and not neutral.remaining() and raw==record(w,h,name,op));rows.append((name,op))
    layers=[(name,pair.read_pixels(info,w,h),op) for name,op in rows]
    require(info.remaining()<=1 and not any(info.take(info.remaining())))
    require(preview==pair.planar(compose(w,h,layers),3))
    return w,h,layers


def selection(req):
    require(type(req) is dict and req.keys() in ({'profile','layers'},{'profile','layers','confirmationDigest'}) and req['profile']==PROFILE)
    rows=req['layers'];require(type(rows) is list and stack.MIN_LAYERS<=len(rows)<=stack.MAX_LAYERS)
    for r in rows:
        require(type(r) is dict and r.keys()=={'assetId','name','opacityByte'} and op_ok(r['opacityByte']) and
                type(r['assetId']) is str and re.fullmatch('[0-9a-f]{32}',r['assetId']) is not None and smart.exact_label(r['name']))
    require(rows[0]['opacityByte']==255 and any(r['opacityByte']!=255 for r in rows[1:]))
    require(len({r['assetId'] for r in rows})==len(rows));stack.names_ok([r['name'] for r in rows])
    if 'confirmationDigest' in req:require(type(req['confirmationDigest']) is str and re.fullmatch('[0-9a-f]{64}',req['confirmationDigest']) is not None)
    return req


def dispatch_export(handler,read_metadata,media):
    def unique(rows):
        value=dict(rows);require(len(value)==len(rows));return value
    try:req=selection(json.loads(handler.data(4096),object_pairs_hook=unique,parse_constant=lambda _: (_ for _ in ()).throw(ValueError(PROFILE))))
    except (RecursionError,TypeError):raise ValueError(PROFILE) from None
    require(not handler.headers.get('Range') and smart.GATE.acquire(blocking=False))
    try:
        w,h,sources,bindings,unchanged=stack.snapshot(req['layers'],read_metadata,media)
        ops=[r['opacityByte'] for r in req['layers']]
        layers=[(name,raw,op) for (name,raw),op in zip(sources,ops,strict=True)]
        compose(w,h,layers)
        binding={'profile':PROFILE,'width':w,'height':h,'layers':bindings}
        digest=hashlib.sha256(json.dumps(binding,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        report={'profile':PROFILE,'width':w,'height':h,'layerCount':len(layers),'wireOrder':'bottom-to-top','visible':True,'opacityBytes':ops,'normalBlend':True,'binaryAlphaOnly':True,'previewRounding':'exact-rational-nearest-byte'}
        unchanged()
        if 'confirmationDigest' not in req:return handler.payload(409,{'digest':digest,'report':report})
        require(req['confirmationDigest']==digest)
        data=write(w,h,layers);require(read(data)==(w,h,layers));unchanged()
        handler.send_response(200);handler.safety();handler.send_header('Content-Type',PSD_MIME)
        handler.send_header('Content-Disposition','attachment; filename="'+FILENAME+'"');handler.send_header('Content-Length',str(len(data)));handler.end_headers();handler.wfile.write(data)
    finally:smart.GATE.release()
