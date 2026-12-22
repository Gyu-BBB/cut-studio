"""Authorized synthetic input plus independent libtiff sample verification."""
import ctypes
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest

from psd_float_proof import read, write
import psd_icc


VALUES=((-.25,1.5,4.0,0.0),(2.125,.125,0.5,.375),(0.0,1.25,-.125,1.0),(2.25,-.5,.25,.75))


def fixture():
    profile=psd_icc.srgb()
    section=lambda b:struct.pack('>I',len(b))+b
    header=struct.pack('>4sH6sHIIHH',b'8BPS',1,bytes(6),3,2,2,32,3)
    asset=[bytes(2)+b''.join(struct.pack('>f',v) for v in channel) for channel in zip(*VALUES)]
    record=struct.pack('>iiiiH',0,0,2,2,4)+b''.join(struct.pack('>hI',i,len(c)) for i,c in zip((0,1,2,-1),asset))
    record+=struct.pack('>4s4sBBBB',b'8BIM',b'norm',191,0,0,0)
    record+=section(bytes(8)+b'\x03HDR')
    info=struct.pack('>h',1)+record+b''.join(asset)
    info+=bytes(-len(info)%4)
    return header+bytes(4)+section(psd_icc.resource_bytes(profile))+section(bytes(8)+b'8BIMLr32'+section(info))+bytes(2+12*4)


def independent_tiff(path):
    lib=ctypes.CDLL('/opt/homebrew/opt/libtiff/lib/libtiff.6.dylib')
    lib.TIFFOpen.argtypes=[ctypes.c_char_p,ctypes.c_char_p];lib.TIFFOpen.restype=ctypes.c_void_p
    lib.TIFFGetField.argtypes=[ctypes.c_void_p,ctypes.c_uint32]
    lib.TIFFReadScanline.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_uint32,ctypes.c_uint16]
    lib.TIFFClose.argtypes=[ctypes.c_void_p]
    f=lib.TIFFOpen(bytes(path),'rb'.encode())
    if not f:raise AssertionError('Independent libtiff could not parse')
    def field(tag,T):
        value=T()
        assert lib.TIFFGetField(f,tag,ctypes.byref(value))==1
        return value.value
    try:
        sw,sh=[field(i,ctypes.c_uint32) for i in (256,257)]
        depth,fmt,planes=[field(i,ctypes.c_uint16) for i in (258,339,277)]
        n=ctypes.c_uint16();alpha=ctypes.POINTER(ctypes.c_uint16)()
        assert lib.TIFFGetField(f,338,ctypes.byref(n),ctypes.byref(alpha))==1 and n.value==1 and alpha[0]==2
        size=ctypes.c_uint32();profile=ctypes.c_void_p()
        assert lib.TIFFGetField(f,34675,ctypes.byref(size),ctypes.byref(profile))==1
        icc=hashlib.sha256(ctypes.string_at(profile,size.value)).hexdigest()
        data=[]; row=ctypes.create_string_buffer(sw*16)
        for y in range(sh):
            assert lib.TIFFReadScanline(f,row,y,0)==1
            data.extend(row.raw)
        exact=[f'{bits:08x}' for bits, in struct.iter_unpack('=I',bytes(data))]
        return {'width':sw,'height':sh,'depth':depth,'format':fmt,'channels':planes,'icc':icc,
                'description':field(270,ctypes.c_char_p).decode(),'exact':exact}
    finally:
        lib.TIFFClose(f)


class FloatProof(unittest.TestCase):
    def test_native_source_and_independent_float_read(self):
        w,h,profile,rows=read(fixture())
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/'proof.tiff'
            write(dest,w,h,profile,rows[0])
            actual=independent_tiff(dest)
            self.assertEqual((actual['width'],actual['height'],actual['depth'],actual['format'],actual['channels']),(2,2,32,3,4))
            self.assertEqual(actual['exact'],[struct.pack('>f',v).hex() for pixel in VALUES for v in pixel])
            self.assertIn('191/255 unbaked',actual['description'])


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--fixture':
        Path(sys.argv[2]).write_bytes(fixture())
    elif len(sys.argv)==3 and sys.argv[1]=='--inspect':
        print(json.dumps(independent_tiff(Path(sys.argv[2]))))
    else:
        unittest.main()
