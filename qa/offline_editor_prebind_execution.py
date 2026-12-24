"""Guarded, exact-pinned private pre-bind candidate; no listener or renderer."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import time

from qa import offline_editor_bootstrap_plan as bootstrap
from qa import offline_editor_execution as ordinary
from offline_runtime_manifest import need, unique_fields

FORMAT='cut-studio.private-editor-prebind-proof-v1'
MODE='CUT_STUDIO_QA_PRIVATE_BOOTSTRAP_PREBIND'
PLAN_SHA='13cfd50441bc9bfff7c7d846cbb3a8148c3b3560a444e6f7a78c58f6eb55da2d'
CONTRACT_SHA='ff95c4f8c80d62564a9f9dd86786dad1016c441f93874930416475e34fbe6eff'
WORKER_SHA='cedba3980c629e85bdb0fedd4fda473940e7296cd1b2fb109175f37f09b98c36'
FALSE_FLAGS=('sourceExtractionPerformed','runtimeExecuted','prebindWorkerExecuted','listenerStarted',
             'networkPolicyCreated','httpVerified','browserVerified','editorExecuted','executionReady',*bootstrap.plan.FLAGS)
WALL=30  # same bounded copied-Python smoke window, not the longer render window
CAP=ordinary.REPORT_CAP


PHASES=frozenset(('approval','plan-pin','runtime-pin','staging','guard','child-launch',
                  'child-ownership','child-monitor','child-exit','child-output','proof',
                  'final-inventory','final-pin','cleanup'))
REASONS=frozenset(('permission','not-found','os-error','subprocess','validation','runtime',
                   'type','key','syntax','archive','arithmetic','recursion','guard-blocked',
                   'owned-cleanup-unverified','unknown'))
ERRORS=ordinary.OUTER_ERRORS+(SyntaxError,)


class Refused(ValueError):
    """Only fixed categories are allowed in the public diagnostic."""
    def __init__(self,phase,reason,*,guard_field=None,guard_phase=None,cleanup=True):
        super().__init__('private prebind proof refused')
        self.phase=phase if phase in PHASES else 'proof'
        self.reason=reason if reason in REASONS else 'unknown'
        self.guard_field=guard_field if guard_field in (*ordinary.ownership.FIELDS,'sampleUnavailable') else None
        self.guard_phase=guard_phase if guard_phase in ordinary.ownership.PHASES else None
        self.cleanup=cleanup is True


def classify(stage,exc):
    if isinstance(exc,Refused):return exc
    if isinstance(exc,ordinary.ownership.Blocked):
        return Refused('guard','guard-blocked',guard_field=exc.evidence.get('violatedField'),guard_phase=exc.evidence.get('phase'))
    if isinstance(exc,ordinary.ExecutionFailure) and not exc.cleanup:
        return Refused('cleanup','owned-cleanup-unverified',cleanup=False)
    kinds=((PermissionError,'permission'),(FileNotFoundError,'not-found'),(OSError,'os-error'),
           (subprocess.SubprocessError,'subprocess'),(ordinary.zipfile.BadZipFile,'archive'),
           (RecursionError,'recursion'),(ArithmeticError,'arithmetic'),(KeyError,'key'),
           (TypeError,'type'),(SyntaxError,'syntax'),(ValueError,'validation'),(RuntimeError,'runtime'))
    return Refused(stage,next((label for kind,label in kinds if isinstance(exc,kind)),'unknown'))


@contextmanager
def phase(stage):
    need(stage in PHASES,'unknown fixed diagnostic phase')
    try:yield
    except ERRORS as exc:raise classify(stage,exc) from None


def refusal(exc):
    safe=classify('proof',exc)
    return {'format':FORMAT,'status':'blocked','reason':'private prebind proof refused',
            'failurePhase':safe.phase if safe.phase in PHASES else 'proof',
            'failureCategory':safe.reason if safe.reason in REASONS else 'unknown',
            'guardField':safe.guard_field if safe.guard_field in (*ordinary.ownership.FIELDS,'sampleUnavailable') else None,
            'guardPhase':safe.guard_phase if safe.guard_phase in ordinary.ownership.PHASES else None,
            'completionUnverified':True,'ownedCleanupUnverified':not safe.cleanup,
            'listenerStarted':False,'httpVerified':False,**{k:False for k in bootstrap.plan.FLAGS}}


def bind(values,combined,combined_pin,reports):
    report=bootstrap.prepare(values,combined,combined_pin,reports,approve=True)
    need(report['format']==bootstrap.FORMAT and report['status']=='bound_metadata_bootstrap_plan_only'
         and report['exactRuntimeBytesChecked'] is True and all(report[k] is False for k in FALSE_FLAGS),
         'bootstrap metadata not eligible')
    need(ordinary.digest((json.dumps(report)+'\n').encode())==PLAN_SHA,
         'exact observed bootstrap plan changed')
    c=report['bootstrapContract']
    worker=bootstrap.worker_source(c)
    need(ordinary.digest(ordinary.encode_json(c))==report['bootstrapContractSha256']==CONTRACT_SHA
         and ordinary.digest(worker.encode())==report['prebindWorkerSha256']==WORKER_SHA,
         'exact observed contract or worker changed')
    return report,worker


def directory(path):
    st=path.lstat()
    need(path.is_absolute() and path.resolve(strict=True)==path and stat.S_ISDIR(st.st_mode)
         and st.st_uid==os.geteuid() and stat.S_IMODE(st.st_mode)==0o700,'invalid private directory')
    return (st.st_dev,st.st_ino)


def exact_inventory(root,files,dirs):
    need(set(ordinary.safe_tree(root))==set(files),'unexpected private files')
    seen=set()
    for folder,children,_ in os.walk(root,followlinks=False):
        for child in children:
            path=Path(folder)/child
            directory(path)
            seen.add(path.relative_to(root).as_posix())
    need(seen==set(dirs),'unexpected private directories')


def profile(app,files,pr,py,fr,scratch,denied):
    # Same exact system read exceptions as previously verified Python lane.
    # No media binary read or exec, no process-fork, no private write.
    af,ad=ordinary.paths_for(app,files)
    pf,pd=ordinary.paths_for(pr,py['files'])
    need(pd<=({pr}|{pr/n for n in py['directories']}),'private Python directory missing')
    pd|={pr/n for n in py['directories']}
    reads={Path('/'),Path('/dev/null'),*af,*ad,*pf,*pd,scratch,
           *(scratch/n for n in bootstrap.EMPTY_DIRS),fr,fr/'bin'}
    metadata=reads|{pr/bootstrap.plan.python.ZIP}|{fr/n for n in bootstrap.plan.media.ROLE_PATHS.values()}|{p for item in reads for p in item.parents}
    literal=lambda p:'(literal '+json.dumps(str(p))+')'
    subpath=lambda p:'(subpath '+json.dumps(str(p))+')'
    executable=pr/bootstrap.plan.python.framework.APP
    need(executable in pf,'copied embedded entry missing')
    system=' (subpath "/usr/lib") (subpath "/System/Library")'
    lines=['(version 1)','(deny default)','(deny network*)','(deny file-write*)',
           '(allow process-exec '+literal(executable)+')','(allow sysctl-read)',
           '(allow file-read-metadata '+' '.join(map(literal,sorted(metadata)))+system+')',
           '(allow file-read-data '+' '.join(map(literal,sorted(reads)))+system+')']
    for d in denied:lines.append('(deny file-read* process-exec '+subpath(d)+')')
    result='\n'.join(lines).encode()
    need(0<len(result)<=ordinary.PROFILE_CAP,'prebind policy cap')
    return result


def command(app,scratch,pr,fr,worker):
    need(ordinary.digest(worker.encode())==WORKER_SHA,'unbound worker')
    return [str(pr/bootstrap.plan.python.framework.APP),'-I','-S','-B','-c',worker,
            str(app),str(scratch),str(pr),str(fr)]


def verify_worker(raw,count):
    need(type(raw) is bytes and 0<len(raw)<=CAP,'bounded worker output required')
    value=json.loads(raw,object_pairs_hook=unique_fields)
    expected={'prebindOnly':True,'privateEmptyStoreVerified':True,'directStaticVerified':count,
              'fixedMetadataValidated':True,'listenerStarted':False,'networkAttempted':False,'renderStarted':False}
    need(type(value) is dict and value.keys()==expected.keys() and all(bootstrap.exact(value[k],v) for k,v in expected.items()),
         'worker output differs')


def run_owned(owned,flat,scratch,profile_path,cmd):
    # Exact one child group. No launch retries, no shell, no fallback.
    with phase('guard'):ordinary.checkpoint(owned,flat,'before-start')
    env={'PATH':'/usr/bin:/bin','HOME':str(scratch/'home'),'TMPDIR':str(scratch/'tmp'),
         'LANG':'C','LC_ALL':'C','CUT_STUDIO_DATA':str(scratch/'data'),
         'CUT_STUDIO_MEDIA_BIN':str(Path(cmd[-1])/'bin'),MODE:'1'}
    outpath=owned/'prebind.stdout';errpath=owned/'prebind.stderr'
    with outpath.open('xb') as out,errpath.open('xb') as err:
        outpath.chmod(0o600);errpath.chmod(0o600)
        with phase('child-launch'):proc=subprocess.Popen(['/usr/bin/nice','-n',str(ordinary.guard.NICE),
                               '/usr/bin/sandbox-exec','-f',str(profile_path),*cmd],
                              cwd=scratch,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=err,
                              start_new_session=True,umask=0o077)
        group=None;failed=None;clean=False;stage='child-ownership'
        try:
            group=ordinary.ownership.OwnedGroup(proc.pid,os.geteuid(),os.getpid(),os.getpgrp())
            need(os.getpgid(proc.pid)==os.getsid(proc.pid)==proc.pid,'owned session unavailable')
            group.session_proved=True;group.confirm(ordinary.ownership.processes())
            stage='child-monitor';start=time.monotonic()
            while ordinary.ownership.peek_exit(proc) is None:
                _,escaped=group.observe(ordinary.ownership.processes())
                need(not escaped and time.monotonic()-start<=WALL,'prebind timeout or escaped group')
                need(os.fstat(out.fileno()).st_size<=CAP and os.fstat(err.fileno()).st_size<=ordinary.ERR_CAP,
                     'prebind output cap')
                with phase('guard'):ordinary.checkpoint(owned,flat,'child-active',proc.pid)
                time.sleep(.25)
            stage='child-exit'
            need(ordinary.ownership.peek_exit(proc)==0 and group.empty(ordinary.ownership.processes()),
                 'prebind failed or owned child remained')
        except BaseException as exc:failed=exc
        finally:
            try:
                if group is not None and group.session_proved:
                    clean=ordinary.ownership.cleanup(proc,group) and ordinary.ownership.marker_absent(owned)
                else:
                    if proc.poll() is None:proc.kill()
                    proc.wait(timeout=2)
            except BaseException:clean=False
        if not clean:
            raise Refused('cleanup','owned-cleanup-unverified',cleanup=False)
        if failed is not None:
            raise classify(stage,failed) from None
    with phase('guard'):ordinary.checkpoint(owned,flat,'after-exit')
    with phase('child-output'):
        raw=ordinary.bounded_log(outpath,CAP)
        need(ordinary.bounded_log(errpath,ordinary.ERR_CAP)==b'' and raw,'bounded clean prebind output required')
    return raw


def execute(values,combined,combined_pin,reports,*,approve=False):
    with phase('approval'):need(approve is True and os.environ.get(MODE)=='1' and sys.platform=='darwin'
         and os.uname().machine=='arm64' and Path('/usr/bin/sandbox-exec').is_file(),
         'explicit private ARM64 prebind approval required')
    with phase('plan-pin'):report,worker=bind(values,combined,combined_pin,reports)
    metadata={'legacyDenyRootsSha256':report['legacyDenyRootsSha256']}
    with phase('runtime-pin'):pr,fr,py,ff,denied=ordinary.recheck_static(values,metadata)
    root=None;identity=None;cleanup=True;stage='staging'
    try:
        root=Path(tempfile.mkdtemp(prefix='cut-private-editor-bootstrap-',dir='/private/tmp'))
        identity=directory(root)
        need(not any(root.is_relative_to(p) or p.is_relative_to(root) for p in (pr,fr,*denied)),
             'private stage overlaps pinned roots')
        flat=root/'sample-empty';flat.mkdir(mode=0o700)
        with phase('guard'):ordinary.checkpoint(root,flat,'before-start')
        stage='plan-pin'
        body=bootstrap.plan.pinned(values['source_zip'],values['source_pin'],bootstrap.plan.SOURCE_LIMIT)
        source=bootstrap.plan.source_identity(body,values['revision'])
        need(source['revision']==report['sourceRevision'] and source['archiveSha256']==report['sourceArchiveSha256'],
             'pinned source identity changed')
        _,files=bootstrap.plan.source.checked_bytes(body)
        stage='staging'
        app=root/'app';app.mkdir(mode=0o700)
        scratch=root/'scratch';scratch.mkdir(mode=0o700)
        for name,payload in sorted(files.items()):ordinary.new_file(app,name,payload)
        for name in bootstrap.EMPTY_DIRS:(scratch/name).mkdir(mode=0o700)
        filepaths={'app/'+n for n in files}
        dirs={'sample-empty','app','scratch',*('scratch/'+n for n in bootstrap.EMPTY_DIRS)}
        dirs|={str(p) for n in filepaths for p in Path(n).parents if p!=Path('.')}
        policy=profile(app,files,pr,py,fr,scratch,denied)
        policy_path=root/'prebind.sb';ordinary.new_file(root,policy_path.name,policy)
        expected_files=filepaths|{policy_path.name}
        exact_inventory(root,expected_files,dirs)
        ordinary.immutable_files(app,files)
        stage='child-launch'
        raw=run_owned(root,flat,scratch,policy_path,command(app,scratch,pr,fr,worker))
        stage='proof'
        verify_worker(raw,report['directStaticCount'])
        stage='final-inventory'
        exact_inventory(root,expected_files|{'prebind.stdout','prebind.stderr'},dirs)
        ordinary.immutable_files(app,files)
        ordinary.immutable_files(root,{policy_path.name:policy})
        stage='final-pin'
        need(bind(values,combined,combined_pin,reports)==(report,worker),'bound metadata changed')
        ordinary.recheck_static(values,metadata)
        with phase('guard'):ordinary.checkpoint(root,flat,'after-exit')
        return {'format':FORMAT,'status':'private_copied_prebind_verified','bootstrapPlanSha256':PLAN_SHA,
                'bootstrapContractSha256':CONTRACT_SHA,'prebindWorkerSha256':WORKER_SHA,
                'directStaticVerified':report['directStaticCount'],'prebindWorkerExecuted':True,
                'sourceExtractionPerformed':True,'privateEmptyStoreVerified':True,'fixedMetadataValidated':True,
                'ownedCleanupVerified':True,'privateStageRemoved':True,'sourceRuntimePinsUnchanged':True,
                'runtimeExecuted':True,'listenerStarted':False,'networkPolicyCreated':False,
                'networkAllowedByPolicy':False,'networkAttempted':False,'renderStarted':False,
                'httpVerified':False,'browserVerified':False,'editorExecuted':False,'executionReady':False,
                **{k:False for k in bootstrap.plan.FLAGS}}
    except ERRORS as exc:
        fail=classify(stage,exc)
        cleanup=fail.cleanup
        raise fail from None
    finally:
        if root is not None and cleanup:
            try:
                need(identity is not None and directory(root)==identity,'owned stage identity changed')
                shutil.rmtree(root)
                need(not root.exists(),'owned stage removal failed')
            except ERRORS:
                raise Refused('cleanup','owned-cleanup-unverified',cleanup=False) from None


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('source_zip','source_pin','revision','python_root','python_plan','python_plan_pin','python_receipt_pin',
                'python_report','python_report_pin','ffmpeg_root','ffmpeg_plan','ffmpeg_plan_pin','ffmpeg_receipt_pin',
                'ffmpeg_report','ffmpeg_report_pin','combined_report','combined_pin',
                'cuts_report','cuts_pin','composite_report','composite_pin','motion_report','motion_pin'):
        p.add_argument(key)
    p.add_argument('--deny-original-root',action='append',required=True)
    p.add_argument('--approve-private-prebind-proof',action='store_true')
    args=vars(p.parse_args(argv))
    approve=args.pop('approve_private_prebind_proof');combined=args.pop('combined_report');pin=args.pop('combined_pin')
    reports=[(args.pop(k+'_report'),args.pop(k+'_pin')) for k in ('cuts','composite','motion')]
    args['deny_original_roots']=args.pop('deny_original_root')
    try:result=execute(args,combined,pin,reports,approve=approve)
    except ERRORS as exc:
        print(json.dumps(refusal(exc)))
        return 1
    print(json.dumps(result));return 0


if __name__=='__main__':raise SystemExit(main())
