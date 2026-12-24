"""Explicit private ARM64 FFmpeg/FFprobe isolated silent-runtime smoke test.

Only an exact private relocated plan/receipt and exclusively pinned files are
accepted. Never redistributes binaries or alters installed tools. Not a
Python, editor, clean-Mac or license acceptance test.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import socket
import selectors
import subprocess
import sys
import tempfile
import time
from fractions import Fraction

import offline_private_relocator as reloc
from offline_runtime_manifest import need, fields, relative, HEX
import chunk_export_resource_guard as guard

FORMAT='cut-studio.private-ffmpeg-smoke-v1'
ROLE_PATHS={'ffmpeg':'bin/ffmpeg','ffprobe':'bin/ffprobe'}
CAP=256*1024
STDERR_CAP=64*1024
STAGES=frozenset(('version-primary','version-secondary','file-denial','loopback-denial',
                 'silent-encode','frame-probe','pixel-decode','python-stub','python-embedded'))
GUARD_PHASES=frozenset(('before-start','child-active','after-exit'))
TIMEOUT_PHASES=frozenset(('child-active','pipe-drain-after-exit'))
TIMEOUT_CLEANUP_SECONDS=2
GUARD_FIELDS=('outsideCPU','freePercent','rssMiB','outsideWorkers','childNice','diskGiB','stageBytes','maxStageFileBytes')


class SmokeGuardBlocked(ValueError):
    def __init__(self,stage,phase,sample,field):
        super().__init__(guard.ERROR)
        # Only known aggregate fields, fixed stage labels and finite numbers.
        # No ps rows, PIDs, command arguments, process names, or paths.
        cleaned=None
        if type(sample) is dict:
            cleaned={}
            for key in GUARD_FIELDS:
                value=sample.get(key)
                if key=='outsideWorkers':cleaned[key]=value if type(value) is bool else None
                elif type(value) in (int,float) and abs(value)<=10**12 and math.isfinite(value):cleaned[key]=value
                else:cleaned[key]=None
        self.evidence={'stage':stage if stage in STAGES else 'unknown',
                       'phase':phase if phase in GUARD_PHASES else 'unknown',
                       'violatedField':field if field in GUARD_FIELDS else 'sampleUnavailable',
                       'sample':cleaned,'sampleAvailable':cleaned is not None}


class SmokeTimeout(ValueError):
    def __init__(self,stage,phase,limit):
        super().__init__('private runtime smoke timeout')
        # No output bytes, command arguments, process identifiers, paths,
        # exception text, return code or arbitrary labels in this evidence.
        self.evidence={'stage':stage if stage in STAGES else 'unknown',
                       'phase':phase if phase in TIMEOUT_PHASES else 'unknown',
                       'deadlineSeconds':limit if type(limit) is int and limit in (5,15) else None,
                       'ownChildKillRequested':False,'ownChildWaitVerified':False,'parentDescriptorsClosedVerified':False}

    def cleanup(self,proc):
        # Only this Popen's child may be signalled. If it exited while pipes
        # were still open, poll/wait proves the direct child was reaped; this
        # is not proof about descendants or a claim that all pipes drained.
        try:
            if proc.poll() is None:
                proc.kill()
                self.evidence['ownChildKillRequested']=True
        except (OSError,ValueError,subprocess.SubprocessError):
            pass
        # A separate bounded cleanup wait does not extend the smoke
        # execution deadline. If exit cannot be established, preserve the
        # timeout report and explicitly mark cleanup unverified.
        try:
            result=proc.wait(timeout=TIMEOUT_CLEANUP_SECONDS)
            self.evidence['ownChildWaitVerified']=type(result) is int and proc.returncode==result
        except (OSError,ValueError,subprocess.SubprocessError):
            pass

    def close_descriptors(self,selector,streams):
        # Do not let close errors mask a fixed-label timeout or expose raw
        # exception text; independently attempt every parent descriptor.
        closed=True
        try:selector.close()
        except (OSError,ValueError):closed=False
        for stream in streams:
            try:
                if stream and not stream.closed:stream.close()
                if stream and not stream.closed:closed=False
            except (OSError,ValueError):closed=False
        self.evidence['parentDescriptorsClosedVerified']=closed


def evidence_binding(plan_pin,receipt_pin,roots,runtime):
    """Bind success evidence to exact supplied private records and deny policy.

    This is not a signature; consumers still require an operator-approved
    exact report digest and fresh independent validation of inputs.
    """
    need(all(isinstance(v,str) and HEX.fullmatch(v) for v in (plan_pin,receipt_pin)),'exact evidence pins required')
    canonical=[str(p) for p in roots]
    need(1<=len(canonical)<=8 and len(set(canonical))==len(canonical),'explicit legacy deny roots required')
    digest=hashlib.sha256(json.dumps(sorted(canonical),ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    root=reloc.canonical(runtime)
    need(root==root.resolve(strict=True),'exact canonical private runtime root required')
    return {'planSha256':plan_pin,'receiptSha256':receipt_pin,'legacyDenyRootsSha256':digest,
            'runtimeRootSha256':hashlib.sha256(str(root).encode()).hexdigest()}

def guard_checkpoint(scratch,stage,phase,child=None):
    need(stage in STAGES and phase in GUARD_PHASES,'unknown private smoke guard checkpoint')
    try:sample=guard.sample(scratch,child)
    except (ValueError,OSError,subprocess.SubprocessError):
        raise SmokeGuardBlocked(stage,phase,None,'sampleUnavailable') from None
    try:guard.enforce(sample,phase=='before-start')
    except ValueError:
        raise SmokeGuardBlocked(stage,phase,sample,guard.violated_field(sample,phase=='before-start')) from None



def owned_dir(path):
    s=path.lstat()
    need(path==path.resolve(strict=True) and stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700,'owner-private canonical directory required')


def owned_file(path,mode):
    s=path.lstat()
    need(path==path.resolve(strict=True) and stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==mode,'owner-private regular file required')


def plan_receipt(root,plan_file,plan_pin,receipt_pin):
    root=reloc.canonical(root);owned_dir(root);owned_dir(root/'bin');owned_dir(root/'lib')
    plan_file=reloc.canonical(plan_file);owned_file(plan_file,0o600)
    receipt_file=root/'RELOCATION.json';owned_file(receipt_file,0o600)
    plan=reloc.read_plan(plan_file,plan_pin);receipt=reloc.read_plan(receipt_file,receipt_pin)
    need(plan.get('format')==reloc.FORMAT and receipt.get('format')==reloc.FORMAT,'matching v2 private relocation plan and receipt required')
    fields(receipt,('format','status','files','planCanonicalSha256','entries','adHocSignaturesVerified','copiedBinaryExecuted',
                    'dynamicLoadingVerified','independentRuntimeVerified','redistributionRightsVerified','publishingPermitted'))
    need(receipt['status']=='private_copied_static_closure_verified' and receipt['adHocSignaturesVerified'] is True and
         all(receipt[k] is False for k in ('copiedBinaryExecuted','dynamicLoadingVerified','independentRuntimeVerified','redistributionRightsVerified','publishingPermitted')),'static-only private relocation receipt required')
    canonical_sha=hashlib.sha256(json.dumps(plan,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    need(receipt['planCanonicalSha256']==canonical_sha,'receipt not bound to exact plan')
    need(receipt['entries']==ROLE_PATHS and set(plan['entries'])==set(ROLE_PATHS) and set(plan['entryAliases'])==set(ROLE_PATHS),'FFmpeg/FFprobe pair only')
    need(plan['privateOnly'] is True and all(plan[k] is False for k in ('copiedBinaryExecuted','dynamicLoadingVerified','independentRuntimeVerified','redistributionRightsVerified','publishingPermitted')),'private-only plan required')
    records=plan['records'];by_dest={}
    need(type(records) is dict and 1<len(records)<=reloc.MAX_FILES and plan['binaryCount']==len(records),'invalid source plan image count')
    for source,record in records.items():
        name=relative(record['destination'])
        need(name in ROLE_PATHS.values() or re.fullmatch(r'lib/d[0-9]{4}\.dylib',name),'unexpected private runtime image path')
        need(name not in by_dest,'duplicate runtime destination');by_dest[name]=record
        need(isinstance(record['sourceSha256'],str) and HEX.fullmatch(record['sourceSha256']) and type(record['sourceSize']) is int and 0<record['sourceSize']<=reloc.MAX_BYTES,'invalid source hash/size')
        fields(record['after'],('loads','rpaths','identity'))
        need(record['after']['rpaths']==[],'unresolved runtime rpath')
        identity=record['after']['identity']
        need(identity is None or identity=='@loader_path/'+Path(name).name,'unresolved runtime library identity')
    need(sum(x['sourceSize'] for x in records.values())==plan['sourceBytes']<=reloc.MAX_BYTES,'source plan size mismatch')
    for role,name in ROLE_PATHS.items():need(records[plan['entries'][role]]['destination']==name,'entry does not match plan role')
    need(type(receipt['files']) is dict and set(receipt['files'])==set(by_dest),'receipt does not cover exact runtime closure')
    for name,record in by_dest.items():
        pinned=receipt['files'][name];fields(pinned,('sha256','bytes','sourceSha256'))
        need(pinned['sourceSha256']==record['sourceSha256'] and isinstance(pinned['sha256'],str) and HEX.fullmatch(pinned['sha256']) and
             type(pinned['bytes']) is int and 0<pinned['bytes']<=reloc.MAX_BYTES,'receipt source pin or output hash/size differs')
        for cmd,dep in record['after']['loads']:
            need(isinstance(dep,str),'invalid runtime load path')
            need(cmd in ('LC_LOAD_DYLIB','LC_LOAD_WEAK_DYLIB','LC_REEXPORT_DYLIB','LC_LOAD_UPWARD_DYLIB','LC_LAZY_LOAD_DYLIB','LC_LOAD_DYLINKER'),'unknown runtime load command')
            if reloc.system_path(dep):continue
            need(dep.startswith('@loader_path/'),'unresolved absolute/context-dependent runtime load')
            target=os.path.normpath(str(Path(name).parent/dep[len('@loader_path/'):]))
            need(target in by_dest,'private runtime load escapes pinned image set')
    need(sum(x['bytes'] for x in receipt['files'].values())<=reloc.MAX_BYTES,'private runtime byte cap exceeded')
    return plan,receipt,by_dest


def verify_bytes(root,receipt):
    owned_dir(root);owned_dir(root/'bin');owned_dir(root/'lib')
    need({p.name for p in root.iterdir()}=={'bin','lib','RELOCATION.json'},'unexpected private runtime root inventory')
    for directory in ('bin','lib'):
        names={str(p.relative_to(root)) for p in (root/directory).iterdir()}
        need(names=={name for name in receipt['files'] if name.startswith(directory+'/')},'unexpected runtime image inventory')
    for name,record in receipt['files'].items():
        path=root/name;owned_file(path,0o700)
        need(reloc.fingerprint(path)==(record['sha256'],record['bytes']),'private runtime image hash/size changed')


def verify_static(root,plan_file,plan_pin,receipt_pin,runner=reloc.run):
    plan,receipt,by_dest=plan_receipt(root,plan_file,plan_pin,receipt_pin)
    verify_bytes(root,receipt)
    for name,record in by_dest.items():
        path=root/name
        need(reloc.inspect(path,runner)==record['after'],'private runtime native commands changed')
        runner(['/usr/bin/codesign','--verify','--strict',str(path)])
    verify_bytes(root,receipt)
    return plan,receipt


def deny_roots(plan,requested,runtime):
    roots=[reloc.canonical(p).resolve(strict=True) for p in requested]
    need(roots and len(set(roots))==len(roots) and len(roots)<=8,'explicit independent legacy roots required')
    for p in roots:need(p.is_dir() and p!=Path('/') and not runtime.is_relative_to(p) and not p.is_relative_to(runtime),'legacy roots cannot overlap private runtime')
    original_paths=[*plan['trustedRoots'],*plan['entryAliases'].values(),*plan['records'],*plan['resolvedAliases']]
    need(all(any(reloc.canonical(x).is_relative_to(p) for p in roots) for x in original_paths),'deny roots do not cover installed source paths/aliases')
    # Installed source paths are never passed to a copied executable, even
    # as a denial probe. The sandbox allowlist excludes all of them and
    # explicitly denies their declared roots.
    return roots



def profile(runtime,receipt,scratch,roots):
    """Allow only pinned images, explicit system libraries and inherited FDs."""
    literal=lambda p:'(literal '+json.dumps(str(p))+')'
    dirs={runtime,runtime/'bin',runtime/'lib',scratch}
    reads={Path('/'),Path('/dev/null'),*dirs,*(runtime/name for name in receipt['files'])}
    metadata=reads|{parent for path in reads for parent in path.parents}
    system=' (subpath "/usr/lib") (subpath "/System/Library")'
    lines=['(version 1)','(deny default)','(deny network*)',
           '(allow process-exec '+ ' '.join(literal(runtime/p) for p in ROLE_PATHS.values())+')',
           '(allow sysctl-read)',
           '(allow file-read-metadata '+' '.join(literal(p) for p in sorted(metadata))+system+')',
           '(allow file-read-data '+' '.join(literal(p) for p in sorted(reads))+system+')']
    for root in roots:lines.append('(deny file-read* process-exec (subpath '+json.dumps(str(root))+'))')
    # No file-write allow, no network or arbitrary process-exec allow. All
    # encoded/probed media is passed via parent-owned inherited descriptors.
    return '\n'.join(lines)


def guarded_command(runtime,receipt,scratch,roots,role,args,*,stage,input_data=b'',timeout=15):
    need(role in ROLE_PATHS and len(input_data)<=CAP,'bounded copied tool/input required')
    verify_bytes(runtime,receipt)
    guard_checkpoint(scratch,stage,'before-start')
    sandbox='/usr/bin/sandbox-exec';need(Path(sandbox).is_file(),'required Seatbelt isolation unavailable')
    env={'PATH':'/usr/bin:/bin','HOME':str(scratch),'TMPDIR':str(scratch),'LC_ALL':'C','LANG':'C'}
    # Pipes rather than regular tempfile output descriptors: the sandbox
    # grants no file-write permission and the media never touches disk.
    proc=subprocess.Popen(['/usr/bin/nice','-n',str(guard.NICE),sandbox,'-p',profile(runtime,receipt,scratch,roots),
                           str(runtime/ROLE_PATHS[role]),*args],cwd=scratch,env=env,
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    started=time.monotonic();data={'stdout':bytearray(),'stderr':bytearray()};offset=0
    selector=selectors.DefaultSelector();timeout_error=None
    try:
        for stream,name in ((proc.stdout,'stdout'),(proc.stderr,'stderr')):
            os.set_blocking(stream.fileno(),False);selector.register(stream,selectors.EVENT_READ,name)
        if input_data:
            os.set_blocking(proc.stdin.fileno(),False);selector.register(proc.stdin,selectors.EVENT_WRITE,'stdin')
        else:proc.stdin.close()
        while selector.get_map() or proc.poll() is None:
            running=proc.poll() is None
            if time.monotonic()-started>timeout:
                timeout_error=SmokeTimeout(stage,'child-active' if running else 'pipe-drain-after-exit',timeout)
                raise timeout_error
            if running:guard_checkpoint(scratch,stage,'child-active',proc.pid)
            for key,_ in selector.select(.1):
                stream=key.fileobj;label=key.data
                if label=='stdin':
                    try:offset+=os.write(stream.fileno(),input_data[offset:offset+65536])
                    except BlockingIOError:continue
                    except BrokenPipeError:offset=len(input_data)
                    if offset>=len(input_data):selector.unregister(stream);stream.close()
                else:
                    try:block=os.read(stream.fileno(),65536)
                    except BlockingIOError:continue
                    if not block:selector.unregister(stream);stream.close();continue
                    data[label].extend(block)
                    need(len(data['stdout'])<=CAP and len(data['stderr'])<=STDERR_CAP,'private smoke output budget exceeded')
        guard_checkpoint(scratch,stage,'after-exit')
        return subprocess.CompletedProcess([],proc.returncode,bytes(data['stdout']),bytes(data['stderr']))
    finally:
        try:
            if timeout_error is not None:timeout_error.cleanup(proc)
            elif proc.poll() is None:proc.kill();proc.wait()
        finally:
            streams=(proc.stdin,proc.stdout,proc.stderr)
            if timeout_error is not None:timeout_error.close_descriptors(selector,streams)
            else:
                selector.close()
                for stream in streams:
                    if stream and not stream.closed:stream.close()


def require_denied(result,label):
    err=result.stderr.decode('utf-8','replace').lower()
    need(result.returncode!=0 and any(text in err for text in ('operation not permitted','permission denied')),
         label+' was not proven kernel-denied')


def success(result,label):
    need(result.returncode==0 and not result.stderr,label+' failed in private sandbox');return result.stdout


def version(data,role):
    text=data.decode('utf-8','strict');lines=text.splitlines()
    need(lines and re.fullmatch(role+r' version \S+(?: .*)?',lines[0]),'unexpected copied media tool version')
    configs=[line for line in lines if line.startswith('configuration: ')]
    need(len(configs)==1,'missing copied media build configuration')
    return lines[0].split()[2],('--enable-gpl' in configs[0].split()),('--enable-version3' in configs[0].split())


def frame_proof(raw):
    data=json.loads(raw);streams=data['streams'];frames=data['frames']
    need(len(streams)==1,'silent proof should contain only one video stream')
    v=streams[0]
    need(v.get('codec_type')=='video' and v.get('codec_name')=='h264' and v.get('pix_fmt')=='yuv420p' and
         (v.get('width'),v.get('height'))==(32,32) and v.get('avg_frame_rate')=='30/1','unexpected silent proof video metadata')
    need(len(frames)==3 and all(row.get('media_type')=='video' and abs(Fraction(row['best_effort_timestamp_time'])-Fraction(i,30))<=Fraction(1,100000) for i,row in enumerate(frames)),
         'silent proof frame clock mismatch')
    return {'frames':3,'width':32,'height':32,'codec':'h264','audioStreams':0,'fps':'30/1'}


def smoke(root,plan_file,plan_pin,receipt_pin,legacy_roots,*,approve=False):
    need(sys.platform=='darwin' and os.uname().machine=='arm64' and approve is True and os.environ.get('CUT_STUDIO_QA_PRIVATE_FFMPEG_SMOKE')=='1',
         'explicit authorized private ARM64 runtime smoke required')
    root=reloc.canonical(root);plan,receipt=verify_static(root,plan_file,plan_pin,receipt_pin)
    roots=deny_roots(plan,legacy_roots,root)
    with tempfile.TemporaryDirectory(prefix='cut-private-media-smoke-') as tmp:
        parent=Path(tmp).resolve();scratch=parent/'scratch';scratch.mkdir(mode=0o700)
        outside=parent/'unrelated-sentinel';outside.write_bytes(b'owned synthetic unrelated-file sentinel')
        def run(role,items,**kwargs):return guarded_command(root,receipt,scratch,roots,role,items,**kwargs)
        versions={role:version(success(run(role,['-version'],stage=('version-primary' if role=='ffmpeg' else 'version-secondary')),role+' version'),role) for role in ROLE_PATHS}
        need(versions['ffmpeg']==versions['ffprobe'] and versions['ffmpeg'][1],'copied pair version/build flags differ or not expected private GPL build')
        denied_args=['-v','error','-protocol_whitelist','file','-f','mov','-show_streams']
        require_denied(run('ffprobe',[*denied_args,str(outside)],stage='file-denial'),'unrelated owned sentinel')
        # A test-owned local listener is the only network witness. Even if
        # isolation is unexpectedly absent, no external host can be reached.
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0));listener.listen(1);listener.settimeout(.2)
            local_url=f'http://127.0.0.1:{listener.getsockname()[1]}/cut-studio-private-smoke'
            require_denied(run('ffprobe',['-v','error','-protocol_whitelist','http,tcp','-rw_timeout','500000','-f','mov','-show_streams',local_url],stage='loopback-denial',timeout=5),'owned loopback network')
            try:connection,_=listener.accept()
            except TimeoutError:pass
            else:connection.close();raise ValueError('copied runtime reached the owned network sentinel')
        media=success(run('ffmpeg',['-v','error','-nostdin','-f','lavfi','-i','color=red:s=32x32:r=30',
                                    '-frames:v','3','-an','-c:v','libx264','-threads','1','-bf','0','-g','1','-pix_fmt','yuv420p',
                                    '-movflags','frag_keyframe+empty_moov','-f','mp4','pipe:1'],stage='silent-encode'),'silent software H264 encode')
        need(128<len(media)<=CAP,'silent proof MP4 size outside bound')
        proof=frame_proof(success(run('ffprobe',['-v','error','-protocol_whitelist','pipe','-f','mov','-show_streams','-show_frames','-of','json','pipe:0'],stage='frame-probe',input_data=media),'silent MP4 decoded frame probe'))
        rgb=success(run('ffmpeg',['-v','error','-nostdin','-protocol_whitelist','pipe','-f','mov','-i','pipe:0','-frames:v','1','-an','-pix_fmt','rgb24','-f','rawvideo','pipe:1'],stage='pixel-decode',input_data=media),'silent MP4 pixel decode')
        need(len(rgb)==32*32*3 and all(rgb[i]>=235 and rgb[i+1]<=20 and rgb[i+2]<=20 for i in range(0,len(rgb),3)),'silent MP4 red pixel proof mismatch')
        need(outside.read_bytes()==b'owned synthetic unrelated-file sentinel','unrelated witness changed')
        verify_static(root,plan_file,plan_pin,receipt_pin)
        return {'format':FORMAT,'status':'private_copied_ffmpeg_pair_smoke_verified','ffmpegVersion':versions['ffmpeg'][0],
                'evidenceBinding':evidence_binding(plan_pin,receipt_pin,roots,root),'privateGplBuild':True,'version3Build':versions['ffmpeg'][2],'silentVideo':proof,'redPixelDecodeVerified':True,
                'legacyRootsDenyPolicy':True,'unrelatedReadDenied':True,'ownedLoopbackNetworkDenied':True,'noFileWriteAllowedPolicy':True,
                'relocatedPinsUnchanged':True,'copiedRuntimeExecuted':True,'independentPythonVerified':False,
                'independentEditorRuntimeVerified':False,'cleanMacVerified':False,'redistributionRightsVerified':False,'publishingPermitted':False}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('private_runtime');p.add_argument('plan_file');p.add_argument('plan_sha256');p.add_argument('receipt_sha256')
    p.add_argument('--deny-original-root',action='append',required=True);p.add_argument('--approve-private-ffmpeg-smoke',action='store_true');args=p.parse_args(argv)
    try:result=smoke(args.private_runtime,args.plan_file,args.plan_sha256,args.receipt_sha256,args.deny_original_root,approve=args.approve_private_ffmpeg_smoke)
    except SmokeGuardBlocked as exc:
        print(json.dumps({'format':FORMAT,'status':'blocked','reason':str(exc),'resourceGuard':exc.evidence,
                          'independentEditorRuntimeVerified':False,'cleanMacVerified':False,'redistributionRightsVerified':False,'publishingPermitted':False}));return 1
    except SmokeTimeout as exc:
        print(json.dumps({'format':FORMAT,'status':'blocked','reason':str(exc),'timeout':exc.evidence,
                          'independentEditorRuntimeVerified':False,'cleanMacVerified':False,'redistributionRightsVerified':False,'publishingPermitted':False}));return 1
    except (ValueError,OSError,TypeError,KeyError,subprocess.SubprocessError,RecursionError) as exc:
        print(json.dumps({'format':FORMAT,'status':'blocked','reason':str(exc),'independentEditorRuntimeVerified':False,'cleanMacVerified':False,'redistributionRightsVerified':False,'publishingPermitted':False}));return 1
    print(json.dumps(result,indent=2));return 0

if __name__=='__main__':sys.exit(main())
