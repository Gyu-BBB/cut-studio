"""Exact per-channel envelopes for bounded canonical registered stereo PCM16 WAV."""
import os,re,stat,struct,time
from pathlib import Path
import audio_wave

RATE=48000
MAX_SAMPLES=RATE*10
BINS=320
TIMEOUT=2
NUMBER=re.compile(r'(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{1,3})?\Z')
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

def exact_read(fd,count,deadline):
    out=bytearray()
    while len(out)<count:
        require(time.monotonic()<deadline)
        part=os.read(fd,min(65536,count-len(out)))
        require(part);out.extend(part)
    return bytes(out)

def waveform(asset,path,query):
    require(type(query)is dict and set(query)=={'start','duration'})
    start=samples(query,'start');length=samples(query,'duration')
    require(0<length<=MAX_SAMPLES)
    extent=asset.get('nativeWavSamples')
    if (asset.get('type')!='audio' or asset.get('hasAudio') is not True or type(extent)is not int or not 0<extent<=0x3ffffff0 or Path(path).suffix.lower()!='.wav'):
        return {'state':'unsupported'}
    require(0<=start<extent)
    length=min(length,extent-start)
    if not audio_wave._SLOTS.acquire(blocking=False):return {'state':'busy'}
    try:
        try:return _read(path,extent,start,length)
        except OSError:raise ValueError(ERROR) from None
    finally:audio_wave._SLOTS.release()

def _read(path,extent,start,length):
    deadline=time.monotonic()+TIMEOUT
    path=Path(path)
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    try:
        before=os.fstat(fd)
        require(stat.S_ISREG(before.st_mode) and before.st_uid==os.geteuid() and before.st_nlink==1 and not before.st_mode&0o022 and identity(before)==identity(path.lstat()))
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
        require(time.monotonic()<deadline and identity(before)==identity(os.fstat(fd))==identity(path.lstat()))
        return {'state':'complete','sampleRate':RATE,'startSample':start,'sampleCount':length,'stepSamples':block,'channels':['left','right'],'peaks':peaks}
    finally:os.close(fd)
