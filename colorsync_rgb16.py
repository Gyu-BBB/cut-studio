"""Mac ColorSync unsigned straight RGB16 conversion for two local ICCs."""

import ctypes as c
from functools import lru_cache
from pathlib import Path

import psd_icc

P3=Path('/System/Library/ColorSync/Profiles/Display P3.icc')
ERROR='This Mac could not convert the verified Display P3 RGB16 profile.'
RGB16=3  # kColorSync16BitInteger
NO_ALPHA_BIG_ENDIAN=3<<12  # kColorSyncAlphaNone | kColorSyncByteOrder16Big
MAX_PIXELS=2_000_000


@lru_cache(maxsize=1)
def p3():
    try:
        with P3.open('rb') as f:
            profile=f.read(psd_icc.MAX_PROFILE+1)
        info=psd_icc.header(profile)
        if info and info['space']=='RGB' and info['class']=='display':
            return profile
    except OSError:
        pass
    return None


@lru_cache(maxsize=1)
def bindings():
    cf=c.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
    cs=c.CDLL('/System/Library/Frameworks/ColorSync.framework/ColorSync')
    ptr=c.c_void_p
    array=c.POINTER(ptr)
    def bind(dll,name,out,*args):
        f=getattr(dll,name); f.restype=out; f.argtypes=args
    bind(cf,'CFDataCreate',ptr,ptr,c.c_char_p,c.c_long)
    bind(cf,'CFDictionaryCreate',ptr,ptr,array,array,c.c_long,ptr,ptr)
    bind(cf,'CFArrayCreate',ptr,ptr,array,c.c_long,ptr)
    bind(cf,'CFRelease',None,ptr)
    bind(cs,'ColorSyncProfileCreate',ptr,ptr,ptr)
    bind(cs,'ColorSyncTransformCreate',ptr,ptr,ptr)
    bind(cs,'ColorSyncTransformConvert',c.c_bool,ptr,c.c_size_t,c.c_size_t,ptr,c.c_int,
         c.c_uint32,c.c_size_t,ptr,c.c_int,c.c_uint32,c.c_size_t,ptr)
    return cf,cs


def to_srgb(raw,w,h):
    # Interleaved big-endian 16-bit RGB. Both profiles are immutable known
    # macOS system profiles; a candidate's bytes are never sent to ColorSync.
    return convert_to_srgb(raw,w,h,p3(),3)


def convert_to_srgb(raw,w,h,start,channels):
    # A caller must supply a validated local system profile, never an embedded ICC.
    end=psd_icc.srgb()
    if not start or not end or not (0<w and 0<h and w*h<=MAX_PIXELS and channels in (3,4) and len(raw)==channels*2*w*h):
        raise ValueError(ERROR)
    objects=[]
    try:
        cf,cs=bindings()
        def own(obj):
            if not obj:raise ValueError(ERROR)
            objects.append(obj)
            return obj
        ptr=c.c_void_p
        def constant(name):
            return ptr.in_dll(cs,'kColorSync'+name).value
        keys=(ptr*3)(*(constant(x) for x in ('Profile','RenderingIntent','TransformTag')))
        tables=[]
        for profile,tag in [(start,'DeviceToPCS'),(end,'PCSToDevice')]:
            data=own(cf.CFDataCreate(None,profile,len(profile)))
            native=own(cs.ColorSyncProfileCreate(data,None))
            vals=(ptr*3)(native,constant('RenderingIntentRelative'),constant('Transform'+tag))
            # Objects stay alive explicitly through transform conversion.
            tables.append(own(cf.CFDictionaryCreate(None,keys,vals,3,None,None)))
        chain=own(cf.CFArrayCreate(None,(ptr*2)(*tables),2,None))
        t=own(cs.ColorSyncTransformCreate(chain,None))
        dst=bytearray(6*w*h)
        arr=c.c_ubyte*len(raw)
        if not cs.ColorSyncTransformConvert(t,w,h,(c.c_ubyte*len(dst)).from_buffer(dst),RGB16,NO_ALPHA_BIG_ENDIAN,w*6,
                                            arr.from_buffer(raw),RGB16,NO_ALPHA_BIG_ENDIAN,w*channels*2,None):
            raise ValueError(ERROR)
        return dst
    except (AttributeError,OSError) as exc:
        raise ValueError(ERROR) from exc
    finally:
        for obj in reversed(objects):cf.CFRelease(obj)
