"""Generate a CMYK TIFF and independent Little CMS reference values (QA only)."""
import ctypes
import hashlib
import json
from pathlib import Path
import struct
import sys

MAC=Path('/System/Library/ColorSync/Profiles')
CMYK=MAC/'Generic CMYK Profile.icc'
SRGB=MAC/'sRGB Profile.icc'
PATCHES=[
    (0,0,0,0),(0,0,0,255),(230,20,50,4),(0,200,110,2),
    (20,12,170,35),(40,50,11,90),(140,22,36,150),(120,120,120,0),
]


PATCHES16=[tuple(v*257 for v in p) for p in PATCHES]+[(20000,13000,41000,22000),(20020,13000,41000,22000)]

def build_tiff(bits=8,endian='<'):
    def pack(fmt,*a):return struct.pack(endian+fmt,*a)
    profile=CMYK.read_bytes()
    assert hashlib.sha256(profile).hexdigest()=='0c8a584b288a306eac9e1d3f1e68bc1b64331c717ceb051420e6257f17b3509a'
    values=PATCHES16 if bits==16 else PATCHES
    w,h=len(values)*12,16
    pixels=b''.join(pack('4H' if bits==16 else '4B',*sample)*12 for sample in values)*h
    tags=[
        (256,4,1,w),(257,4,1,h),(258,3,4,pack('4H',*(bits,)*4)),(259,3,1,1),
        (262,3,1,5),(273,4,1,0),(274,3,1,1),(277,3,1,4),
        (278,4,1,h),(279,4,1,len(pixels)),(284,3,1,1),(332,3,1,1),(34675,7,len(profile),profile),
    ]
    offset=8+2+4+12*len(tags)
    external=bytearray()
    entries=[]
    for tag,kind,count,value in tags:
        if tag==273:value=offset+8+len(profile)
        if isinstance(value,bytes):
            entries.append(pack('HHII',tag,kind,count,offset+len(external)))
            external.extend(value)
        else:entries.append(pack('HHIH',tag,kind,count,value)+bytes(2) if kind==3 else pack('HHII',tag,kind,count,value))
    return (b'II*\0' if endian=='<' else b'MM\0*')+pack('IH',8,len(tags))+b''.join(entries)+bytes(4)+external+pixels


def oracle(bits=8):
    lcms=ctypes.CDLL('/opt/homebrew/lib/liblcms2.dylib')
    lcms.cmsOpenProfileFromFile.argtypes=[ctypes.c_char_p,ctypes.c_char_p]
    lcms.cmsOpenProfileFromFile.restype=ctypes.c_void_p
    lcms.cmsCreateTransform.argtypes=[ctypes.c_void_p,ctypes.c_uint32,ctypes.c_void_p,ctypes.c_uint32,ctypes.c_uint32,ctypes.c_uint32]
    lcms.cmsCreateTransform.restype=ctypes.c_void_p
    lcms.cmsDoTransform.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_uint32]
    lcms.cmsDeleteTransform.argtypes=[ctypes.c_void_p]
    lcms.cmsCloseProfile.argtypes=[ctypes.c_void_p]
    c,s=[lcms.cmsOpenProfileFromFile(bytes(p),b'r') for p in (CMYK,SRGB)]
    assert c and s
    # Matching Little CMS CMYK/RGB channel depths, relative intent, no BPC.
    depth=bits//8
    tr=lcms.cmsCreateTransform(c,(6<<16)|(4<<3)|depth,s,(4<<16)|(3<<3)|depth,1,0)
    assert tr
    values=PATCHES16 if bits==16 else PATCHES
    samples=b''.join(struct.pack('=4H' if bits==16 else '=4B',*p) for p in values)
    result=ctypes.create_string_buffer(3*depth*len(values))
    try:
        lcms.cmsDoTransform(tr,samples,result,len(values))
        return list(struct.iter_unpack('=3H' if bits==16 else '=3B',result.raw))
    finally:
        lcms.cmsDeleteTransform(tr)
        lcms.cmsCloseProfile(c);lcms.cmsCloseProfile(s)


if __name__=='__main__':
    bits=int(sys.argv[2]) if len(sys.argv)>2 else 8
    Path(sys.argv[1]).write_bytes(build_tiff(bits,'>' if len(sys.argv)>3 else '<'))
    print(json.dumps(oracle(bits)))
