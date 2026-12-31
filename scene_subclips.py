"""Bounded hard-cut suggestions on one held, registered silent CFR source."""
import hashlib
import os
import selectors
import stat
import subprocess
import time

import subclips

W,H=64,36
STRIDE=W*H*3
MAX_FRAMES=240
MAX_SCENES=12
THRESHOLD=50
ALGORITHM='rgb-mean-hard-cut-v1'
ERROR='짧은 무음 H.264 영상의 명확한 장면 경계만 분석할 수 있어요.'


def need(ok):
    if not ok:raise ValueError(ERROR)


def ranges(raw,count):
    """Exact half-open ordinal partition, or no suggested hard cuts."""
    need(type(count)is int and 2<=count<=MAX_FRAMES and type(raw)is bytes and len(raw)==count*STRIDE)
    view=memoryview(raw);cuts=[0]
    for frame in range(1,count):
        a=view[(frame-1)*STRIDE:frame*STRIDE];b=view[frame*STRIDE:(frame+1)*STRIDE]
        if sum(abs(x-y) for x,y in zip(a,b,strict=True))>=STRIDE*THRESHOLD:
            # Adjacent changes may be a one-frame flash or uncertain
            # transition. Do not guess an editable scene partition.
            need(frame-cuts[-1]>=2 and len(cuts)<MAX_SCENES)
            cuts.append(frame)
    if len(cuts)==1:return []
    need(count-cuts[-1]>=2)
    cuts.append(count)
    return [{'inFrame':a,'outFrame':b} for a,b in zip(cuts,cuts[1:])]


def decode(fd,ffmpeg,count):
    need(type(count)is int and 2<=count<=MAX_FRAMES)
    cap=count*STRIDE;limit=time.monotonic()+5
    os.lseek(fd,0,os.SEEK_SET)
    cmd=[ffmpeg,'-v','error','-nostdin','-threads','1','-filter_threads','1','-f','mov',
         '-protocol_whitelist','file','-enable_drefs','0','-use_absolute_path','0','-i',f'/dev/fd/{fd}',
         '-map','0:v:0','-an','-sn','-dn','-vf',f'scale={W}:{H}:flags=area,format=rgb24',
         '-fps_mode','passthrough','-frames:v',str(count+1),'-threads','1','-f','rawvideo','pipe:1']
    with subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                          pass_fds=(fd,),close_fds=True) as proc:
        try:
            data=bytearray();error=bytearray()
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ);sel.register(proc.stderr,selectors.EVENT_READ)
                while sel.get_map():
                    left=limit-time.monotonic();need(left>0)
                    for key,_ in sel.select(left):
                        part=os.read(key.fileobj.fileno(),65536)
                        if not part:sel.unregister(key.fileobj);continue
                        target=data if key.fileobj is proc.stdout else error
                        need(len(target)+len(part)<=(cap if target is data else 8192));target.extend(part)
            need(time.monotonic()<limit and proc.wait(timeout=max(.001,limit-time.monotonic()))==0
                 and not error and len(data)==cap)
            return bytes(data)
        finally:
            if proc.poll() is None:proc.kill();proc.wait(timeout=2)


def binding_for(a,path,fd,fps,count):
    need(path.suffix.lower()=='.mp4' and a.get('hasAudio') is False)
    st=os.fstat(fd);need(stat.S_ISREG(st.st_mode) and 0<st.st_size<=64*1024**2)
    # Same bounded descriptor identity as existing subclip source proof.
    os.lseek(fd,0,os.SEEK_SET);digest=hashlib.sha256();left=st.st_size;limit=time.monotonic()+2
    while left:
        need(time.monotonic()<limit)
        part=os.read(fd,min(1<<20,left));need(part);digest.update(part);left-=len(part)
    need(not os.read(fd,1))
    return subclips.valid_binding({'assetId':a['id'],'fps':fps,'sourceFrames':count,
        'sourceSha256':digest.hexdigest(),'metadataSha256':subclips.revision(a)},fps)


def plan(req,media,ffmpeg,ffprobe,validate,*,decoder=decode):
    need(type(req)is dict and set(req)=={'assetId','fps'} and type(req['assetId'])is str
         and subclips.SOURCE.fullmatch(req['assetId']) and type(req['fps'])is int and req['fps'] in subclips.RATES)
    aid,fps=req['assetId'],req['fps'];held=subclips.held
    try:
        with held.registry(media,[aid],ffprobe,validate,held.probe_opacity_fd) as (read,_,known,verify,paths):
            a,path=read(aid)
            need(path.suffix.lower()=='.mp4' and a.get('hasAudio') is False and 2<=a['width']<=1280
                 and 2<=a['height']<=720 and 0<a['duration']<=8)
            info=verify(aid,fps,(a['width'],a['height']));v=info['streams'][0]
            need(v.get('codec_name')=='h264' and not v.get('side_data_list'))
            count=int(v['nb_frames']);need(2<=count<=min(MAX_FRAMES,8*fps))
            _,fd=paths[path];binding=binding_for(a,path,fd,fps,count)
            cuts=ranges(decoder(fd,ffmpeg,count),count)
        # registry context rehashes the captured media + metadata and checks
        # their original identity before publishing this read-only result.
        return {'algorithm':ALGORITHM,'threshold':THRESHOLD,'binding':binding,'ranges':cuts}
    except (OSError,ValueError,TypeError,KeyError,IndexError,ArithmeticError,subprocess.SubprocessError) as exc:
        raise ValueError(ERROR) from exc
