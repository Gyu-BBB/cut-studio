"""Exact per-channel envelopes for bounded canonical registered stereo PCM16 WAV."""
import json,os,re,stat,struct,time
from pathlib import Path
import audio_wave

RATE=48000
MAX_SAMPLES=RATE*10
BINS=320
TIMEOUT=2
META_CAP=2*1024**2
NUMBER=re.compile(r'(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{1,3})?\Z')
ID=re.compile(r'[0-9a-f]{32}\Z')
ERROR='지원되는 스테레오 WAV의 파형을 확인할 수 없어요.'

def require(ok):
    if not ok:raise ValueError(ERROR)

def samples(query,key):
    v=query.get(key)
    require(type(v)is list and len(v)==1 and type(v[0])is str and NUMBER.fullmatch(v[0]))
    integer,_,fraction=v[0].partition('.')
    return int(integer)*RATE+int(fraction.ljust(3,'0') or '0')*48

def identity(s):
    return s.st_dev,s.st_ino,s.st_uid,s.st_mode,s.st_nlink,s.st_size,s.st_mtime_ns,s.st_ctime_ns

def owned_file(s):
    return stat.S_ISREG(s.st_mode) and s.st_uid==os.geteuid() and s.st_nlink==1 and not s.st_mode&0o022

def exact_read(fd,count,deadline):
    out=bytearray()
    while len(out)<count:
        require(time.monotonic()<deadline)
        part=os.read(fd,min(65536,count-len(out)))
        require(part);out.extend(part)
    return bytes(out)

def waveform(media_dir,aid,query,validate):
    require(type(aid)is str and ID.fullmatch(aid))
    require(type(query)is dict and set(query)=={'start','duration'})
    start=samples(query,'start');length=samples(query,'duration')
    require(0<length<=MAX_SAMPLES)
    if not audio_wave._SLOTS.acquire(blocking=False):return {'state':'busy'}
    try:
        try:return _capture(media_dir,aid,start,length,validate)
        except (OSError,ValueError,TypeError,KeyError,RecursionError):raise ValueError(ERROR) from None
    finally:audio_wave._SLOTS.release()

def _capture(media_dir,aid,start,length,validate):
    deadline=time.monotonic()+TIMEOUT
    root=Path(media_dir)
    require(root.resolve(strict=True)==root)
    rootfd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC)
    try:
        root_before=os.fstat(rootfd)
        require(stat.S_ISDIR(root_before.st_mode) and root_before.st_uid==os.geteuid() and not root_before.st_mode&0o022 and identity(root_before)==identity(root.lstat()))
        flags=os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC
        meta_name=aid+'.json';source_name=aid+'.wav'
        meta=os.open(meta_name,flags,dir_fd=rootfd)
        try:
            m=os.fstat(meta)
            require(owned_file(m) and m.st_dev==root_before.st_dev and 0<m.st_size<=META_CAP and identity(m)==identity(os.stat(meta_name,dir_fd=rootfd,follow_symlinks=False)))
            receipt=exact_read(meta,m.st_size,deadline)
            def unique(pairs):
                out=dict(pairs);require(len(out)==len(pairs));return out
            asset=validate(aid,json.loads(receipt,object_pairs_hook=unique,parse_constant=lambda _: (_ for _ in ()).throw(ValueError(ERROR))))
            require(type(asset)is dict and asset.get('id')==aid and asset.get('filename')==source_name)
            extent=asset.get('nativeWavSamples')
            require(asset.get('type')=='audio' and asset.get('hasAudio') is True and type(extent)is int and 0<extent<=0x3ffffff0 and 0<=start<extent)
            length=min(length,extent-start)
            source=os.open(source_name,flags,dir_fd=rootfd)
            try:
                f=os.fstat(source)
                require(owned_file(f) and f.st_dev==root_before.st_dev and identity(f)==identity(os.stat(source_name,dir_fd=rootfd,follow_symlinks=False)))
                result=_read(source,f,extent,start,length,deadline)
                require(os.lseek(meta,0,os.SEEK_SET)==0 and exact_read(meta,m.st_size,deadline)==receipt)
                require(time.monotonic()<deadline and identity(m)==identity(os.fstat(meta))==identity(os.stat(meta_name,dir_fd=rootfd,follow_symlinks=False)))
                require(identity(f)==identity(os.fstat(source))==identity(os.stat(source_name,dir_fd=rootfd,follow_symlinks=False)))
                require(identity(root_before)==identity(os.fstat(rootfd))==identity(root.lstat()))
                return result
            finally:os.close(source)
        finally:os.close(meta)
    finally:os.close(rootfd)

def _read(fd,before,extent,start,length,deadline):
    if before.st_size!=44+extent*4:return {'state':'unsupported'}
    header=exact_read(fd,44,deadline)
    # Exact little-endian PCM format, no extra chunks or hidden offsets.
    expected=struct.pack('<4sI4s4sIHHIIHH4sI',b'RIFF',36+extent*4,b'WAVE',b'fmt ',16,1,2,RATE,RATE*4,4,16,b'data',extent*4)
    if header!=expected:return {'state':'unsupported'}
    require(os.lseek(fd,44+start*4,os.SEEK_SET)==44+start*4)
    block=(length+BINS-1)//BINS
    peaks=[]
    for begin in range(0,length,block):
        count=min(block,length-begin)
        raw=exact_read(fd,count*4,deadline)
        left_min=right_min=32767;left_max=right_max=-32768
        for l,r in struct.iter_unpack('<hh',raw):
            left_min=min(left_min,l);left_max=max(left_max,l)
            right_min=min(right_min,r);right_max=max(right_max,r)
        peaks.append([[left_min,left_max],[right_min,right_max]])
    return {'state':'complete','sampleRate':RATE,'startSample':start,'sampleCount':length,'stepSamples':block,'channels':['left','right'],'peaks':peaks}
