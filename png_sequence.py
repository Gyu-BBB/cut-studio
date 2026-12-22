"""Bounded ZIP packaging for app-owned PNG or TIFF RGBA image2 frames."""
from __future__ import annotations

from dataclasses import dataclass
import os
import stat
import struct
from zipfile import ZIP_STORED, ZipFile, ZipInfo

PRESET='pngSequence'
TIFF='tiffSequence'
PRESETS=frozenset((PRESET,TIFF))
MAX_FRAMES=240
MAX_RAW_BYTES=512*1024**2
MAX_PREFIX_PIXELS=12_000_000_000
MAX_ZIP_BYTES=544*1024**2
BLOCK=1 << 20
RANGE_ONLY='PNG 시퀀스는 시작과 끝을 지정한 구간에서만 내보낼 수 있어요.'
TOO_LARGE='PNG 시퀀스는 최대 240장과 RGBA 기준 512 MiB까지 내보낼 수 있어요. 구간을 줄이세요.'
TOO_LATE='이 위치까지 계산할 PNG 시퀀스 프레임이 너무 많아요. 해상도를 낮추거나 구간을 앞당기세요.'
DISK_LOW='PNG 시퀀스 임시 저장 공간이 부족해요.'
INVALID_PNG='PNG 시퀀스 프레임이 누락되었거나 RGBA 출력이 올바르지 않아요.'
INVALID_TIFF='TIFF 시퀀스의 비압축 8비트 RGBA 프레임을 확인하지 못했어요.'
ZIP_LARGE='PNG 시퀀스 ZIP의 최대 크기를 넘었어요.'
OUTPUT_EXISTS='이름이 같은 PNG 시퀀스 ZIP이 이미 있어요. 기존 파일을 변경하지 않았어요.'
UNSUPPORTED='PNG 시퀀스는 투명도를 보존하므로 구간 내 디프·푸시·슬라이드 전환을 지원하지 않아요.'


@dataclass(frozen=True)
class Sequence:
    start:int
    end:int
    width:int
    height:int
    preset:str=PRESET

    @property
    def codec(self):
        return ('tiff', ('-compression_algo','raw')) if self.preset==TIFF else ('png',('-compression_level','6'))

    @property
    def count(self):
        return self.end-self.start

    @property
    def raw_bytes(self):
        return self.count*self.width*self.height*4

    @property
    def required_disk(self):
        # Staged frame plus ZIP_STORED copy; allow codec and directory overhead.
        return self.raw_bytes*9//4+64*1024**2


def msg(preset,message):
    return message.replace('PNG','TIFF') if preset==TIFF else message


def plan(region,width,height,preset=PRESET):
    if (type(region) is not tuple or len(region)!=2 or any(type(i) is not int for i in region)
        or not 0<=region[0]<region[1]<=108000):
        raise ValueError(msg(preset,RANGE_ONLY))
    if type(width) is not int or type(height) is not int or not 320<=width<=3840 or not 320<=height<=3840:
        raise ValueError(msg(preset,TOO_LARGE))
    job=Sequence(*region,width,height,preset)
    if job.count>MAX_FRAMES or job.raw_bytes>MAX_RAW_BYTES:
        raise ValueError(msg(preset,TOO_LARGE))
    if job.end*width*height>MAX_PREFIX_PIXELS:
        raise ValueError(msg(preset,TOO_LATE))
    return job


def filename(frame,extension='png'):
    return f'frame_{frame:08d}.{extension}'


def verify_tiff(frame, size, job):
    # Strictly validate the shape written by our own FFmpeg TIFF encoder. Its
    # raw strips are contiguous; the alpha must be unassociated (TIFF tag 338).
    def unpack(fmt,offset):
        fmt='<'+fmt
        n=struct.calcsize(fmt)
        if not 0<=offset<=size-n:raise ValueError(INVALID_TIFF)
        frame.seek(offset)
        return struct.unpack(fmt,frame.read(n))
    if frame.read(4)!=b'II*\0':raise ValueError(INVALID_TIFF)
    (ifd,)=unpack('I',4)
    (n,)=unpack('H',ifd)
    if not 12<=n<=24 or size!=ifd+2+12*n+4 or unpack('I',size-4)!=(0,):
        raise ValueError(INVALID_TIFF)
    tags={}
    for i in range(n):
        tag,fmt,count,value=unpack('HHII',ifd+2+12*i)
        if tag in tags:raise ValueError(INVALID_TIFF)
        tags[tag]=(fmt,count,value)
    mandatory={256:(4,1,job.width),257:(4,1,job.height),259:(3,1,1),
               262:(3,1,2),277:(3,1,4),338:(3,1,2)}
    if any(tags.get(tag)!=fields for tag,fields in mandatory.items()):
        raise ValueError(INVALID_TIFF)
    bitfmt,bitcount,bitofs=tags.get(258,(0,0,0))
    rowsfmt,rowscnt,rows=tags.get(278,(0,0,0))
    if ((bitfmt,bitcount)!=(3,4) or unpack('4H',bitofs)!=(8,8,8,8) or
            (rowsfmt,rowscnt)!=(4,1) or rows<1 or
            tags.get(284,(3,1,1))!=(3,1,1) or tags.get(274,(3,1,1))!=(3,1,1)):
        raise ValueError(INVALID_TIFF)
    strips=(job.height+rows-1)//rows
    def values(tag):
        fmt,n,data=tags.get(tag,(0,0,0))
        if (fmt,n)!=(4,strips):raise ValueError(INVALID_TIFF)
        return (data,) if strips==1 else unpack(f'{strips}I',data)
    offset=8
    for i,(actual,length) in enumerate(zip(values(273),values(279))):
        expected=4*job.width*min(rows,job.height-i*rows)
        if actual!=offset or length!=expected:raise ValueError(INVALID_TIFF)
        offset+=length
    if offset>ifd:raise ValueError(INVALID_TIFF)
    frame.seek(0)


def pack(frames_dir,dest,job,progress):
    """Return false on cancel; caller owns private staging and atomically publishes on success."""
    tiff=job.preset==TIFF
    invalid=INVALID_TIFF if tiff else INVALID_PNG
    names=[filename(frame,job.codec[0]) for frame in range(job.start,job.end)]
    if {entry.name for entry in frames_dir.iterdir()}!=set(names):
        raise ValueError(invalid)
    sizes=[]
    for name in names:
        fields=(frames_dir/name).lstat()
        if not stat.S_ISREG(fields.st_mode) or not 33<=fields.st_size<=job.width*job.height*5+65536:
            raise ValueError(invalid)
        sizes.append(fields.st_size)
    if sum(sizes)+256*job.count>MAX_ZIP_BYTES:
        raise ValueError(msg(job.preset,ZIP_LARGE))
    with ZipFile(dest,'x',compression=ZIP_STORED,allowZip64=False) as archive:
        for n,name in enumerate(names):
            percent=94+min(5,(n*6)//job.count)
            if not progress(percent):
                return False
            info=ZipInfo(name,date_time=(1980,1,1,0,0,0))
            info.create_system=3
            info.external_attr=0o600<<16
            info.file_size=sizes[n]
            with (frames_dir/name).open('rb') as frame, archive.open(info,'w') as target:
                if tiff:
                    verify_tiff(frame,sizes[n],job)
                else:
                    head=frame.read(26)
                    if (len(head)!=26 or head[:16]!=b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'
                        or struct.unpack('>II',head[16:24])!=(job.width,job.height) or head[24:26]!=b'\x08\x06'):
                        raise ValueError(invalid)
                    target.write(head)
                while True:
                    chunk=frame.read(BLOCK)
                    if not chunk:
                        break
                    if not progress(percent):
                        return False
                    target.write(chunk)
    if dest.stat().st_size>MAX_ZIP_BYTES:
        raise ValueError(msg(job.preset,ZIP_LARGE))
    return True


def publish(archive,destination,preset=PRESET):
    # Both are on the export volume. link publishes in one operation without
    # replacing an existing name; private staging cleanup releases the first link.
    try:
        os.link(archive,destination,follow_symlinks=False)
    except FileExistsError:
        raise ValueError(msg(preset,OUTPUT_EXISTS)) from None
