"""Fixed app-owned C image worker; no plugin discovery or executable input."""
import hashlib
import json
import os
import pathlib
import platform
import stat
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
ROOT=pathlib.Path(__file__).resolve().parent
SOURCE=ROOT/'native'/'tone_copy.c'
INSTALL=ROOT/'.native-tone-local-v1'
SCHEMA='cut-studio.fixed-tone-copy-build-v1'
MAX_WORKER=2*1024*1024
MODES=frozenset(('neutral','mono','contrast'))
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


def decode(png, *, max_edge=MAX_EDGE, max_pixels=MAX_EDGE**2):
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
            if not (1<=width<=max_edge and 1<=height<=max_edge and width*height<=max_pixels):raise ToneError('size')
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


def _compatible():
    return sys.platform=='darwin' and platform.machine()=='arm64'


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _source():
    if SOURCE.is_symlink():raise ToneError('unavailable')
    with SOURCE.open('rb') as f:body=f.read(32*1024+1)
    if not 0<len(body)<=32*1024:raise ToneError('unavailable')
    return body


def _read_owned(dfd,name,mode,limit):
    fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=dfd)
    with os.fdopen(fd,'rb') as f:
        st=os.fstat(f.fileno())
        if (not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_nlink!=1
            or stat.S_IMODE(st.st_mode)!=mode or not 0<st.st_size<=limit):
            raise ToneError('unavailable')
        body=f.read(limit+1)
        if len(body)!=st.st_size:raise ToneError('unavailable')
        return body


def _receipt(worker,source_hash):
    if not 32<=len(worker)<=MAX_WORKER:raise ToneError('unavailable')
    magic,cpu,_,kind,ncmds,command_len,_,_=struct.unpack_from('<8I',worker)
    if (magic,cpu,kind)!=(0xfeedfacf,0x0100000c,2) or not 1<=ncmds<=256 or not ncmds*8<=command_len<=len(worker)-32:
        raise ToneError('unavailable')
    return {'schema':SCHEMA,'architecture':'arm64','sourceSha256':source_hash,
            'workerSha256':_digest(worker),'workerSize':len(worker)}


def checked_worker():
    if not _compatible():raise ToneError('unavailable')
    def unique(pairs):
        result=dict(pairs)
        if len(result)!=len(pairs):raise ToneError('unavailable')
        return result
    try:
        dfd=os.open(INSTALL,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            st=os.fstat(dfd)
            if st.st_uid!=os.getuid() or stat.S_IMODE(st.st_mode)!=0o700:raise ToneError('unavailable')
            receipt=json.loads(_read_owned(dfd,'receipt.json',0o600,1024),object_pairs_hook=unique)
            worker=_read_owned(dfd,'worker',0o700,MAX_WORKER)
            expected=_receipt(worker,_digest(_source()))
            if type(receipt) is not dict or type(receipt.get('workerSize')) is not int or receipt!=expected:
                raise ToneError('unavailable')
            return worker
        finally:
            os.close(dfd)
    except (OSError,ValueError,RecursionError) as error:
        raise ToneError('unavailable') from error


def available():
    try:checked_worker()
    except ToneError:return False
    return True


def _private_write(path,body,mode):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode)
    try:
        with os.fdopen(fd,'wb') as f:
            os.fchmod(f.fileno(),mode)
            f.write(body)
    except OSError:
        path.unlink(missing_ok=True)
        raise


def _env(directory):
    return {'PATH':'/usr/bin:/bin','LC_ALL':'C','HOME':str(directory),'TMPDIR':str(directory)}


def build():
    """Explicit app-owned operator build; no request path calls this function."""
    if not _compatible() or not COMPILER.is_file() or INSTALL.exists() or INSTALL.is_symlink():
        raise ToneError('unavailable')
    try:
        with tempfile.TemporaryDirectory(prefix='.native-tone-stage-',dir=ROOT) as directory:
            stage=pathlib.Path(directory);source=stage/'tone_copy.c';worker=stage/'worker'
            code=_source()
            _private_write(source,code,0o600)
            complete=subprocess.run([str(COMPILER),'-arch','arm64','-std=c17','-O2','-Wall','-Wextra','-Werror',
                str(source),'-o',str(worker)],stdin=subprocess.DEVNULL,capture_output=True,
                cwd=stage,env=_env(stage),timeout=30,check=False)
            if complete.returncode or complete.stderr or not worker.is_file():raise ToneError('unavailable')
            with worker.open('rb') as f:body=f.read(MAX_WORKER+1)
            if _source()!=code:raise ToneError('unavailable')
            receipt=_receipt(body,_digest(code))
            # Exclusive destination creation never replaces a prior build.
            # Receipt is published last; concurrent checks fail closed until then.
            os.mkdir(INSTALL,0o700)
            created=[]
            try:
                program=INSTALL/'worker';metadata=INSTALL/'receipt.json'
                _private_write(program,body,0o700);created.append(program)
                _private_write(metadata,json.dumps(receipt,sort_keys=True).encode('ascii'),0o600);created.append(metadata)
                if checked_worker()!=body:raise ToneError('unavailable')
            except (OSError,ToneError):
                for path in created:path.unlink(missing_ok=True)
                if not any(INSTALL.iterdir()):INSTALL.rmdir()
                raise
    except (OSError,subprocess.TimeoutExpired) as error:
        raise ToneError('unavailable') from error


def _run(width,height,rgba,mode,root):
    body=checked_worker()
    with tempfile.TemporaryDirectory(prefix='.native-tone-',dir=root) as directory:
        stage=pathlib.Path(directory);worker=stage/'worker'
        try:
            _private_write(worker,body,0o700)
            return subprocess.run([str(worker),mode,str(width),str(height)],input=rgba,capture_output=True,
                cwd=stage,env=_env(stage),timeout=2,check=False)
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
        if mode=='contrast' and any(result[i]!=max(0,min(255,(5*rgba[i]-126)//4))
                                    for i in range(len(rgba)) if i%4!=3):
            raise ToneError('engine')
        return encode(width,height,profile,result)
    finally:
        GATE.release()

if __name__=='__main__':
    if sys.argv[1:]!=['--build']:
        raise SystemExit('사용법: python3 -B native_tone.py --build')
    try:build()
    except ToneError:
        raise SystemExit('Apple Silicon macOS 명령줄 도구와 비어 있는 작업기 위치를 확인하세요.')
    print('Native Tone: local worker and receipt ready.')
