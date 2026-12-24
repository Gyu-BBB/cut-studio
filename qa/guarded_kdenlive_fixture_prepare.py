"""One opt-in synthetic fixture preparation candidate for native verify.

Use the exact previously private copied FFmpeg pair. Normal seekable MP4
without faststart avoids asking the muxer to reopen its own output for a
relocation pass. This is a concrete command change, not attribution of a
historical permission failure. No broader write/read rule, retries, network,
user media or audio. No Kdenlive execution.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time

import chunk_export_resource_guard as guard
import offline_private_runtime_smoke as media
from qa import guarded_hidden_psd_browser as ownership
from qa import offline_editor_execution as resource
from qa import kdenlive_native_migration as migration

MODE='CUT_STUDIO_QA_KDENLIVE_FIXTURE_PREPARE'
PLAN_PIN='919e00124830bd6055bbc80a62c441d6ae5c47e3ed5bc4bbbf662f36d1b9419c'
RECEIPT_PIN='9a72f389b865f0138504d865caf23c0e04921363d1203f9e52a9a89f74cc7be4'
W,H,FPS,FRAMES=1280,720,30,12
MARKERS=tuple(96+96*i for i in range(FRAMES))
CLOCK_CAP=256*1024
PIXEL_BYTES=FRAMES*W*2*3
ERR_CAP=64*1024
WALL=30
PROBE_KEYS=('codec_type','codec_name','width','height','r_frame_rate','avg_frame_rate',
            'nb_frames','sample_aspect_ratio','field_order','start_time')
STAGES=('encode','clock','marker-decode')
# Exact harmless metadata observed on the fixed copied FFmpeg 7.1
# synthetic H.264 stream. Never reinterpret unknown disposition flags/tags.
EXPECTED_DISPOSITION={
    'attached_pic':0,'captions':0,'clean_effects':0,'comment':0,'default':1,
    'dependent':0,'descriptions':0,'dub':0,'forced':0,'hearing_impaired':0,
    'karaoke':0,'lyrics':0,'metadata':0,'non_diegetic':0,'original':0,
    'still_image':0,'timed_thumbnails':0,'visual_impaired':0,
}
EXPECTED_TAGS={
    'encoder':'Lavc61.19.101 libx264','handler_name':'VideoHandler',
    'language':'und','vendor_id':'[0][0][0][0]',
}


def need(ok):
    if not ok:
        raise ValueError('fixed silent synthetic fixture refused')


def unique(pairs):
    d={}
    for k,v in pairs:
        need(k not in d)
        d[k]=v
    return d


def source_path(root,name):
    sources=migration.fixture_sources(root)
    need(name in sources)
    return sources[name]


def marker_filter():
    return ','.join(f"drawbox=x={64+96*i}:y=128:w=64:h=64:color=white:t=fill:enable='eq(n,{i})'"
                    for i in range(FRAMES))


def fixed_command(stage,root,name):
    source=source_path(root,name)
    need(stage in STAGES)
    if stage=='encode':
        # Ordinary seekable MP4. Do not request +faststart / relocation,
        # do not permit overwriting and never read the destination.
        return ('ffmpeg',
                ['-v','error','-nostdin','-n','-f','lavfi','-i',
                 f'color=c={name}:s={W}x{H}:r={FPS}',
                 '-vf',marker_filter(),'-frames:v',str(FRAMES),'-an',
                 '-c:v','libx264','-preset','ultrafast','-pix_fmt','yuv420p',
                 '-threads','1','-filter_threads','1','-video_track_timescale','30000',
                 '-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709',
                 '-color_range','tv','-f','mp4',str(source)],None,source,CLOCK_CAP)
    if stage=='clock':
        return ('ffprobe',
                ['-v','error','-protocol_whitelist','file,pipe','-count_frames',
                 '-show_streams','-show_frames','-show_entries',
                 'stream=codec_type,codec_name,width,height,r_frame_rate,avg_frame_rate,'
                 'nb_frames,nb_read_frames,sample_aspect_ratio,field_order,start_time,'
                 'time_base,duration_ts:stream_disposition=:stream_tags=:'
                 'frame=media_type,best_effort_timestamp,pts,width,height:frame_side_data=',
                 '-of','json',str(source)],source,None,CLOCK_CAP)
    return ('ffmpeg',
            ['-v','error','-nostdin','-protocol_whitelist','file,pipe','-i',str(source),
             '-an','-vf','crop=1280:2:0:158,format=rgb24','-c:v','rawvideo',
             '-threads','1','-f','rawvideo','pipe:1'],source,None,PIXEL_BYTES)


def fixed_policy(stage,root,name,runtime,receipt,denied):
    role,_,read,write,_=fixed_command(stage,root,name)
    runtime=Path(runtime)
    exe=runtime/media.ROLE_PATHS[role]
    literal=lambda p:'(literal '+json.dumps(str(p))+')'
    dirs={runtime,runtime/'bin',runtime/'lib',Path(root)}
    reads={Path('/'),Path('/dev/null'),*dirs,*(runtime/n for n in receipt['files'])}
    if read is not None:reads.add(read)
    metadata=reads|({write} if write else set())|{p for n in reads for p in n.parents}
    system=' (subpath "/usr/lib") (subpath "/System/Library")'
    lines=['(version 1)','(deny default)','(deny network*)','(deny file-write*)',
           '(allow process-exec '+literal(exe)+')','(allow sysctl-read)',
           '(allow file-read-metadata '+' '.join(literal(p) for p in sorted(metadata))+system+')',
           '(allow file-read-data '+' '.join(literal(p) for p in sorted(reads))+system+')']
    if write is not None:
        lines.append('(allow file-write* '+literal(write)+')')
    lines.extend('(deny file-read* process-exec (subpath '+json.dumps(str(p))+'))' for p in denied)
    return '\n'.join(lines)


def validate_probe(raw):
    need(type(raw) is bytes and 0<len(raw)<=CLOCK_CAP)
    observed=json.loads(raw,object_pairs_hook=unique)
    top={'streams','frames'}
    need(type(observed) is dict and top<=set(observed)<=top|{'programs','stream_groups'})
    # FFprobe 7.1 emits these inventory arrays when showing streams. They
    # must be absent or empty; never omit actual alternate programs/groups.
    for key in ('programs','stream_groups'):
        need(observed.get(key,[])==[] and type(observed.get(key,[])) is list)
    streams,frames=observed['streams'],observed['frames']
    need(type(streams) is list and len(streams)==1 and type(frames) is list and len(frames)==FRAMES)
    stream=streams[0]
    need(type(stream) is dict and set(stream)<=set(PROBE_KEYS)|{
        'nb_read_frames','time_base','duration_ts','disposition','tags'})
    # Explicitly suppress stream disposition/tag values in the fixed
    # command. A copied FFprobe may emit empty object placeholders, or
    # the exact observed synthetic metadata. No wildcard metadata.
    disposition=stream.get('disposition',{})
    tags=stream.get('tags',{})
    need(type(disposition) is dict and
         (disposition=={} or (disposition==EXPECTED_DISPOSITION and
                             all(type(v) is int for v in disposition.values()))))
    need(type(tags) is dict and (tags=={} or (tags==EXPECTED_TAGS and
                             all(type(v) is str for v in tags.values()))))
    need((stream.get('codec_type'),stream.get('codec_name'),stream.get('width'),stream.get('height'),
          stream.get('r_frame_rate'),stream.get('avg_frame_rate'),stream.get('nb_frames'),
          stream.get('nb_read_frames'),stream.get('time_base'),stream.get('duration_ts'),
          stream.get('start_time'))==('video','h264',W,H,'30/1','30/1','12','12','1/30000',12000,'0.000000'))
    need(type(stream['width']) is int and type(stream['height']) is int and
         type(stream['duration_ts']) is int)
    need(stream.get('sample_aspect_ratio') in (None,'1:1') and
         stream.get('field_order') in (None,'progressive'))
    for i,f in enumerate(frames):
        required={'media_type','pts','best_effort_timestamp','width','height'}
        need(type(f) is dict and required<=set(f)<=required|{'side_data_list'})
        # Explicitly suppressed frame side-data fields may still emit empty
        # placeholder records in FFprobe JSON. They cannot carry values.
        side=f.get('side_data_list',[])
        need(type(side) is list and
             (side==[] or (i==0 and side==[{}])))
        need(f['media_type']=='video' and f['width']==W and f['height']==H
             and type(f['pts']) is int and type(f['best_effort_timestamp']) is int
             and f['pts']==f['best_effort_timestamp']==1000*i)
    return {'streams':[{k:stream[k] for k in PROBE_KEYS if k in stream}]}


def validates_marker_pixels(name,pixels):
    need(name in migration.SOURCE_NAMES and type(pixels) is bytes and len(pixels)==PIXEL_BYTES)
    for i in range(FRAMES):
        for row in range(2):
            # Check all marker centres, other-frame exclusions, and background.
            for j,x in enumerate((8,*MARKERS)):
                index=(i*W*2+row*W+x)*3
                r,g,b=pixels[index:index+3]
                if j==i+1:need(min(r,g,b)>=230)
                elif name=='red':need(r>=220 and g<=35 and b<=35)
                else:need(b>=220 and r<=35 and g<=35)
    return True


def file_pin(path):
    path=Path(path)
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    with os.fdopen(fd,'rb') as stream:
        before=os.fstat(stream.fileno())
        ident=lambda s:(s.st_dev,s.st_ino,s.st_mode,s.st_uid,s.st_nlink,s.st_size)
        need(stat.S_ISREG(before.st_mode) and stat.S_IMODE(before.st_mode)==0o600
             and before.st_uid==os.geteuid() and before.st_nlink==1 and
             0<before.st_size<=guard.MAX_STAGE_FILE_BYTES)
        data=stream.read(guard.MAX_STAGE_FILE_BYTES+1)
        need(len(data)==before.st_size and ident(before)==ident(os.fstat(stream.fileno()))
             and ident(before)==ident(path.lstat()))
    return hashlib.sha256(data).hexdigest()


def checkpoint(root,phase,child=None):
    try:
        if phase=='before-start':resource.fresh_idle()
        sample=guard.sample(root,child)
    except (ValueError,OSError,subprocess.SubprocessError):
        raise ownership.Blocked(phase,'sampleUnavailable') from None
    bad=guard.violated_field(sample,phase=='before-start')
    if bad is not None:
        raise ownership.Blocked(phase,bad,sample)


class PreparationBlocked(RuntimeError):
    def __init__(self,stage,name,reason,cleanup,exit_code=None,guard_evidence=None,stderr_indicator=None):
        super().__init__(reason)
        self.stage=stage;self.name=name;self.cleanup=cleanup
        self.exit_code=exit_code;self.guard_evidence=guard_evidence;self.stderr_indicator=stderr_indicator


def stderr_indicator(raw):
    raw=raw.lower()
    if b'permission denied' in raw or b'operation not permitted' in raw:return 'PERMISSION_REPORTED'
    return 'UNCLASSIFIED_STDERR' if raw else 'NO_STDERR'


def run_guarded(stage,name,root,runtime,receipt,denied,expected_read_pin=None):
    role,args,read,write,cap=fixed_command(stage,root,name)
    if write is not None:need(not write.exists() and not write.is_symlink())
    before=file_pin(read) if read is not None else None
    need(before==expected_read_pin)
    try:checkpoint(root,'before-start')
    except ownership.Blocked as exc:
        raise PreparationBlocked(stage,name,'guardBlocked',True,guard_evidence=exc.evidence) from None
    env={'PATH':'/usr/bin:/bin','HOME':str(root),'TMPDIR':str(root),'LC_ALL':'C','LANG':'C'}
    command=['/usr/bin/nice','-n',str(guard.NICE),'/usr/bin/sandbox-exec','-p',
             fixed_policy(stage,root,name,runtime,receipt,denied),str(runtime/media.ROLE_PATHS[role]),*args]
    with tempfile.TemporaryFile(dir=root) as out,tempfile.TemporaryFile(dir=root) as err:
        proc=subprocess.Popen(command,cwd=root,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=err,
                              start_new_session=True,umask=0o077)
        group=None;clean=False;failed=None;exit_code=None
        try:
            group=ownership.OwnedGroup(proc.pid,os.geteuid(),os.getpid(),os.getpgrp())
            need(os.getpgid(proc.pid)==os.getsid(proc.pid)==proc.pid)
            group.session_proved=True;group.confirm(ownership.processes())
            st=time.monotonic()
            while ownership.peek_exit(proc) is None:
                _,escaped=group.observe(ownership.processes())
                need(not escaped and time.monotonic()-st<=WALL)
                need(os.fstat(out.fileno()).st_size<=cap and os.fstat(err.fileno()).st_size<=ERR_CAP)
                checkpoint(root,'child-active',proc.pid);time.sleep(.25)
            exit_code=ownership.peek_exit(proc)
            need(exit_code==0 and group.empty(ownership.processes()))
            need(os.fstat(out.fileno()).st_size<=cap and os.fstat(err.fileno()).st_size<=ERR_CAP)
            checkpoint(root,'after-exit')
        except BaseException as exc:
            failed=exc
        finally:
            if group is None:
                if proc.poll() is None:proc.kill()
                proc.wait(timeout=2)
            else:
                try:clean=ownership.cleanup(proc,group)
                except (ValueError,RuntimeError,OSError,subprocess.SubprocessError):
                    ownership._last_resort(proc,group);clean=False
        if not clean or failed is not None:
            err.seek(0)
            blocked=isinstance(failed,ownership.Blocked)
            reason='ownedCleanupUnverified' if not clean else ('guardBlocked' if blocked else 'childBlocked')
            raise PreparationBlocked(stage,name,reason,clean,exit_code,
                                     getattr(failed,'evidence',None) if blocked else None,
                                     stderr_indicator(err.read(ERR_CAP))) from None
        if read is not None:need(file_pin(read)==before)
        out.seek(0);return out.read(cap+1)


def runtime_binding(runtime,plan_path):
    runtime=Path(runtime);plan_path=Path(plan_path)
    need(runtime==runtime.resolve(strict=True) and plan_path==plan_path.resolve(strict=True))
    plan,receipt,_=media.plan_receipt(runtime,plan_path,PLAN_PIN,RECEIPT_PIN)
    media.verify_bytes(runtime,receipt)
    denied=media.deny_roots(plan,[Path('/opt/homebrew')],runtime)
    return receipt,denied


def publish_witness(root,report,pins):
    """Last step only; no accepted witness exists on a failed guard."""
    need(set(os.listdir(root))==set(migration.SOURCE_NAMES.values()))
    need(type(report) is dict and set(report)==set(pins)==set(migration.SOURCE_NAMES))
    need({name:file_pin(source_path(root,name)) for name in migration.SOURCE_NAMES}==pins)
    from otio_export import _source
    for name,item in report.items():
        need(type(item) is dict and set(item)=={'sha256','probe'} and item['sha256']==pins[name])
        probe=item['probe']
        need(type(probe) is dict and set(probe)=={'streams'} and type(probe['streams']) is list
             and len(probe['streams'])==1 and type(probe['streams'][0]) is dict
             and set(probe['streams'][0])<=set(PROBE_KEYS))
        asset={'type':'video','hasAudio':False}
        _,frames=_source(asset,source_path(root,name),lambda path:probe,FPS,W,H)
        need(frames==FRAMES)
    body=json.dumps(report,sort_keys=True,separators=(',',':')).encode()
    pending=root/'sources.pending'
    accepted=root/'sources.json'
    need(not pending.exists() and not accepted.exists())
    resource.new_file(root,pending.name,body)
    sha=hashlib.sha256(body).hexdigest()
    try:
        need(file_pin(pending)==sha and not accepted.exists())
        checkpoint(root,'before-start')
        need({name:file_pin(source_path(root,name)) for name in migration.SOURCE_NAMES}==pins)
        os.rename(pending,accepted)
    except BaseException:
        if pending.is_file() and not pending.is_symlink() and file_pin(pending)==sha:
            pending.unlink()
        raise
    # All checks were completed before this exclusive private rename.
    return sha


def execute(a):
    need(os.environ.get(MODE)=='1' and a.approve_fixed_fixture_prepare
         and sys.platform=='darwin' and os.uname().machine=='arm64')
    root=Path(a.root);runtime=Path(a.runtime);plan_path=Path(a.plan)
    migration.fixture_sources(root)
    need(root.parent==Path('/private/tmp') and not root.exists() and not root.is_symlink()
         and not runtime.is_relative_to(root))
    root.mkdir(mode=0o700)
    need(root==root.resolve(strict=True) and root.lstat().st_uid==os.geteuid()
         and stat.S_IMODE(root.lstat().st_mode)==0o700)
    report={};pins={};stage='preflight';name=None
    try:
        checkpoint(root,'before-start')
        receipt,denied=runtime_binding(runtime,plan_path)
        for name in migration.SOURCE_NAMES:
            stage='encode'
            run_guarded(stage,name,root,runtime,receipt,denied)
            source=source_path(root,name);pins[name]=file_pin(source)
            stage='clock'
            probe=validate_probe(run_guarded(stage,name,root,runtime,receipt,denied,pins[name]))
            stage='marker-decode'
            validates_marker_pixels(name,run_guarded(stage,name,root,runtime,receipt,denied,pins[name]))
            need(file_pin(source)==pins[name])
            report[name]={'sha256':pins[name],'probe':probe}
        stage='final-runtime-pin'
        checked,again=runtime_binding(runtime,plan_path)
        need(checked==receipt and again==denied)
        stage='publish-witness'
        witness_sha=publish_witness(root,report,pins)
    except PreparationBlocked as exc:
        return {'status':'blocked','stage':exc.stage,'source':exc.name,'reason':str(exc),
                'exitStatus':exc.exit_code,'guardEvidence':exc.guard_evidence,
                'stderrIndicator':exc.stderr_indicator,'ownedCleanupVerified':exc.cleanup,
                'witnessCreated':False,'sourcePrepared':False,'privateRoot':str(root)}
    except ownership.Blocked as exc:
        return {'status':'blocked','stage':stage,'source':name,'reason':'guardBlocked',
                'guardEvidence':exc.evidence,'witnessCreated':False,'sourcePrepared':False,'privateRoot':str(root)}
    except (ValueError,OSError,TypeError,KeyError,RuntimeError,subprocess.SubprocessError):
        return {'status':'blocked','stage':stage,'source':name,'reason':'prerequisiteOrProofRefused',
                'witnessCreated':False,'sourcePrepared':False,'privateRoot':str(root)}
    return {'status':'prepared','privateRoot':str(root),'sourcePins':pins,'witnessSha256':witness_sha,
            'sourcePrepared':True,'witnessCreated':True,'sourceFrames':FRAMES,'fps':FPS,
            'allSourceDecoderClocksVerified':True,'eachDistinctMarkerVerified':True,'audioStreams':0,
            'runtimePinsUnchanged':True,'hostLaunched':False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('root','runtime','plan'):p.add_argument(name)
    p.add_argument('--approve-fixed-fixture-prepare',action='store_true')
    try:report=execute(p.parse_args())
    except (ValueError,OSError,TypeError,KeyError,RuntimeError,subprocess.SubprocessError):
        report={'status':'blocked','stage':'preflight','sourcePrepared':False,'witnessCreated':False}
    print(json.dumps(report,sort_keys=True))
    return 0 if report['status']=='prepared' else 1


if __name__=='__main__':
    sys.exit(main())
