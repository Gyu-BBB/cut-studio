"""Explicit owned ordinary-render proof using already-pinned copied runtimes.

No HTTP, browser, sockets, host application, user media, installed tools,
network, automatic retry, or distribution certification. Source-only QA tool.
"""
from __future__ import annotations

import argparse
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import time
import zipfile
import zlib

import offline_editor_smoke_plan as plan
import chunk_export_resource_guard as guard
from offline_runtime_manifest import need, unique_fields
from qa import guarded_hidden_psd_browser as ownership

FORMAT='cut-studio.private-editor-render-proof-v1'
MODE='CUT_STUDIO_QA_PRIVATE_EDITOR_RENDER'
W,H,FPS=1280,720,30
FRAMES=6
SAMPLES=9600
VIDEO_BYTES=W*H*3*FRAMES
CAP=guard.MAX_STAGE_FILE_BYTES
REPORT_CAP=256*1024
ERR_CAP=64*1024
MAX_ENTRIES=1200
MAX_DEPTH=8
WALLS={'ordinary-render':75,'output-clock':15,'output-packets':15,'video-decode':30,'audio-decode':15}
PROFILE_CAP=2*1024**2
OUTPUT_NAME=re.compile(r'offline-proof · [0-9]{8}-[0-9]{6}-abcdef\.mp4\Z')


def digest(value):
    return hashlib.sha256(value).hexdigest()


def encode_json(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode('utf-8')


def same_report(expected,actual):
    need(type(expected) is dict and expected==actual and expected.get('status')=='bound_metadata_preflight_only'
         and expected.get('exactRuntimeBytesChecked') is True and
         all(expected.get(k) is False for k in (*plan.FLAGS,'runtimeExecuted','editorExecuted','executionReady',
                                                'sourceExtractionPerformed','staticSignatureRechecked')),
         'combined proof-plan binding differs')


def png(rgb):
    def chunk(t,data):
        return struct.pack('>I',len(data))+t+data+struct.pack('>I',zlib.crc32(t+data)&0xffffffff)
    need(type(rgb) is tuple and len(rgb)==3 and all(type(c)is int and c in (0,255) for c in rgb),'fixed opaque fixture color required')
    row=b'\0'+bytes((*rgb,255))*W
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',W,H,8,6,0,0,0))
            +chunk(b'IDAT',zlib.compress(row*H,9))+chunk(b'IEND',b''))


def fixture():
    files={}
    ids=('red','blue')
    for ident,rgb in zip(ids,((255,0,0),(0,0,255))):
        files[f'data/media/{ident}.png']=png(rgb)
        files[f'data/media/{ident}.json']=encode_json({'id':ident,'name':ident+'.png','type':'image',
            'filename':ident+'.png','duration':5.0,'width':W,'height':H,'hasAudio':False,
            'url':'/media/'+ident,'size':len(files[f'data/media/{ident}.png'])})
    project={'id':'offline-proof','version':1,'name':'offline-proof','width':W,'height':H,'fps':FPS,
             'tracks':[{'id':'visual','type':'visual','name':'Visual','muted':False}],
             'assets':[{'id':i} for i in ids],
             'clips':[{'id':i,'assetId':i,'trackId':'visual','kind':'image',
                       'start':n/10,'duration':.1} for n,i in enumerate(ids)]}
    files['data/projects/offline-proof.cutstudio.json']=encode_json(project)
    return files


def new_file(root,name,body):
    path=root/name
    need(root.is_absolute() and path.is_relative_to(root) and '..' not in Path(name).parts
         and not Path(name).is_absolute(),'invalid private destination')
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'wb') as out:
        out.write(body)
    path.chmod(0o600)


def safe_tree(root):
    """Recursive bounded stage inventory. Reject links, devices and raced reads.

    Includes source extraction, scratch and parent-owned named output logs.
    """
    n=0
    result={}
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
    rootfd=os.open(root,flags)
    try:
        base=os.fstat(rootfd)
        def valid(st):
            nonlocal n
            need(st.st_dev==base.st_dev and st.st_uid==os.geteuid()
                 and not stat.S_IMODE(st.st_mode)&0o077,'nonprivate stage entry')
            n+=1
            need(n<=MAX_ENTRIES,'private stage entry cap exceeded')
        valid(base)
        def visit(fd,parts,depth):
            need(depth<=MAX_DEPTH,'private stage depth exceeded')
            for name in os.listdir(fd):
                st=os.stat(name,dir_fd=fd,follow_symlinks=False)
                valid(st)
                if stat.S_ISDIR(st.st_mode):
                    child=os.open(name,flags,dir_fd=fd)
                    try:
                        observed=os.fstat(child)
                        need((st.st_dev,st.st_ino,st.st_mode,st.st_uid)==
                             (observed.st_dev,observed.st_ino,observed.st_mode,observed.st_uid),
                             'private stage directory changed')
                        visit(child,parts+(name,),depth+1)
                    finally:os.close(child)
                else:
                    need(stat.S_ISREG(st.st_mode) and st.st_nlink==1,'private stage nonregular entry')
                    result['/'.join(parts+(name,))]=st.st_size
        visit(rootfd,(),0)
        return result
    finally:os.close(rootfd)


def fresh_idle():
    # Never treat an absent/ambiguous HID report as quiet.
    raw=subprocess.check_output(['/usr/sbin/ioreg','-r','-d','1','-c','IOHIDSystem'],timeout=3)
    matches=re.findall(rb'"HIDIdleTime"\s*=\s*([0-9]+)',raw)
    need(len(raw)<=256*1024 and len(matches)==1 and len(matches[0])<=20
         and int(matches[0])>=90_000_000_000,'Mac user idle unavailable')


def checkpoint(owned,flat,phase,child=None):
    """Reuse existing process/free/disk sampling and guard; count ALL nested bytes.

    flat must stay empty forever. It is not an alternate stage byte source.
    Exact private tree inventory is mandatory on every checkpoint.
    """
    try:
        if phase=='before-start':fresh_idle()
        plan.media.owned_dir(flat)
        need(flat.parent==owned and not any(flat.iterdir()),'flat process sample gate must stay empty')
        sample=guard.sample(flat,child)
        need(sample['stageBytes']==sample['maxStageFileBytes']==0,'flat process sample gate changed')
        sizes=safe_tree(owned)
        sample['stageBytes']=sum(sizes.values())
        sample['maxStageFileBytes']=max(sizes.values(),default=0)
    except (ValueError,OSError,subprocess.SubprocessError):
        raise ownership.Blocked(phase,'sampleUnavailable') from None
    try:guard.enforce(sample,phase=='before-start')
    except ValueError:raise ownership.Blocked(phase,guard.violated_field(sample,phase=='before-start'),sample) from None


def paths_for(root,names):
    files={root/name for name in names}
    dirs={root}|{d for p in files for d in p.parents if d.is_relative_to(root)}
    return files,dirs


def sandbox_profile(app,app_files,pr,py_receipt,fr,ff_receipt,scratch,fixture_files,denied,*,verifier_output=None):
    literal=lambda p:'(literal '+json.dumps(str(p))+')'
    subpath=lambda p:'(subpath '+json.dumps(str(p))+')'
    ff,fd=paths_for(fr,ff_receipt['files'])
    if verifier_output is None:
        af,ad=paths_for(app,app_files)
        pf,pd=paths_for(pr,py_receipt['files'])
        need(pd<=({pr}|{pr/n for n in py_receipt['directories']}),'missing private Python directory')
        pd|={pr/n for n in py_receipt['directories']}
        sf,sd=paths_for(scratch,fixture_files)
        mutable=(scratch/'tmp',scratch/'data'/'exports')
        sd.update((*mutable,scratch/'home'))
        reads={Path('/'),Path('/dev/null'),*af,*ad,*pf,*pd,*ff,*fd,*sf,*sd}
        metadata=reads|{pr/plan.python.ZIP}|{p for item in reads for p in item.parents}
    else:
        need(verifier_output.parent==scratch/'data'/'exports' and OUTPUT_NAME.fullmatch(verifier_output.name),
             'invalid private verifier output')
        mutable=()
        reads={Path('/'),Path('/dev/null'),*ff,*fd,verifier_output,scratch/'tmp',scratch/'home'}
        metadata=reads|{p for item in reads for p in item.parents}
    system=' (subpath "/usr/lib") (subpath "/System/Library")'
    exact_exec=[fr/p for p in plan.media.ROLE_PATHS.values()]
    if verifier_output is None:exact_exec.insert(0,pr/plan.python.framework.STUB)
    lines=['(version 1)','(deny default)','(deny network*)','(deny file-write*)',
           *(['(allow process-fork)'] if verifier_output is None else []),
           '(allow process-exec '+' '.join(map(literal,exact_exec))+')',

           '(allow sysctl-read)',
           '(allow file-read-metadata '+' '.join(map(literal,sorted(metadata)))+system+' '+ ' '.join(map(subpath,mutable))+')',
           '(allow file-read-data '+' '.join(map(literal,sorted(reads)))+system+' '+ ' '.join(map(subpath,mutable))+')',
           *(['(allow file-write* '+' '.join(map(subpath,mutable))+')'] if mutable else [])]
    for root in denied:
        lines.append('(deny file-read* process-exec '+subpath(root)+')')
    # Source/media/project data and all runtime files are never writable.
    # Declared writable roots are only two newly created owned scratch dirs.
    return '\n'.join(lines)


WORKER=r"""
import sys
from pathlib import Path
import json,os
app,scratch,pr,fr=map(Path,sys.argv[1:5])
stub=pr/'bin/python3.13'
assert sys.implementation.name=='cpython'
assert sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode and sys.flags.ignore_environment
assert 'site' not in sys.modules and Path(sys.executable)==stub and Path(sys._base_executable)==stub
assert all(Path(p)==pr for p in (sys.prefix,sys.base_prefix,sys.exec_prefix,sys.base_exec_prefix))
assert len(sys.path)==3 and {Path(p) for p in sys.path}=={pr/'lib/python313.zip',pr/'lib/python3.13',pr/'lib/python3.13/lib-dynload'}
sys.path.insert(0,str(app))
import server
assert Path(server.__file__)==app/'server.py' and server.ROOT==app
assert server.DATA==scratch/'data' and server.EXPORTS==scratch/'data'/'exports'
assert server.FFMPEG==str(fr/'bin/ffmpeg') and server.FFPROBE==str(fr/'bin/ffprobe')
# Ordinary local project re-open and validation, same function used by the editor.
project=server.validate(server.load(server.PROJECTS/'offline-proof.cutstudio.json'))
assert [(c['assetId'],round(c['start']*30),round(c['duration']*30)) for c in project['clips']]==[('red',0,3),('blue',3,3)]
token='abcdef0123456789abcdef0123456789'
server.TASKS[token]={'state':'queued','percent':0,'renderFormat':'mp4'}
server.render(project,token)
result=server.TASKS[token]
assert result['state']=='complete' and result['percent']==100
assert result['encoderCodec']=='libx264' and result['encoderPath']=='software'
assert not server.ACTIVE_RENDER
print(json.dumps({'ordinaryRenderComplete':True,'validatedClips':2,'copiedMediaConfigured':True,
                  'softwareH264':True,'privatePrefixes':True,'httpStarted':False}))
"""

EXPECTED_RENDER={'ordinaryRenderComplete':True,'validatedClips':2,'copiedMediaConfigured':True,
                 'softwareH264':True,'privatePrefixes':True,'httpStarted':False}


def report_object(raw):
    need(type(raw) is bytes and 0<len(raw)<=REPORT_CAP,'private report cap exceeded')
    obj=json.loads(raw,object_pairs_hook=unique_fields)
    need(type(obj) is dict,'private report not an object')
    return obj


def check_render(raw):
    result=report_object(raw)
    need(result==EXPECTED_RENDER and type(result['validatedClips']) is int
         and all(result[k] is v for k,v in EXPECTED_RENDER.items() if type(v)is bool),
         'ordinary render report mismatch')


def exact_int(value):
    need(type(value) is int or type(value) is str and re.fullmatch(r'-?[0-9]{1,18}',value),
         'integer media timestamp required')
    return int(value)


def clock_proof(raw):
    obj=report_object(raw)
    streams=obj['streams'];frames=obj['frames']
    need(type(streams) is list and len(streams)==2 and type(frames) is list and 6<len(frames)<=30,
         'unexpected stream/frame inventory')
    v,a=streams
    need(v['codec_type']=='video' and a['codec_type']=='audio' and v['codec_name']=='h264'
         and v['pix_fmt']=='yuv420p' and a['codec_name']=='aac' and exact_int(a['sample_rate'])==48000
         and exact_int(a['channels'])==2 and exact_int(v['width'])==W and exact_int(v['height'])==H
         and Fraction(v['avg_frame_rate'])==Fraction(FPS),'output stream shape differs')
    vt=Fraction(v['time_base']);at=Fraction(a['time_base'])
    need(vt>0 and at==Fraction(1,48000) and exact_int(v['start_pts'])==exact_int(a['start_pts'])==0
         and exact_int(v['duration_ts'])*vt==Fraction(FRAMES,FPS)
         and exact_int(a['duration_ts'])==SAMPLES,'output declared duration differs')
    visual=[f for f in frames if f['media_type']=='video']
    audio=[f for f in frames if f['media_type']=='audio']
    need(len(visual)==FRAMES and len(audio)+len(visual)==len(frames),'unexpected decoded frame count')
    for i,f in enumerate(visual):
        need(exact_int(f['stream_index'])==exact_int(v['index'])
             and exact_int(f['best_effort_timestamp'])*vt==Fraction(i,FPS),
             'output frame timestamps differ')
    cursor=0
    for f in audio:
        count=exact_int(f['nb_samples'])
        need(exact_int(f['stream_index'])==exact_int(a['index'])
             and exact_int(f['best_effort_timestamp'])==cursor and 1<=count<=1024,
             'output audio frame clock differs')
        cursor+=count
    # AAC codec padding beyond the declared presentation duration is permitted
    # only within one access unit; the entire decoded padding must be silent.
    need(SAMPLES<=cursor<SAMPLES+1024,'output decoded audio sample clock differs')
    return cursor


def packet_audio_proof(raw):
    """Independent AAC edit timeline: one priming packet, contiguous visible
    packet clock, and an exact declared partial final packet. Do not infer
    presentation duration from padded decoded frames alone.
    """
    obj=report_object(raw)
    packets=obj['packets']
    need(type(packets) is list and len(packets)<=30,'unexpected packet inventory')
    audio=[a for a in packets if a['codec_type']=='audio']
    need(len(audio)>=2 and all(a['codec_type'] in ('audio','video') for a in packets)
         and len(packets)-len(audio)==FRAMES,'unexpected audio/video packet inventory')
    first=audio[0]
    need(exact_int(first['pts'])==exact_int(first['dts'])==-1024 and exact_int(first['duration'])==1024,
         'AAC priming packet clock differs')
    side=first['side_data_list']
    need(type(side) is list and len(side)==1 and side[0]['side_data_type']=='Skip Samples'
         and exact_int(side[0]['skip_samples'])==1024 and exact_int(side[0]['discard_padding'])==0,
         'AAC skip-sample evidence differs')
    cursor=0
    for i,a in enumerate(audio[1:]):
        count=exact_int(a['duration'])
        need(exact_int(a['pts'])==exact_int(a['dts'])==cursor
             and count==min(1024,SAMPLES-cursor)
             and count>0 and not a.get('side_data_list'),'AAC presentation packet clock differs')
        cursor+=count
    need(cursor==SAMPLES,'AAC presentation packet duration differs')



def pixel_proof(raw):
    need(len(raw)==VIDEO_BYTES,'output video decode length differs')
    n=W*H*3
    for i in range(FRAMES):
        frame=raw[i*n:(i+1)*n]
        hot=0 if i<3 else 2
        for j in range(3):
            plane=frame[j::3]
            need(min(plane)>=240 if j==hot else max(plane)<=16,'output pixel color differs')


def audio_proof(raw,decoded):
    need(type(decoded) is int and SAMPLES<=decoded<SAMPLES+1024
         and len(raw)==decoded*2*2 and not any(raw),'output silence decode differs')


def commands(app,scratch,pr,fr,p=None):
    if p is None:
        return { 'ordinary-render':[str(pr/plan.python.framework.STUB),'-I','-S','-B','-c',WORKER,
                                     str(app),str(scratch),str(pr),str(fr)]}
    need(p.parent==scratch/'data'/'exports' and OUTPUT_NAME.fullmatch(p.name),'private output path differs')
    probe=str(fr/plan.media.ROLE_PATHS['ffprobe'])
    ff=str(fr/plan.media.ROLE_PATHS['ffmpeg'])
    return {
        'output-clock':[probe,'-v','error','-protocol_whitelist','file,pipe','-show_streams','-show_frames',
                        '-show_entries','stream=index,codec_type,codec_name,pix_fmt,width,height,avg_frame_rate,time_base,start_pts,duration_ts,sample_rate,channels:frame=media_type,stream_index,best_effort_timestamp,nb_samples',
                        '-of','json',str(p)],
        'output-packets':[probe,'-v','error','-protocol_whitelist','file,pipe','-show_packets',
                          '-show_entries','packet=codec_type,pts,dts,duration:packet_side_data=side_data_type,skip_samples,discard_padding',
                          '-of','json',str(p)],
        'video-decode':[ff,'-v','error','-nostdin','-protocol_whitelist','file,pipe','-i',str(p),'-map','0:v:0',
                        '-an','-c:v','rawvideo','-threads','1','-pix_fmt','rgb24','-f','rawvideo','pipe:1'],
        'audio-decode':[ff,'-v','error','-nostdin','-protocol_whitelist','file,pipe','-i',str(p),'-map','0:a:0',
                        '-vn','-c:a','pcm_s16le','-f','s16le','pipe:1']
    }


class ExecutionFailure(RuntimeError):
    def __init__(self,stage,reason,cleanup=True,guard_evidence=None):
        super().__init__(reason);self.stage=stage;self.cleanup=cleanup;self.guard_evidence=guard_evidence


def guarded_run(stage,cmd,profile,owned,flat,scratch,cap):
    need(stage in WALLS and type(cap)is int and 0<cap<=CAP,'invalid fixed proof stage')
    try:checkpoint(owned,flat,'before-start')
    except ownership.Blocked as exc:raise ExecutionFailure(stage,'guardBlocked',True,exc.evidence) from None
    env={'PATH':'/usr/bin:/bin','HOME':str(scratch/'home'),'TMPDIR':str(scratch/'tmp'),
         'LANG':'C','LC_ALL':'C','CUT_STUDIO_DATA':str(scratch/'data')}
    # exact configured media path comes from fixed command role, not caller env
    if stage=='ordinary-render':
        env['CUT_STUDIO_MEDIA_BIN']=str(Path(cmd[-1])/'bin')
    outpath=owned/(stage+'.stdout');errpath=owned/(stage+'.stderr')
    with outpath.open('xb') as out,errpath.open('xb') as err:
        outpath.chmod(0o600);errpath.chmod(0o600)
        proc=subprocess.Popen(['/usr/bin/nice','-n',str(guard.NICE),'/usr/bin/sandbox-exec','-f',str(profile),*cmd],
                              cwd=scratch,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=err,
                              start_new_session=True,umask=0o077)
        try:group=ownership.OwnedGroup(proc.pid,os.geteuid(),os.getpid(),os.getpgrp())
        except BaseException:
            # Exact direct child only; group ownership was not established.
            # Even if the child is reaped, descendants remain unverified.
            try:
                if proc.poll() is None:proc.kill()
                proc.wait(timeout=2)
            except BaseException:pass
            raise ExecutionFailure(stage,'ownedCleanupUnverified',False) from None
        failed=None;clean=False
        try:
            need(os.getpgid(proc.pid)==os.getsid(proc.pid)==proc.pid,'owned process group unavailable')
            group.session_proved=True;group.confirm(ownership.processes())
            start=time.monotonic()
            while ownership.peek_exit(proc) is None:
                _,escaped=group.observe(ownership.processes())
                need(not escaped,'owned child escaped process group')
                need(time.monotonic()-start<=WALLS[stage],'private proof timeout')
                need(os.fstat(out.fileno()).st_size<=cap and os.fstat(err.fileno()).st_size<=ERR_CAP,'private proof output cap exceeded')
                checkpoint(owned,flat,'child-active',proc.pid)
                time.sleep(.25)
            need(ownership.peek_exit(proc)==0,'private proof child failed')
            need(group.empty(ownership.processes()),'owned child remained after exit')
        except BaseException as exc:
            failed=exc
        finally:
            try:clean=ownership.cleanup(proc,group) and ownership.marker_absent(owned)
            except BaseException:clean=False
        if not clean:
            raise ExecutionFailure(stage,'ownedCleanupUnverified',False)
        if failed is not None:
            raise ExecutionFailure(stage,'guardBlocked' if isinstance(failed,ownership.Blocked) else 'childBlocked',
                                   True,getattr(failed,'evidence',None)) from None
    try:
        checkpoint(owned,flat,'after-exit')
        need(errpath.stat().st_size==0 and 0<outpath.stat().st_size<=cap,'private proof output differs')
        return outpath.read_bytes()
    except (ValueError,OSError,RuntimeError) as exc:
        raise ExecutionFailure(stage,'guardBlocked' if isinstance(exc,ownership.Blocked) else 'childBlocked',
                               True,getattr(exc,'evidence',None)) from None


def recheck_static(values,metadata):
    pr=plan.reloc.canonical(values['python_root']);fr=plan.reloc.canonical(values['ffmpeg_root'])
    pp,py=plan.python.verify_static(pr,plan.reloc.canonical(values['python_plan']),values['python_plan_pin'],values['python_receipt_pin'])
    fp,ff=plan.media.verify_static(fr,plan.reloc.canonical(values['ffmpeg_plan']),values['ffmpeg_plan_pin'],values['ffmpeg_receipt_pin'])
    pd=plan.python.legacy_roots(pp,pr,values['deny_original_roots'])
    fd=plan.media.deny_roots(fp,values['deny_original_roots'],fr)
    need(pd==fd,'legacy deny policy differs between runtimes')
    pb=plan.media.evidence_binding(values['python_plan_pin'],values['python_receipt_pin'],pd,pr)
    fb=plan.media.evidence_binding(values['ffmpeg_plan_pin'],values['ffmpeg_receipt_pin'],fd,fr)
    need(pb['legacyDenyRootsSha256']==fb['legacyDenyRootsSha256']==metadata['legacyDenyRootsSha256'],
         'legacy root evidence differs')
    return pr,fr,py,ff,pd


def immutable_files(root,files):
    for name,body in files.items():
        p=root/name
        plan.media.owned_file(p,0o600)
        need(p.read_bytes()==body,'immutable proof input changed')


def eligible(values,combined_report,combined_pin):
    prior=report_object(plan.pinned(combined_report,combined_pin,plan.REPORT_LIMIT))
    current=plan.plan(**values,approve=True)
    same_report(prior,current)
    return current


def execute(values,combined_report,combined_pin,*,approve=False):
    need(approve is True and sys.platform=='darwin' and os.uname().machine=='arm64'
         and os.environ.get(MODE)=='1','explicit private ARM64 ordinary proof required')
    need(Path('/usr/bin/sandbox-exec').is_file(),'Seatbelt unavailable')
    metadata=eligible(values,combined_report,combined_pin)
    owned=Path(tempfile.mkdtemp(prefix='cut-private-editor-proof-')).resolve()
    cleanup=True
    try:
        plan.media.owned_dir(owned)
        flat=owned/'sample-empty';flat.mkdir(mode=0o700)
        checkpoint(owned,flat,'before-start')
        pr,fr,py,ff,denied=recheck_static(values,metadata)
        need(not any(owned.is_relative_to(d) or d.is_relative_to(owned) for d in denied)
             and not any(owned.is_relative_to(d) or d.is_relative_to(owned) for d in (pr,fr)),
             'proof scratch overlaps pinned or denied root')
        body=plan.pinned(values['source_zip'],values['source_pin'],plan.SOURCE_LIMIT)
        current=plan.source_identity(body,values['revision'])
        need(current==metadata['sourceArchive'],'source archive changed')
        _,files=plan.source.checked_bytes(body)
        app=owned/'app';app.mkdir(mode=0o700)
        scratch=owned/'scratch';scratch.mkdir(mode=0o700)
        for name,payload in sorted(files.items()):new_file(app,name,payload)
        fixture_files=fixture()
        for name,payload in fixture_files.items():new_file(scratch,name,payload)
        for name in ('tmp','home','data/exports'): (scratch/name).mkdir(mode=0o700,parents=True,exist_ok=True)
        profile=owned/'policy.sb'
        policy=sandbox_profile(app,files,pr,py,fr,ff,scratch,fixture_files,denied).encode()
        need(0<len(policy)<=PROFILE_CAP,'private sandbox profile cap exceeded')
        new_file(owned,profile.name,policy)
        check_render(guarded_run('ordinary-render',commands(app,scratch,pr,fr)['ordinary-render'],profile,
                                 owned,flat,scratch,REPORT_CAP))
        outputs=list((scratch/'data/exports').iterdir())
        need(len(outputs)==1 and OUTPUT_NAME.fullmatch(outputs[0].name),'unexpected ordinary output inventory')
        output=outputs[0];plan.media.owned_file(output,0o600)
        need(0<output.stat().st_size<=CAP,'private ordinary output outside cap')
        output_pin=digest(output.read_bytes())
        verifier=commands(app,scratch,pr,fr,output)
        def read_output(stage,cap):
            # The output becomes read-only in the separate verifier policy.
            plan.media.owned_file(output,0o600)
            need(digest(output.read_bytes())==output_pin,'private ordinary output changed')
            return guarded_run(stage,verifier[stage],verify_policy,owned,flat,scratch,cap)
        # No renderer or scratch writes by the separate verifier children.
        verify_policy=owned/'verify.sb'
        vp=sandbox_profile(app,files,pr,py,fr,ff,scratch,fixture_files,denied,
                           verifier_output=output).encode()
        need(0<len(vp)<=PROFILE_CAP,'private verifier sandbox profile cap exceeded')
        new_file(owned,verify_policy.name,vp)
        decoded=clock_proof(read_output('output-clock',REPORT_CAP))
        packet_audio_proof(read_output('output-packets',REPORT_CAP))
        pixel_proof(read_output('video-decode',VIDEO_BYTES))
        audio_proof(read_output('audio-decode',64*1024),decoded)
        needs_files={str(Path('app')/name) for name in files}|{str(Path('scratch')/name) for name in fixture_files}
        needs_files|={str(output.relative_to(owned)),'policy.sb','verify.sb'}
        needs_files|={stage+suffix for stage in WALLS for suffix in ('.stdout','.stderr')}
        need(set(safe_tree(owned))==needs_files and digest(output.read_bytes())==output_pin
             and not list((scratch/'tmp').iterdir()),'private final stage inventory or output changed')
        immutable_files(app,files);immutable_files(scratch,fixture_files)
        need(eligible(values,combined_report,combined_pin)==metadata,'pinned proof plan changed')
        recheck_static(values,metadata)
        checkpoint(owned,flat,'after-exit')
        return {'format':FORMAT,'status':'private_copied_ordinary_render_verified','sourceRevision':metadata['sourceArchive']['revision'],
                'sourceArchiveSha256':values['source_pin'],'combinedPlanSha256':combined_pin,
                'pythonReportSha256':values['python_report_pin'],'ffmpegReportSha256':values['ffmpeg_report_pin'],
                'staticSignaturesRechecked':True,'sourcePinsUnchanged':True,'runtimePinsUnchanged':True,
                'ordinaryRendererVerified':True,'frames':FRAMES,'width':W,'height':H,'fps':FPS,
                'declaredAudioSamplesPerChannel':SAMPLES,'decodedAudioSamplesPerChannel':decoded,
                'aacPrimingAndPresentationPacketClockVerified':True,'silenceIncludingPaddingVerified':True,'allPixelsWithinDeclaredColorBounds':True,
                'privateOutputRemovedOnSuccess':True,'ownedCleanupVerified':True,'httpStarted':False,
                'networkAllowedByPolicy':False,'networkAttempted':False,'privateFixtureOnly':True,
                'independentEditorRuntimeVerified':False,'cleanMacVerified':False,
                'redistributionRightsVerified':False,'publishingPermitted':False}
    except ExecutionFailure as exc:
        cleanup=exc.cleanup
        raise
    finally:
        # If ownership cleanup was not verified, retain only this owned scratch.
        # No path is exposed in public output and no broad process/files cleanup.
        if cleanup:
            shutil.rmtree(owned)
            need(not owned.exists(),'owned proof scratch removal failed')


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('source_zip','source_pin','revision','python_root','python_plan','python_plan_pin','python_receipt_pin',
                'python_report','python_report_pin','ffmpeg_root','ffmpeg_plan','ffmpeg_plan_pin','ffmpeg_receipt_pin',
                'ffmpeg_report','ffmpeg_report_pin','combined_report','combined_pin'):p.add_argument(key)
    p.add_argument('--deny-original-root',action='append',required=True)
    p.add_argument('--approve-private-editor-render',action='store_true')
    args=vars(p.parse_args(argv))
    approve=args.pop('approve_private_editor_render');combined=args.pop('combined_report');pin=args.pop('combined_pin')
    args['deny_original_roots']=args.pop('deny_original_root')
    try:
        report=execute(args,combined,pin,approve=approve)
    except ExecutionFailure as exc:
        report={'format':FORMAT,'status':'blocked','stage':exc.stage,'reason':str(exc),
                'ownedCleanupVerified':exc.cleanup,'guardEvidence':exc.guard_evidence,
                **{k:False for k in (*plan.FLAGS,'ordinaryRendererVerified')}}
        print(json.dumps(report));return 1
    except (ValueError,OSError,TypeError,KeyError,RuntimeError,zipfile.BadZipFile,subprocess.SubprocessError,RecursionError,ArithmeticError):
        print(json.dumps({'format':FORMAT,'status':'blocked','reason':'private ordinary proof prerequisites or verification failed',
                          **{k:False for k in (*plan.FLAGS,'ordinaryRendererVerified')}}));return 1
    print(json.dumps(report));return 0


if __name__=='__main__':sys.exit(main())
