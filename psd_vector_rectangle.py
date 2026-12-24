"""One safe editable PSD vector rectangle, formal path records only.

No hidden pixels are imported: every sample outside the rectangle, including
RGB under zero alpha, must already be zero. Never unmask concealed source data.
"""
import json
import os
import struct
from pathlib import Path
import tempfile
import threading
import uuid
import hashlib

from psd_io import HEADER
from psd_layers import Reader,image

LIMIT=8*1024**2 # existing exact approved MCP one-layer scope
NATIVE_LIMIT=12*1024**2 # explicit native-only optional solid RGB base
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


def _background_mode(base,l,t,r,b):
    """No detailed concealed samples: a flat, visible-adjacent patch only."""
    w,h=DIMS;pixels=w*h
    require(base[-1]==bytes([255])*pixels)
    if all(base[k]==base[k][:1]*pixels for k in range(3)):
        return 'solid'
    # The complete hidden rectangle plus its available immediate perimeter
    # must have the very same RGB value. This excludes both hidden detail
    # and an unrelated hidden constant color. The wider visible exterior
    # can contain arbitrary RGB variation. No pixel is inferred or changed.
    require(l>0 or t>0 or r<w or b<h)
    x0,x1=max(0,l-1),min(w,r+1);y0,y1=max(0,t-1),min(h,b+1)
    for k in range(3):
        plane=base[k];sample=plane[t*w+l:t*w+l+1]
        expected=sample*(x1-x0)
        require(all(plane[y*w+x0:y*w+x1]==expected for y in range(y0,y1)))
    return 'raster'


def _read(data,project_size,*,native_pair=False):
    require(type(data) is bytes and 0<len(data)<=(NATIVE_LIMIT if native_pair else LIMIT))
    require(project_size==DIMS)
    w,h=DIMS;pixels=w*h
    root=Reader(data)
    require(HEADER.unpack(root.take(HEADER.size))==(b'8BPS',1,bytes(6),3,h,w,8,3))
    require(not root.section().remaining() and not root.section().remaining())
    layer=root.section();info=layer.section()
    require(not layer.section().remaining() and not layer.remaining())
    count=info.n('h')
    require(count in ((1,2) if native_pair else (1,)))
    records=[]
    for i in range(count):
        top,left,bottom,right,nch=info.unpack('iiiiH')
        bounds=(top,left,bottom,right)
        full=(0,0,h,w)
        require(nch==4 and 0<=top<bottom<=h and 0<=left<right<=w)
        if i or not native_pair:require(bounds==full)
        area=(bottom-top)*(right-left)
        channels=[info.unpack('hI') for _ in range(4)]
        require({k for k,_ in channels}=={-1,0,1,2} and all(n==area+2 for _,n in channels))
        require(info.unpack('4s4sBBBB')==(b'8BIM',b'norm',255,0,0,0))
        extra=info.section()
        require(not extra.section().remaining() and not extra.section().remaining())
        n=extra.n('B')
        # Labels remain generic, never used as paths or interpreted as instructions.
        require(0<n<=64)
        extra.take(n)
        require(not any(extra.take((-(n+1))%4)))
        if i==0:
            signature,key,size=extra.unpack('4s4sI')
            require((signature,key)==(b'8BIM',b'vmsk') and size==8+7*26)
            x0,y0,x1,y1=rectangle(extra.take(size))
            require(not any(extra.take(size%2)))
            tight=(y0*h//UNIT,x0*w//UNIT,y1*h//UNIT,x1*w//UNIT)
            # Outside whole-canvas records, allow only a native top record
            # whose raster bounds exactly equal the vector's document bounds.
            # No invisible raster sample can exist outside this rectangle.
            require(bounds==full or (native_pair and bounds==tight))
        require(not extra.remaining())
        records.append((bounds,channels))
    decoded=[]
    for (top,left,bottom,right),channels in records:
        planes={}
        for k,n in channels:
            row=info.take(n)
            require(bytes(row[:2])==bytes(2))
            samples=bytes(row[2:])
            if (top,left,bottom,right)!=(0,0,h,w):
                # Re-expand to document size with zero outside the original
                # raster, preserving row-major channel values and positions.
                pitch=right-left
                plane=bytearray(pixels)
                for y in range(top,bottom):
                    offset=(y-top)*pitch
                    plane[y*w+left:y*w+right]=samples[offset:offset+pitch]
                samples=bytes(plane)
            planes[k]=samples
        decoded.append(planes)
    require(info.remaining()<=1 and not any(info.take(info.remaining())))
    planes=decoded[0]
    # Full opaque rectangle inside, no concealed channel samples elsewhere.
    l,t,r,b=x0*w//UNIT,y0*h//UNIT,x1*w//UNIT,y1*h//UNIT
    expected_alpha=(bytes(w)*t+(bytes(l)+bytes([255])*(r-l)+bytes(w-r))*(b-t)+bytes(w)*(h-b))
    require(planes[-1]==expected_alpha)
    for k in range(3):
        color=planes[k]
        require(not any(color[:t*w]) and not any(color[b*w:]))
        require(all(not any(color[y*w:y*w+l]) and not any(color[y*w+r:(y+1)*w]) for y in range(t,b)))
    require(root.n('H')==0 and root.remaining()==3*pixels)
    # Preserve the existing uniform background scope and admit varying
    # visible exterior only if the hidden patch and adjoining RGB agree.
    # Reconstruct the exact raw merged RGB independently.
    base=decoded[1] if count==2 else None
    base_mode=None
    if base is None:
        require(all(bytes(root.take(pixels))==planes[k] for k in range(3)))
    else:
        base_mode=_background_mode(base,l,t,r,b)
        for k in range(3):
            expected=bytearray(base[k])
            for y in range(t,b):
                start=y*w+l;end=y*w+r
                expected[start:end]=planes[k][start:end]
            require(bytes(root.take(pixels))==expected)
    mask=dict(maskShape='rectangle',maskX=(x0+x1)/(2*UNIT),maskY=(y0+y1)/(2*UNIT),
              maskWidth=(x1-x0)/UNIT,maskHeight=(y1-y0)/UNIT,maskFeather=0,maskInvert=False)
    return mask,planes,base,base_mode


def read(data,project_size):
    """Exact existing one-layer API (including approved MCP)."""
    mask,planes,_,_=_read(data,project_size)
    return mask,planes


def read_native(data,project_size):
    """Native UI only: full/tight rectangle, optionally on a safe opaque raster."""
    mask,overlay,base,base_mode=_read(data,project_size,native_pair=True)
    name='Solid raster background' if base_mode=='solid' else 'Raster background'
    rows=[{'name':name,'planes':base}] if base is not None else []
    rows.append({'name':'Vector rectangle','planes':overlay,'nativeMask':mask})
    return rows


def register_native(rows,store_media,media):
    # Stage the complete group in the destination filesystem before linking
    # any new file into Media. Failure/collision cannot publish half a pair.
    with tempfile.TemporaryDirectory(prefix='cut-psd-vector-',dir=media.parent) as temp:
        directory=Path(temp)
        stage=directory/'stage';stage.mkdir(mode=0o700)
        response=[];files=[]
        for index,row in enumerate(rows):
            png=directory/(str(index)+'.png')
            name=row['name']
            image(png,*DIMS,{'bounds':(0,0,*DIMS),'opacity':255},row['planes'])
            ident=uuid.uuid4().hex
            asset=store_media(png,ident,name+'.png',media_dir=stage,source_ext='.png',
                              preview_timeout=8,private_png_import=True)
            require(type(asset) is dict and asset.get('id')==ident and asset.get('type')=='image'
                    and asset.get('hasAudio') is False and (asset.get('width'),asset.get('height'))==DIMS
                    and asset.get('url')=='/media/'+ident and not (set(asset)&{'previewFilename','previewUrl'}))
            new_png,new_meta=stage/(ident+'.png'),stage/(ident+'.json')
            require(new_png.is_file() and not new_png.is_symlink() and new_meta.is_file() and not new_meta.is_symlink()
                    and new_png.stat().st_size==png.stat().st_size and new_png.read_bytes()==png.read_bytes()
                    and 0<new_meta.stat().st_size<=64*1024)
            meta=json.loads(new_meta.read_text())
            require(type(meta) is dict and meta.get('filename')==new_png.name and
                    all(meta.get(k)==asset.get(k) for k in ('id','type','hasAudio','width','height','url'))
                    and not (set(meta)&{'previewFilename','previewUrl'}))
            files.extend((new_png.name,new_meta.name))
            response.append({'name':name,'visible':True,'opacity':1,'asset':asset,
                             **({'nativeMask':row['nativeMask']} if 'nativeMask' in row else {})})
        require({p.name for p in stage.iterdir()}==set(files) and all(
            (stage/name).is_file() and not (stage/name).is_symlink() for name in files))
        linked=[]
        try:
            for name in files:
                destination=media/name
                os.link(stage/name,destination)
                linked.append(destination)
        except OSError:
            for path in linked:path.unlink(missing_ok=True)
            raise ValueError(ERROR) from None
    return response

def dispatch(handler,store_media,media):
    if not ACTIVE.acquire(blocking=False):
        return handler.payload(429,{'error':ERROR})
    try:
        try:
            require(handler.headers.get('X-PSD-Max-Layers','').isdigit())
            capacity=int(handler.headers['X-PSD-Max-Layers'])
            require(1<=capacity<=16 and not handler.headers.get('Range'))
            project_size=(int(handler.headers.get('X-PSD-Project-Width','0')),int(handler.headers.get('X-PSD-Project-Height','0')))
            body=handler.data(NATIVE_LIMIT)
            rows=read_native(body,project_size)
            require(len(rows)<=capacity)
            digest=hashlib.sha256(body).hexdigest()
            if handler.headers.get('X-PSD-Confirm-Loss')!='1':
                code=('vector_rectangle_ready' if len(rows)==1 else
                      'vector_rectangle_pair_ready' if rows[0]['name']=='Solid raster background' else
                      'vector_rectangle_raster_base_ready')
                return handler.payload(409,{'digest':digest,'report':{'mode':'RGB','depth':8,'width':DIMS[0],'height':DIMS[1],
                    'layerCount':len(rows),'issues':[{'code':code,'level':'notice'}]}})
            require(handler.headers.get('X-PSD-Vector-Digest')==digest)
            layers=register_native(rows,store_media,media)
        except (ValueError,TypeError,KeyError,struct.error,OSError,UnicodeError):
            return handler.payload(422,{'error':ERROR,'report':{'issues':[{'code':'vector_rectangle_block','level':'block'}]}})
        return handler.payload(201,{'layers':layers,'mode':'vector-rectangle'})
    finally:ACTIVE.release()
