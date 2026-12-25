"""Fixed, guarded local AAF migration acceptance, no browser/ordinary app."""
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time

from qa import guarded_hidden_psd_browser as runner
from qa.seatbelt_loopback_child import FILTER

ROOT=Path(__file__).resolve().parents[1]
OPT='CUT_STUDIO_QA_GUARDED_AAF_HTTP'
DIRECT_OPT='CUT_STUDIO_QA_GUARDED_AAF_DIRECT_HTTP'
FOUR_OPT='CUT_STUDIO_QA_GUARDED_AAF_FOUR_HTTP'
MULTI_OPT='CUT_STUDIO_QA_GUARDED_AAF_MULTI_REFERENCE_HTTP'
WRAPPED_OPT='CUT_STUDIO_QA_GUARDED_AAF_WRAPPED_HTTP'
SLOT_ORDER_OPT='CUT_STUDIO_QA_GUARDED_AAF_SLOT_ORDER_HTTP'
AUDIO_ONLY_OPT='CUT_STUDIO_QA_GUARDED_AAF_AUDIO_ONLY_HTTP'
MAC='/usr/bin/sandbox-exec'
PY='/opt/homebrew/bin/python3'
PREFIX='AAF HTTP stage: '
MATCH='AAF HTTP mismatch: '
PROOF='AAF HTTP proof: '
STAGES=('policy','server','metadata','native','refusals','cleanup','accepted')
EXPECTED={'fixtureSourceMetadataOnly':True,'mediaRegistrationVerified':False,'mediaDecodeVerified':False,
          'nativePreviewReadOnly':True,'nativeSaveReopen':True,'nativeReexportExact':True,
          'exactClips':2,'trailingAudioSamples':7680,'lossCasesRefusedOnBothRoutes':4,
          'refusalsUnchanged':True,'sourceAndPriorProjectUnchanged':True,'inputAafUnchanged':True,
          'kernelLoopbackVerified':True,'ownedServerCleanup':True,
          'renderVerified':False,'adobeHostVerified':False,'mcpVerified':False}
DIRECT_EXPECTED={'fixtureSourceMetadataOnly':True,'mediaRegistrationVerified':False,'mediaDecodeVerified':False,
                 'nativePreviewReadOnly':True,'nativeSaveReopen':True,'nativeReexportExact':True,
                 'directLanes':2,'exactClips':2,'ndfOriginFrame':250,'referenceSlotsExact':True,
                 'canonicalSequenceVerified':True,'lossCasesRefusedOnBothRoutes':6,
                 'refusalsUnchanged':True,'sourceAndPriorProjectUnchanged':True,'inputAafUnchanged':True,
                 'kernelLoopbackVerified':True,'ownedServerCleanup':True,
                 'renderVerified':False,'adobeHostVerified':False,'mcpVerified':False,'browserVerified':False}


FOUR_EXPECTED={'fixtureSourceMetadataOnly':True,'mediaRegistrationVerified':False,'mediaDecodeVerified':False,
               'nativePreviewReadOnly':True,'nativeSaveReopen':True,'nativeReexportExact':True,
               'pictureCuts':4,'audioCuts':4,'exactClips':8,'ndfOriginFrame':375,
               'referenceSlotsExact':True,'canonicalSequenceVerified':True,'oneOriginalPerLane':True,
               'lossCasesRefusedOnBothRoutes':6,'refusalsUnchanged':True,
               'sourceAndPriorProjectUnchanged':True,'inputAafUnchanged':True,
               'kernelLoopbackVerified':True,'ownedServerCleanup':True,'renderVerified':False,
               'adobeHostVerified':False,'mcpVerified':False,'browserVerified':False}


MULTI_EXPECTED={'fixtureSourceMetadataOnly':True,'mediaRegistrationVerified':False,'mediaDecodeVerified':False,
                'nativePreviewReadOnly':True,'nativeSaveReopen':True,'nativeReexportExact':True,
                'pictureCuts':4,'audioCuts':4,'exactClips':8,'referenceSourcesPerLane':2,'ndfOriginFrame':500,
                'referenceSlotsExact':True,'reorderedFirstUseExact':True,'canonicalSequenceVerified':True,
                'defaultFreshIdsVerified':True,'mappingRefusals':2,'preserveExportRefusals':2,
                'refusalsUnchanged':True,'sourceAndPriorProjectUnchanged':True,'inputAafUnchanged':True,
                'kernelLoopbackVerified':True,'ownedServerCleanup':True,'renderVerified':False,
                'adobeHostVerified':False,'mcpVerified':False,'browserVerified':False}


WRAPPED_EXPECTED={**DIRECT_EXPECTED,'sourceSequenceWrappers':4,'lossCasesRefusedOnBothRoutes':5}
del WRAPPED_EXPECTED['directLanes']


SLOT_ORDER_EXPECTED={'fixtureSourceMetadataOnly':True,'mediaRegistrationVerified':False,'mediaDecodeVerified':False,
                'nativePreviewReadOnly':True,'nativeSaveReopen':True,'nativeReexportExact':True,
                'pictureCuts':4,'audioCuts':4,'exactClips':8,'referenceSourcesPerLane':2,'ndfOriginFrame':500,
                'referenceSlotsExact':True,'declaredSlotOrderExact':True,'canonicalSlotOrderExact':True,
                'canonicalSequenceVerified':True,'lossCasesRefusedOnBothRoutes':6,
                'staleRevisionRefused':True,'aliasMapRefused':True,
                'refusalsUnchanged':True,'sourceAndPriorProjectUnchanged':True,'inputAafUnchanged':True,
                'kernelLoopbackVerified':True,'ownedServerCleanup':True,'renderVerified':False,
                'adobeHostVerified':False,'mcpVerified':False,'browserVerified':False}


AUDIO_ONLY_EXPECTED={'fixtureSourceMetadataOnly':True,'mediaRegistrationVerified':False,'mediaDecodeVerified':False,
                'nativePreviewReadOnly':True,'nativeSaveReopen':True,'nativeReexportExact':True,
                'pictureCuts':0,'audioCuts':2,'exactClips':2,'ndfOriginFrame':375,
                'canonicalSoundTimecodeOnly':True,'preflightVerified':True,'lossCasesRefusedOnBothRoutes':2,
                'mappingRefusal':True,'staleRevisionRefusal':True,'ordinaryExportRefusal':True,'mixedModesRefused':True,
                'refusalsUnchanged':True,'sourceAndPriorProjectUnchanged':True,'inputAafUnchanged':True,
                'kernelLoopbackVerified':True,'ownedServerCleanup':True,
                'renderVerified':False,'adobeHostVerified':False,'mcpVerified':False,'browserVerified':False}


def fixed_profile(direct,four=False,multi=False,wrapped=False,slot_order=False,audio_only=False):
    if any(type(x) is not bool for x in (direct,four,multi,wrapped,slot_order,audio_only)) or sum((direct,four,multi,wrapped,slot_order,audio_only))>1:
        raise ValueError('Fixed AAF HTTP QA profile required')
    if audio_only:return 'aaf_audio_only_http_fixture.py',AUDIO_ONLY_OPT,AUDIO_ONLY_EXPECTED
    if slot_order:return 'aaf_slot_order_http_fixture.py',SLOT_ORDER_OPT,SLOT_ORDER_EXPECTED
    if wrapped:return 'aaf_wrapped_http_fixture.py',WRAPPED_OPT,WRAPPED_EXPECTED
    if multi:return 'aaf_multi_reference_http_fixture.py',MULTI_OPT,MULTI_EXPECTED
    if four:return 'aaf_four_http_fixture.py',FOUR_OPT,FOUR_EXPECTED
    return ('aaf_direct_http_fixture.py',DIRECT_OPT,DIRECT_EXPECTED) if direct else (
        'aaf_http_fixture.py',OPT,EXPECTED)


def configured_worker():
    """Explicit existing private pyaaf2 venv, never an arbitrary executable."""
    path=Path(os.environ.get('CUT_STUDIO_AAF_PYTHON',''))
    root=path.parent.parent.parent
    if (not path.is_absolute() or path.parent.name!='bin' or path.parent.parent.name!='venv' or
            path.name!='python' or root.parent!=Path('/private/tmp') or
            not re.fullmatch(r'cut-aaf-qa\.[A-Za-z0-9]+',root.name)):
        raise ValueError('Exact existing private AAF venv required')
    for d in (root,root/'venv',root/'venv'/'bin'):
        st=d.stat(follow_symlinks=False)
        if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.geteuid() or st.st_mode&0o022:
            raise ValueError('Owned AAF venv required')
    if stat.S_IMODE(root.stat().st_mode)!=0o700 or not path.is_file() or not os.access(path,os.X_OK):
        raise ValueError('Private executable AAF venv required')
    if path.resolve(strict=True)!=Path(PY).resolve(strict=True):
        raise ValueError('Existing Homebrew interpreter required')
    return str(path)


def unique(pairs):
    d={}
    for k,v in pairs:
        if k in d:raise ValueError('duplicate evidence field')
        d[k]=v
    return d


def diagnostic(log, *, direct=False, four=False, multi=False, wrapped=False, slot_order=False, audio_only=False):
    _,_,expected=fixed_profile(direct,four,multi,wrapped,slot_order,audio_only)
    expected_stages=STAGES
    stages=[];valid=True;proof=None;mismatch=None
    for line in log.splitlines():
        if line.startswith(PREFIX):
            code=line[len(PREFIX):]
            if len(stages)>=len(expected_stages) or code!=expected_stages[len(stages)]:valid=False
            else:stages.append(code)
        elif line.startswith(MATCH):
            if mismatch is not None or len(line)>512:valid=False;continue
            try:value=json.loads(line[len(MATCH):],object_pairs_hook=unique)
            except (TypeError,ValueError):valid=False;continue
            if (type(value) is not dict or set(value)!={'route','expected','actual'}
                or value['route'] not in ('check','plan','export','other')
                or any(type(value[k]) is not int or not 100<=value[k]<=599 for k in ('expected','actual'))
                or value['expected']==value['actual']):valid=False;continue
            mismatch=value
        elif line.startswith(PROOF):
            if proof is not None or len(line)>2048 or tuple(stages)!=expected_stages:
                valid=False;continue
            try:value=json.loads(line[len(PROOF):],object_pairs_hook=unique)
            except (TypeError,ValueError):valid=False;continue
            if (type(value) is not dict or set(value)!=set(expected)
                or any(type(value[k]) is not type(v) or value[k]!=v for k,v in expected.items())):
                valid=False;continue
            proof=value
    return {'stageSequenceValid':valid,'allStagesEntered':tuple(stages)==expected_stages,
            'lastEnteredStage':stages[-1] if stages else None,'httpMismatch':mismatch if valid else None,
            'proof':proof if valid and mismatch is None and tuple(stages)==expected_stages else None}


def environment(owned, *, direct=False, four=False, multi=False, wrapped=False, slot_order=False, audio_only=False):
    fixed_profile(direct,four,multi,wrapped,slot_order,audio_only)
    return {'PATH':'/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin','HOME':str(owned/'home'),
            'LANG':'en_US.UTF-8','LC_ALL':'en_US.UTF-8','TMPDIR':str(owned),'TMP':str(owned),'TEMP':str(owned),
            OPT:'1',**({DIRECT_OPT:'1'} if direct else {FOUR_OPT:'1'} if four else {MULTI_OPT:'1'} if multi else {WRAPPED_OPT:'1'} if wrapped else {SLOT_ORDER_OPT:'1'} if slot_order else {AUDIO_ONLY_OPT:'1'} if audio_only else {}),'CUT_STUDIO_QA_OWNED_GROUP':'1','CUT_STUDIO_QA_OWNED_TEMP':str(owned),
            'CUT_STUDIO_QA_LOOPBACK_ONLY':'1',
            'PYTHONDONTWRITEBYTECODE':'1','CUT_STUDIO_AAF_PYTHON':configured_worker()}


def command(owned, *, direct=False, four=False, multi=False, wrapped=False, slot_order=False, audio_only=False):
    fixture,_,_=fixed_profile(direct,four,multi,wrapped,slot_order,audio_only)
    return [MAC,'-p',FILTER,PY,'-I','-B',str(ROOT/'qa'/fixture),'--fixture',str(owned)]


def quiet():
    # Guard the interactive user separately, fail closed if idle is unknown.
    raw=subprocess.check_output(['/usr/sbin/ioreg','-r','-d','1','-c','IOHIDSystem'],timeout=3)
    matches=re.findall(rb'"HIDIdleTime"\s*=\s*([0-9]+)',raw)
    return len(matches)==1 and len(matches[0])<=20 and int(matches[0])>=90_000_000_000


def run(scratch,owned, *, direct=False, four=False, multi=False, wrapped=False, slot_order=False, audio_only=False):
    fixed_profile(direct,four,multi,wrapped,slot_order,audio_only)
    report={'stage':'native-aaf-audio-only-http-only' if audio_only else 'native-aaf-direct-http-only' if direct else 'native-aaf-four-http-only' if four else 'native-aaf-multi-reference-http-only' if multi else 'native-aaf-wrapped-http-only' if wrapped else 'native-aaf-slot-order-http-only' if slot_order else 'native-aaf-http-only',
            'status':'notStarted','guardEvidence':None,'fixtureExit':None,'stageEvidence':None,
            'ownedGroupGone':True,'ownedTempMarkerAbsent':True,'preCleanupStatus':None}
    try:
        if not quiet():report['status']='userIdleUnavailable';return report
        runner.checkpoint(scratch,'before-start')
    except runner.Blocked as exc:
        report.update(status='guardBlocked',guardEvidence=exc.evidence)
        return report
    except (OSError,ValueError,subprocess.SubprocessError):
        report['status']='userIdleUnavailable';return report
    with tempfile.TemporaryFile(dir=scratch) as out,tempfile.TemporaryFile(dir=scratch) as err:
        try:
            proc=subprocess.Popen(['/usr/bin/nice','-n',str(runner.guard.NICE),*command(owned,direct=direct,four=four,multi=multi,wrapped=wrapped,slot_order=slot_order,audio_only=audio_only)],
                cwd=ROOT,env=environment(owned,direct=direct,four=four,multi=multi,wrapped=wrapped,slot_order=slot_order,audio_only=audio_only),stdin=subprocess.DEVNULL,stdout=out,stderr=err,start_new_session=True)
        except (ValueError,OSError):report['status']='runnerFailed';return report
        group=runner.OwnedGroup(proc.pid,os.geteuid(),os.getpid(),os.getpgrp())
        try:
            if os.getpgid(proc.pid)!=proc.pid or os.getsid(proc.pid)!=proc.pid:
                raise RuntimeError('OWNED_GROUP_NOT_CONFIRMED')
            group.session_proved=True;group.confirm(runner.processes())
            start=time.monotonic()
            while runner.peek_exit(proc) is None:
                _,escaped=group.observe(runner.processes())
                if escaped:raise RuntimeError('OWNED_CHILD_ESCAPED_GROUP')
                if time.monotonic()-start>runner.WALL:raise RuntimeError('QA_WALL_LIMIT')
                if max(os.fstat(out.fileno()).st_size,os.fstat(err.fileno()).st_size)>runner.CAP:raise RuntimeError('QA_OUTPUT_LIMIT')
                runner.checkpoint(scratch,'child-active',proc.pid);time.sleep(.25)
            report['fixtureExit']=runner.peek_exit(proc)
            if max(os.fstat(out.fileno()).st_size,os.fstat(err.fileno()).st_size)>runner.CAP:raise RuntimeError('QA_OUTPUT_LIMIT')
            out.seek(0);report['stageEvidence']=diagnostic(out.read(runner.CAP).decode(errors='replace'),direct=direct,four=four,multi=multi,wrapped=wrapped,slot_order=slot_order,audio_only=audio_only)
            runner.checkpoint(scratch,'after-exit')
            report['status']='passed' if report['fixtureExit']==0 and report['stageEvidence']['proof'] else 'fixtureFailed'
        except runner.Blocked as exc:report.update(status='guardBlocked',guardEvidence=exc.evidence)
        except KeyboardInterrupt:report['status']='QA_INTERRUPTED'
        except (ValueError,RuntimeError,OSError,subprocess.SubprocessError) as exc:
            allowed={'OWNED_GROUP_NOT_CONFIRMED','OWNED_GROUP_IDENTITY_FAILED','OWNED_CHILD_ESCAPED_GROUP',
                     'OWNED_PROCESS_SAMPLE_UNAVAILABLE','QA_WALL_LIMIT','QA_OUTPUT_LIMIT'}
            report['status']=str(exc) if str(exc) in allowed else 'runnerFailed'
        finally:
            try:
                report['ownedGroupGone']=runner.cleanup(proc,group)
                report['ownedTempMarkerAbsent']=runner.marker_absent(owned)
            except (ValueError,RuntimeError,OSError,subprocess.SubprocessError):
                if proc.returncode is None:
                    try:runner._last_resort(proc,group)
                    except (ValueError,RuntimeError,OSError,subprocess.SubprocessError):pass
                report.update(ownedGroupGone=False,ownedTempMarkerAbsent=False)
            if report['stageEvidence'] is None and max(os.fstat(out.fileno()).st_size,os.fstat(err.fileno()).st_size)<=runner.CAP:
                out.seek(0);report['stageEvidence']=diagnostic(out.read(runner.CAP).decode(errors='replace'),direct=direct,four=four,multi=multi,wrapped=wrapped,slot_order=slot_order,audio_only=audio_only)
            if not report['ownedGroupGone'] or not report['ownedTempMarkerAbsent']:
                report['preCleanupStatus']=report['status'];report['status']='cleanupUnverified'
        return report


def main(*, direct=False, four=False, multi=False, wrapped=False, slot_order=False, audio_only=False):
    fixture,opt,_=fixed_profile(direct,four,multi,wrapped,slot_order,audio_only)
    if sys.argv[1:] or os.environ.get(opt)!='1' or os.uname().sysname!='Darwin' or os.uname().machine!='arm64':
        raise SystemExit('Explicit guarded Mac ARM64 AAF acceptance opt-in required.')
    if ROOT.parent!=Path('/private/tmp') or ROOT!=ROOT.resolve(strict=True) or ROOT.stat().st_uid!=os.geteuid():
        raise SystemExit('Owned disposable worktree required.')
    for file in (ROOT/'.git',ROOT/'server.py',ROOT/'qa/aaf_http_fixture.py',ROOT/'qa'/fixture):
        if file.resolve(strict=True)!=file or not file.is_file():raise SystemExit('Exact disposable source required.')
    try:worker=configured_worker()
    except (ValueError,OSError):raise SystemExit('Exact existing owned pyaaf2 environment required.') from None
    for executable in (PY,MAC,worker):
        if not os.access(executable,os.X_OK):raise SystemExit('Exact existing local tools required.')
    old_umask=os.umask(0o077)
    try:
        with tempfile.TemporaryDirectory(prefix='aaf-http-evidence-',dir='/private/tmp') as scratch:
            owned=Path(tempfile.mkdtemp(prefix='aaf-http-owned-',dir='/private/tmp')).resolve()
            (owned/'home').mkdir(mode=0o700)
            report=run(Path(scratch),owned,direct=direct,four=four,multi=multi,wrapped=wrapped,slot_order=slot_order,audio_only=audio_only)
            if report['ownedGroupGone'] and report['ownedTempMarkerAbsent']:
                shutil.rmtree(owned);report['ownedTempRemoved']=True
            else:report['ownedTempRemoved']=False
            print(json.dumps(report,sort_keys=True))
            raise SystemExit(0 if report['status']=='passed' else 75 if report['status'] in ('guardBlocked','userIdleUnavailable') else 1)
    finally:os.umask(old_umask)


if __name__=='__main__':main()
