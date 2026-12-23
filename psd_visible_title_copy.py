"""Opt-in literal title copy from one visible, synthetic, plain TySh layer.

Official PSD TySh + descriptor framing only. A tiny independently recognizable
bitmap glyph profile binds literal to visible pixels; no EngineData, styles,
hidden layer or Unicode metadata guessing. Native typography is new, not PSD.
"""
import base64
import hashlib
from pathlib import Path
import re
import struct
import tempfile
import threading
import uuid

from psd_io import HEADER
from psd_layers import Reader, image

DIMS=(1280,720)
LIMIT=8*1024**2
ERROR='Unsupported visible plain PSD text profile.'
ACTIVE=threading.BoundedSemaphore(1)
GLYPHS={
    'C':('01110','10001','10000','10000','10000','10001','01110'),
    'U':('10001','10001','10001','10001','10001','10001','01110'),
    'T':('11111','00100','00100','00100','00100','00100','00100'),
}

def require(ok):
    if not ok:raise ValueError(ERROR)

def literal(tag):
    r=Reader(tag)
    require(r.unpack('H6dHI')==(1,1.,0.,0.,1.,0.,0.,50,16))
    require(r.n('I')==0) # empty descriptor class name
    require(r.n('I')==0 and bytes(r.take(4))==b'TxLr' and r.n('I')==1)
    require(r.n('I')==0 and bytes(r.take(8))==b'Txt TEXT')
    n=r.n('I')
    require(1<=n<=4)
    s=bytes(r.take(2*n)).decode('utf-16-be')
    require(re.fullmatch(r'[CUT]{1,4}',s) is not None)
    # No warp properties, no EngineData, no additional private strings.
    require(r.unpack('HI')==(1,16))
    require(r.n('I')==0 and r.n('I')==0 and bytes(r.take(4))==b'warp' and r.n('I')==0)
    require(r.unpack('4d')==(0.,0.,1280.,720.) and not r.remaining())
    return s

def visible_bitmap(text):
    w,h=DIMS
    pixels=bytearray(w*h)
    for i,char in enumerate(text):
        for y,row in enumerate(GLYPHS[char]):
            for x,bit in enumerate(row):
                if bit=='1':
                    left=100+(i*6+x)*12
                    for yy in range(100+y*12,100+(y+1)*12):
                        pos=yy*w+left
                        pixels[pos:pos+12]=bytes([255])*12
    return bytes(pixels)

def read(data,project_size):
    require(type(data) is bytes and 0<len(data)<=LIMIT and project_size==DIMS)
    w,h=DIMS;p=w*h
    root=Reader(data)
    require(HEADER.unpack(root.take(HEADER.size))==(b'8BPS',1,bytes(6),3,h,w,8,3))
    require(not root.section().remaining() and not root.section().remaining())
    layer=root.section();info=layer.section()
    require(not layer.section().remaining() and not layer.remaining() and info.n('h')==1)
    require(info.unpack('iiiiH')==(0,0,h,w,4))
    channels=[info.unpack('hI') for _ in range(4)]
    require({k for k,_ in channels}=={-1,0,1,2} and all(n==p+2 for _,n in channels))
    require(info.unpack('4s4sBBBB')==(b'8BIM',b'norm',255,0,0,0))
    extra=info.section()
    require(not extra.section().remaining() and not extra.section().remaining())
    n=extra.n('B')
    require(0<n<=64);extra.take(n)
    require(not any(extra.take((-(n+1))%4)))
    sig,key,size=extra.unpack('4s4sI')
    require((sig,key)==(b'8BIM',b'TySh') and 0<size<=512)
    title=literal(extra.take(size))
    require(not any(extra.take(size%2)) and not extra.remaining())
    planes={}
    for k,n in channels:
        require(info.n('H')==0);planes[k]=bytes(info.take(n-2))
    require(info.remaining()<=1 and not any(info.take(info.remaining())))
    expected=visible_bitmap(title)
    require(all(planes[k]==expected for k in (-1,0,1,2)))
    require(root.n('H')==0 and root.remaining()==3*p)
    require(all(bytes(root.take(p))==planes[k] for k in range(3)))
    return title,planes

def dispatch(handler,store_media):
    if not ACTIVE.acquire(blocking=False):return handler.payload(429,{'error':ERROR})
    try:
        try:
            require(handler.headers.get('X-PSD-Max-Layers','').isdigit() and int(handler.headers['X-PSD-Max-Layers'])>=2)
            require(not handler.headers.get('Range'))
            size=(int(handler.headers.get('X-PSD-Project-Width','0')),int(handler.headers.get('X-PSD-Project-Height','0')))
            body=handler.data(LIMIT);title,planes=read(body,size)
            digest=hashlib.sha256(body).hexdigest()
            consent=handler.headers.get('X-PSD-Confirm-Loss')
            require(consent in (None,'1'))
            if consent:require(handler.headers.get('X-PSD-Title-Digest')==digest)
        except (ValueError,TypeError,KeyError,struct.error,OSError):
            return handler.payload(422,{'error':ERROR,'report':{'issues':[{'code':'visible_title_block','level':'block'}]}})
        with tempfile.TemporaryDirectory(prefix='cut-title-copy-') as temp:
            png=Path(temp)/'visible-title.png'
            image(png,*DIMS,{'bounds':(0,0,*DIMS),'opacity':255},planes)
            if not consent:
                return handler.payload(409,{'digest':digest,'report':{'mode':'RGB','depth':8,'width':DIMS[0],'height':DIMS[1],
                    'layerCount':1,'titleCandidate':title,'titlePreview':base64.b64encode(png.read_bytes()).decode('ascii'),
                    'issues':[{'code':'visible_title_ready','level':'notice'}]}})
            asset=store_media(png,uuid.uuid4().hex,'Visible source raster.png')
            return handler.payload(201,{'layers':[{'name':'Visible source raster','visible':True,'opacity':1,'asset':asset,'nativeTitleCopy':title}], 'mode':'visible-title-copy'})
    finally:ACTIVE.release()
