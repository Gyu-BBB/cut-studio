"""Separate QA03 final-file guard; never used by the short workbench.

Same (or stricter) short CPU/free/RSS/nice/disk/outside-worker limits, plus
full QA03 idle90/15. Distinct bounded scratch capacities are required by
one continuous float audio stream and the existing 256 MiB full-output
ceiling; no previous guard or threshold is modified.
"""
import hashlib
import math
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import time

import chunk_export_resource_guard as short
from qa import long_chunk_plan as q

ERROR='QA03_LONG_FINAL_RESOURCE_UNAVAILABLE'
PCM_BYTES=q.TOTAL_SAMPLES*2*4
PCM_DECODE_CAP=(q.TOTAL_SAMPLES+1024)*2*2
AAC_CAP=32*1024**2
MANIFEST_CAP=128*1024
RECEIPT_CAP=128*1024
STDERR_CAP=1024**2
METADATA_CAP=16*1024**2
# Fixed stage names; no general per-file allowance and no input media staged.
FILE_CAPS={'concat.ffconcat':MANIFEST_CAP,'continuous.f32':PCM_BYTES,
           'audio.m4a':AAC_CAP,'final.mp4':q.MAX_TOTAL_BYTES,
           'audio-receipt.json':RECEIPT_CAP}
STAGE_CAP=sum(FILE_CAPS.values())
MAX_TIMEOUT=18*60
IDLE_START=90
IDLE_ACTIVE=15


def need(ok):
    if not ok:raise ValueError(ERROR)


def inventory(stage):
    root=stage.lstat()
    need(stat.S_ISDIR(root.st_mode) and root.st_uid==os.geteuid()
         and stat.S_IMODE(root.st_mode)==0o700)
    files={}
    for p in stage.iterdir():
        st=p.lstat()
        need(p.name in FILE_CAPS and stat.S_ISREG(st.st_mode) and st.st_uid==os.geteuid()
             and st.st_nlink==1 and not st.st_mode&0o022 and 0<=st.st_size<=FILE_CAPS[p.name])
        files[p.name]=st.st_size
    return files


def idle_seconds():
    raw=subprocess.check_output(['/usr/sbin/ioreg','-r','-c','IOHIDSystem'],timeout=3,text=True)
    values=re.findall(r'"HIDIdleTime"\s*=\s*([0-9]+)',raw)
    need(len(values)==1)
    return int(values[0])/1e9


def enforce(sample,idle,files,starting,*,stdout_bytes=0,stderr_bytes=0,cap=0):
    need(type(starting) is bool and type(sample) is dict and type(files) is dict)
    conditions=(('outsideCPU',0,short.START_CPU if starting else short.ACTIVE_CPU),
                ('freePercent',short.START_FREE if starting else short.ACTIVE_FREE,100),
                ('rssMiB',0,short.MAX_RSS_MIB),('diskGiB',short.MIN_DISK_GIB,float('inf')))
    for key,low,high in conditions:
        v=sample.get(key)
        need(type(v) in (int,float) and math.isfinite(v) and low<=v<=high)
    need(sample.get('outsideWorkers') is False and type(idle) in (float,int)
         and math.isfinite(idle) and idle>=(IDLE_START if starting else IDLE_ACTIVE))
    if not starting:
        v=sample.get('childNice')
        need(v is None or type(v) is int and v>=short.MIN_NICE)
    need(all(k in FILE_CAPS and type(v) is int and 0<=v<=FILE_CAPS[k] for k,v in files.items()))
    stage=sum(files.values())
    sampled_stage=sample.get('stageBytes');sampled_max=sample.get('maxStageFileBytes')
    need(type(sampled_stage) is int and type(sampled_max) is int
         and 0<=sampled_max<=min(sampled_stage,max(FILE_CAPS.values()))
         and 0<=sampled_stage<=STAGE_CAP and stage<=STAGE_CAP)
    # While a known writer is active, these two adjacent scans legitimately
    # see different sizes. Both bounded samples count; no unmeasured file
    # or missing telemetry is accepted. A quiescent startup must agree.
    if starting:need(sampled_stage==stage and sampled_max==max(files.values(),default=0))
    need(type(cap) is int and 0<=cap<=PCM_DECODE_CAP
         and type(stdout_bytes) is int and 0<=stdout_bytes<=cap
         and type(stderr_bytes) is int and 0<=stderr_bytes<=STDERR_CAP
         and max(stage,sampled_stage)+stdout_bytes+stderr_bytes<=STAGE_CAP+PCM_DECODE_CAP+STDERR_CAP)


def check(stage,starting,child=None,*,stdout_bytes=0,stderr_bytes=0,cap=0):
    try:
        # Separate stage scans are independently bounded; startup is quiescent.
        # Unavailable telemetry defers rather than attributing other workers.
        sample=short.sample(stage,child)
        files=inventory(stage);idle=idle_seconds()
        enforce(sample,idle,files,starting,stdout_bytes=stdout_bytes,stderr_bytes=stderr_bytes,cap=cap)
    except (OSError,ValueError,TypeError,subprocess.SubprocessError):raise ValueError(ERROR) from None


def checked_run(args,stage,timeout,cap,*,digest_stdout=False):
    """Internal fixed QA command child. No retries, no unrelated kills.
    Large PCM decode stdout is hashed incrementally, never returned to RAM."""
    need(type(timeout) in (int,float) and 0<timeout<=MAX_TIMEOUT and type(cap) is int
         and 0<=cap<=(PCM_DECODE_CAP if digest_stdout else METADATA_CAP))
    check(stage,True,cap=cap)
    with tempfile.TemporaryFile(dir=stage) as out,tempfile.TemporaryFile(dir=stage) as err:
        proc=subprocess.Popen(['/usr/bin/nice','-n',str(short.NICE),*map(str,args)],
            stdin=subprocess.DEVNULL,stdout=out,stderr=err)
        start=time.monotonic()
        try:
            while proc.poll() is None:
                need(time.monotonic()-start<=timeout)
                check(stage,False,proc.pid,stdout_bytes=os.fstat(out.fileno()).st_size,
                      stderr_bytes=os.fstat(err.fileno()).st_size,cap=cap)
                time.sleep(.25)
            need(proc.returncode==0)
            size=os.fstat(out.fileno()).st_size;errors=os.fstat(err.fileno()).st_size
            check(stage,False,stdout_bytes=size,stderr_bytes=errors,cap=cap)
            # -v error commands must not emit decoder errors even on exit0.
            need(errors==0)
            out.seek(0)
            if digest_stdout:
                h=hashlib.sha256();count=0
                while block:=out.read(1024*1024):
                    h.update(block);count+=len(block)
                    need(count<=cap)
                need(count==size)
                check(stage,False,stdout_bytes=size,stderr_bytes=errors,cap=cap)
                return count,h.hexdigest()
            body=out.read(cap+1);need(len(body)==size)
            return body
        finally:
            if proc.poll() is None:proc.kill();proc.wait()
