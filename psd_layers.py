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


def clean_name(s, default):
    s = ''.join(c if c.isprintable() else ' ' for c in s).strip()
    return s[:65] or default


def decode_name(extra, default):
    if extra.n('I'):
        raise ValueError('Photoshop masks are unsupported in layer import.')
    ranges = extra.take(extra.n('I'))
    if len(ranges) and (len(ranges)>40 or bytes(ranges) != DEFAULT_RANGE * (len(ranges)//8)):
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
        if sig != b'8BIM' or key not in META_KEYS:
            raise ValueError('Photoshop text, groups, effects and smart objects are unsupported in layer import.')
        payload = extra.take(payload_len)
        extra.take(payload_len%2)
        if key == b'luni':
            uni = Reader(payload)
            count = uni.n('I')
            if count > 8192:
                raise ValueError('A Photoshop layer name exceeds the import limit.')
            name = bytes(uni.take(count*2)).decode('utf-16-be','replace').rstrip('\x00')
    return clean_name(name, default)


def metadata(data, max_layers):
    width,height = inspect_psd(data)
    if width*height > MAX_CANVAS_PIXELS:
        raise ValueError('The PSD canvas is too large for pixel-layer import.')
    _,_,_,_,_,_,depth,mode=HEADER.unpack_from(data)
    if depth != 8 or mode != 3:
        raise ValueError('Pixel-layer import supports Photoshop RGB, 8 bits/channel only.')
    root = Reader(data)
    root.take(HEADER.size)
    root.section() # color-mode data
    root.section() # image resources; no external paths are used
    layer_mask=root.section()
    info=layer_mask.section()
    count=abs(info.n('h'))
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
        if not 3 <= nc <= 4:
            raise ValueError('Unsupported PSD raster channel layout.')
        channels=[info.unpack('hI') for _ in range(nc)]
        ids={k for k,_ in channels}
        if len(ids)!=nc or ids not in ({0,1,2},{-1,0,1,2}):
            raise ValueError('Only RGB pixel channels with optional transparency are supported.')
        sig, blend, opacity, clipping, flags, pad=info.unpack('4s4sBBBB')
        if (sig,blend,clipping,pad)!=(b'8BIM',b'norm',0,0) or (flags & 24)==24:
            raise ValueError('Only normal, unclipped Photoshop pixel layers are supported.')
        name=decode_name(info.section(), f'Layer {i+1}')
        records.append({'name':name,'visible':not flags&2,'bounds':(left,top,w,h),'opacity':opacity,'channels':channels})
    return (width,height,records,info)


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


def rasterize(data, directory, max_layers, profile=None):
    w,h,records,reader=metadata(data,max_layers)
    for i,record in enumerate(records):
        _,_,lw,lh=record['bounds']
        channels={k:decode_channel(reader.take(n),lw,lh) for k,n in record['channels']}
        path=directory/f'layer-{i}.png'
        image(path,w,h,record,channels,profile)
        record['path']=path
    if reader.remaining()>1 or any(reader.take(reader.remaining())):
        raise ValueError('Unexpected data at the end of the Photoshop layer section.')
    return list(reversed(records)) # PSD records are top-down; editor composites bottom-up.


def dispatch(handler, store_media):
    capacity=int(handler.headers.get('X-PSD-Max-Layers',str(MAX_LAYERS)))
    if capacity<1:
        raise ValueError('No room to add PSD layers to the project.')
    body=handler.data(MAX_PSD)
    from psd_report import inspect, blocked
    report=inspect(body,min(capacity,MAX_LAYERS))
    if blocked(report):
        return handler.payload(422,{'error':'This PSD cannot be imported as separate pixel layers.','report':report})
    if report['issues'] and handler.headers.get('X-PSD-Confirm-Loss')!='1':
        return handler.payload(409,{'error':'Review the PSD import notices before continuing.','report':report})
    with tempfile.TemporaryDirectory(prefix='cut-psd-layers-') as tmp:
        try:
            profile=psd_icc.srgb() if report.get('iccProfile',{}).get('state')=='srgb' else None
            records=rasterize(body,Path(tmp),min(capacity,MAX_LAYERS),profile)
        except ValueError:
            report['issues'].append({'code':'raster_data','level':'block'})
            return handler.payload(422,{'error':'The PSD pixel data could not be decoded.','report':report})
        layers=[]
        for record in records:
            name=record['name']
            asset=store_media(record['path'],uuid.uuid4().hex,name+'.png')
            layers.append({'name':name,'visible':record['visible'],'asset':asset})
        return handler.payload(201,{'layers':layers,'mode':'pixel-layers'})
