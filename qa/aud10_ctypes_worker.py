"""App-owned held disposable AU highpass worker. No native compilation or vendor discovery."""
import ctypes as C
import json
import math
import struct
import sys

U32=C.c_uint32; I32=C.c_int32; Ptr=C.c_void_p; F32=C.c_float
N=24000; BLOCK=512; BYTES=N*8

def need(x):
    if not x: raise ValueError('native-contract')

def four(s): return int.from_bytes(s.encode('ascii'),'big')

class Desc(C.Structure):
    _fields_=[(n,U32) for n in ('type','subtype','manufacturer','flags','mask')]
class ASBD(C.Structure):
    _fields_=[('rate',C.c_double)]+[(n,U32) for n in ('format','flags','bytesPacket','framesPacket','bytesFrame','channels','bits','reserved')]
class SMPTE(C.Structure):
    _fields_=[('subframes',C.c_int16),('divisor',C.c_int16),('counter',U32),('type',U32),('flags',U32)]+[(n,C.c_int16) for n in ('hours','minutes','seconds','frames')]
class Stamp(C.Structure):
    _fields_=[('sampleTime',C.c_double),('hostTime',C.c_uint64),('rateScalar',C.c_double),('wordClockTime',C.c_uint64),('smpte',SMPTE),('flags',U32),('reserved',U32)]
class Buffer(C.Structure):
    _fields_=[('channels',U32),('size',U32),('data',Ptr)]
class Buffers(C.Structure):
    _fields_=[('count',U32),('buffers',Buffer*2)]

TRIPLE=(four('aufx'),four('hpas'),four('appl'))

def arguments(args):
    need(len(args)==3 and args[0] in ('scan','render','reject') and args[1].isdigit() and args[2] in ('80','120','250'))
    version=int(args[1]); need(0<version<=0xffffffff and str(version)==args[1]); return args[0],version,int(args[2])

def identity(desc): return (desc.type,desc.subtype,desc.manufacturer)==TRIPLE and desc.flags&2==2 and not desc.flags&4

def abi():
    need(C.sizeof(Ptr)==8 and C.sizeof(Desc)==20 and C.sizeof(ASBD)==40 and C.sizeof(SMPTE)==24 and C.sizeof(Stamp)==64 and C.sizeof(Buffer)==16 and C.sizeof(Buffers)==40 and Buffers.buffers.offset==8)

def bind(lib,name,typ,*args):
    f=getattr(lib,name); f.restype=typ; f.argtypes=args; return f

class AU:
    def __init__(self,version):
        abi()
        self.lib=C.CDLL('/System/Library/Frameworks/AudioToolbox.framework/AudioToolbox')
        cf=C.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
        b=lambda name,typ,*args:bind(self.lib,name,typ,*args)
        count=b('AudioComponentCount',U32,C.POINTER(Desc)); find=b('AudioComponentFindNext',Ptr,Ptr,C.POINTER(Desc))
        self.describe=b('AudioComponentGetDescription',I32,Ptr,C.POINTER(Desc))
        ver=b('AudioComponentGetVersion',I32,Ptr,C.POINTER(U32))
        copyname=b('AudioComponentCopyName',I32,Ptr,C.POINTER(Ptr))
        cfstring=bind(cf,'CFStringGetCString',C.c_bool,Ptr,Ptr,C.c_long,U32)
        release=bind(cf,'CFRelease',None,Ptr)
        # Exact triple count, no wildcard. Only a single FindNext call; safe-only.
        need(count(C.byref(Desc(*TRIPLE,0,0)))==1)
        self.component=find(None,C.byref(Desc(*TRIPLE,2,2))); need(self.component)
        d=Desc(); need(self.describe(self.component,C.byref(d))==0 and identity(d))
        v=U32(); need(ver(self.component,C.byref(v))==0 and v.value==version)
        name=Ptr(); need(copyname(self.component,C.byref(name))==0 and name.value)
        try:
            text=C.create_string_buffer(128); need(cfstring(name,text,128,0x08000100) and text.value==b'Apple: AUHipass')
        finally: release(name)
        self.new=b('AudioComponentInstanceNew',I32,Ptr,C.POINTER(Ptr)); self.dispose=b('AudioComponentInstanceDispose',I32,Ptr)
        self.getcomponent=b('AudioComponentInstanceGetComponent',Ptr,Ptr); self.cando=b('AudioComponentInstanceCanDo',C.c_bool,Ptr,C.c_int16)
        self.set=b('AudioUnitSetProperty',I32,Ptr,U32,U32,U32,Ptr,U32); self.get=b('AudioUnitGetProperty',I32,Ptr,U32,U32,U32,Ptr,C.POINTER(U32))
        self.init=b('AudioUnitInitialize',I32,Ptr); self.uninit=b('AudioUnitUninitialize',I32,Ptr)
        self.setparam=b('AudioUnitSetParameter',I32,Ptr,U32,U32,U32,F32,U32); self.getparam=b('AudioUnitGetParameter',I32,Ptr,U32,U32,U32,C.POINTER(F32))
        self.process=b('AudioUnitProcess',I32,Ptr,C.POINTER(U32),C.POINTER(Stamp),U32,C.POINTER(Buffers))
    def getprop(self,u,id,scope,obj):
        size=U32(C.sizeof(obj)); need(self.get(u,id,scope,0,C.byref(obj),C.byref(size))==0 and size.value==C.sizeof(obj)); return obj
    def setprop(self,u,id,scope,obj): need(self.set(u,id,scope,0,C.byref(obj),C.sizeof(obj))==0)
    def render(self,pcm,cutoff):
        u=Ptr(); initial=False
        need(self.new(self.component,C.byref(u))==0 and u.value)
        try:
            need(self.getcomponent(u)==self.component and self.cando(u,0x14))
            for scope in (1,2):
                need(self.getprop(u,11,scope,U32()).value==1) # one input/output bus only
                format=ASBD(48000,four('lpcm'),1|8|32,4,1,4,2,32,0)
                self.setprop(u,8,scope,format)
                need(bytes(self.getprop(u,8,scope,ASBD()))==bytes(format))
            self.setprop(u,14,0,U32(BLOCK)); need(self.getprop(u,14,0,U32()).value==BLOCK)
            need(self.getprop(u,29,0,U32()).value==1) # native in-place supported, never force unsupported mode
            for param,value in ((0,cutoff),(1,0)):
                need(self.setparam(u,param,0,0,F32(value),0)==0)
                read=F32(); need(self.getparam(u,param,0,0,C.byref(read))==0 and read.value==value)
            need(self.init(u)==0); initial=True
            out=bytearray()
            for i in range(0,N,BLOCK):
                n=min(BLOCK,N-i); samples=[(F32*n)() for _ in range(2)]
                for j in range(n):
                    x=struct.unpack_from('<ff',pcm,(i+j)*8)
                    for c,v in enumerate(x):need(math.isfinite(v) and abs(v)<=1); samples[c][j]=v
                addr=[C.addressof(x) for x in samples]; buffers=Buffers(2,(Buffer*2)(*(Buffer(1,n*4,a) for a in addr)))
                stamp=Stamp();stamp.sampleTime=i;stamp.flags=1; flags=U32()
                need(self.process(u,C.byref(flags),C.byref(stamp),n,C.byref(buffers))==0)
                need(buffers.count==2 and all((b.channels,b.size,b.data)==(1,n*4,a) for b,a in zip(buffers.buffers,addr)))
                for j in range(n):
                    pair=tuple(x[j] for x in samples); need(all(math.isfinite(x) and abs(x)<=1 for x in pair)); out.extend(struct.pack('<ff',*pair))
            need(len(out)==BYTES); return bytes(out)
        finally:
            a=self.uninit(u) if initial else 0; b=self.dispose(u); need(a==0 and b==0)

def main():
    try: mode,version,cutoff=arguments(sys.argv[1:]); raw=sys.stdin.buffer.read(BYTES+1); need(len(raw)==(0 if mode=='scan' else BYTES))
    except (ValueError,OSError): return 64
    try:
        # Validate source PCM fully prior to any native call.
        if raw: need(all(math.isfinite(v) and abs(v)<=1 for pair in struct.iter_unpack('<ff',raw) for v in pair))
        au=AU(version)
        if mode=='scan': sys.stdout.write(json.dumps({'type':'aufx','subtype':'hpas','manufacturer':'appl','manifestVersion':version,'sandboxSafe':True,'exactRegistryMatch':True})); return 0
        output=au.render(raw,cutoff); sys.stdout.buffer.write(output);return 70 if mode=='reject' else 0
    except (ValueError,OSError,AttributeError,OverflowError): return 74

if __name__=='__main__': raise SystemExit(main())
