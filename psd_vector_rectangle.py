"""One safe editable PSD vector rectangle, formal path records only.

No hidden pixels are imported: every sample outside the rectangle, including
RGB under zero alpha, must already be zero. Never unmask concealed source data.
"""
import struct
from pathlib import Path
import tempfile
import threading
import uuid
import hashlib

from psd_io import HEADER
from psd_layers import Reader,image

LIMIT=8*1024**2
DIMS=(1280,720)
UNIT=1<<24
MIN_EXTENT=UNIT//4
ERROR='Unsupported simple PSD vector rectangle or concealed pixel content.'
ACTIVE=threading.BoundedSemaphore(1)


def require(ok):
    if not ok:raise ValueError(ERROR)


def rectangle(data):
    """Adobe vmsk v3, flags 0, even/odd, initial empty, 4 corner knots."""
    r=Reader(data)
    require(r.unpack('II')==(3,0))
    require(r.unpack('H24s')==(6,bytes(24)))
    require(r.unpack('HH22s')==(8,0,bytes(22)))
    require(r.unpack('HH22s')==(0,4,bytes(22)))
    corners=[]
    for _ in range(4):
        selector,*coords=r.unpack('H6i')
        require(selector==2)
        a,b,c,d,e,f=coords
        # Native mask coordinates must correspond to exact whole document pixels.
        # 8.24 PSD coordinates can represent many more edges than a quarter grid;
        # refuse subpixel geometry rather than round a potentially different mask.
        w,h=DIMS
        require((a,b)==(c,d)==(e,f) and 0<=c<=UNIT and 0<=d<=UNIT and
                (d*w)%UNIT==0 and (c*h)%UNIT==0)
        corners.append((d,c))
    require(not r.remaining())
    xs=sorted({x for x,_ in corners});ys=sorted({y for _,y in corners})
    require(len(xs)==len(ys)==2 and len(set(corners))==4 and
            set(corners)=={(x,y) for x in xs for y in ys})
    require(all((x0==x1) != (y0==y1) for (x0,y0),(x1,y1) in zip(corners,corners[1:]+corners[:1])))
    require(xs[1]-xs[0]>=MIN_EXTENT and ys[1]-ys[0]>=MIN_EXTENT)
    return xs[0],ys[0],xs[1],ys[1]


def read(data,project_size):
    require(type(data) is bytes and 0<len(data)<=LIMIT)
    require(project_size==DIMS)
    w,h=DIMS;pixels=w*h
    root=Reader(data)
    require(HEADER.unpack(root.take(HEADER.size))==(b'8BPS',1,bytes(6),3,h,w,8,3))
    require(not root.section().remaining() and not root.section().remaining())
    layer=root.section();info=layer.section()
    require(not layer.section().remaining() and not layer.remaining() and info.n('h')==1)
    require(info.unpack('iiiiH')==(0,0,h,w,4))
    channels=[info.unpack('hI') for _ in range(4)]
    require({k for k,_ in channels}=={-1,0,1,2} and all(n==pixels+2 for _,n in channels))
    require(info.unpack('4s4sBBBB')==(b'8BIM',b'norm',255,0,0,0))
    extra=info.section()
    require(not extra.section().remaining() and not extra.section().remaining())
    n=extra.n('B')
    # The label is not imported; it is not a file path or instruction.
    require(0<n<=64)
    extra.take(n)
    require(not any(extra.take((-(n+1))%4)))
    signature,key,size=extra.unpack('4s4sI')
    require((signature,key)==(b'8BIM',b'vmsk') and size==8+7*26)
    x0,y0,x1,y1=rectangle(extra.take(size))
    require(not any(extra.take(size%2)) and not extra.remaining())
    planes={}
    for k,n in channels:
        row=info.take(n)
        require(bytes(row[:2])==bytes(2))
        planes[k]=bytes(row[2:])
    require(info.remaining()<=1 and not any(info.take(info.remaining())))
    # Full opaque synthetic rectangle inside, no concealed or partially hidden
    # pixels anywhere else. This avoids exposing data through mask edits.
    l,t,r,b=x0*w//UNIT,y0*h//UNIT,x1*w//UNIT,y1*h//UNIT
    expected_alpha=(bytes(w)*t+(bytes(l)+bytes([255])*(r-l)+bytes(w-r))*(b-t)+bytes(w)*(h-b))
    require(planes[-1]==expected_alpha)
    for k in range(3):
        color=planes[k]
        require(not any(color[:t*w]) and not any(color[b*w:]))
        require(all(not any(color[y*w:y*w+l]) and not any(color[y*w+r:(y+1)*w]) for y in range(t,b)))
    # RAW merged RGB over black is independent evidence of the declared
    # rectangle's visible raster. No other resource or alternate layer data.
    require(root.n('H')==0 and root.remaining()==3*pixels)
    require(all(bytes(root.take(pixels))==planes[k] for k in range(3)))
    mask=dict(maskShape='rectangle',maskX=(x0+x1)/(2*UNIT),maskY=(y0+y1)/(2*UNIT),
              maskWidth=(x1-x0)/UNIT,maskHeight=(y1-y0)/UNIT,maskFeather=0,maskInvert=False)
    return mask,planes


def dispatch(handler,store_media):
    if not ACTIVE.acquire(blocking=False):
        return handler.payload(429,{'error':ERROR})
    try:
        try:
            require(handler.headers.get('X-PSD-Max-Layers','').isdigit() and int(handler.headers['X-PSD-Max-Layers'])>=1)
            require(not handler.headers.get('Range'))
            project_size=(int(handler.headers.get('X-PSD-Project-Width','0')),int(handler.headers.get('X-PSD-Project-Height','0')))
            body=handler.data(LIMIT)
            mask,planes=read(body,project_size)
            digest=hashlib.sha256(body).hexdigest()
            if handler.headers.get('X-PSD-Confirm-Loss')!='1':
                return handler.payload(409,{'digest':digest,'report':{'mode':'RGB','depth':8,'width':DIMS[0],'height':DIMS[1],
                    'layerCount':1,'issues':[{'code':'vector_rectangle_ready','level':'notice'}]}})
            require(handler.headers.get('X-PSD-Vector-Digest')==digest)
        except (ValueError,TypeError,KeyError,struct.error,OSError):
            return handler.payload(422,{'error':ERROR,'report':{'issues':[{'code':'vector_rectangle_block','level':'block'}]}})
        with tempfile.TemporaryDirectory(prefix='cut-psd-vector-') as temp:
            png=Path(temp)/'visible-rectangle.png'
            name='Vector rectangle'
            image(png,*DIMS,{'bounds':(0,0,*DIMS),'opacity':255},planes)
            asset=store_media(png,uuid.uuid4().hex,name+'.png')
            return handler.payload(201,{'layers':[{'name':name,'visible':True,'opacity':1,'asset':asset,'nativeMask':mask}],
                                        'mode':'vector-rectangle'})
    finally:ACTIVE.release()
