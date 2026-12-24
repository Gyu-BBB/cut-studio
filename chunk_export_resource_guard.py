"""Conservative opt-in three-second 4K workbench child gate (not full QA gate)."""
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

ERROR='CHUNK_4K_RESOURCE_UNAVAILABLE'
START_CPU=185
ACTIVE_CPU=200
START_FREE=65
ACTIVE_FREE=45
MAX_RSS_MIB=3072
MIN_DISK_GIB=2
MAX_STAGE_BYTES=96*1024**2
MAX_STAGE_FILE_BYTES=16*1024**2
MIN_NICE=12
NICE=15

def violated_field(sample,starting):
    """First failed field, using the exact existing fail-closed thresholds."""
    checks=(('outsideCPU',lambda v:0<=v<=(START_CPU if starting else ACTIVE_CPU)),
        ('freePercent',lambda v:(START_FREE if starting else ACTIVE_FREE)<=v<=100),
        ('rssMiB',lambda v:0<=v<=MAX_RSS_MIB),('stageBytes',lambda v:0<=v<=MAX_STAGE_BYTES),
        ('maxStageFileBytes',lambda v:0<=v<=MAX_STAGE_FILE_BYTES),('diskGiB',lambda v:v>=MIN_DISK_GIB))
    for key,check in checks:
        value=sample.get(key)
        if type(value) not in (int,float) or not math.isfinite(value) or not check(value):
            return key
    if sample.get('outsideWorkers') is not False:return 'outsideWorkers'
    if not starting and sample.get('childNice') is not None:
        if type(sample['childNice']) is not int or sample['childNice']<MIN_NICE:return 'childNice'
    return None


def enforce(sample,starting):
    if violated_field(sample,starting) is not None:raise ValueError(ERROR)

def sample(directory,child=None):
    # Never return process IDs/names or command paths to clients.
    raw=subprocess.check_output(['/bin/ps','-axo','pid=,ppid=,rss=,pcpu=,nice=,comm='],
        timeout=3,text=True)
    rows=[]
    for line in raw.splitlines():
        a=line.strip().split(None,5)
        if len(a)!=6:raise ValueError(ERROR)
        pid,ppid,rss,nice=int(a[0]),int(a[1]),int(a[2]),int(a[4]);cpu=float(a[3])
        if not math.isfinite(cpu) or min(pid,ppid,rss,cpu)<0:raise ValueError(ERROR)
        rows.append((pid,ppid,rss,cpu,nice,Path(a[5]).name))
    if not rows:raise ValueError(ERROR)
    children={child} if child is not None else set()
    while True:
        expanded=children|{r[0] for r in rows if r[1] in children}
        if expanded==children:break
        children=expanded
    # Only our guarded child tree is exempted from outside-CPU accounting;
    # don't assume a system VideoToolbox worker belongs to us.
    outside=[r for r in rows if r[0] not in children]
    pressure=subprocess.check_output(['/usr/bin/memory_pressure','-Q'],timeout=3,text=True)
    match=re.search(r'System-wide memory free percentage: (\d+)%',pressure)
    if not match:raise ValueError(ERROR)
    stage=0;max_file=0
    for entry in directory.iterdir():
        if entry.is_symlink() or not entry.is_file():raise ValueError(ERROR)
        size=entry.stat().st_size;stage+=size;max_file=max(max_file,size)
    return {'outsideCPU':round(sum(r[3] for r in outside)),
        'freePercent':int(match[1]),'rssMiB':sum(r[2] for r in rows if r[0] in children)/1024,
        'outsideWorkers':any(r[5] in ('ffmpeg','ffprobe') for r in outside),
        'childNice':min((r[4] for r in rows if r[0] in children),default=None),
        'diskGiB':shutil.disk_usage(directory).free/1024**3,'stageBytes':stage,'maxStageFileBytes':max_file}

def checked_run(args,directory,timeout,cap):
    """One explicit command only; failure kills only its own child, no retries."""
    enforce(sample(directory),True)
    # Temporary descriptors avoid blocked pipes and permit live byte checks.
    with tempfile.TemporaryFile(dir=directory) as out,tempfile.TemporaryFile(dir=directory) as err:
        proc=subprocess.Popen(['/usr/bin/nice','-n',str(NICE),*map(str,args)],
            stdin=subprocess.DEVNULL,stdout=out,stderr=err)
        start=time.monotonic()
        try:
            while proc.poll() is None:
                if time.monotonic()-start>timeout:raise ValueError(ERROR)
                enforce(sample(directory,proc.pid),False)
                if os.fstat(out.fileno()).st_size>cap or os.fstat(err.fileno()).st_size>1024**2:raise ValueError(ERROR)
                time.sleep(.25)
            if proc.returncode!=0:raise ValueError(ERROR)
            enforce(sample(directory),False)
            if os.fstat(out.fileno()).st_size>cap or os.fstat(err.fileno()).st_size>1024**2:raise ValueError(ERROR)
            out.seek(0);return out.read(cap+1)
        finally:
            if proc.poll() is None:proc.kill();proc.wait()
