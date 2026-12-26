"""Owned local synthetic MSK05 HTTP guard. One explicit opt-in, no retry."""
import hashlib,json,os,re,shutil,stat,subprocess,sys,tempfile,time
from pathlib import Path
from qa import guarded_hidden_psd_browser as runner
from qa import guarded_psd_positioned_mask_http as existing
from qa.seatbelt_loopback_child import FILTER

ROOT=Path(__file__).resolve().parents[1]
OPT='CUT_MSK05_MULTIPATCH_HTTP'
PY='/opt/homebrew/bin/python3';MAC='/usr/bin/sandbox-exec'
PREFIX='MSK05_MULTIPATCH HTTP stage: '
PROOF='MSK05_MULTIPATCH HTTP proof: '
MATCH='MSK05_MULTIPATCH HTTP mismatch: '
OBS='MSK05_MULTIPATCH HTTP observation: '
SUMMARY='MSK05_MULTIPATCH HTTP comparison: '
COMPARE_STAGES=('policy','author','server','imports','trackLegacy','trackClean','trackPartial','refusal','save','cleanup','compared')
TRACK_STAGES=('trackLegacy','trackClean','trackPartial','refusal')
COMPARE_EXPECTED={'syntheticSourceClips':3,'independentlyDecodedFrames':18,'inputBytesUnchanged':True,
                  'kernelLoopbackVerified':True,'ownedServerCleanup':True,'realCameraVerified':False,
                  'browserVerified':False,'renderVerified':False,'mcpVerified':False,'qaCompleted':False,'fullAcceptanceProof':False}
STAGES=('policy','author','server','imports','trackLegacy','trackClean','trackPartial','save','refusal','cleanup','accepted')
EXPECTED={'syntheticSourceClips':3,'independentlyDecodedFrames':18,'legacyTranslationSamples':6,'newTranslationSamples':6,
          'newPartialOcclusionSimilaritySamples':6,'knownPoseWithinTolerance':True,'sampleIntervalsExact':True,
          'completeOcclusionRefusedAtSample':3,'noPartialKeysOnRefusal':True,'nativeSaveReopenExact':True,'inputAndPriorProjectUnchanged':True,
          'kernelLoopbackVerified':True,'ownedServerCleanup':True,'realCameraVerified':False,'browserVerified':False,
          'renderVerified':False,'mcpVerified':False,'qaCompleted':False}
BASE='6a0256775bd3146001ff08abeaec0d17b534fff7'
def need(v):
    if not v:raise RuntimeError('exact fixture binding refused')
def sha(b):return hashlib.sha256(b).hexdigest()
def verify_pins():
    manifest=json.loads((ROOT/'qa/msk05-multipatch-http-pins.json').read_bytes())
    need(set(manifest)=={'base','files','runtime','policySha256'} and manifest['base']==BASE and sha(FILTER.encode())==manifest['policySha256'])
    pins=manifest['files']
    need({p.name for p in ROOT.glob('*.py')}=={n for n in pins if '/' not in n and n.endswith('.py')})
    for name,h in pins.items():
        p=ROOT/name;need(p.resolve(strict=True)==p and p.is_file() and sha(p.read_bytes())==h)
    runtime=manifest['runtime']
    need(set(runtime)=={PY,MAC,'/opt/homebrew/bin/ffmpeg','/opt/homebrew/bin/ffprobe','/usr/bin/nice'})
    for name,row in runtime.items():
        p=Path(name).resolve(strict=True);s=p.stat()
        need(str(p)==row['resolved'] and stat.S_ISREG(s.st_mode) and s.st_size==row['bytes'] and not s.st_mode&0o022 and os.access(p,os.X_OK))
        need(sha(p.read_bytes())==row['sha256'])
def unique(pairs):
    value={}
    for k,v in pairs:
        if k in value:raise ValueError('duplicate')
        value[k]=v
    return value
def bounded_refusal(value):
    if type(value) is not dict or set(value)!={'kind','reason','sample','noKeys'} or type(value['noKeys']) is not bool:return False
    kind,reason,sample=value['kind'],value['reason'],value['sample']
    if kind=='unclassified':return reason is None and sample is None and not value['noKeys']
    if not value['noKeys']:return False
    if kind=='errorOnly':return sample is None and type(reason) is str and reason in ('legacyDuration','legacyDecode','legacyBoundary','multiDecodeOrInput','multiInvalid','multiBusy','otherError')
    if kind!='trackingFailure' or type(reason) is not str:return False
    if sample is None:return reason in ('seedResolution','seedBoundary','analysisBudget')
    return type(sample) is int and 0<=sample<6 and reason in ('weakSeed','weakMatch','ambiguous','analysisBudget')
def diagnostic(log):
    stages=[];valid=True;proof=None;mismatch=None
    for line in log.splitlines():
        if line.startswith(PREFIX):
            code=line[len(PREFIX):]
            if len(stages)>=len(STAGES) or code!=STAGES[len(stages)]:valid=False
            else:stages.append(code)
        elif line.startswith(MATCH):
            if mismatch is not None or len(line)>512:valid=False;continue
            try:value=json.loads(line[len(MATCH):],object_pairs_hook=unique)
            except (ValueError,TypeError):valid=False;continue
            if (type(value) is not dict or set(value) not in ({'route','expected','actual'},{'route','expected','actual','refusal'}) or value['route'] not in ('health','assets','mask-track','save','project')
                or any(type(value[k]) is not int or not 100<=value[k]<=599 for k in ('expected','actual')) or value['expected']==value['actual']):
                valid=False;continue
            if 'refusal' in value and (value['route']!='mask-track' or value['actual']!=400 or stages[-1:] not in (['trackLegacy'],['trackClean'],['trackPartial'],['refusal']) or not bounded_refusal(value['refusal'])):
                valid=False;continue
            mismatch=value
        elif line.startswith(PROOF):
            if proof is not None or len(line)>2048 or tuple(stages)!=STAGES:valid=False;continue
            try:value=json.loads(line[len(PROOF):],object_pairs_hook=unique)
            except (ValueError,TypeError):valid=False;continue
            if type(value) is not dict or set(value)!=set(EXPECTED) or any(type(value[k]) is not type(v) or value[k]!=v for k,v in EXPECTED.items()):
                valid=False;continue
            proof=value
    return {'stageSequenceValid':valid,'allStagesEntered':tuple(stages)==STAGES,
            'lastEnteredStage':stages[-1] if stages else None,'httpMismatch':mismatch if valid else None,
            'proof':proof if valid and mismatch is None and tuple(stages)==STAGES else None}
def bounded_observation(value,stage):
    if type(value) is not dict or set(value)!={'expected','actual','outcome','refusal','inputsUnchanged'} or value['inputsUnchanged'] is not True:return False
    expected=400 if stage=='refusal' else 200
    if type(value['expected']) is not int or value['expected']!=expected or type(value['actual']) is not int or not 100<=value['actual']<=599:return False
    actual,outcome,refusal=value['actual'],value['outcome'],value['refusal']
    if actual==400 and refusal is not None:
        if not bounded_refusal(refusal):return False
        correct=stage=='refusal' and refusal=={'kind':'trackingFailure','reason':'weakMatch','sample':3,'noKeys':True}
        return outcome==('expectedRefusal' if correct else 'refused' if refusal['noKeys'] else 'unexpectedResponse')
    if refusal is not None:return False
    if actual==200:return outcome in (('unexpectedAcceptance','unexpectedResponse') if stage=='refusal' else ('poseAccepted','poseMismatch','unexpectedResponse'))
    return outcome=='unexpectedResponse'
def comparison_diagnostic(log):
    stages=[];valid=True;observations={};summary=None;mismatch=None
    for line in log.splitlines():
        if line.startswith(PREFIX):
            code=line[len(PREFIX):]
            if (len(stages)>=len(COMPARE_STAGES) or code!=COMPARE_STAGES[len(stages)]
                or (stages[-1:] and stages[-1] in TRACK_STAGES and stages[-1] not in observations)):
                valid=False
            else:stages.append(code)
        elif line.startswith(OBS):
            stage=stages[-1] if stages else None
            if stage not in TRACK_STAGES or stage in observations or len(line)>512:valid=False;continue
            try:value=json.loads(line[len(OBS):],object_pairs_hook=unique)
            except (ValueError,TypeError):valid=False;continue
            if not bounded_observation(value,stage):valid=False;continue
            observations[stage]=value
        elif line.startswith(SUMMARY):
            if summary is not None or mismatch is not None or len(line)>1024 or tuple(stages)!=COMPARE_STAGES or tuple(observations)!=TRACK_STAGES:valid=False;continue
            try:value=json.loads(line[len(SUMMARY):],object_pairs_hook=unique)
            except (ValueError,TypeError):valid=False;continue
            save='verified' if observations['trackPartial']['outcome']=='poseAccepted' else 'skippedPartialNotVerified'
            expected=dict(COMPARE_EXPECTED,nativeSaveReopen=save)
            if type(value) is not dict or set(value)!=set(expected) or any(type(value[k]) is not type(v) or value[k]!=v for k,v in expected.items()):valid=False;continue
            summary=value
        elif line.startswith(PROOF):valid=False
        # Save failure must not erase four independent observations.
        elif line.startswith(MATCH):
            if mismatch is not None or stages[-1:]!=['save'] or observations.get('trackPartial',{}).get('outcome')!='poseAccepted' or len(line)>512:valid=False;continue
            try:value=json.loads(line[len(MATCH):],object_pairs_hook=unique)
            except (ValueError,TypeError):valid=False;continue
            if (type(value) is not dict or set(value)!={'route','expected','actual'} or value['route'] not in ('save','project')
                or type(value['expected']) is not int or value['expected']!=200 or type(value['actual']) is not int or not 100<=value['actual']<=599 or value['actual']==200):valid=False;continue
            mismatch=value
    return {'stageSequenceValid':valid,'lastEnteredStage':stages[-1] if stages else None,
            'observations':observations if valid else {},'comparison':summary if valid and mismatch is None else None,
            'saveHttpMismatch':mismatch if valid else None,'proof':None}
def environment(owned):
    return {'PATH':'/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin','HOME':str(owned/'home'),
            'LANG':'en_US.UTF-8','LC_ALL':'en_US.UTF-8','TMPDIR':str(owned),'TMP':str(owned),'TEMP':str(owned),
            OPT:'1','CUT_STUDIO_QA_OWNED_GROUP':'1','CUT_STUDIO_QA_OWNED_TEMP':str(owned),
            'CUT_STUDIO_QA_LOOPBACK_ONLY':'1','PYTHONDONTWRITEBYTECODE':'1'}
def command(owned,comparison=False):
    return [MAC,'-p',FILTER,PY,'-I','-B',str(ROOT/'qa/msk05_multipatch_http_fixture.py'),'--compare' if comparison else '--fixture',str(owned)]
def run(scratch,owned,comparison=False):
    parse=comparison_diagnostic if comparison else diagnostic
    report={'stage':'native-msk05-multipatch-synthetic-comparison' if comparison else 'native-msk05-multipatch-synthetic-http-only','status':'notStarted','guardEvidence':None,'fixtureExit':None,
            'stageEvidence':None,'ownedGroupGone':True,'ownedTempMarkerAbsent':True,'preCleanupStatus':None}
    try:
        if not existing.quiet():report['status']='userIdleUnavailable';return report
        existing.checkpoint(scratch,owned,'before-start')
    except runner.Blocked as exc:report.update(status='guardBlocked',guardEvidence=exc.evidence);return report
    except (OSError,ValueError,subprocess.SubprocessError):report['status']='userIdleUnavailable';return report
    with tempfile.TemporaryFile(dir=scratch) as out,tempfile.TemporaryFile(dir=scratch) as err:
        try:
            proc=subprocess.Popen(['/usr/bin/nice','-n',str(runner.guard.NICE),*command(owned,comparison)],cwd=ROOT,env=environment(owned),
                stdin=subprocess.DEVNULL,stdout=out,stderr=err,start_new_session=True)
        except OSError:report['status']='runnerFailed';return report
        group=runner.OwnedGroup(proc.pid,os.geteuid(),os.getpid(),os.getpgrp())
        try:
            if os.getpgid(proc.pid)!=proc.pid or os.getsid(proc.pid)!=proc.pid:raise RuntimeError('OWNED_GROUP_NOT_CONFIRMED')
            group.session_proved=True;group.confirm(runner.processes());start=time.monotonic()
            while runner.peek_exit(proc) is None:
                _,escaped=group.observe(runner.processes())
                if escaped:raise RuntimeError('OWNED_CHILD_ESCAPED_GROUP')
                if time.monotonic()-start>runner.WALL:raise RuntimeError('QA_WALL_LIMIT')
                if max(os.fstat(out.fileno()).st_size,os.fstat(err.fileno()).st_size)>runner.CAP:raise RuntimeError('QA_OUTPUT_LIMIT')
                existing.checkpoint(scratch,owned,'child-active',proc.pid);time.sleep(.25)
            report['fixtureExit']=runner.peek_exit(proc)
            if max(os.fstat(out.fileno()).st_size,os.fstat(err.fileno()).st_size)>runner.CAP:raise RuntimeError('QA_OUTPUT_LIMIT')
            out.seek(0);report['stageEvidence']=parse(out.read(runner.CAP).decode(errors='replace'))
            existing.checkpoint(scratch,owned,'after-exit')
            report['status']=('comparisonComplete' if comparison else 'passed') if report['fixtureExit']==0 and report['stageEvidence']['comparison' if comparison else 'proof'] else 'fixtureFailed'
        except runner.Blocked as exc:report.update(status='guardBlocked',guardEvidence=exc.evidence)
        except KeyboardInterrupt:report['status']='QA_INTERRUPTED'
        except (ValueError,RuntimeError,OSError,subprocess.SubprocessError) as exc:
            allowed={'OWNED_GROUP_NOT_CONFIRMED','OWNED_GROUP_IDENTITY_FAILED','OWNED_CHILD_ESCAPED_GROUP','OWNED_PROCESS_SAMPLE_UNAVAILABLE','QA_WALL_LIMIT','QA_OUTPUT_LIMIT'}
            report['status']=str(exc) if str(exc) in allowed else 'runnerFailed'
        finally:
            try:report['ownedGroupGone']=runner.cleanup(proc,group);report['ownedTempMarkerAbsent']=runner.marker_absent(owned)
            except (ValueError,RuntimeError,OSError,subprocess.SubprocessError):
                if proc.returncode is None:
                    try:runner._last_resort(proc,group)
                    except (ValueError,RuntimeError,OSError,subprocess.SubprocessError):pass
                report.update(ownedGroupGone=False,ownedTempMarkerAbsent=False)
            if report['stageEvidence'] is None and max(os.fstat(out.fileno()).st_size,os.fstat(err.fileno()).st_size)<=runner.CAP:
                out.seek(0);report['stageEvidence']=parse(out.read(runner.CAP).decode(errors='replace'))
            if not report['ownedGroupGone'] or not report['ownedTempMarkerAbsent']:
                report['preCleanupStatus']=report['status'];report['status']='cleanupUnverified'
        return report
def main():
    if sys.argv[1:] not in ([],['--compare']) or os.environ.get(OPT)!='1' or os.uname().sysname!='Darwin' or os.uname().machine!='arm64':
        raise SystemExit('Explicit guarded Mac ARM64 MSK05 synthetic acceptance opt-in required.')
    if ROOT.parent!=Path('/private/tmp') or ROOT!=ROOT.resolve(strict=True) or ROOT.stat().st_uid!=os.geteuid():
        raise SystemExit('Owned disposable worktree required.')
    verify_pins()
    comparison=sys.argv[1:]==['--compare']
    old_umask=os.umask(0o077)
    try:
        with tempfile.TemporaryDirectory(prefix='msk05-multipatch-http-evidence-',dir='/private/tmp') as scratch:
            owned=Path(tempfile.mkdtemp(prefix='msk05-multipatch-http-owned-',dir='/private/tmp')).resolve()
            (owned/'home').mkdir(mode=0o700);report=run(Path(scratch),owned,comparison)
            if report['ownedGroupGone'] and report['ownedTempMarkerAbsent']:
                shutil.rmtree(owned);report['ownedTempRemoved']=True
            else:report['ownedTempRemoved']=False
            print(json.dumps(report,sort_keys=True))
            raise SystemExit(0 if report['status'] in ('passed','comparisonComplete') else 75 if report['status'] in ('guardBlocked','userIdleUnavailable') else 1)
    finally:os.umask(old_umask)
if __name__=='__main__':main()
