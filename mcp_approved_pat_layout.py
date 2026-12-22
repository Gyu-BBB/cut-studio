"""Preflight a tiny native single opaque raw RGB8 PAT and exact tile settings."""
import struct

from mcp_read_store import ReadFault
from mcp_staged_data_read import ApprovedStagedReadStore

MAX_BYTES=16*1024
MAX_SIDE=64
MAX_RASTER=1920


class _Reader:
    def __init__(self,data):self.data=memoryview(data);self.pos=0
    def take(self,n):
        end=self.pos+n
        if not 0<=n or end>len(self.data):raise ValueError()
        data=self.data[self.pos:end];self.pos=end
        return data
    def ints(self,fmt):return struct.unpack('>'+fmt,self.take(struct.calcsize('>'+fmt)))
    def end(self):return self.pos==len(self.data)


def tile_dimensions(raw):
    """Opaque uncompressed native browser PAT subset. Pixel planes stay private."""
    try:
        if not 1<=len(raw)<=MAX_BYTES:raise ValueError()
        r=_Reader(raw)
        if r.ints('4sHIII')!=(b'8BPT',1,1,1,3):raise ValueError()
        height,width=r.ints('HH')
        if not 1<=height<=MAX_SIDE or not 1<=width<=MAX_SIDE:raise ValueError()
        units,=r.ints('I')
        if units>256:raise ValueError()
        r.take(2*units)
        id_size,=r.ints('B');r.take(id_size)
        version,size=r.ints('II')
        if version!=3:raise ValueError()
        planes=_Reader(r.take(size))
        if not r.end() or planes.ints('IIII')!=(0,0,height,width):raise ValueError()
        count,=planes.ints('I')
        if not 3<=count<=32:raise ValueError()
        for i in range(count+2):
            written,=planes.ints('I')
            if i>=3:
                if written!=0:raise ValueError()
                continue
            if written!=1:raise ValueError()
            size,=planes.ints('I')
            if size!=23+width*height:raise ValueError()
            plane=_Reader(planes.take(size))
            if plane.ints('IIIIIHB')!=(8,0,0,height,width,8,0):raise ValueError()
            plane.take(width*height)
        if not planes.end():raise ValueError()
        return width,height
    except (ValueError,struct.error):
        raise ReadFault('PAT_RAW_RGB8_REQUIRED') from None


class ApprovedPATLayoutStore(ApprovedStagedReadStore):
    prefix='PAT_LAYOUT'
    suffix='.pat'
    max_bytes=MAX_BYTES

    def get_approved_pat_layout(self,approval_id,scale,columns,rows):
        if any(type(n) is not int or not 1<=n<=hi for n,hi in ((scale,8),(columns,16),(rows,16))):
            raise ReadFault('INVALID_PAT_LAYOUT_ARGUMENTS')
        w,h=tile_dimensions(self._approved_bytes(approval_id))
        rw,rh=w*scale*columns,h*scale*rows
        return {'kind':'approved_pat_raw_rgb8_layout','tileWidth':w,'tileHeight':h,
                'scale':scale,'columns':columns,'rows':rows,'outputWidth':rw,'outputHeight':rh,
                'acceptedByNativeLayout':rw<=MAX_RASTER and rh<=MAX_RASTER,
                'opaque':True,'registeredInEditor':False}
