"""Bounded opaque RGB PSB composite reader (Adobe PSD/PSB spec, version 2)."""
from dataclasses import dataclass
import struct
import zlib

from psd_io import HEADER, MAX_PSD

MAX_EDGE = 8192
MAX_PIXELS = 18_000_000
LARGE_NOTICE_PIXELS = 12_000_000
FORMAT_EDGE = 300_000


@dataclass(frozen=True)
class Composite:
    width: int
    height: int
    image: memoryview
    compression: int
    offsets: tuple
    layer_records: int | None
    metadata: bool


class PSBError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__('The PSB embedded composite is unsupported or incomplete.')


def header_report(data,file_size):
    # Read the fixed 26-byte header only. Eligibility is not consent,
    # and does not prove an embedded composite actually exists.
    problems=[]
    report={'format':'PSB','headerOnly':True,'layerCount':None,'canFlatten':False,
            'issues':problems,'omitted':0,'limits':{'maxBytes':MAX_PSD,'maxEdge':MAX_EDGE,'maxPixels':MAX_PIXELS}}
    def block(code):problems.append({'code':code,'level':'block'})
    if not isinstance(data,(bytes,memoryview)) or len(data)!=HEADER.size:
        block('invalid_header');return report
    sig,version,reserved,channels,h,w,depth,mode=HEADER.unpack_from(data)
    if sig!=b'8BPS' or version!=2 or reserved!=bytes(6) or not (1<=w<=FORMAT_EDGE and 1<=h<=FORMAT_EDGE):
        block('invalid_header');return report
    report.update(width=w,height=h,depth=depth,mode={3:'RGB',4:'CMYK',1:'Grayscale'}.get(mode,'#'+str(mode)),
                  estimatedRgbaBytes=w*h*4)
    if type(file_size) is not int or file_size<HEADER.size+18:
        block('invalid_header')
    elif file_size>MAX_PSD:
        block('psb_upload_size')
    if w>MAX_EDGE or h>MAX_EDGE or w*h>MAX_PIXELS:
        block('psb_size')
    if channels!=3 or depth!=8 or mode!=3:
        block('psb_rgb')
    return report


def primary_layer_records(section):
    """Bounded structural count, not an editable layer count or a pixel check.

    Sections tagged with alternate layer info are deliberately ignored. Group
    delimiters and other non-raster records may be counted. A malformed primary
    section must never be reported as a known count.
    """
    from psd_layers import Reader
    try:
        layer_mask=Reader(section)
        info=Reader(layer_mask.take(layer_mask.n('Q')))
        count=abs(info.n('h'))
        if not 1 <= count <= 512:
            return None
        pixels=0
        for _ in range(count):
            info.take(16)  # signed top/left/bottom/right; irrelevant to this count
            channels=info.n('H')
            if channels>64:
                return None
            for _ in range(channels):
                _,size=info.unpack('hQ')
                if size<2:  # every present channel begins with a compression ID
                    return None
                pixels+=size
                if pixels>len(section):
                    return None
            sig,*_=info.unpack('4s4sBBBB')
            if sig!=b'8BIM':
                return None
            info.section()  # 32-bit extra-data length within a layer record
        info.take(pixels)
        if info.remaining()>3 or any(info.take(info.remaining())):
            return None
        return count
    except (ValueError,struct.error):
        return None


def inspect(data, *, report_layers=False):
    """Inspect composite bounds/row offsets; optionally count primary layer records."""
    from psd_layers import Reader
    r = Reader(data)
    report=header_report(memoryview(data)[:HEADER.size],len(data))
    if report['issues']:raise PSBError(report['issues'][0]['code'])
    w,h=report['width'],report['height']
    try:
        r.take(HEADER.size)
        color_mode = r.n('I')
        r.take(color_mode)
        resources = r.n('I')
        r.take(resources)
        layer_bytes = r.n('Q')  # PSB, unlike PSD, declares this section with a 64-bit length.
        layer_data=r.take(layer_bytes)
        compression = r.n('H')
        offsets=()
        if compression == 0:
            if r.remaining() != 3*w*h:
                raise PSBError('no_composite')
        elif compression == 1:
            table = r.take(4*h*3)  # PSB rows each use a 32-bit packed byte count.
            bounds=[0]
            for (n,) in struct.iter_unpack('>I', table):
                if not 1 <= n <= 2*w + 16:
                    raise PSBError('psb_row')
                bounds.append(bounds[-1]+n)
            if r.remaining() != bounds[-1]:
                raise PSBError('psb_row')
            offsets=tuple(bounds)
        else:
            raise PSBError('psb_compression')
        return Composite(w,h,r.take(r.remaining()),compression,offsets,primary_layer_records(layer_data) if report_layers else None,bool(color_mode or resources))
    except PSBError:
        raise
    except (ValueError,struct.error) as e:
        raise PSBError('structure') from e


def decode(data, target):
    """Stream one interleaved RGB row at a time into PNG; no PSB metadata is copied."""
    from psd_layers import chunk, packbits
    p=inspect(data)
    w,h=p.width,p.height
    with target.open('xb') as f:
        f.write(b'\x89PNG\r\n\x1a\n')
        chunk(f,b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))
        codec=zlib.compressobj(3)
        scanline=bytearray(1+3*w)
        for y in range(h):
            for channel in range(3):
                row=channel*h+y
                if p.compression:
                    try:
                        raw=packbits(p.image[p.offsets[row]:p.offsets[row+1]],w)
                    except ValueError as e:
                        raise PSBError('psb_row') from e
                else:
                    raw=p.image[row*w:(row+1)*w]
                scanline[1+channel::3]=raw
            block=codec.compress(scanline)
            if block:chunk(f,b'IDAT',block)
        chunk(f,b'IDAT',codec.flush())
        chunk(f,b'IEND',b'')
