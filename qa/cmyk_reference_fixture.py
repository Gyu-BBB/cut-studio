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


def build_tiff():
    def pack(fmt,*a):return struct.pack('<'+fmt,*a)
    profile=CMYK.read_bytes()
    assert hashlib.sha256(profile).hexdigest()=='0c8a584b288a306eac9e1d3f1e68bc1b64331c717ceb051420e6257f17b3509a'
    w,h=len(PATCHES)*12,16
    pixels=b''.join(bytes(sample)*12 for sample in PATCHES)*h
    tags=[
        (256,4,1,w),(257,4,1,h),(258,3,4,pack('4H',8,8,8,8)),(259,3,1,1),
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
        else:entries.append(pack('HHII',tag,kind,count,value))
    return b'II*\0'+pack('IH',8,len(tags))+b''.join(entries)+bytes(4)+external+pixels


def oracle():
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
    # Little CMS TYPE_CMYK_8, TYPE_RGB_8, relative intent, no BPC.
    tr=lcms.cmsCreateTransform(c,(6<<16)|(4<<3)|1,s,(4<<16)|(3<<3)|1,1,0)
    assert tr
    samples=bytes(v for patch in PATCHES for v in patch)
    result=ctypes.create_string_buffer(3*len(PATCHES))
    try:
        lcms.cmsDoTransform(tr,samples,result,len(PATCHES))
        return [list(result.raw[i:i+3]) for i in range(0,len(result.raw),3)]
    finally:
        lcms.cmsDeleteTransform(tr)
        lcms.cmsCloseProfile(c);lcms.cmsCloseProfile(s)


if __name__=='__main__':
    Path(sys.argv[1]).write_bytes(build_tiff())
    print(json.dumps(oracle()))
