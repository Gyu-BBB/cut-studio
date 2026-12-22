"""Fixed app-owned C image worker; no plugin discovery or executable input."""
import pathlib
import struct
import subprocess
import sys
import tempfile
import threading
import zlib

SIGNATURE=b'\x89PNG\r\n\x1a\n'
MAX_EDGE=512
MAX_BYTES=2*1024*1024
COMPILER=pathlib.Path('/usr/bin/clang')
SOURCE=pathlib.Path(__file__).resolve().parent/'native'/'tone_copy.c'
MODES=frozenset(('neutral','mono'))
GATE=threading.BoundedSemaphore(1)

class ToneError(ValueError):
    pass


def _chunk(tag,payload):
    return struct.pack('>I',len(payload))+tag+payload+struct.pack('>I',zlib.crc32(tag+payload))


def _paeth(a,b,c):
    p=a+b-c
    da,db,dc=abs(p-a),abs(p-b),abs(p-c)
    if da<=db and da<=dc:return a
    return b if db<=dc else c


def decode(png):
    if not png.startswith(SIGNATURE) or not len(png)<=MAX_BYTES:raise ToneError('format')
    pos=8
    width=height=bpp=0
    profile=None
    chunks=[]
    physical=False
    for i in range(512):
        if pos+12>len(png):raise ToneError('format')
        size,tag=struct.unpack_from('>I4s',png,pos)
        pos+=8
        end=pos+size
        if end+4>len(png):raise ToneError('format')
        payload=png[pos:end]
        if zlib.crc32(payload,zlib.crc32(tag))!=struct.unpack_from('>I',png,end)[0]:raise ToneError('format')
        pos=end+4
        if not i:
            if tag!=b'IHDR' or size!=13:raise ToneError('format')
            width,height,depth,mode,method,filter_,interlace=struct.unpack('>IIBBBBB',payload)
            if not (1<=width<=MAX_EDGE and 1<=height<=MAX_EDGE):raise ToneError('size')
            if depth!=8 or mode not in (2,6) or method or filter_ or interlace:raise ToneError('format')
            bpp=3 if mode==2 else 4
        elif tag==b'IDAT':
            chunks.append(payload)
        elif tag==b'sRGB' and profile is None and not chunks and size==1 and payload[0]<4:
            profile=payload
        elif tag==b'pHYs' and not physical and not chunks and size==9 and payload[8]<2:
            physical=True
        elif tag==b'IEND':
            if size or not chunks or pos!=len(png):raise ToneError('format')
            break
        else:
            # Unknown ICC/gamma, palette, animation, orientation, etc.
            raise ToneError('format')
    else:raise ToneError('format')
    stride=width*bpp
    expected=(stride+1)*height
    zdata=zlib.decompressobj()
    try:decoded=zdata.decompress(b''.join(chunks),expected+1)
    except zlib.error as error:raise ToneError('format') from error
    if len(decoded)!=expected or not zdata.eof or zdata.unused_data or zdata.unconsumed_tail:
        raise ToneError('format')
    all_pixels=bytearray()
    last=bytearray(stride)
    for y in range(height):
        offset=y*(stride+1)
        filt=decoded[offset]
        if filt>4:raise ToneError('format')
        row=bytearray(decoded[offset+1:offset+1+stride])
        if filt:
            for x in range(stride):
                a=row[x-bpp] if x>=bpp else 0
                b=last[x]
                if filt==1:pred=a
                elif filt==2:pred=b
                elif filt==3:pred=(a+b)//2
                else:pred=_paeth(a,b,last[x-bpp] if x>=bpp else 0)
                row[x]=(row[x]+pred)&255
        all_pixels.extend(row)
        last=row
    if bpp==3:
        rgba=bytearray(b'\xff'*(width*height*4))
        for k in range(3):rgba[k::4]=all_pixels[k::3]
        all_pixels=rgba
    return width,height,profile,bytes(all_pixels)


def encode(w,h,profile,rgba):
    row=w*4
    raw=b''.join(b'\x00'+rgba[i:i+row] for i in range(0,len(rgba),row))
    return (SIGNATURE+_chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,6,0,0,0))
            +(_chunk(b'sRGB',profile) if profile is not None else b'')
            +_chunk(b'IDAT',zlib.compress(raw))+_chunk(b'IEND',b''))


def _run(width,height,rgba,mode,root):
    if sys.platform!='darwin' or not COMPILER.is_file() or not SOURCE.is_file():raise ToneError('unavailable')
    with tempfile.TemporaryDirectory(prefix='.native-tone-',dir=root) as directory:
        worker=pathlib.Path(directory)/'worker'
        env={'PATH':'/usr/bin:/bin','LC_ALL':'C','HOME':directory,'TMPDIR':directory}
        try:
            built=subprocess.run([str(COMPILER),'-std=c17','-O2','-Wall','-Wextra','-Werror',
                str(SOURCE),'-o',str(worker)],capture_output=True,cwd=directory,env=env,timeout=15,check=False)
            if built.returncode!=0 or built.stderr or not worker.is_file():raise ToneError('unavailable')
            return subprocess.run([str(worker),mode,str(width),str(height)],input=rgba,capture_output=True,
                cwd=directory,env=env,timeout=2,check=False)
        except (OSError,subprocess.TimeoutExpired) as error:raise ToneError('engine') from error


def derive(source,mode,root):
    if not isinstance(mode,str) or mode not in MODES:raise ToneError('mode')
    if not GATE.acquire(blocking=False):raise ToneError('busy')
    try:
        with source.open('rb') as input_:png=input_.read(MAX_BYTES+1)
        width,height,profile,rgba=decode(png)
        completed=_run(width,height,rgba,mode,root)
        result=completed.stdout
        if (completed.returncode or completed.stderr or len(result)!=len(rgba)
            or result[3::4]!=rgba[3::4]
            or mode=='neutral' and result!=rgba
            or mode=='mono' and (result[0::4]!=result[1::4] or result[1::4]!=result[2::4])):
            raise ToneError('engine')
        if mode=='mono' and any(result[i]!=(2126*rgba[i]+7152*rgba[i+1]+722*rgba[i+2]+5000)//10000
                                for i in range(0,len(result),4)):
            raise ToneError('engine')
        return encode(width,height,profile,result)
    finally:
        GATE.release()
