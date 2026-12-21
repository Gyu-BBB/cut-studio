"""Bounded deterministic ZIP packaging for app-owned RGBA image2 frames."""
from __future__ import annotations

from dataclasses import dataclass
import os
import stat
import struct
from zipfile import ZIP_STORED, ZipFile, ZipInfo

PRESET='pngSequence'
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
ZIP_LARGE='PNG 시퀀스 ZIP의 최대 크기를 넘었어요.'
OUTPUT_EXISTS='이름이 같은 PNG 시퀀스 ZIP이 이미 있어요. 기존 파일을 변경하지 않았어요.'
UNSUPPORTED='PNG 시퀀스는 투명도를 보존하므로 구간 내 디프·푸시·슬라이드 전환을 지원하지 않아요.'


@dataclass(frozen=True)
class Sequence:
    start:int
    end:int
    width:int
    height:int

    @property
    def count(self):
        return self.end-self.start

    @property
    def raw_bytes(self):
        return self.count*self.width*self.height*4

    @property
    def required_disk(self):
        # Original compressed PNG plus ZIP_STORED copy; allow compression overhead.
        return self.raw_bytes*9//4+64*1024**2


def plan(region,width,height):
    if (type(region) is not tuple or len(region)!=2 or any(type(i) is not int for i in region)
        or not 0<=region[0]<region[1]<=108000):
        raise ValueError(RANGE_ONLY)
    if type(width) is not int or type(height) is not int or not 320<=width<=3840 or not 320<=height<=3840:
        raise ValueError(TOO_LARGE)
    job=Sequence(*region,width,height)
    if job.count>MAX_FRAMES or job.raw_bytes>MAX_RAW_BYTES:
        raise ValueError(TOO_LARGE)
    if job.end*width*height>MAX_PREFIX_PIXELS:
        raise ValueError(TOO_LATE)
    return job


def filename(frame):
    return f'frame_{frame:08d}.png'


def pack(frames_dir,dest,job,progress):
    """Return false on cancel; caller owns private staging and atomically publishes on success."""
    names=[filename(frame) for frame in range(job.start,job.end)]
    if {entry.name for entry in frames_dir.iterdir()}!=set(names):
        raise ValueError(INVALID_PNG)
    sizes=[]
    for name in names:
        fields=(frames_dir/name).lstat()
        if not stat.S_ISREG(fields.st_mode) or not 33<=fields.st_size<=job.width*job.height*5+65536:
            raise ValueError(INVALID_PNG)
        sizes.append(fields.st_size)
    if sum(sizes)+256*job.count>MAX_ZIP_BYTES:
        raise ValueError(ZIP_LARGE)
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
                head=frame.read(26)
                if (len(head)!=26 or head[:16]!=b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'
                    or struct.unpack('>II',head[16:24])!=(job.width,job.height) or head[24:26]!=b'\x08\x06'):
                    raise ValueError(INVALID_PNG)
                target.write(head)
                while True:
                    chunk=frame.read(BLOCK)
                    if not chunk:
                        break
                    if not progress(percent):
                        return False
                    target.write(chunk)
    if dest.stat().st_size>MAX_ZIP_BYTES:
        raise ValueError(ZIP_LARGE)
    return True


def publish(archive,destination):
    # Both are on the export volume. link publishes in one operation without
    # replacing an existing name; private staging cleanup releases the first link.
    try:
        os.link(archive,destination,follow_symlinks=False)
    except FileExistsError:
        raise ValueError(OUTPUT_EXISTS) from None
