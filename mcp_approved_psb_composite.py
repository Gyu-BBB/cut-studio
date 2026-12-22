"""Bounded raw or PackBits opaque PSB v2 image; fixed native converter and pixel proof."""
import struct

import psb_composite
from psd_io import HEADER
from mcp_approved_psd_composite import ApprovedPsdCompositeStore,MAX_EDGE
from mcp_read_store import ReadFault

MAX_INPUT=2*1024**2
PREFIX='PSB_COMPOSITE'
IMAGE_OFFSET=HEADER.size+18


def _row(encoded,width):
    """Independent small row oracle for any admitted PackBits literal/repeat run."""
    out=bytearray();i=0
    while i<len(encoded):
        code=encoded[i];i+=1
        if code<128:
            n=code+1
            if i+n>len(encoded) or len(out)+n>width:raise ReadFault(PREFIX+'_UNSUPPORTED')
            out.extend(encoded[i:i+n]);i+=n
        elif code>128:
            n=257-code
            if i>=len(encoded) or len(out)+n>width:raise ReadFault(PREFIX+'_UNSUPPORTED')
            out.extend(bytes((encoded[i],))*n);i+=1
        else:
            raise ReadFault(PREFIX+'_UNSUPPORTED')
    if len(out)!=width:raise ReadFault(PREFIX+'_UNSUPPORTED')
    return out


def _planes(raw):
    if not IMAGE_OFFSET<len(raw)<=MAX_INPUT:raise ReadFault(PREFIX+'_UNSUPPORTED')
    magic,version,reserved,channels,h,w,depth,mode=HEADER.unpack_from(raw)
    if ((magic,version,reserved,channels,depth,mode)!=(b'8BPS',2,bytes(6),3,8,3)
        or not 1<=w<=MAX_EDGE or not 1<=h<=MAX_EDGE or any(raw[HEADER.size:IMAGE_OFFSET-2])):
        raise ReadFault(PREFIX+'_UNSUPPORTED')
    p=w*h
    packed=memoryview(raw)
    pixels=bytearray(b'\xff'*(4*p))
    comp=int.from_bytes(packed[IMAGE_OFFSET-2:IMAGE_OFFSET],'big')
    if comp==0 and len(raw)==IMAGE_OFFSET+3*p:
        for c in range(3):pixels[c::4]=packed[IMAGE_OFFSET+c*p:IMAGE_OFFSET+(c+1)*p]
    elif comp==1 and len(raw)>IMAGE_OFFSET+12*h:
        table=packed[IMAGE_OFFSET:IMAGE_OFFSET+12*h]
        cursor=IMAGE_OFFSET+12*h
        for index,(size,) in enumerate(struct.iter_unpack('>I',table)):
            if not 0<size<=2*w+16 or cursor+size>len(raw):raise ReadFault(PREFIX+'_UNSUPPORTED')
            channel,y=divmod(index,h)
            dst=4*w*y+channel
            pixels[dst:dst+4*w:4]=_row(packed[cursor:cursor+size],w)
            cursor+=size
        if cursor!=len(raw):raise ReadFault(PREFIX+'_UNSUPPORTED')
    else:raise ReadFault(PREFIX+'_UNSUPPORTED')
    return w,h,pixels


class ApprovedPsbCompositeStore(ApprovedPsdCompositeStore):
    prefix=PREFIX
    source_suffix='.psb'
    label='승인된 PSB 합성 이미지.png'
    max_input=MAX_INPUT

    def input_planes(self,raw):
        return _planes(raw)

    def decode(self,raw,target,folder,ffmpeg):
        psb_composite.decode(raw,target)
