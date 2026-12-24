from __future__ import annotations

"""Bounded 8-bit RGB raster-layer reader for version-1 PSD files."""
import struct
import tempfile
import uuid
import zlib
from pathlib import Path
import psd_icc

from psd_io import MAX_PSD, HEADER, inspect_psd

MAX_LAYERS = 16
MAX_RENDERED_PIXELS = 36_000_000
MAX_LAYER_PIXELS = 12_000_000
MAX_CANVAS_PIXELS = 12_000_000
MAX_EDITABLE_MASK_PIXELS = 4_000_000
META_KEYS = {
    b'luni', b'lyid', b'lyvr', b'lnsr', b'lspf', b'lclr', b'shmd',
    b'fxrp', b'clbl', b'infx', b'knko', b'tsly', b'lmgm', b'vmgm',
}
DEFAULT_RANGE = bytes((0, 0, 255, 255, 0, 0, 255, 255))


class Reader:
    def __init__(self, data):
        self.d = memoryview(data)
        self.i = 0

    def remaining(self):
        return len(self.d)-self.i

    def take(self, n):
        if n < 0 or n > self.remaining():
            raise ValueError('The PSD layer section is incomplete.')
        i = self.i
        self.i += n
        return self.d[i:self.i]

    def unpack(self, fmt):
        form = struct.Struct('>'+fmt)
        return form.unpack(self.take(form.size))

    def n(self, fmt):
        return self.unpack(fmt)[0]

    def section(self):
        return Reader(self.take(self.n('I')))


def clean_name(s, default, limit=65):
    s = ''.join(c if c.isprintable() else ' ' for c in s).strip()
    return s[:limit] or default


def simple_raster_mask(mask, bounds, width, height, ids):
    # Adobe PSD fixed 20-byte form, absolute integer document coordinates,
    # each -2 row is the mask's own width (not the owning layer's width).
    if mask.remaining()!=20 or -2 not in ids or -3 in ids:
        return None
    mt,ml,mb,mr,default,flags,pad=mask.unpack('iiiiBBH')
    if (bounds!=(0,0,height,width) or not (0<=ml<mr<=width and 0<=mt<mb<=height)
        or default not in (0,255) or flags or pad or width*height>MAX_EDITABLE_MASK_PIXELS):
        return None
    return (ml,mt,mr-ml,mb-mt,default)


def canvas_mask(mask, pixels, width, height):
    left,top,w,h,default=mask
    if (left,top,w,h)==(0,0,width,height):
        return pixels
    alpha=bytearray(bytes((default,))*(width*height))
    for y in range(h):
        dst=(y+top)*width+left
        alpha[dst:dst+w]=pixels[y*w:(y+1)*w]
    return alpha


def decode_name(extra, default, only_name=False):
    ranges = extra.take(extra.n('I'))
    if len(ranges) and (only_name or len(ranges)>40 or bytes(ranges) != DEFAULT_RANGE * (len(ranges)//8)):
        raise ValueError('Custom Photoshop blending ranges are unsupported in layer import.')
    size = extra.n('B')
    name = bytes(extra.take(size)).decode('mac_roman', 'replace')
    extra.take((-(size+1))%4)
    while extra.remaining():
        if extra.remaining() < 12:
            if any(extra.take(extra.remaining())):
                raise ValueError('Invalid Photoshop layer metadata.')
            break
        sig, key, payload_len = extra.unpack('4s4sI')
        if sig != b'8BIM' or key not in ({b'luni'} if only_name else META_KEYS):
            raise ValueError('Photoshop text, groups, effects and smart objects are unsupported in layer import.')
        payload = extra.take(payload_len)
        extra.take(payload_len%2)
        if key == b'luni':
            uni = Reader(payload)
            count = uni.n('I')
            if count > 8192:
                raise ValueError('A Photoshop layer name exceeds the import limit.')
            name = bytes(uni.take(count*2)).decode('utf-16-be','replace').rstrip('\x00')
    return clean_name(name, default, 80 if only_name else 65)


def metadata(data, max_layers, allow_mask=False, *, blend_pair=False, private_raw=False):
    width,height = inspect_psd(data)
    if width*height > MAX_CANVAS_PIXELS:
        raise ValueError('The PSD canvas is too large for pixel-layer import.')
    _,_,_,_,_,_,depth,mode=HEADER.unpack_from(data)
    if depth != 8 or mode != 3:
        raise ValueError('Pixel-layer import supports Photoshop RGB, 8 bits/channel only.')
    root = Reader(data)
    root.take(HEADER.size)
    color = root.section()
    resources = root.section()  # never open references
    if blend_pair:
        profile = psd_icc.srgb()
        if (width*height>4_000_000 or not profile or bytes(resources.d)!=psd_icc.resource_bytes(profile)
            or color.remaining() or HEADER.unpack_from(data)[3]!=3):
            raise ValueError('Only the native RGB8 sRGB PSD blend profile is supported.')

    if private_raw and (allow_mask or blend_pair or color.remaining() or resources.remaining()
        or HEADER.unpack_from(data)[3]!=3 or width>320 or height>180 or width*9!=height*16):
        raise ValueError('Unsupported private PSD raster profile.')
    layer_mask=root.section()
    info=layer_mask.section()
    count_raw=info.n('h')
    count=abs(count_raw)
    if private_raw and (not 1<=count_raw<=2 or layer_mask.n('I')!=0 or layer_mask.remaining()
        or root.n('H')!=0 or root.remaining()!=width*height*3):
        raise ValueError('Private PSD must have plain layers and a raw embedded RGB composite.')
    if blend_pair and (count!=2 or layer_mask.n('I')!=0 or layer_mask.remaining()):
        raise ValueError('Only two ordinary raster layers with no global mask are supported.')
    masked_count=0
    if not count:
        raise ValueError('No PSD pixel layers were found. Use composite import for flattened PSDs.')
    if count>max_layers or count*width*height>MAX_RENDERED_PIXELS:
        raise ValueError('The PSD layers exceed this project or renderer capacity.')
    records=[]
    area_total=0
    for i in range(count):
        top,left,bottom,right,nc=info.unpack('iiiiH')
        w,h=right-left,bottom-top
        area_total+=w*h
        if not (0<w<=8192 and 0<h<=8192 and w*h<=MAX_LAYER_PIXELS and area_total<=MAX_RENDERED_PIXELS):
            raise ValueError('Invalid or oversized PSD pixel layer.')
        if not 3 <= nc <= (5 if allow_mask else 4):
            raise ValueError('Unsupported PSD raster channel layout.')
        channels=[info.unpack('hI') for _ in range(nc)]
        ids={k for k,_ in channels}
        mask_channel=-2 in ids
        if len(ids)!=nc or ids-({-2} if allow_mask else set()) not in ({0,1,2},{-1,0,1,2}):
            raise ValueError('Only RGB pixel channels with optional transparency are supported.')
        sig, blend, opacity, clipping, flags, pad=info.unpack('4s4sBBBB')
        if private_raw and (flags not in (0,2) or not (0<=top<bottom<=height and 0<=left<right<=width)
                            or any(n!=w*h+2 for _,n in channels)):
            raise ValueError('Unsupported private PSD raster record.')
        supported = ((b'mul ',b'scrn') if allow_mask else (b'mul ',b'scrn',b'over')) if blend_pair and i==0 else (b'norm',)
        if blend_pair and blend==b'over' and (count_raw!=2 or width*height>1_000_000 or (top,left,bottom,right)!=(0,0,height,width)):
            raise ValueError('Overlay PSD requires a fully opaque whole-canvas raster pair.')
        if blend_pair:
            combo=allow_mask and i==0
            if (flags or nc!=(5 if combo else 4) or (not combo and opacity!=255)
                    or (top<0 or left<0 or bottom>height or right>width)
                    or ((i==1 or combo) and (top,left,bottom,right)!=(0,0,height,width))):
                raise ValueError('Unsupported PSD blend layer geometry, visibility or opacity.')
        if (sig,clipping,pad)!=(b'8BIM',0,0) or blend not in supported or (flags & 24)==24:
            raise ValueError('This Photoshop blend mode or clipping configuration is unsupported.')
        extra=info.section();mask=extra.section()
        placement=None
        if mask.remaining() or mask_channel:
            if not allow_mask or not (placement:=simple_raster_mask(mask,(top,left,bottom,right),width,height,ids)):
                raise ValueError('Unsupported PSD layer mask.')
            if blend_pair and (i!=0 or placement!=(0,0,width,height,0)):
                raise ValueError('A combined blend requires a full-canvas absolute user mask.')
            masked_count+=1
        name=decode_name(extra, f'Layer {i+1}', only_name=blend_pair or private_raw)
        records.append({'name':name,'visible':not flags&2,'bounds':(left,top,w,h),'opacity':opacity,'channels':channels,'mask':placement})
        if blend_pair:
            records[-1]['blendMode'] = {b'mul ':'multiply',b'scrn':'screen',b'over':'overlay',b'norm':'normal'}[blend]
    if private_raw:
        check=Reader(info.d[info.i:])
        for rec in records:
            for _,n in rec['channels']:
                if bytes(check.take(n)[:2])!=bytes(2):raise ValueError('Only raw private layer channels are supported.')
        if check.remaining()>1 or any(check.take(check.remaining())):
            raise ValueError('Unexpected private PSD raster data.')
    if allow_mask and (masked_count!=1 or count+1>max_layers or (count+1)*width*height>MAX_RENDERED_PIXELS):
        raise ValueError('This editable PSD import needs exactly one simple mask and room for its matte track.')
    return (width,height,records,info,root) if blend_pair else (width,height,records,info)


def packbits(data, width):
    out=bytearray()
    i=0
    while i<len(data):
        n=data[i]
        i+=1
        if n<=127:
            k=n+1
            if i+k>len(data) or len(out)+k>width:
                raise ValueError('Corrupt Photoshop RLE data.')
            out.extend(data[i:i+k])
            i+=k
        elif n!=128:
            k=257-n
            if i>=len(data) or len(out)+k>width:
                raise ValueError('Corrupt Photoshop RLE run.')
            out.extend(bytes((data[i],))*k)
            i+=1
    if len(out)!=width:
        raise ValueError('Incomplete Photoshop RLE row.')
    return out


def decode_channel(data,w,h):
    r=Reader(data)
    compression=r.n('H')
    size=w*h
    if compression==0:
        result=r.take(size)
        if r.remaining():
            raise ValueError('Invalid raw Photoshop channel length.')
        return result
    if compression==1:
        rows=r.unpack(f'{h}H')
        result=bytearray(size)
        for y,n in enumerate(rows):
            result[y*w:(y+1)*w]=packbits(r.take(n),w)
        if r.remaining():
            raise ValueError('Invalid Photoshop RLE channel length.')
        return result
    if compression in (2,3):
        z=zlib.decompressobj()
        try:
            buf=z.decompress(r.take(r.remaining()),size+1)
        except zlib.error as err:
            raise ValueError('Invalid compressed Photoshop channel.') from err
        if len(buf)!=size or not z.eof or z.unconsumed_tail or z.unused_data:
            raise ValueError('Invalid Photoshop ZIP channel length.')
        if compression==2:
            return buf
        result=bytearray(buf)
        for y in range(h):
            idx=y*w
            total=result[idx]
            for x in range(idx+1,idx+w):
                total=(total+result[x])&255
                result[x]=total
        return result
    raise ValueError('Unsupported Photoshop raster compression.')


def chunk(f, name, data):
    f.write(struct.pack('>I',len(data)))
    f.write(name)
    f.write(data)
    f.write(struct.pack('>I',zlib.crc32(data,zlib.crc32(name))))


def image(path, width, height, record, channels, profile=None):
    left,top,w,h=record['bounds']
    x0,x1=max(0,left),min(width,left+w)
    alpha=channels.get(-1)
    opacity=record['opacity']
    opacity_lut=bytes(round(i*opacity/255) for i in range(256)) if opacity!=255 else None
    empty=bytes(width*4+1)
    with path.open('xb') as file:
        file.write(b'\x89PNG\r\n\x1a\n')
        chunk(file,b'IHDR',struct.pack('>IIBBBBB',width,height,8,6,0,0,0))
        if profile:chunk(file,b'iCCP',psd_icc.png_profile_payload(profile))
        compressor=zlib.compressobj(3)
        for y in range(height):
            row=empty
            if top<=y<top+h and x1>x0:
                begin=(y-top)*w+x0-left
                end=begin+x1-x0
                row=bytearray(empty)
                for c in range(3):
                    row[1+4*x0+c:1+4*x1+c:4]=channels[c][begin:end]
                a=bytes(alpha[begin:end]) if alpha is not None else bytes((255,))*(x1-x0)
                if opacity_lut:
                    a=a.translate(opacity_lut)
                row[4+4*x0:4+4*x1:4]=a
            package=compressor.compress(row)
            if package:
                chunk(file,b'IDAT',package)
        chunk(file,b'IDAT',compressor.flush())
        chunk(file,b'IEND',b'')


def rasterize(data, directory, max_layers, profile=None, *, allow_mask=False, preserve_opacity=False, private_raw=False):
    w,h,records,reader=metadata(data,max_layers,allow_mask,private_raw=private_raw)
    for i,record in enumerate(records):
        _,_,lw,lh=record['bounds']
        placement=record['mask']
        channels={k:decode_channel(reader.take(n),*(placement[2:4] if k==-2 else (lw,lh))) for k,n in record['channels']}
        path=directory/f'layer-{i}.png'
        image(path,w,h,dict(record,opacity=255) if preserve_opacity else record,channels,profile)
        record['path']=path
        if record['mask']:
            target=directory/f'mask-{i}.png'
            zeros=bytes(w*h)
            image(target,w,h,{'bounds':(0,0,w,h),'opacity':255},{0:zeros,1:zeros,2:zeros,-1:canvas_mask(placement,channels[-2],w,h)})
            record['mask_path']=target
    if reader.remaining()>1 or any(reader.take(reader.remaining())):
        raise ValueError('Unexpected data at the end of the Photoshop layer section.')
    return list(reversed(records)) # PSD records are top-down; editor composites bottom-up.


def dispatch(handler, store_media, *, allow_mask=False):
    capacity=int(handler.headers.get('X-PSD-Max-Layers',str(MAX_LAYERS)))
    if capacity<1:
        raise ValueError('No room to add PSD layers to the project.')
    body=handler.data(MAX_PSD)
    from psd_report import inspect, blocked
    report=inspect(body,min(capacity,MAX_LAYERS),allow_mask=allow_mask)
    if allow_mask and (str(report.get('width'))!=handler.headers.get('X-PSD-Project-Width')
                       or str(report.get('height'))!=handler.headers.get('X-PSD-Project-Height')):
        report['issues'].append({'code':'mask_canvas','level':'block'})
    if blocked(report):
        return handler.payload(422,{'error':'This PSD cannot be imported as separate pixel layers.','report':report})
    if report['issues'] and handler.headers.get('X-PSD-Confirm-Loss')!='1':
        return handler.payload(409,{'error':'Review the PSD import notices before continuing.','report':report})
    with tempfile.TemporaryDirectory(prefix='cut-psd-layers-') as tmp:
        try:
            profile=psd_icc.srgb() if report.get('iccProfile',{}).get('state')=='srgb' else None
            records=rasterize(body,Path(tmp),min(capacity,MAX_LAYERS),profile,allow_mask=allow_mask,preserve_opacity=not allow_mask)
        except ValueError:
            report['issues'].append({'code':'raster_data','level':'block'})
            return handler.payload(422,{'error':'The PSD pixel data could not be decoded.','report':report})
        layers=[]
        for record in records:
            name=record['name']
            asset=store_media(record['path'],uuid.uuid4().hex,name+'.png')
            layer={'name':name,'visible':record['visible'],'asset':asset}
            if not allow_mask and record['opacity']!=255:
                layer['opacity']=record['opacity']/255
            if record.get('mask_path'):
                layer['matteAsset']=store_media(record['mask_path'],uuid.uuid4().hex,name+' mask.png')
            layers.append(layer)
        return handler.payload(201,{'layers':layers,'mode':'pixel-layers'})
