"""Bounded opaque RGB PSB composite reader (Adobe PSD/PSB spec, version 2)."""
from dataclasses import dataclass
import struct
import zlib

from psd_io import HEADER, MAX_PSD

MAX_EDGE = 8192
MAX_PIXELS = 12_000_000


@dataclass(frozen=True)
class Composite:
    width: int
    height: int
    image: memoryview
    compression: int
    offsets: tuple
    layers: bool
    metadata: bool


class PSBError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__('The PSB embedded composite is unsupported or incomplete.')


def inspect(data):
    """Inspect bounds and row offsets without decompressing or reading layer data."""
    from psd_layers import Reader
    r = Reader(data)
    if len(data) > MAX_PSD or len(data) < HEADER.size + 18:
        raise PSBError('psb_size')
    try:
        sig, version, reserved, channels, h, w, depth, mode = HEADER.unpack_from(r.take(HEADER.size))
        if sig != b'8BPS' or version != 2 or reserved != bytes(6):
            raise PSBError('invalid_header')
        if not (1 <= w <= MAX_EDGE and 1 <= h <= MAX_EDGE and w*h <= MAX_PIXELS):
            raise PSBError('psb_size')
        if channels != 3 or depth != 8 or mode != 3:
            raise PSBError('psb_rgb')
        color_mode = r.n('I')
        r.take(color_mode)
        resources = r.n('I')
        r.take(resources)
        layer_bytes = r.n('Q')  # PSB, unlike PSD, declares this section with a 64-bit length.
        r.take(layer_bytes)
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
        return Composite(w,h,r.take(r.remaining()),compression,offsets,bool(layer_bytes),bool(color_mode or resources))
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
