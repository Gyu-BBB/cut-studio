from __future__ import annotations

"""Serialize a preview snapshot as PSD v1 ordinary raster layers."""
import json
import shutil
import struct
import psd_icc
import tempfile

from psd_io import HEADER, PSD_MIME

MAX_WIDTH = 8192
MAX_PIXELS = 12_000_000
MAX_BYTES = 96 * 1024**2
MAX_META = 8192
MAX_LAYERS = 16
SIZE = struct.Struct('>I')
BLEND_KEYS = {'multiply': b'mul ', 'screen': b'scrn', 'overlay': b'over'}
OVERLAY_PIXELS=1_000_000
BLEND_ERROR = 'Editable PSD blending requires a fully opaque lower layer and a matching sRGB preview. Save composite PNG instead.'


def check_blend(mode, width, height, composite, layers):
    if type(mode) is not str or mode not in BLEND_KEYS or len(layers)!=2 or width*height>4_000_000:
        raise ValueError(BLEND_ERROR)
    if any(len(x)!=width*height*4 for x in (composite, layers[0][1], layers[1][1])):
        raise ValueError(BLEND_ERROR)
    base, upper = (rgba for _,rgba in layers)
    multiply = mode == 'multiply'
    exact_overlay=mode=='overlay'
    if exact_overlay and width*height>OVERLAY_PIXELS:raise ValueError(BLEND_ERROR)
    for i in range(0, len(composite), 4):
        if base[i+3]!=255 or composite[i+3]!=255:
            raise ValueError(BLEND_ERROR)
        a = upper[i+3]
        if exact_overlay and a!=255:raise ValueError(BLEND_ERROR)
        for j in range(i,i+3):
            b,f = base[j],upper[j]
            if exact_overlay:
                # Overlay chooses its branch from the LOWER channel;
                # 8-bit full opacity, exact nearest integer RGB.
                numerator=2*b*f if b<128 else 255*255-2*(255-b)*(255-f)
                expected=(numerator+127)//255
                if composite[j]!=expected:raise ValueError(BLEND_ERROR)
            else:
                blend = b*f if multiply else 255*(b+f)-b*f
                expected = (255*(255-a)*b+a*blend+32512)//65025
                # Preserve the legacy Multiply/Screen premultiplication tolerance.
                if abs(composite[j]-expected)>2:raise ValueError(BLEND_ERROR)



def snapshot(packet):
    if not 4 < len(packet) <= MAX_BYTES + MAX_META + 4:
        raise ValueError('PSD snapshot is incomplete or too large.')
    size = SIZE.unpack_from(packet)[0]
    if not 1 <= size <= MAX_META or size > len(packet)-4:
        raise ValueError('Invalid PSD snapshot manifest size.')
    try:
        doc = json.loads(packet[4:4+size].decode('utf-8'))
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise ValueError('Invalid PSD snapshot manifest.') from exc
    if not isinstance(doc,dict):
        raise ValueError('Invalid PSD snapshot manifest.')
    width,height,names=doc.get('width'),doc.get('height'),doc.get('names')
    if type(width) is not int or type(height) is not int or not (1<=width<=MAX_WIDTH and 1<=height<=MAX_WIDTH and width*height<=MAX_PIXELS):
        raise ValueError('PSD snapshot dimensions exceed the local limit.')
    if not isinstance(names,list) or not 1<=len(names)<=MAX_LAYERS or not all(isinstance(n,str) and len(n)<=80 for n in names):
        raise ValueError('Invalid PSD layer names or count.')
    frame=width*height*4
    image=4+size
    if (len(names)+1)*frame>MAX_BYTES or len(packet)!=image+(len(names)+1)*frame:
        raise ValueError('Incomplete PSD frame data or snapshot too large.')
    view=memoryview(packet)
    result = width,height,view[image:image+frame],[
        (name,view[image+j*frame:image+(j+1)*frame]) for j,name in enumerate(names,1)
    ]
    if 'opacities' in doc:
        opacities=doc['opacities']
        if ('upperBlend' in doc or not isinstance(opacities,list) or len(opacities)!=len(names)
            or any(type(n) is not int or not 0<=n<=255 for n in opacities)):
            raise ValueError('Invalid PSD layer opacity.')
        return (*result,None,opacities)
    if 'upperBlend' not in doc:
        return result
    if type(doc['upperBlend']) is not str or doc['upperBlend'] not in BLEND_KEYS:
        raise ValueError(BLEND_ERROR)
    return (*result,doc['upperBlend'])


def layer_bounds(rgba,width,height):
    # Crop payload to nontransparent area while preserving its original canvas coordinates.
    alpha=rgba[3::4].tobytes()
    x0=width;x1=0;y0=height;y1=0
    for y in range(height):
        start=y*width
        row=alpha[start:start+width]
        leading=width-len(row.lstrip(b'\0'))
        if leading==width:
            continue
        right=len(row.rstrip(b'\0'))
        x0=min(x0,leading);x1=max(x1,right);y0=min(y0,y);y1=y+1
    if y1==0:
        return 0,0,1,1
    return y0,x0,y1,x1


def label_bytes(name):
    name=''.join(c if c.isprintable() else ' ' for c in name).strip() or 'Visual track'
    legacy=name.encode('mac_roman','replace')[:255]
    pascal=bytes((len(legacy),))+legacy+bytes((-(1+len(legacy)))%4)
    uni=name.encode('utf-16-be')
    data=SIZE.pack(len(uni)//2)+uni
    return pascal+b'8BIMluni'+SIZE.pack(len(data))+data


def channel_rows(f,rgba,width,box,channel):
    top,left,bottom,right=box
    f.write(b'\0\0') # raw 8-bit channel
    for y in range(top,bottom):
        start=(y*width+left)*4+channel
        stop=start+(right-left)*4
        f.write(rgba[start:stop:4].tobytes())


def encode(f,width,height,composite,layers,upper_blend=None,opacities=None,*,profile=None,visibilities=None):
    """Layers are supplied bottom-to-top; enumerate and emit Photoshop's top-down order."""
    if not (1 <= len(layers) <= MAX_LAYERS):
        raise ValueError('At least one visual layer is required.')
    if (len(layers)+1)*width*height*4>MAX_BYTES:
        raise ValueError('PSD snapshot exceeds the local limit.')
    if upper_blend is not None:
        if profile != psd_icc.srgb() or profile is None:
            raise ValueError(BLEND_ERROR)
        check_blend(upper_blend,width,height,composite,layers)
    if opacities is not None and (upper_blend is not None or len(opacities)!=len(layers)
            or any(type(v) is not int or not 0<=v<=255 for v in opacities)):
        raise ValueError('Invalid PSD layer opacity.')
    if visibilities is not None and (upper_blend is not None or type(visibilities) is not list
            or len(visibilities)!=len(layers) or any(type(v) is not bool for v in visibilities)):
        raise ValueError('Invalid PSD layer visibility.')
    descriptors=[]
    channel_total=0
    for i,(name,rgba) in enumerate(reversed(layers)):
        key=BLEND_KEYS[upper_blend] if i==0 and upper_blend is not None else b'norm'
        top,left,bottom,right=box=layer_bounds(rgba,width,height)
        length=(bottom-top)*(right-left)+2
        extra=bytes(8)+label_bytes(name) # no per-layer mask, default blending ranges
        chans=b''.join(struct.pack('>hI',chan,length) for chan in (0,1,2,-1))
        opacity=opacities[-i-1] if opacities is not None else 255
        # Adobe PSD layer record flag bit 1 means hidden. No browser snapshot
        # input accepts visibility; only the explicit approved hidden export uses this.
        flag=2 if visibilities is not None and not visibilities[-i-1] else 0
        descriptor=struct.pack('>iiiiH',top,left,bottom,right,4)+chans+b'8BIM'+key+bytes((opacity,0,flag,0))+SIZE.pack(len(extra))+extra
        descriptors.append((descriptor,box,rgba))
        channel_total+=length*4
    unpadded=2+sum(len(rec) for rec,_,_ in descriptors)+channel_total
    layer_info=unpadded+(unpadded%2)
    f.write(HEADER.pack(b'8BPS',1,bytes(6),3,height,width,8,3))
    resource=psd_icc.resource_bytes(profile)
    f.write(bytes(4)+SIZE.pack(len(resource))) # no color-mode data
    f.write(resource)
    f.write(SIZE.pack(4+layer_info+4))
    f.write(SIZE.pack(layer_info))
    f.write(struct.pack('>h',len(descriptors)))
    for record,_,_ in descriptors:
        f.write(record)
    for _,box,rgba in descriptors:
        for channel in range(4):
            channel_rows(f,rgba,width,box,channel)
    if unpadded%2:
        f.write(b'\0')
    f.write(bytes(4)) # no global layer mask
    f.write(bytes(2)) # raw RGB embedded composite with editor's black canvas background
    row_bytes=width*4
    for channel in range(3):
        for y in range(height):
            off=y*row_bytes
            f.write(composite[off+channel:off+row_bytes:4].tobytes())


def dispatch(handler):
    packet=handler.data(MAX_BYTES+MAX_META+4)
    args=snapshot(packet)
    with tempfile.TemporaryFile(prefix='cut-layered-psd-') as target:
        encode(target,*args,profile=psd_icc.srgb())
        out_size=target.tell()
        target.seek(0)
        handler.send_response(200)
        handler.send_header('Content-Type',PSD_MIME)
        handler.send_header('Content-Disposition','attachment; filename="cut-studio-layers.psd"')
        handler.send_header('X-Content-Type-Options','nosniff')
        handler.send_header('Cache-Control','no-store')
        handler.send_header('Content-Length',str(out_size))
        handler.end_headers()
        shutil.copyfileobj(target,handler.wfile,length=1024*1024)
