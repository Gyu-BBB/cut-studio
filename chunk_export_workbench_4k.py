"""Opt-in explicit three-second experimental HEVC checkpoint export.

Only ordinary *saved* certified neutral sources. No normal render fallback,
arbitrary path, background retry, or pixel-identical output contract.
"""
import hashlib
import fcntl
import json
import os
from pathlib import Path
import platform
import re
import stat
import subprocess
import tempfile
import threading
import uuid

import bounded_cut_mix as bounded
import chunk_export_resource_guard as resource_guard
from dataclasses import dataclass
from contextvars import ContextVar
from mask_extent_store import _dir,_read,decode

MODE='CUT_STUDIO_EXPERIMENTAL_CHUNK_EXPORT'
PROFILE='experimental-chunked-hevc-v1'
ROOT='chunk-export-jobs-v1'
ERROR='CHUNK_EXPORT_REFUSED'
MAX_SOURCE=8*1024**2
MAX_OUTPUT=16*1024**2
MAX_STATE=64*1024
MAX_JOBS=4
W,H=1280,720
VIDEO=['-c:v','hevc_videotoolbox','-allow_sw','0','-profile:v','main','-q:v','65','-tag:v','hvc1']
AUDIO=['-c:a','aac','-b:a','192k']
FORMAT=['-movflags','+faststart']
@dataclass(frozen=True)
class Profile:
    name:str
    root:str
    width:int
    height:int
    guarded:bool=False
    @property
    def filter(self):
        return f'trim=end_frame=30,settb=1/30,setpts=N,scale={self.width}:{self.height}:flags=bicubic,setsar=1,format=rgba,format=yuv420p'

PROFILE_720=Profile(PROFILE,ROOT,W,H)
PROFILE_4K=Profile('experimental-chunked-hevc-4k-v1','chunk-export-4k-jobs-v1',3840,2160,True)
CURRENT=ContextVar('chunk_profile',default=PROFILE_720)
STAGE=ContextVar('chunk_stage',default=None)

FIELDS=('codec_name','profile','width','height','pix_fmt','color_range','color_space','color_transfer','color_primaries','chroma_location','sample_aspect_ratio','r_frame_rate','avg_frame_rate','time_base','codec_tag_string','extradata_hash')
ID=re.compile(r'[A-Za-z0-9_-]{1,64}\Z',re.ASCII)
JOB=re.compile(r'[a-f0-9]{32}\Z',re.ASCII)
SHA=re.compile(r'[a-f0-9]{64}\Z',re.ASCII)
LOCK=threading.Lock()

def need(ok,code=ERROR):
    if not ok:raise ValueError(code)

def matches(regex,value):return type(value) is str and regex.fullmatch(value) is not None

def digest(data):return hashlib.sha256(data).hexdigest()

def encoded(value):return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()

def write(fd,name,body,replace=False):
    tmp='.'+uuid.uuid4().hex+'.tmp'
    try:
        f=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd)
        with os.fdopen(f,'wb') as out:out.write(body);out.flush();os.fsync(out.fileno())
        if replace:os.replace(tmp,name,src_dir_fd=fd,dst_dir_fd=fd)
        else:
            os.link(tmp,name,src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
            os.unlink(tmp,dir_fd=fd)
        os.fsync(fd)
    finally:
        try:os.unlink(tmp,dir_fd=fd)
        except FileNotFoundError:pass

def root_fd(data,create=False):
    path=data/CURRENT.get().root
    if create:
        try:path.mkdir(mode=0o700)
        except FileExistsError:pass
    fd=_dir(path,True)
    try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except OSError:
        os.close(fd);raise ValueError('CHUNK_BUSY') from None
    return fd

def job_fd(root,ident):
    need(matches(JOB,ident))
    fd=os.open(ident,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=root)
    st=os.fstat(fd)
    if st.st_uid!=os.geteuid() or stat.S_IMODE(st.st_mode)!=0o700:
        os.close(fd);raise ValueError(ERROR)
    return fd

def exact(raw,fields,approval=False):
    need(type(raw) is dict and set(raw)==set(fields.split()))
    if approval:need(raw.get('approve') is True)

def run(ff,args,timeout=30,cap=MAX_OUTPUT):
    args=list(args)
    if CURRENT.get().guarded and isinstance(args[-1],Path):
        args[-1:-1]=['-fs',str(MAX_OUTPUT)]
    command=[ff,'-v','error','-nostdin','-filter_complex_threads','1',*map(str,args)]
    if CURRENT.get().guarded:
        command[1:1]=['-xerror','-filter_threads','1']
        out=resource_guard.checked_run(command,STAGE.get(),timeout,cap)
    else:out=subprocess.run(command,capture_output=True,check=True,timeout=timeout).stdout
    need(len(out)<=cap)
    return out

def probe(ff,path):
    command=[ff,'-v','error','-protocol_whitelist','file','-f','mov','-enable_drefs','0',
        '-use_absolute_path','0','-show_streams','-show_packets','-show_frames','-show_data_hash','sha256',
        '-of','json',str(path)]
    if CURRENT.get().guarded:
        command[-1:-1]=['-threads','1']
        out=resource_guard.checked_run(command,STAGE.get(),20,2*1024**2)
    else:out=subprocess.run(command,capture_output=True,check=True,timeout=10).stdout
    need(len(out)<=2*1024**2)
    val=json.loads(out);mixed=val.pop('packets_and_frames',[])
    val.setdefault('frames',[x for x in mixed if x['type']=='frame'])
    val.setdefault('packets',[x for x in mixed if x['type']=='packet'])
    return val

def config(ffmpeg,ffprobe):
    profile=CURRENT.get()
    return digest(encoded({'profile':profile.name,'codec':VIDEO,'audio':AUDIO,'format':FORMAT,'graph':profile.filter,
        'code':digest(Path(__file__).read_bytes()),'bounded':digest(Path(bounded.__file__).read_bytes()),
        'guardCode':digest(Path(resource_guard.__file__).read_bytes()),'platform':platform.mac_ver()[0],'tools':[digest(subprocess.check_output([f,'-version'],timeout=5)) for f in (ffmpeg,ffprobe)]}))

def load_binding(data,projects,media,ident,ffmpeg,ffprobe):
    need(matches(ID,ident))
    fd=_dir(projects,False)
    try:raw=_read(fd,ident+'.cutstudio.json',2*1024**2)
    finally:os.close(fd)
    doc=decode(raw);need(type(doc) is dict and doc.get('id')==ident)
    selected=bounded.candidate(doc)
    need(selected is not None and (doc['width'],doc['height'],doc['fps'])==(CURRENT.get().width,CURRENT.get().height,30),'CHUNK_PROFILE_UNSUPPORTED')
    clips,dims=selected
    need(len(clips)==3 and dims==(320,180) and all(c['duration']==1 for c in clips),'CHUNK_PROFILE_UNSUPPORTED')
    source_records=[];source_bytes=[];metadata=[]
    fd=_dir(media,False)
    try:
        for clip in clips:
            aid=clip['assetId'];need(matches(ID,aid))
            meta_raw=_read(fd,aid+'.json',MAX_STATE)
            meta=decode(meta_raw);name=meta.get('filename')
            need(meta.get('id')==aid and type(name) is str and Path(name).name==name and name.endswith('.mp4'))
            body=_read(fd,name,MAX_SOURCE)
            need(_read(fd,aid+'.json',MAX_STATE)==meta_raw)
            source_records.append([aid,digest(meta_raw),digest(body)])
            source_bytes.append(body);metadata.append(meta)
    finally:os.close(fd)
    revision=digest(raw)
    binding=digest(encoded({'project':ident,'revision':revision,'sources':source_records,'config':config(ffmpeg,ffprobe)}))
    return revision,binding,doc,clips,source_bytes,metadata

def stage_sources(directory,bodies):
    paths=[]
    for i,body in enumerate(bodies):
        path=directory/f'source{i}.mp4';path.write_bytes(body);path.chmod(0o600);paths.append(path)
    return paths

def verify_sources(doc,clips,paths,metadata,ffprobe):
    staged={c['assetId']:(m|{'filename':p.name},p) for c,m,p in zip(clips,metadata,paths)}
    def reader(args):
        result=subprocess.run(args,capture_output=True,check=True,timeout=5).stdout
        return result if len(result)<=2*1024**2 else None
    selected=bounded.verify(doc,staged.__getitem__,ffprobe,lambda _:['-protocol_whitelist','file','-f','mov'],reader)
    need(selected is not None and selected[2],'CHUNK_MEDIA_NOT_CERTIFIED')

def preflight(data,projects,media,raw,ffmpeg,ffprobe):
    exact(raw,'id')
    rev,binding,doc,clips,bodies,meta=load_binding(data,projects,media,raw['id'],ffmpeg,ffprobe)
    with tempfile.TemporaryDirectory(prefix='cut-chunk-preflight-',dir=data) as temp:
        paths=stage_sources(Path(temp),bodies)
        verify_sources(doc,clips,paths,meta,ffprobe)
    return {'projectId':raw['id'],'revision':rev,'binding':binding,'eligible':True,'frames':90,
        'segmentCount':3,'profile':CURRENT.get().name,'pixelIdentical':False}

def public(state):
    n=len(state['parts']);complete=state['final'] is not None
    return {'jobId':state['jobId'],'binding':state['binding'],'completedSegments':n,'segmentCount':3,
        'state':'complete' if complete else 'ready' if n==3 else 'paused','downloadReady':complete}

def create(data,projects,media,raw,ffmpeg,ffprobe):
    exact(raw,'id revision binding approve',True)
    rev,binding,doc,clips,bodies,meta=load_binding(data,projects,media,raw['id'],ffmpeg,ffprobe)
    need(raw['revision']==rev and raw['binding']==binding,'CHUNK_BINDING_MISMATCH')
    with tempfile.TemporaryDirectory(prefix='cut-chunk-create-',dir=data) as temp:
        verify_sources(doc,clips,stage_sources(Path(temp),bodies),meta,ffprobe)
    root=root_fd(data,True);ident=uuid.uuid4().hex;fd=None
    try:
        with os.scandir(root) as entries:need(sum(1 for _ in entries)<MAX_JOBS,'CHUNK_JOB_LIMIT')
        os.mkdir(ident,0o700,dir_fd=root);fd=job_fd(root,ident)
        state={'jobId':ident,'profile':CURRENT.get().name,'projectId':raw['id'],'revision':rev,'binding':binding,
            'parts':[],'final':None}
        write(fd,'state.json',encoded(state))
        return public(state)
    finally:
        if fd is not None:os.close(fd)
        os.close(root)

def state_read(fd,ident,binding):
    state=decode(_read(fd,'state.json',MAX_STATE,True))
    need(type(state) is dict and set(state)=={'jobId','profile','projectId','revision','binding','parts','final'}
        and state['jobId']==ident and state['profile']==CURRENT.get().name and state['binding']==binding
        and matches(SHA,binding) and matches(SHA,state['revision']) and matches(ID,state['projectId'])
        and type(state['parts']) is list and len(state['parts'])<=3)
    need(state['final'] is None or len(state['parts'])==3)
    return state

def pixels(ffmpeg,path):
    raw=run(ffmpeg,['-protocol_whitelist','file','-f','mov','-enable_drefs','0','-use_absolute_path','0',
        *(['-threads','2'] if CURRENT.get().guarded else []),
        '-i',path,'-an','-pix_fmt','yuv420p','-f','framemd5','pipe:1'])
    return [line.rsplit(b',',1)[-1].strip().decode('ascii') for line in raw.splitlines() if line.startswith(b'0,')]

def video_cert(path,ffmpeg,ffprobe,count,with_audio=False):
    raw=probe(ffprobe,path);streams=raw['streams']
    need(len(streams)==(2 if with_audio else 1))
    v=streams[0];need((v.get('codec_name'),v.get('codec_tag_string'),v.get('width'),v.get('height'),
        v.get('pix_fmt'),v.get('time_base'),v.get('avg_frame_rate'))==('hevc','hvc1',CURRENT.get().width,CURRENT.get().height,'yuv420p','1/15360','30/1'))
    fr=[x for x in raw['frames'] if x['media_type']=='video'];pack=[x for x in raw['packets'] if x['codec_type']=='video']
    ticks=[512*i for i in range(count)]
    need(len(fr)==len(pack)==count and fr[0].get('key_frame')==1 and 'K' in pack[0].get('flags','')
        and [x.get('best_effort_timestamp') for x in fr]==ticks
        and sorted((x.get('pts'),x.get('duration')) for x in pack)==[(t,512) for t in ticks])
    if with_audio:need(streams[1].get('codec_name')=='aac' and streams[1].get('sample_rate')=='48000'
        and streams[1].get('channels')==2 and streams[1].get('duration_ts')==144000)
    hashes=pixels(ffmpeg,path);need(len(hashes)==count)
    need(type(v.get('extradata_hash')) is str)
    return {'stream':{k:v.get(k) for k in FIELDS},'colors':[ {k:x.get(k) for k in FIELDS[5:11]} for x in fr],
        'pixels':hashes}

def record(path,ffmpeg,ffprobe):
    need(0<path.stat().st_size<=MAX_OUTPUT);body=path.read_bytes();need(0<len(body)<=MAX_OUTPUT)
    cert=video_cert(path,ffmpeg,ffprobe,30)
    return {'sha256':digest(body),'size':len(body),'cert':cert}

def verified_parts(fd,state,directory,ffmpeg,ffprobe):
    parts=[]
    for i,expected in enumerate(state['parts']):
        body=_read(fd,f'part{i}.mp4',MAX_OUTPUT,True)
        need(type(expected) is dict and digest(body)==expected.get('sha256'),'CHUNK_PART_CHANGED')
        path=directory/f'part{i}.mp4';path.write_bytes(body)
        need(record(path,ffmpeg,ffprobe)==expected,'CHUNK_PART_CHANGED')
        if i:need(expected['cert']['stream']==state['parts'][0]['cert']['stream'])
        parts.append(path)
    return parts

def stage_final(directory,paths,parts,state,ffmpeg,ffprobe):
    g=[];bounded.graph_filters([{'duration':1}]*3,(320,180),CURRENT.get().width,CURRENT.get().height,[2,3,4],g,direct_opaque=True)
    audio=[row for row in g if 'smalla' in row or 'boundeda' in row]
    audio+=['[1:a][boundeda]amix=inputs=2:duration=first:normalize=0,alimiter=limit=.97:latency=1[outa]']
    sound=directory/'continuous.m4a';manifest=directory/'manifest.ffconcat';out=directory/'output.mp4'
    args=['-f','lavfi','-i',f'color=black:s={W}x{H}:r=30:d=3','-f','lavfi','-i','anullsrc=r=48000:cl=stereo:d=3']
    for path in paths:args+=['-threads','1','-protocol_whitelist','file','-f','mov','-enable_drefs','0','-use_absolute_path','0','-i',path]
    run(ffmpeg,[*args,'-filter_complex',';'.join(audio),'-map','[outa]','-t','3',*AUDIO,*FORMAT,sound])
    manifest.write_text('ffconcat version 1.0\n'+''.join(f'file {p.name}\nduration 1.000000\n' for p in parts))
    run(ffmpeg,['-f','concat','-safe','1','-i',manifest,'-i',sound,'-map','0:v','-map','1:a','-c','copy','-tag:v','hvc1',*FORMAT,out])
    cert=video_cert(out,ffmpeg,ffprobe,90,True)
    need(cert['stream']==state['parts'][0]['cert']['stream'])
    for field in ('pixels','colors'):
        need(cert[field]==[v for part in state['parts'] for v in part['cert'][field]],'CHUNK_JOIN_MISMATCH')
    pcm=lambda path:run(ffmpeg,['-i',path,'-vn','-ac','2','-ar','48000','-f','s16le','pipe:1'])
    actual=pcm(out);need(actual==pcm(sound) and 144000<=len(actual)//4<=145024,'CHUNK_AUDIO_MISMATCH')
    need(0<out.stat().st_size<=MAX_OUTPUT);body=out.read_bytes();need(0<len(body)<=MAX_OUTPUT)
    return body

def apply(data,projects,media,action,raw,ffmpeg,ffprobe):
    exact(raw,'jobId binding' if action=='status' else 'jobId binding approve',action!='status')
    root=root_fd(data);fd=None
    try:
        fd=job_fd(root,raw['jobId']);state=state_read(fd,raw['jobId'],raw['binding'])
        if action=='discard':
            # Explicit discard only fixed files; unknown entries are refused.
            with os.scandir(fd) as entries:names=[e.name for e in entries]
            need(all(n in {'state.json','part0.mp4','part1.mp4','part2.mp4','output.mp4'} for n in names))
            for name in names:os.unlink(name,dir_fd=fd)
            os.close(fd);fd=None;os.rmdir(raw['jobId'],dir_fd=root);os.fsync(root)
            return {'discarded':True}
        rev,binding,doc,clips,bodies,meta=load_binding(data,projects,media,state['projectId'],ffmpeg,ffprobe)
        need(rev==state['revision'] and binding==state['binding'],'CHUNK_BINDING_MISMATCH')
        with tempfile.TemporaryDirectory(prefix='cut-chunk-job-',dir=data) as temp:
            directory=Path(temp)
            STAGE.set(directory)
            parts=verified_parts(fd,state,directory,ffmpeg,ffprobe)
            if state['final'] is not None:
                body=_read(fd,'output.mp4',MAX_OUTPUT,True)
                need(state['final']=={'sha256':digest(body),'size':len(body)},'CHUNK_OUTPUT_CHANGED')
                if action=='download':return body
            if action=='status':return public(state)
            need(state['final'] is None and action in ('step','finalize'))
            paths=stage_sources(directory,bodies)
            if action=='step':
                i=len(parts);need(i<3)
                path=directory/f'part{i}.mp4'
                run(ffmpeg,['-threads','1','-protocol_whitelist','file','-f','mov','-enable_drefs','0','-use_absolute_path','0',
                    '-i',paths[i],'-vf',CURRENT.get().filter,'-an','-t','1','-r','30',*VIDEO,*FORMAT,path])
                cert=record(path,ffmpeg,ffprobe)
                if i:need(cert['cert']['stream']==state['parts'][0]['cert']['stream'])
                need(load_binding(data,projects,media,state['projectId'],ffmpeg,ffprobe)[1]==binding,'CHUNK_BINDING_MISMATCH')
                # A fixed unrecorded orphan from interruption is overwritten
                # only after a newly encoded, verified part.
                write(fd,path.name,path.read_bytes(),replace=True)
                state['parts'].append(cert)
            else:
                need(len(parts)==3,'CHUNK_INCOMPLETE')
                body=stage_final(directory,paths,parts,state,ffmpeg,ffprobe)
                need(load_binding(data,projects,media,state['projectId'],ffmpeg,ffprobe)[1]==binding,'CHUNK_BINDING_MISMATCH')
                write(fd,'output.mp4',body,replace=True);state['final']={'sha256':digest(body),'size':len(body)}
            write(fd,'state.json',encoded(state),replace=True)
            return public(state)
    finally:
        if fd is not None:os.close(fd)
        os.close(root)

def dispatch(data,projects,media,action,raw,ffmpeg,ffprobe,*,profile=PROFILE_720):
    need(LOCK.acquire(blocking=False),'CHUNK_BUSY')
    token=CURRENT.set(profile);stage=STAGE.set(None)
    try:
        if action=='preflight':return preflight(data,projects,media,raw,ffmpeg,ffprobe)
        if action=='create':return create(data,projects,media,raw,ffmpeg,ffprobe)
        need(action in ('status','step','finalize','discard','download'))
        return apply(data,projects,media,action,raw,ffmpeg,ffprobe)
    finally:STAGE.reset(stage);CURRENT.reset(token);LOCK.release()
