"""Fixed worker for one local audited Frei0r Invert0r bundle, no path API."""
import ctypes as c
import os
from pathlib import Path
import sys


class PluginInfo(c.Structure):
    _fields_=[('name',c.c_char_p),('author',c.c_char_p),('kind',c.c_int),
              ('format',c.c_int),('abi',c.c_int),('major',c.c_int),('minor',c.c_int),
              ('parameters',c.c_int),('explanation',c.c_char_p)]


def apply(w,h,rgba):
    # The parent stages the only allowlisted bundle in this private run dir.
    p=Path.cwd()/'invert0r.so'
    lib=c.CDLL(str(p),mode=os.RTLD_LOCAL|os.RTLD_NOW)
    lib.f0r_init.argtypes=[];lib.f0r_init.restype=c.c_int
    lib.f0r_deinit.argtypes=[];lib.f0r_deinit.restype=None
    lib.f0r_get_plugin_info.argtypes=[c.POINTER(PluginInfo)];lib.f0r_get_plugin_info.restype=None
    lib.f0r_construct.argtypes=[c.c_uint,c.c_uint];lib.f0r_construct.restype=c.c_void_p
    lib.f0r_destruct.argtypes=[c.c_void_p];lib.f0r_destruct.restype=None
    lib.f0r_update.argtypes=[c.c_void_p,c.c_double,c.c_void_p,c.c_void_p];lib.f0r_update.restype=None
    if lib.f0r_init()!=1:raise ValueError('init')
    try:
        info=PluginInfo();lib.f0r_get_plugin_info(c.byref(info))
        if (info.name,info.author,info.kind,info.format,info.abi,info.major,info.minor,info.parameters)!=(
                b'Invert0r',b'Gephex crew',0,1,1,0,9,0):
            raise ValueError('identity')
        instance=lib.f0r_construct(w,h)
        if not instance:raise ValueError('construct')
        try:
            n=len(rgba)
            source=c.create_string_buffer(n+15);output=c.create_string_buffer(n+15)
            source_addr=(c.addressof(source)+15)&~15
            output_addr=(c.addressof(output)+15)&~15
            c.memmove(source_addr,rgba,n)
            lib.f0r_update(instance,0.,source_addr,output_addr)
            return c.string_at(output_addr,n)
        finally:
            lib.f0r_destruct(instance)
    finally:
        lib.f0r_deinit()


def main():
    try:
        args=sys.argv[1:]
        if len(args)!=2 or not all(x.isdecimal() and len(x)<=3 for x in args):return 64
        w,h=map(int,args)
        if not all(8<=v<=512 and v%8==0 for v in (w,h)):return 64
        n=w*h*4
        rgba=sys.stdin.buffer.read(n+1)
        if len(rgba)!=n:return 64
        result=apply(w,h,rgba)
        sys.stdout.buffer.write(result);sys.stdout.buffer.flush()
        return 0
    except (OSError,ValueError,AttributeError):
        return 70


if __name__=='__main__':
    raise SystemExit(main())
