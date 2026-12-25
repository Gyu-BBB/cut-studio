"""Fixed, guarded local PSD_ORDINARY_EXACT migration acceptance, no browser/ordinary app."""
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
OPT='CUT_STUDIO_QA_GUARDED_PSD_ORDINARY_EXACT_HTTP'
MAC='/usr/bin/sandbox-exec'
PY='/opt/homebrew/bin/python3'
PREFIX='PSD_ORDINARY_EXACT HTTP stage: '
MATCH='PSD_ORDINARY_EXACT HTTP mismatch: '
PROOF='PSD_ORDINARY_EXACT HTTP proof: '
STAGES=('policy','server','preview','native','reexport','refusals','cleanup','accepted')
EXPECTED={'nativePreviewReadOnly':True,'nativeSaveReopen':True,'nativeProjectExport':True,
          'registeredPngPixelsExact':3686400,'storedSourceRasterPixelsExact':1267200,'storedMergedRgbExact':921600,
          'reexportSourcePlanesExact':True,'standardTopDownExact':True,'mixedRawRleLayerInput':True,
          'rleMergedInput':True,'authoredTransparentBorderExact':True,'longTrackLabelExact':80,
          'editedOpacityExportExact':True,'nativeReimportExact':True,'changedInputRefused':True,
          'punctuationTrackLabelsExact':3,'editedTrackLabelsExact':True,'invalidLabelSaveRefused':True,
          'invalidImportRefused':8,'invalidExportRefused':5,'refusalsUnchanged':True,
          'rgbOnlyBasePreviewModes':3,'rgbOnlyBaseMixedRegistrationExact':True,
          'rgbOnlyBaseExplicitAlphaExportReimportExact':True,'rgbOnlyBaseMalformedRefused':4,
          'inputAndPriorProjectUnchanged':True,'kernelLoopbackVerified':True,'ownedServerCleanup':True,
          'syntheticStillsOnly':True,'browserVerified':False,'renderVerified':False,'adobeHostVerified':False,'mcpVerified':False}


# Separate, explicitly selected proof. Reusing a single owned data directory
# across both suites would exceed the established inventory/time budgets.
# No guard limits, subprocess policy, or default proof are changed.
ZIP_EXPECTED={'zipPreviewModes':3,'zipMixedAllLayerCodesVerified':True,
    'zipPredictedMergedVerified':True,'zipMixedRegistrationExact':True,
    'zipRegisteredPngPixelsExact':3686400,'zipSourceRasterPixelsExact':1267200,
    'zipMergedRgbPixelsExact':921600,'zipNativeSaveReopen':True,
    'zipCanonicalRawReexportReimportExact':True,'zipMalformedRefused':8,
    'zipPreviewConfirmedRefusalsUnchanged':True,'inputAndPriorProjectUnchanged':True,
    'kernelLoopbackVerified':True,'ownedServerCleanup':True,'syntheticStillsOnly':True,
    'browserVerified':False,'renderVerified':False,'adobeHostVerified':False,'mcpVerified':False}


HIDDEN_EXPECTED={'hiddenPreviewReadOnly':True,'hiddenExplicitRegistrationExact':True,
    'hiddenRegisteredPngPixelsExact':3686400,'hiddenSourceRasterPixelsExact':1267200,
    'hiddenVisibleMergedRgbPixelsExact':921600,'hiddenNativeSaveReopen':True,
    'hiddenExplicitRawReexportReimportExact':True,'hiddenUnmutedDefaultExportExact':True,
    'hiddenMalformedRefused':6,'hiddenWithoutConsentRefused':True,
    'hiddenRefusalsUnchanged':True,'inputAndPriorProjectUnchanged':True,
    'kernelLoopbackVerified':True,'ownedServerCleanup':True,'syntheticStillsOnly':True,
    'browserVerified':False,'renderVerified':False,'adobeHostVerified':False,'mcpVerified':False}


def unique(pairs):
    d={}
    for k,v in pairs:
        if k in d:raise ValueError('duplicate evidence field')
        d[k]=v
    return d


def diagnostic(log,*,zip_mode=False,hidden_mode=False):
    if zip_mode and hidden_mode:raise ValueError('one fixed proof mode required')
    expected=HIDDEN_EXPECTED if hidden_mode else ZIP_EXPECTED if zip_mode else EXPECTED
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
                or value['route'] not in ('preview','import','save','export','other')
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


def environment(owned):
    return {'PATH':'/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin','HOME':str(owned/'home'),
            'LANG':'en_US.UTF-8','LC_ALL':'en_US.UTF-8','TMPDIR':str(owned),'TMP':str(owned),'TEMP':str(owned),
            OPT:'1','CUT_STUDIO_QA_OWNED_GROUP':'1','CUT_STUDIO_QA_OWNED_TEMP':str(owned),
            'CUT_STUDIO_QA_LOOPBACK_ONLY':'1',
            'PYTHONDONTWRITEBYTECODE':'1'}


def command(owned,*,zip_mode=False,hidden_mode=False):
    if zip_mode and hidden_mode:raise ValueError('one fixed proof mode required')
    return [MAC,'-p',FILTER,PY,'-I','-B',str(ROOT/'qa/psd_ordinary_exact_http_fixture.py'),
            '--hidden-fixture' if hidden_mode else '--zip-fixture' if zip_mode else '--fixture',str(owned)]


def quiet():
    # Guard the interactive user separately, fail closed if idle is unknown.
    raw=subprocess.check_output(['/usr/sbin/ioreg','-r','-d','1','-c','IOHIDSystem'],timeout=3)
    matches=re.findall(rb'"HIDIdleTime"\s*=\s*([0-9]+)',raw)
    return len(matches)==1 and len(matches[0])<=20 and int(matches[0])>=90_000_000_000


def owned_sizes(owned):
    """Bound and include the entire private fixture tree, including staging."""
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
    rootfd=os.open(owned,flags)
    records={};sizes=[];entries=0
    try:
        root=os.fstat(rootfd)
        def verify(st):
            nonlocal entries
            entries+=1
            if (entries>96 or st.st_uid!=os.geteuid() or st.st_dev!=root.st_dev or
                    stat.S_IMODE(st.st_mode)&0o077):
                raise ValueError('unsafe fixture stage')
        def visit(fd,depth):
            if depth>6:raise ValueError('fixture stage depth')
            for name in os.listdir(fd):
                st=os.stat(name,dir_fd=fd,follow_symlinks=False)
                verify(st)
                if stat.S_ISDIR(st.st_mode):
                    child=os.open(name,flags,dir_fd=fd)
                    try:
                        checked=os.fstat(child)
                        if (checked.st_dev,checked.st_ino,checked.st_uid,checked.st_mode)!=(st.st_dev,st.st_ino,st.st_uid,st.st_mode):
                            raise ValueError('fixture stage directory changed')
                        visit(child,depth+1)
                    finally:os.close(child)
                elif stat.S_ISREG(st.st_mode):
                    key=(st.st_dev,st.st_ino)
                    signature=(st.st_nlink,st.st_size,st.st_mode)
                    if st.st_nlink not in (1,2):raise ValueError('unexpected fixture stage hardlink')
                    row=records.setdefault(key,[signature,0])
                    if row[0]!=signature:raise ValueError('fixture stage hardlink changed')
                    row[1]+=1;sizes.append(st.st_size)
                else:raise ValueError('unexpected fixture stage object')
        verify(root);visit(rootfd,0)
        # During native publication the second link is allowed only when
        # both links are observed in this exact owned stage. Count twice
        # toward the byte cap; no external alias or unexplained link.
        if any(count!=signature[0] for signature,count in records.values()):
            raise ValueError('fixture stage hardlink escaped')
        return sum(sizes),max(sizes,default=0)
    finally:os.close(rootfd)


def checkpoint(scratch,owned,phase,child=None):
    try:
        sample=runner.guard.sample(scratch,child)
        nested,largest=owned_sizes(owned)
        sample['stageBytes']+=nested
        sample['maxStageFileBytes']=max(sample['maxStageFileBytes'],largest)
    except (ValueError,OSError,subprocess.SubprocessError):
        raise runner.Blocked(phase,'sampleUnavailable') from None
    try:runner.guard.enforce(sample,phase=='before-start')
    except ValueError:raise runner.Blocked(phase,runner.guard.violated_field(sample,phase=='before-start'),sample) from None


def run(scratch,owned,*,zip_mode=False,hidden_mode=False):
    if zip_mode and hidden_mode:raise ValueError('one fixed proof mode required')
    report={'stage':'native-psd-ordinary-exact-hidden-http-only' if hidden_mode else 'native-psd-ordinary-exact-zip-http-only' if zip_mode else 'native-psd-ordinary-exact-http-only',
            'status':'notStarted','guardEvidence':None,'fixtureExit':None,'stageEvidence':None,
            'ownedGroupGone':True,'ownedTempMarkerAbsent':True,'preCleanupStatus':None}
    try:
        if not quiet():report['status']='userIdleUnavailable';return report
        checkpoint(scratch,owned,'before-start')
    except runner.Blocked as exc:
        report.update(status='guardBlocked',guardEvidence=exc.evidence)
        return report
    except (OSError,ValueError,subprocess.SubprocessError):
        report['status']='userIdleUnavailable';return report
    with tempfile.TemporaryFile(dir=scratch) as out,tempfile.TemporaryFile(dir=scratch) as err:
        try:
            proc=subprocess.Popen(['/usr/bin/nice','-n',str(runner.guard.NICE),*command(owned,zip_mode=zip_mode,hidden_mode=hidden_mode)],
                cwd=ROOT,env=environment(owned),stdin=subprocess.DEVNULL,stdout=out,stderr=err,start_new_session=True)
        except OSError:report['status']='runnerFailed';return report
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
                checkpoint(scratch,owned,'child-active',proc.pid);time.sleep(.25)
            report['fixtureExit']=runner.peek_exit(proc)
            if max(os.fstat(out.fileno()).st_size,os.fstat(err.fileno()).st_size)>runner.CAP:raise RuntimeError('QA_OUTPUT_LIMIT')
            out.seek(0);report['stageEvidence']=diagnostic(out.read(runner.CAP).decode(errors='replace'),zip_mode=zip_mode,hidden_mode=hidden_mode)
            checkpoint(scratch,owned,'after-exit')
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
                out.seek(0);report['stageEvidence']=diagnostic(out.read(runner.CAP).decode(errors='replace'),zip_mode=zip_mode,hidden_mode=hidden_mode)
            if not report['ownedGroupGone'] or not report['ownedTempMarkerAbsent']:
                report['preCleanupStatus']=report['status'];report['status']='cleanupUnverified'
        return report


def main():
    if sys.argv[1:] not in ([],['--zip'],['--hidden']) or os.environ.get(OPT)!='1' or os.uname().sysname!='Darwin' or os.uname().machine!='arm64':
        raise SystemExit('Explicit guarded Mac ARM64 PSD_ORDINARY_EXACT acceptance opt-in required.')
    if ROOT.parent!=Path('/private/tmp') or ROOT!=ROOT.resolve(strict=True) or ROOT.stat().st_uid!=os.geteuid():
        raise SystemExit('Owned disposable worktree required.')
    for file in (ROOT/'.git',ROOT/'server.py',ROOT/'qa/psd_ordinary_exact_http_fixture.py'):
        if file.resolve(strict=True)!=file or not file.is_file():raise SystemExit('Exact disposable source required.')
    for executable in (PY,MAC,'/opt/homebrew/bin/ffprobe'):
        if not os.access(executable,os.X_OK):raise SystemExit('Exact existing local tools required.')
    old_umask=os.umask(0o077)
    try:
        with tempfile.TemporaryDirectory(prefix='psd-ordinary-exact-http-evidence-',dir='/private/tmp') as scratch:
            owned=Path(tempfile.mkdtemp(prefix='psd-ordinary-exact-http-owned-',dir='/private/tmp')).resolve()
            (owned/'home').mkdir(mode=0o700)
            report=run(Path(scratch),owned,zip_mode=sys.argv[1:]==['--zip'],hidden_mode=sys.argv[1:]==['--hidden'])
            if report['ownedGroupGone'] and report['ownedTempMarkerAbsent']:
                shutil.rmtree(owned);report['ownedTempRemoved']=True
            else:report['ownedTempRemoved']=False
            print(json.dumps(report,sort_keys=True))
            raise SystemExit(0 if report['status']=='passed' else 75 if report['status'] in ('guardBlocked','userIdleUnavailable') else 1)
    finally:os.umask(old_umask)


if __name__=='__main__':main()
