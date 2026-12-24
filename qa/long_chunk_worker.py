"""Explicit QA03 one-window preparation/commit; no normal app route or CLI.

Only fixed local toolchain commands, the exact bound private 50x12s plan,
one selected 320x180 CFR/AAC source and a one-second HEVC 4K output.
Every tool child uses the unchanged short 4K resource guard. Preparation
does not advance the durable ledger; caller externally pins the exact
prospective digest before separate commit. Actual media execution of this
worker still requires independent quiet-window validation.
"""
from dataclasses import dataclass
from fractions import Fraction
import os
from pathlib import Path
import platform
import re
import stat
import sys
import tempfile

import bounded_cut_mix as bounded
import chunk_export_resource_guard as guard
from mask_extent_store import _read, decode
import mask_extent_store
import multicam_timecode
import native_aac_clock
import rec709_export
from qa import long_chunk_plan as q
from qa import long_chunk_store as storage

MODE='CUT_STUDIO_QA_LONG_CHECKPOINT'
FF='/opt/homebrew/bin/ffmpeg'
FP='/opt/homebrew/bin/ffprobe'
ERROR='QA03_LONG_WORKER_REFUSED'
SOURCE_METADATA_CAP=64*1024
PROBE_CAP=2*1024**2
HASH_CAP=128*1024
VERSION_CAP=64*1024
FRAMES=360
SAMPLES=576000
SOURCE_DIMS=(320,180)
OUTPUT_DIMS=(3840,2160)
DEMUX=('-protocol_whitelist','file','-f','mov','-enable_drefs','0','-use_absolute_path','0')
VIDEO=('-c:v','hevc_videotoolbox','-allow_sw','0','-profile:v','main','-q:v','65','-tag:v','hvc1')
FORMAT=('-movflags','+faststart')
SOURCE_ENTRIES=(
    'stream=index,codec_type,codec_name,profile,sample_rate,channels,channel_layout,'
    'duration_ts,pix_fmt,width,height,field_order,sample_aspect_ratio,color_range,'
    'color_space,color_transfer,color_primaries,chroma_location,avg_frame_rate,'
    'r_frame_rate,time_base,start_pts:stream_side_data=side_data_type:packet=stream_index,'
    'pts,duration:frame=media_type,stream_index,nb_samples,best_effort_timestamp,width,'
    'height,pix_fmt,interlaced_frame,color_range,color_space,color_transfer,'
    'color_primaries,chroma_location,sample_aspect_ratio')
CODE=(bounded,guard,mask_extent_store,multicam_timecode,native_aac_clock,rec709_export,q,storage)


def need(ok,code=ERROR):
    if not ok:raise ValueError(code)


def _enabled():
    need(sys.platform=='darwin' and os.environ.get(MODE)=='1'
         and os.environ.get('CUT_STUDIO_QA_LOOPBACK_ONLY')=='1','QA03_LONG_WORKER_DISABLED')


def _run(args,stage,timeout,cap):
    need(args[0] in (FF,FP) and type(cap) is int and 0<cap<=PROBE_CAP)
    body=guard.checked_run(list(map(str,args)),stage,timeout,cap)
    need(type(body) is bytes and len(body)<=cap)
    return body


def _config(stage):
    # Version output and implementation fingerprints, not a claim about
    # every transitive dynamic library. The same fixed toolchain is bound on
    # both sides of a guarded prepare and rechecked before append.
    versions=[]
    for exe in (FF,FP):
        raw=_run([exe,'-version'],stage,10,VERSION_CAP)
        need(raw.startswith(Path(exe).name.encode()+b' version '))
        versions.append(q.digest(raw))
    codes=[q.digest(Path(__file__).read_bytes())]+[q.digest(Path(m.__file__).read_bytes()) for m in CODE]
    return q.digest(q.canonical({'profile':q.PROFILE,'worker':'guarded-one-window-v1',
        'platform':platform.mac_ver()[0],'versions':versions,'implementation':codes,
        'demux':DEMUX,'video':VIDEO,'format':FORMAT,'sourceProbe':SOURCE_ENTRIES}))


def configuration(parent):
    """Separate explicit guarded toolchain/implementation fingerprint for
    initial plan binding. Only an owner-private QA parent, no media reads."""
    _enabled()
    parent=Path(parent)
    need(parent.is_absolute() and '..' not in parent.parts)
    fd=storage._open_dir(parent)
    try:
        with tempfile.TemporaryDirectory(prefix='qa03-long-config-',dir=parent) as stage:
            need(storage._identity(os.stat(parent,follow_symlinks=False))==storage._identity(os.fstat(fd)))
            return _config(Path(stage))
    finally:os.close(fd)


def _subdir(parent_fd,name):
    fd=os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=parent_fd)
    try:
        st=os.fstat(fd)
        need(stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid() and not st.st_mode&0o022)
    except BaseException:
        os.close(fd);raise
    return fd


def _same_dir(parent_fd,name,fd):
    before=os.fstat(fd);after=os.stat(name,dir_fd=parent_fd,follow_symlinks=False)
    need(storage._identity(before)==storage._identity(after) and before.st_mode==after.st_mode
         and before.st_uid==after.st_uid and stat.S_ISDIR(after.st_mode))


@dataclass(frozen=True)
class BoundSource:
    revision: str
    metadata_sha256: str
    body_sha256: str
    body: bytes


def _bound_source(store,index):
    """Read only the current registered source under the private enclosing
    store parent. Rebuild the plan from the exact current project and the
    pinned record list (the other source bytes are deliberately not read)."""
    store._unchanged();p=store.plan;seg=p.segment(index);source=p.sources[seg.source_index]
    projects=_subdir(store.parent_fd,'projects')
    try:
        raw=_read(projects,p.project_id+'.cutstudio.json',q.MAX_PROJECT_BYTES)
        records=[{'assetId':s.asset_id,'metadataSha256':s.metadata_sha256,
                  'sourceSha256':s.body_sha256,'size':s.size} for s in p.sources]
        need(q.plan(raw,records,p.config_sha256)==p,'QA03_BINDING_CHANGED')
        project=decode(raw)
        asset=next(a for a in project['assets'] if a['id']==seg.source_id)
        _same_dir(store.parent_fd,'projects',projects)
        need(_read(projects,p.project_id+'.cutstudio.json',q.MAX_PROJECT_BYTES)==raw,'QA03_BINDING_CHANGED')
    finally:os.close(projects)
    media=_subdir(store.parent_fd,'media')
    try:
        ident=seg.source_id;name=ident+'.mp4'
        meta_raw=_read(media,ident+'.json',SOURCE_METADATA_CAP)
        need(q.digest(meta_raw)==source.metadata_sha256,'QA03_SOURCE_CHANGED')
        meta=decode(meta_raw)
        need(type(meta) is dict and meta.get('filename')==name and meta.get('id')==ident
             and meta.get('type')=='video' and type(meta.get('hasAudio')) is bool and meta['hasAudio']
             and meta.get('duration')==12 and (meta.get('width'),meta.get('height'))==SOURCE_DIMS
             and meta.get('nativeAacSamples')==SAMPLES and meta.get('reverseSource')=={'fps':30,'frames':360}
             and not meta.get('previewUrl') and not meta.get('colorConversion'),'QA03_SOURCE_CHANGED')
        for key in ('id','type','duration','width','height','hasAudio','nativeAacSamples','reverseSource'):
            need(asset.get(key)==meta.get(key),'QA03_SOURCE_CHANGED')
        try:os.stat(ident+'.proxy.mp4',dir_fd=media,follow_symlinks=False)
        except FileNotFoundError:pass
        else:raise ValueError('QA03_SOURCE_PROXY_REFUSED')
        body=_read(media,name,q.MAX_SOURCE_BYTES)
        need(len(body)==source.size and q.digest(body)==source.body_sha256
             and _read(media,ident+'.json',SOURCE_METADATA_CAP)==meta_raw,'QA03_SOURCE_CHANGED')
        _same_dir(store.parent_fd,'media',media)
    finally:os.close(media)
    store._unchanged()
    return BoundSource(p.revision,source.metadata_sha256,source.body_sha256,body)


def _stage_write(stage,name,body):
    need(name=='source.mp4' and type(body) is bytes and 0<len(body)<=q.MAX_SOURCE_BYTES)
    fd=os.open(stage/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'wb') as f:f.write(body)


def _stage_read(stage,name,cap):
    need(name in ('source.mp4','part.mp4'))
    fd=storage._open_dir(stage)
    try:return _read(fd,name,cap,True)
    finally:os.close(fd)


def _probe(stage,name,*,source=False):
    command=[FP,'-v','error',*DEMUX,'-threads','1','-show_streams','-show_packets','-show_frames']
    if source:command+=['-show_entries',SOURCE_ENTRIES]
    else:command+=['-show_data_hash','sha256']
    command+=['-of','json',str(stage/name)]
    data=decode(_run(command,stage,25 if source else 20,PROBE_CAP))
    need(type(data) is dict and type(data.get('streams')) is list)
    if 'packets_and_frames' in data:
        need('frames' not in data and 'packets' not in data)
        mixed=data['packets_and_frames']
        need(type(mixed) is list and all(type(x) is dict and x.get('type') in ('frame','packet') for x in mixed))
        data['frames']=[v for v in mixed if v['type']=='frame']
        data['packets']=[v for v in mixed if v['type']=='packet']
    need(all(type(data.get(k)) is list and all(type(x) is dict for x in data[k])
             for k in ('streams','frames','packets')))
    return data


def _verify_source(data):
    """The same bounded source signature/whole clock requirements, applied
    to exactly one registered source. No partial ffprobe interval."""
    try:
        streams=data['streams']
        need([s.get('codec_type') for s in streams]==['video','audio'])
        video,audio=streams
        need(type(video.get('index')) is int and type(audio.get('index')) is int
             and video['index']!=audio['index'])
        need(video.get('start_pts')==0 and Fraction(video['time_base'])*video['duration_ts']==12)
        need(audio.get('codec_name')=='aac' and audio.get('profile')=='LC'
             and audio.get('sample_rate')=='48000' and audio.get('time_base')=='1/48000'
             and type(audio.get('start_pts')) is int and audio['start_pts']==0
             and audio.get('duration_ts')==SAMPLES
             and (audio.get('channels'),audio.get('channel_layout')) in ((1,'mono'),(2,'stereo'))
             and not audio.get('side_data_list'))
        need(all(row.get('stream_index') in (video['index'],audio['index'])
                 for row in data['frames']+data['packets']))
        vf=[f for f in data['frames'] if f['stream_index']==video['index']]
        vp=[f for f in data['packets'] if f['stream_index']==video['index']]
        af=[f for f in data['frames'] if f['stream_index']==audio['index']]
        need(all(f.get('media_type')=='video' for f in vf)
             and all(f.get('media_type')=='audio' and type(f.get('nb_samples')) is int
                     and type(f.get('best_effort_timestamp')) is int for f in af)
             and native_aac_clock.contiguous(af,SAMPLES))
        sig=bounded.stream_signature({'streams':[video],'frames':vf,'packets':vp},FRAMES,SOURCE_DIMS)
        need(sig is not None and bounded.untagged_opaque_signature(sig)
             and sig[5:] == ('left','1:1'))
    except (TypeError,KeyError,IndexError,ValueError,ZeroDivisionError,OverflowError):
        raise ValueError('QA03_SOURCE_CLOCK_UNVERIFIED') from None


def _trim(seg):
    need(type(seg) is q.Segment and type(seg.source_start_frame) is int
         and seg.frames==30 and 0<=seg.source_start_frame<=330 and seg.source_start_frame%30==0)
    return f'trim=start_frame={seg.source_start_frame}:end_frame={seg.source_start_frame+30},settb=1/30,setpts=N'


def _ffmpeg_prefix(name,stage):
    return [FF,'-xerror','-v','error','-nostdin','-filter_threads','1','-filter_complex_threads','1',
            '-threads','1',*DEMUX,'-i',str(stage/name),'-map','0:v:0','-an']


def _framemd5(stage,name,dims,frames,*,trim=None):
    command=_ffmpeg_prefix(name,stage)
    if trim is not None:command+=['-vf',trim]
    # Explicit rawvideo timestamps, no cadence synthesis/drop. The decoder
    # must produce the expected local frame grid; parser does not infer PTS.
    command+=['-pix_fmt','yuv420p','-c:v','rawvideo','-threads','1',
              '-enc_time_base','1/30','-fps_mode','passthrough','-f','framemd5','pipe:1']
    return parse_framemd5(_run(command,stage,30,HASH_CAP),dims,frames)


def parse_framemd5(raw,dims,frames):
    need(type(raw) is bytes and 0<len(raw)<=HASH_CAP and dims in (SOURCE_DIMS,OUTPUT_DIMS)
         and frames in (30,360))
    try:text=raw.decode('ascii')
    except UnicodeError:raise ValueError(ERROR) from None
    required={'#hash:':'MD5','#tb 0:':'1/30','#media_type 0:':'video',
              '#codec_id 0:':'rawvideo','#dimensions 0:':f'{dims[0]}x{dims[1]}'}
    got={};rows=[]
    for line in text.splitlines():
        if line.startswith('#'):
            stream_header=re.match(r'#(?:tb|media_type|codec_id|dimensions|sar) ([0-9]+):',line)
            need(not stream_header or stream_header[1]=='0')
            for header,wanted in required.items():
                if line.startswith(header):
                    need(header not in got and line[len(header):].strip()==wanted)
                    got[header]=wanted
                    break
            continue
        cols=[c.strip() for c in line.split(',')]
        need(len(cols)==6 and all(re.fullmatch(r'[0-9]+',c) for c in cols[:5]))
        stream,dts,pts,duration,size=map(int,cols[:5])
        need(stream==0 and dts==pts==len(rows) and duration==1 and size==dims[0]*dims[1]*3//2
             and q.matches(q.MD5,cols[5]) and len(rows)<frames)
        rows.append({'frame':pts,'md5':cols[5]})
    need(got==required and len(rows)==frames)
    return rows


def _privatize_output(stage):
    # FFmpeg normally follows its own umask. Its single fixed newly produced
    # artifact is in an owner-private stage; verify identity before further
    # reading and restrict only that owned regular output to 0600.
    fd=storage._open_dir(stage)
    try:
        out=os.open('part.mp4',os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
        try:
            info=os.fstat(out)
            need(stat.S_ISREG(info.st_mode) and info.st_uid==os.geteuid()
                 and info.st_nlink==1 and 0<info.st_size<=q.MAX_SEGMENT_BYTES
                 and not info.st_mode&0o022 and storage._identity(os.stat('part.mp4',dir_fd=fd,follow_symlinks=False))
                 ==storage._identity(info))
            os.fchmod(out,0o600)
        finally:os.close(out)
    finally:os.close(fd)


def _encode(stage,seg):
    filt=_trim(seg)+f',scale={q.WIDTH}:{q.HEIGHT}:flags=bicubic,setsar=1,format=rgba,format=yuv420p'
    command=_ffmpeg_prefix('source.mp4',stage)+['-vf',filt,'-t','1','-frames:v','30','-r','30',
             *VIDEO,*FORMAT,'-fs',str(q.MAX_SEGMENT_BYTES),'-n',str(stage/'part.mp4')]
    _run(command,stage,30,VERSION_CAP)
    _privatize_output(stage)


@dataclass(frozen=True)
class Prepared:
    binding: str
    prior_sha256: str
    next_sha256: str
    record: q.Record
    body: bytes


def prepare_one(store,expected_index,expected_current_sha256):
    """One explicit attempt. All media artifacts are temporary, no durable
    checkpoint changes. Caller must hold store lease and externally pin the
    returned next SHA before authorizing commit. No auto retry."""
    _enabled()
    need(type(store) is storage.Store and store.anchor==expected_current_sha256
         and q.matches(q.SHA,expected_current_sha256),'QA03_STATE_CHANGED')
    store._unchanged();p=store.plan
    # Cheap expected index check first (before any telemetry or tool call).
    need(type(expected_index) is int and 0<=expected_index<q.SEGMENT_COUNT,
         'QA03_STORE_RECOVERY_REQUIRED')
    with tempfile.TemporaryDirectory(prefix='qa03-long-step-',dir=store.parent) as temp:
        stage=Path(temp)
        guard.enforce(guard.sample(stage),True)
        ledger,pending=store.snapshot()
        need(not pending and expected_index==len(ledger.records),'QA03_STORE_RECOVERY_REQUIRED')
        seg=p.segment(expected_index)
        need(_config(stage)==p.config_sha256,'QA03_CONFIG_CHANGED')
        source=_bound_source(store,seg.index)
        _stage_write(stage,'source.mp4',source.body)
        need(_stage_read(stage,'source.mp4',q.MAX_SOURCE_BYTES)==source.body,'QA03_SOURCE_CHANGED')
        source_probe=_probe(stage,'source.mp4',source=True)
        _verify_source(source_probe)
        full=_framemd5(stage,'source.mp4',SOURCE_DIMS,FRAMES)
        local=_framemd5(stage,'source.mp4',SOURCE_DIMS,seg.frames,trim=_trim(seg))
        need([v['md5'] for v in local]==[v['md5'] for v in full[
             seg.source_start_frame:seg.source_start_frame+seg.frames]],'QA03_SOURCE_RANGE_CHANGED')
        need(_stage_read(stage,'source.mp4',q.MAX_SOURCE_BYTES)==source.body,'QA03_SOURCE_CHANGED')
        _encode(stage,seg)
        body=_stage_read(stage,'part.mp4',q.MAX_SEGMENT_BYTES)
        proof=_probe(stage,'part.mp4')
        need(len(proof['streams'])==1 and proof['streams'][0].get('codec_type')=='video'
             and type(proof['streams'][0].get('index')) is int
             and all(type(row.get('stream_index')) is int and row['stream_index']==proof['streams'][0]['index']
                     for row in proof['frames']+proof['packets']))
        decoded=_framemd5(stage,'part.mp4',OUTPUT_DIMS,seg.frames)
        need(_stage_read(stage,'part.mp4',q.MAX_SEGMENT_BYTES)==body
             and _stage_read(stage,'source.mp4',q.MAX_SOURCE_BYTES)==source.body,'QA03_CHUNK_CHANGED')
        need(_bound_source(store,seg.index)==source,'QA03_SOURCE_CHANGED')
        need(_config(stage)==p.config_sha256,'QA03_CONFIG_CHANGED')
        cert=q.certify_chunk(p,seg.index,source.metadata_sha256,source.body_sha256,len(source.body),
                            seg.source_start_frame,seg.frames,body,proof['streams'][0],
                            proof['frames'],proof['packets'],decoded)
        guard.enforce(guard.sample(stage),True)
        next_sha=store.prospective(cert,body)
        need(store.anchor==expected_current_sha256,'QA03_STATE_CHANGED')
        return Prepared(p.binding,expected_current_sha256,next_sha,cert,body)


def commit_prepared(store,prepared,expected_next_sha256,*,recover=False):
    """Explicit externally pinned next-state commitment. The caller retains
    the same prepared body/record for exact crash recovery, not re-encoding.
    Source and toolchain are rechecked; no arbitrary command, path or write."""
    _enabled()
    need(type(store) is storage.Store and type(prepared) is Prepared
         and prepared.binding==store.plan.binding and store.anchor==prepared.prior_sha256
         and q.matches(q.SHA,expected_next_sha256) and expected_next_sha256==prepared.next_sha256,
         'QA03_NEXT_STATE_CHANGED')
    store._unchanged()
    with tempfile.TemporaryDirectory(prefix='qa03-long-commit-',dir=store.parent) as temp:
        stage=Path(temp)
        guard.enforce(guard.sample(stage),True)
        need(store.prospective(prepared.record,prepared.body)==expected_next_sha256,'QA03_NEXT_STATE_CHANGED')
        need(_config(stage)==store.plan.config_sha256,'QA03_CONFIG_CHANGED')
        source=_bound_source(store,prepared.record.index)
        need(source.body_sha256==prepared.record.source_sha256,'QA03_SOURCE_CHANGED')
        # Guard the final bounded state/part writes as well, no guard change.
        guard.enforce(guard.sample(stage),True)
        return store.commit(prepared.record,prepared.body,expected_next_sha256,recover=recover)
