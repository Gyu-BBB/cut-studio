"""Explicit fixed installed-tool capability witness. No app, user media or network."""
import ast
import errno
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import stat
import re
import subprocess
import sys
import tempfile
import time
import types

ROOT=Path('/private/tmp/cut-qa04-toolchain-capability-199')
MODE='CUT_STUDIO_QA_CAPABILITY_ACTUAL'
APPROVE='--approve-fixed-capability-actual'
MAC='/usr/bin/sandbox-exec'
BOOTSTRAP=ROOT/'qa/guarded_launcher_capability_bootstrap.py'
PY=Path('/opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13/bin/python3.13')
FFMPEG=Path('/opt/homebrew/Cellar/ffmpeg/7.1.1_2/bin/ffmpeg')
FFPROBE=FFMPEG.with_name('ffprobe')
MEDIA_PINS={PY:'34af8eed630f46919dcb77457077ae3564f7cd25f5d83c56530e64d00de78804',
            FFMPEG:'48cc76fa936aec61e6459da4366ad8d99da34e4a7f98be66ff5a9130d8ab366f',
            FFPROBE:'28c9fe73413260e2ea4eba2e7ab58f80dcc2e81c5f6f85477bc74c17904b9865',
            Path(MAC):'5979d92a67df6cd1a8e3d3ffdcbc8d98107a049b52012ad96cc6aa1e8525d350',
            Path('/usr/bin/nice'):'76ae04ad36346d339fd77a9d290d0777ececdfa642e0d2f4c1cc9781873efe15'}
SOURCE_PINS={'launcher_preflight.py':'8c921adcf6a6b304dfb584a0230b7a3a014c456b08876885aaa358c3fb4f2a3f',
             'media_toolchain.py':'a77d91282065de8e42ff9d08dd704f2b52d26999d1179472c22d63729c62b291',
             'offline_media_routes.py':'8fed42a479daf29ed618294256b71a91757180a00fcf0425006e659cbf9db46b'}
GUARD_PINS={'chunk_export_resource_guard.py':'36845375706362c7edacd801d1fc190ab17c0d01dacf4e3fefb9b671279d047f',
            'qa/guarded_hidden_psd_browser.py':'5100cf3be298bdcf070eaed73aca22047e2b40ec84f3086005c10277b3b4bba2',
            'qa/offline_editor_execution.py':'726d8df0971420649ce16370ac3418cdd8c88e22772d12d499ffea9e68da4510',
            'offline_runtime_manifest.py':'6d87ef8cf227ff24adf9aeec3fb84341b86b61ccb282ff57b955e55c1964db48'}
# More restrictive than the existing loopback-only control: no loopback
# exception is needed here. No child file writes and no user-home reads.
PROFILE='''(version 1)
(allow default)
(deny network*)
(deny file-write*)
(deny file-read* (subpath "/Users"))
(deny process-exec)
(allow process-exec (literal "/opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13/bin/python3.13") (literal "/opt/homebrew/Cellar/ffmpeg/7.1.1_2/bin/ffmpeg") (literal "/opt/homebrew/Cellar/ffmpeg/7.1.1_2/bin/ffprobe"))
'''
OPTIONS=('-encoders','-filters','-decoders','-demuxers','-muxers','-devices','-protocols')
EXPECTED_LABELS=('기본 실행: H.264/AAC','기본 32×32 MP4 검사','기본 H.264/AAC MP4 내보내기',
                 'H.264 하드웨어 MP4 (제한된 SDR)','일반 MP4 프록시','짧은 MP4 하드웨어 프록시',
                 'ProRes/PCM MOV 미리보기','HEVC 하드웨어 MP4','ProRes MOV (422 / 투명 4444)',
                 'WAV (24비트 PCM)','오디오 스템 (32비트 float / 24비트 마스터)','PNG 시퀀스',
                 'TIFF 시퀀스','HEVC 소프트웨어 MP4','제목·자막 합성 (글꼴 별도)','PQ/HLG → SDR 변환')
CAP=512*1024
WALL=60
STAGE_PREFIX=b'CUT_CAPABILITY_STAGE:'
CHILD_STAGES=('bootstrapEntry','bootstrapBoundary','selfPin','ownedStage','witnessPin',
              'childEnvironment','kernelDenial','sourcePins','modulesLoaded',
              *(f'command{i}' for i in range(11)),'oracle','finalPins')
PARENT_PHASES=('beforeIdle','resourceCheck','preStartPassed','spawnAttempt','spawned',
               'sessionConfirmed','childExit','proofValidated','afterExitGuard','accepted')


def child_stage(name):
    need(name in CHILD_STAGES[5:])
    print(STAGE_PREFIX.decode('ascii')+name,file=sys.stderr,flush=True)


def stage_diagnostic(raw):
    # Never publish uncategorized stderr, paths, command lines or exception
    # details. Only an exact prefix of reviewed finite marker names survives.
    need(type(raw) is bytes and len(raw)<=CAP)
    observed=[];valid=True
    for line in raw.splitlines():
        if not line.startswith(STAGE_PREFIX):continue
        suffix=line[len(STAGE_PREFIX):]
        if len(observed)>=len(CHILD_STAGES) or suffix!=CHILD_STAGES[len(observed)].encode('ascii'):
            valid=False;continue
        observed.append(CHILD_STAGES[len(observed)])
    return {'sequenceValid':valid,'lastChildStage':observed[-1] if valid and observed else None,
            'complete':valid and tuple(observed)==CHILD_STAGES}


def exit_class(code):
    return 'unknown' if type(code) is not int else 'zero' if code==0 else 'signal' if code<0 else 'nonzero'


def set_parent_phase(status,name):
    prior=status.get('parentPhase')
    need(prior in PARENT_PHASES and PARENT_PHASES.index(prior)+1<len(PARENT_PHASES)
         and name==PARENT_PHASES[PARENT_PHASES.index(prior)+1])
    status['parentPhase']=name



def need(ok):
    if not ok:raise ValueError('CAPABILITY_ACTUAL_REFUSED')


def checked_pin(path,pin,*,capture=False):
    need(path.is_absolute() and path.resolve(strict=True)==path)
    stamp=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mode,s.st_uid,s.st_nlink,s.st_mtime_ns,s.st_ctime_ns)
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
        before=os.fstat(f.fileno())
        need(stat.S_ISREG(before.st_mode) and not before.st_mode&0o022
             and 0<before.st_size<=16*1024**2 and stamp(before)==stamp(path.lstat()))
        h=hashlib.sha256();parts=[];size=0
        for chunk in iter(lambda:f.read(64*1024),b''):
            size+=len(chunk);need(size<=before.st_size);h.update(chunk)
            if capture:parts.append(chunk)
        need(size==before.st_size and h.hexdigest()==pin and stamp(before)==stamp(os.fstat(f.fileno()))==stamp(path.lstat()))
        return b''.join(parts) if capture else None


def pins():
    for path,pin in MEDIA_PINS.items():checked_pin(path,pin)
    return {name:checked_pin(ROOT/name,pin,capture=True) for name,pin in {**SOURCE_PINS,**GUARD_PINS}.items()}


def source_module(sources,name,file):
    # No worktree sys.path, no importlib file loader, no pyc, no sourceless
    # module. Dependencies are introduced in fixed topological order.
    need(name not in sys.modules and file in sources)
    module=types.ModuleType(name);module.__file__=str(ROOT/file)
    sys.modules[name]=module
    exec(compile(sources[file],module.__file__,'exec'),module.__dict__)
    return module


def product_modules(sources):
    source_module(sources,'media_toolchain','media_toolchain.py')
    source_module(sources,'offline_media_routes','offline_media_routes.py')
    return source_module(sources,'launcher_preflight','launcher_preflight.py')


def guard_modules(sources):
    source_module(sources,'chunk_export_resource_guard','chunk_export_resource_guard.py')
    owner=source_module(sources,'guarded_hidden_psd_browser','qa/guarded_hidden_psd_browser.py')
    # Re-use the exact validated idle check, not the unrelated offline
    # renderer/import closure. Capture the exact two-argument need()
    # helper as well as fresh_idle(), rather than substituting the
    # witness's one-argument assertion function.
    helper_path='offline_runtime_manifest.py'
    helper_tree=ast.parse(sources[helper_path],filename=str(ROOT/helper_path))
    helpers=[n for n in helper_tree.body if isinstance(n,ast.FunctionDef) and n.name=='need']
    need(len(helpers)==1 and not helpers[0].decorator_list
         and [a.arg for a in helpers[0].args.args]==['condition','message']
         and not helpers[0].args.posonlyargs and not helpers[0].args.kwonlyargs
         and not helpers[0].args.vararg and not helpers[0].args.kwarg and not helpers[0].args.defaults)
    env={'subprocess':subprocess,'re':re}
    exec(compile(ast.Module(body=helpers,type_ignores=[]),str(ROOT/helper_path),'exec'),env)
    path='qa/offline_editor_execution.py'
    tree=ast.parse(sources[path],filename=str(ROOT/path))
    found=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='fresh_idle']
    need(len(found)==1 and not found[0].decorator_list and not found[0].args.args
         and not found[0].args.kwonlyargs and not found[0].args.vararg and not found[0].args.kwarg)
    exec(compile(ast.Module(body=found,type_ignores=[]),str(ROOT/path),'exec'),env)
    return owner,env['fresh_idle']



def sequences():
    f,p=map(str,(FFMPEG,FFPROBE))
    encode=[f,'-v','error','-nostdin','-xerror','-f','lavfi','-i','color=red:s=32x32:r=24',
            '-f','lavfi','-i','sine=frequency=440:sample_rate=48000','-t','0.167',
            '-c:v','libx264','-pix_fmt','yuv420p','-threads','1','-c:a','aac','-movflags',
            'frag_keyframe+empty_moov','-f','mp4','pipe:1']
    probe=[p,'-v','error','-protocol_whitelist','pipe','-f','mov','-show_entries','stream=codec_name','-of','csv=p=0','pipe:0']
    return [[f,'-version'],[p,'-version'],[f,'-hide_banner','-encoders'],[f,'-hide_banner','-filters'],
            encode,probe,*[[f,'-hide_banner',option] for option in OPTIONS[2:]]]


class Trace:
    def __init__(self,run,stage=None):
        self.stage=stage;self.run=run;self.count=0;self.media=None;self.checked=False

    def __call__(self,args,data=None):
        expected=sequences();i=self.count
        need(i<len(expected) and args==expected[i])
        need(data is None if i!=5 else type(data) is bytes and data==self.media)
        if self.stage is not None:self.stage(f'command{i}')
        result=self.run(args,data)
        need(result is not None and result.returncode==0 and type(result.stdout) is bytes
             and type(result.stderr) is bytes and len(result.stdout)<=CAP and len(result.stderr)<=CAP)
        if i==4:
            need(128<len(result.stdout)<128*1024 and result.stdout[4:8]==b'ftyp')
            self.media=result.stdout
        if i==5:
            need(result.stdout.splitlines()==[b'h264',b'aac'])
            self.checked=True
        self.count+=1
        return result


def report_proof(notes,trace):
    header=[i for i,n in enumerate(notes) if n.startswith('[오프라인 기능 목록]')]
    need(len(header)==1 and trace.count==len(sequences()) and trace.checked)
    rows=notes[header[0]+1:header[0]+1+len(EXPECTED_LABELS)]
    need(len(rows)==16)
    listed=missing=unknown=0
    for i,(row,label) in enumerate(zip(rows,EXPECTED_LABELS)):
        scope='기본 요구' if i<3 else '선택 기능'
        states=('목록 확인','목록 누락','목록 확인 불가')
        prefixes=[f'[{scope} · {state}] {label} (' for state in states]
        found=[k for k,prefix in enumerate(prefixes) if row.startswith(prefix)]
        need(len(found)==1 and row.endswith(')'))
        if found[0]==0:listed+=1
        elif found[0]==1:missing+=1
        else:unknown+=1
        need(('기본 32×32 H.264/AAC 출력 검사 통과' in row and '실행 미검증' not in row)
             if i==1 else ('실행 미검증' in row and '출력 검사 통과' not in row))
    # All 16 declarations are expected for this exact installed pair. If a
    # listing is malformed/missing, keep the exact bounded aggregate only.
    return {'rows':16,'listed':listed,'missing':missing,'unknown':unknown,'commands':trace.count,
            'basicSmokePassed':True,'optionalExecutionVerified':False,'installedPairOnly':True,
            'cleanInstallVerified':False,'redistributionRightsVerified':False,'editorStarted':False,
            'networkDenied':True,'loopbackUsed':False}


def environment(owned):
    return {'PATH':'/usr/bin:/bin','HOME':str(owned/'home'),'TMPDIR':str(owned),
            'TMP':str(owned),'TEMP':str(owned),'LANG':'en_US.UTF-8','LC_ALL':'en_US.UTF-8',
            MODE:'1','CUT_STUDIO_MEDIA_BIN':str(FFMPEG.parent)}


def child(owned):
    flags=sys.flags
    actual=dict(os.environ)
    # Darwin inserts this per-user hint on some process launches.
    hint=actual.pop('__CF_USER_TEXT_ENCODING',None)
    if hint is not None:
        import re
        m=re.fullmatch(r'0x([A-Fa-f0-9]{1,8}):0x[A-Fa-f0-9]{1,8}:0x[A-Fa-f0-9]{1,8}',hint)
        need(m is not None and int(m[1],16)==os.geteuid())
    need(actual==environment(owned) and Path.cwd()==ROOT and sys.platform=='darwin'
         and os.uname().machine=='arm64' and flags.isolated and flags.no_site and flags.dont_write_bytecode
         and Path(sys.executable).resolve(strict=True)==PY and sys.version_info[:3]==(3,13,3))
    child_stage('childEnvironment')
    # Fixed reserved address, accept only immediate kernel policy denial.
    with socket.socket() as connection:
        connection.settimeout(.5)
        need(connection.connect_ex(('192.0.2.1',80)) in (errno.EPERM,errno.EACCES))
    child_stage('kernelDenial')
    sources=pins();child_stage('sourcePins')
    product=product_modules(sources);child_stage('modulesLoaded')
    trace=Trace(product._run,child_stage);product._run=trace;notes=[]
    need(product.evaluate(notes.append,detail=True,capabilities=True) is True)
    proof=report_proof(notes,trace);child_stage('oracle')
    pins();child_stage('finalPins')
    print(json.dumps(proof,sort_keys=True))


def command(owned,binding=None):
    binding=BOOTSTRAP_BINDING if binding is None else binding
    need(type(binding) is tuple and len(binding)==3 and re.fullmatch('[0-9a-f]{40}',binding[0]) and all(re.fullmatch('[0-9a-f]{64}',x) for x in binding[1:]))
    return ['/usr/bin/nice','-n','15',MAC,'-p',PROFILE,str(PY),'-I','-S','-B',str(BOOTSTRAP),'--child',*binding,str(owned)]


def valid_proof(raw):
    def unique(pairs):
        d={}
        for k,v in pairs:
            need(k not in d);d[k]=v
        return d
    need(0<len(raw)<=4096)
    value=json.loads(raw,object_pairs_hook=unique)
    expected={'rows':16,'listed':16,'missing':0,'unknown':0,'commands':11,
              'basicSmokePassed':True,'optionalExecutionVerified':False,'installedPairOnly':True,
              'cleanInstallVerified':False,'redistributionRightsVerified':False,'editorStarted':False,
              'networkDenied':True,'loopbackUsed':False}
    need(type(value) is dict and set(value)==set(expected))
    for k,v in expected.items():
        need(type(value[k]) is type(v))
        if k not in ('listed','missing','unknown'):need(value[k]==v)
    need(all(0<=value[k]<=16 for k in ('listed','missing','unknown')) and
         sum(value[k] for k in ('listed','missing','unknown'))==16)
    return value


class IdleUnavailable(RuntimeError):pass


def require_idle(fresh_idle):
    try:fresh_idle()
    except (ValueError,RuntimeError,OSError,subprocess.SubprocessError):
        raise IdleUnavailable('userIdleUnavailable') from None


def parent():
    need(sys.argv[1:]==[APPROVE] and os.environ.get(MODE)=='1' and Path.cwd()==ROOT
         and ROOT.resolve(strict=True)==ROOT and ROOT.stat().st_uid==os.geteuid()
         and not ROOT.stat().st_mode&0o022 and os.uname().machine=='arm64'
         and sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode
         and Path(sys.executable).resolve(strict=True)==PY and sys.version_info[:3]==(3,13,3))
    sources=pins()
    owner,fresh_idle=guard_modules(sources)
    status={'status':'notStarted','proof':None,'ownedGroupGone':True,'ownedTempMarkerAbsent':True,
            'parentPhase':'beforeIdle','childExitClass':'unknown','childExitObservedBeforeCleanup':False,'childStageEvidence':None}
    old=os.umask(0o077)
    try:
        with tempfile.TemporaryDirectory(prefix='cut-capability-guard-',dir='/private/tmp') as scratch:
            owned=Path(tempfile.mkdtemp(prefix='cut-capability-owned-',dir='/private/tmp')).resolve()
            (owned/'home').mkdir(mode=0o700)
            try:
                require_idle(fresh_idle);set_parent_phase(status,'resourceCheck')
                owner.checkpoint(Path(scratch),'before-start');set_parent_phase(status,'preStartPassed')
                with tempfile.TemporaryFile(dir=scratch) as out,tempfile.TemporaryFile(dir=scratch) as err:
                    set_parent_phase(status,'spawnAttempt')
                    proc=subprocess.Popen(command(owned),cwd=ROOT,env=environment(owned),stdin=subprocess.DEVNULL,
                                          stdout=out,stderr=err,start_new_session=True)
                    set_parent_phase(status,'spawned')
                    group=owner.OwnedGroup(proc.pid,os.geteuid(),os.getpid(),os.getpgrp())
                    status['ownedGroupGone']=False;status['ownedTempMarkerAbsent']=False
                    try:
                        need(os.getpgid(proc.pid)==proc.pid and os.getsid(proc.pid)==proc.pid)
                        group.session_proved=True;group.confirm(owner.processes());set_parent_phase(status,'sessionConfirmed')
                        start=time.monotonic()
                        while owner.peek_exit(proc) is None:
                            _,escaped=group.observe(owner.processes());need(not escaped)
                            need(time.monotonic()-start<WALL and max(os.fstat(out.fileno()).st_size,os.fstat(err.fileno()).st_size)<=CAP)
                            owner.checkpoint(Path(scratch),'child-active',proc.pid)
                            time.sleep(.15)
                        code=owner.peek_exit(proc);set_parent_phase(status,'childExit')
                        status['childExitClass']=exit_class(code);status['childExitObservedBeforeCleanup']=True
                        need(code==0 and os.fstat(out.fileno()).st_size<=4096 and os.fstat(err.fileno()).st_size<=CAP)
                        err.seek(0);status['childStageEvidence']=stage_diagnostic(err.read(CAP+1))
                        need(status['childStageEvidence']['complete'])
                        out.seek(0);status['proof']=valid_proof(out.read(4097));set_parent_phase(status,'proofValidated')
                        owner.checkpoint(Path(scratch),'after-exit');set_parent_phase(status,'afterExitGuard')
                        status['status']='passed' if status['proof']['listed']==16 else 'inventoryIncomplete'
                    finally:
                        try:
                            status['ownedGroupGone']=owner.cleanup(proc,group)
                            status['ownedTempMarkerAbsent']=owner.marker_absent(owned)
                        except (ValueError,RuntimeError,OSError,subprocess.SubprocessError):
                            try:owner._last_resort(proc,group)
                            except (ValueError,RuntimeError,OSError,subprocess.SubprocessError):pass
                            status.update(ownedGroupGone=False,ownedTempMarkerAbsent=False)
                        # Even a leader that exits before confirmation may
                        # have reached a closed child stage. Do not replay or
                        # expose the raw captured output.
                        if status['childExitClass']=='unknown':
                            status['childExitClass']=exit_class(proc.returncode)
                        if status['childStageEvidence'] is None and os.fstat(err.fileno()).st_size<=CAP:
                            err.seek(0);status['childStageEvidence']=stage_diagnostic(err.read(CAP+1))
            except IdleUnavailable:status.update(status='userIdleUnavailable',proof=None)
            except owner.Blocked as exc:status.update(status='guardBlocked',guardEvidence=exc.evidence,proof=None)
            except (ValueError,RuntimeError,OSError,subprocess.SubprocessError):status.update(status='proofRefused',proof=None)
            finally:
                if status['ownedGroupGone'] and status['ownedTempMarkerAbsent']:
                    shutil.rmtree(owned);status['ownedTempRemoved']=True
                    if status['status']=='passed':set_parent_phase(status,'accepted')
                else:status.update(status='cleanupUnverified',ownedTempRemoved=False,proof=None)
            print(json.dumps(status,sort_keys=True))
            return 0 if status['status']=='passed' else 75 if status['status'] in ('guardBlocked','userIdleUnavailable') else 1
    finally:os.umask(old)


if __name__=='__main__':
    need(type(globals().get('BOOTSTRAP_BINDING')) is tuple)
    if len(sys.argv)==3 and sys.argv[1]=='--child':
        try:child(Path(sys.argv[2]))
        except (ValueError,RuntimeError,OSError,subprocess.SubprocessError):raise SystemExit('CAPABILITY_ACTUAL_CHILD_REFUSED') from None
    else:sys.exit(parent())
