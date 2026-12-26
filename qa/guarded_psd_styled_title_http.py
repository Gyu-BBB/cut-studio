"""Fixed, guarded local styled PSD title HTTP and PNG acceptance, no browser/ordinary app."""
import hashlib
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

runner=common=None
FILTER=None

ROOT=Path(__file__).resolve().parents[1]
OPT='CUT_STUDIO_QA_GUARDED_PSD_STYLED_TITLE_HTTP'
MAC='/usr/bin/sandbox-exec'
PY='/opt/homebrew/bin/python3'
PREFIX='PSD_STYLED_TITLE HTTP stage: '
MATCH='PSD_STYLED_TITLE HTTP mismatch: '
PROOF='PSD_STYLED_TITLE HTTP proof: '
STAGES=('policy','server','preview','refusals','native','renderSource','renderTitle','renderEdited','renderRestored','cleanup','accepted')
EXPECTED={'routePreviewReadOnly': True, 'cancelAbandonReadOnly': True, 'wrongAndStaleDigestRefused': True, 'invalidPreviewRefused': 8, 'invalidConfirmedRefused': 8, 'sourcePngPixelsExact': 921600, 'nativeSaveReopen': True, 'nativeStyleFieldsExact': True, 'sourceInitiallyVisibleTitleMuted': True, 'sourceInitialRgbaExact': 921600, 'nativeTitleGeometryAndOpaqueColorChecked': True, 'editedTitleGeometryAndOpaqueColorChecked': True, 'editedTextSizeColorPersisted': True, 'editedPixelsChanged': True, 'restoredRgbaExact': 921600, 'inputAndSourceBytesUnchanged': True, 'priorProjectUnchanged': True, 'fourNativePngFrames': 4, 'kernelLoopbackVerified': True, 'ownedServerCleanup': True, 'syntheticOnly': True, 'adobeLiteralParityVerified': False, 'adobeHostVerified': False, 'browserVerified': False, 'mcpVerified': False}


def unique(pairs):
    d={}
    for k,v in pairs:
        if k in d:raise ValueError('duplicate evidence field')
        d[k]=v
    return d


def diagnostic(log):
    expected=EXPECTED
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


def command(owned):
    return [MAC,'-p',FILTER,PY,'-I','-S','-B',str(ROOT/'qa/psd_styled_title_http_fixture.py'),'--fixture',str(owned)]


BASE="53754b52d7c4c1f0fb9fe03b6cd1b66d7201545c"
PINS={'qa/psd_styled_title_http_fixture.py': '12a5c189eaac190b1fdccd4e3c5ebe8a56a73d6776133fec64987e8eb1841101', 'qa/test_psd_styled_title_copy.py': '6e0f67c72fe173bc193784f0cc88a4744c01bc37eabbbbe3d734601eb12fe530', 'qa/test_psb_720_crop.py': '9081a86f1f18d06b825bf93b7a8da9f2b1404af02943ebef58175f4a84f4df8b', 'qa/test_psd_overlay_pair.py': '6956b6babbd1ce29b3e127f9a0d0ae91ea5dccc3381477b703ab230e1b1678a0', 'qa/guarded_psd_smart_exact_http.py': '2bc9cf0c7e4e6499f2e4b1a519d53cc5e4a156ff0ff86808f3cfb4dfdd9b96b7', 'qa/guarded_hidden_psd_browser.py': '5100cf3be298bdcf070eaed73aca22047e2b40ec84f3086005c10277b3b4bba2', 'chunk_export_resource_guard.py': '36845375706362c7edacd801d1fc190ab17c0d01dacf4e3fefb9b671279d047f', 'qa/seatbelt_loopback_child.py': '6143e8a64b24a30d89508a1828d595c935b78ce1f8e3c692df07fa04be7486fb', 'psd_styled_title_copy.py': '53200ee4fb3b1c666befc93e8fd8de062569cb76dbbf8d5d059e785faf80b4b1', 'server.py': '61291cdd7a128e8496294f452426960c514e614314ea6b7ab90c357afba20ea3', 'title_typography.py': 'f89dbf1e56df51e6403aa4a61d25ce1c2fb1993b2a31e963c353403f516a03a6', 'static/editor.js': '9769599ac7ce5e806260813e04a37f674531c66c12dda42495eb717501eb9e8f', 'static/psd-report.js': 'da6a8b988a9fa41bee00aa2ea82fb365639f60acdad9af250b2bb5e799f345bf', 'static/psd_layers.js': 'c3f430bf7e67ab6fbd65aed55f7fdfef08a6ab56a91c87c42bfb62bd16f19eff'}
TOOL_PINS={'/opt/homebrew/bin/ffmpeg':'48cc76fa936aec61e6459da4366ad8d99da34e4a7f98be66ff5a9130d8ab366f','/opt/homebrew/bin/ffprobe':'28c9fe73413260e2ea4eba2e7ab58f80dcc2e81c5f6f85477bc74c17904b9865','/opt/homebrew/bin/python3':'34af8eed630f46919dcb77457077ae3564f7cd25f5d83c56530e64d00de78804','/System/Library/Fonts/Supplemental/Arial.ttf':'525979822591a3447cfc49d943d6f7683508e25543407871c0ed8fed05fd2bd9'}
EXPECTED_DIFF={"A\tqa/guarded_psd_styled_title_http.py","A\tqa/psd_styled_title_http_fixture.py","A\tqa/test_guarded_psd_styled_title_http.py","M\tdocs/PSD-declared-styled-title-copy.md"}
def verify_sources():
    global runner,common,FILTER
    if ROOT!=Path("/private/tmp/cut-psd-styled-title-copy-201") or ROOT!=ROOT.resolve(strict=True) or ROOT.stat().st_uid!=os.geteuid():raise ValueError("EXACT_WORKTREE")
    def git(*args):return subprocess.check_output(["/usr/bin/git","-C",str(ROOT),*args],timeout=4,text=True,env={"PATH":"/usr/bin:/bin","LC_ALL":"C","HOME":"/private/tmp","GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null","GIT_OPTIONAL_LOCKS":"0"})
    if git("rev-parse","HEAD^").strip()!=BASE or git("status","--porcelain","--untracked-files=all") or git("ls-files","--others","-i","--exclude-standard") or set(git("diff","--name-status",BASE,"HEAD").splitlines())!=EXPECTED_DIFF:
        raise ValueError("EXACT_SOURCE_CHANGED")
    for rel,h in PINS.items():
        p=ROOT/rel
        if p.is_symlink() or not p.is_file() or p.resolve(strict=True)!=p or hashlib.sha256(p.read_bytes()).hexdigest()!=h:raise ValueError("EXACT_SOURCE_CHANGED")
    for name,h in TOOL_PINS.items():
        p=Path(name).resolve(strict=True)
        if not p.is_file() or p.stat().st_size>2*1024**2 or hashlib.sha256(p.read_bytes()).hexdigest()!=h:raise ValueError('EXACT_TOOL_CHANGED')
    from qa import guarded_psd_smart_exact_http as original
    from qa import guarded_hidden_psd_browser as ownership
    from qa.seatbelt_loopback_child import FILTER as exact_filter
    runner,common,FILTER=ownership,original,exact_filter
def quiet():return common.quiet()
def checkpoint(scratch,owned,phase,child=None):
    return common.checkpoint(scratch,owned,phase,child)

def run(scratch,owned):
    report={'stage':'native-psd-styled-title-http-png',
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
            proc=subprocess.Popen(['/usr/bin/nice','-n',str(runner.guard.NICE),*command(owned)],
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
            out.seek(0);report['stageEvidence']=diagnostic(out.read(runner.CAP).decode(errors='replace'))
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
                out.seek(0);report['stageEvidence']=diagnostic(out.read(runner.CAP).decode(errors='replace'))
            if not report['ownedGroupGone'] or not report['ownedTempMarkerAbsent']:
                report['preCleanupStatus']=report['status'];report['status']='cleanupUnverified'
        return report


def main():
    if not (sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode):raise SystemExit('Isolated no-site source bootstrap required.')
    if sys.argv[1:] or os.environ.get(OPT)!='1' or os.uname().sysname!='Darwin' or os.uname().machine!='arm64':
        raise SystemExit('Explicit guarded Mac ARM64 PSD_STYLED_TITLE acceptance opt-in required.')
    if ROOT.parent!=Path('/private/tmp') or ROOT!=ROOT.resolve(strict=True) or ROOT.stat().st_uid!=os.geteuid():
        raise SystemExit('Owned disposable worktree required.')
    for file in (ROOT/'.git',ROOT/'server.py',ROOT/'qa/psd_styled_title_http_fixture.py'):
        if file.resolve(strict=True)!=file or not file.is_file():raise SystemExit('Exact disposable source required.')
    try:verify_sources()
    except (OSError,ValueError,subprocess.SubprocessError):raise SystemExit('Exact reviewed source required.') from None
    for executable in (PY,MAC,'/opt/homebrew/bin/ffprobe','/opt/homebrew/bin/ffmpeg'):
        if not os.access(executable,os.X_OK):raise SystemExit('Exact existing local tools required.')
    old_umask=os.umask(0o077)
    try:
        with tempfile.TemporaryDirectory(prefix='psd-styled-title-http-evidence-',dir='/private/tmp') as scratch:
            owned=Path(tempfile.mkdtemp(prefix='psd-styled-title-http-owned-',dir='/private/tmp')).resolve()
            (owned/'home').mkdir(mode=0o700)
            report=run(Path(scratch),owned)
            if report['ownedGroupGone'] and report['ownedTempMarkerAbsent']:
                shutil.rmtree(owned);report['ownedTempRemoved']=True
            else:report['ownedTempRemoved']=False
            print(json.dumps(report,sort_keys=True))
            raise SystemExit(0 if report['status']=='passed' else 75 if report['status'] in ('guardBlocked','userIdleUnavailable') else 1)
    finally:os.umask(old_umask)


if __name__=='__main__':main()
