"""QA-only guarded native hidden-raster diagnostic; exact owned-group cleanup.

No arbitrary command, live app, user project, retry or release operation.
Guard thresholds and violation classification are the existing implementation
from 6474739; synthetic diagnostic output is sanitized and bounded.
"""
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tempfile
import time
from dataclasses import dataclass

import chunk_export_resource_guard as guard

ROOT=Path(__file__).resolve().parents[1]
FIELDS=('outsideCPU','freePercent','rssMiB','outsideWorkers','childNice','diskGiB','stageBytes','maxStageFileBytes')
CAP=64*1024
WALL=75
PHASES=('before-start','child-active','after-exit')


class Blocked(RuntimeError):
    def __init__(self,phase,field,sample=None):
        super().__init__('HIDDEN_PSD_QA_BLOCKED')
        clean=None
        if type(sample) is dict:
            clean={}
            for key in FIELDS:
                v=sample.get(key)
                clean[key]=(v if type(v) is bool else None) if key=='outsideWorkers' else (
                    v if type(v) in (int,float) and math.isfinite(v) and abs(v)<=10**12 else None)
        self.evidence={'phase':phase if phase in PHASES else 'unknown',
                       'violatedField':field if field in FIELDS else 'sampleUnavailable',
                       'sample':clean,'sampleAvailable':clean is not None}


def checkpoint(directory,phase,child=None):
    try:s=guard.sample(directory,child)
    except (ValueError,OSError,subprocess.SubprocessError):raise Blocked(phase,'sampleUnavailable') from None
    try:guard.enforce(s,phase=='before-start')
    except ValueError:raise Blocked(phase,guard.violated_field(s,phase=='before-start'),s) from None


@dataclass(frozen=True)
class Process:
    pid:int
    parent:int
    group:int
    uid:int
    state:str
    started:str

    @property
    def identity(self):return self.pid,self.uid,self.started

    @property
    def live(self):return not self.state.startswith('Z')


def processes():
    raw=subprocess.check_output(['/bin/ps','-axo','pid=,ppid=,pgid=,uid=,stat=,lstart='],
                                timeout=3,text=True,env=dict(os.environ,LC_ALL='C'))
    result=[]
    for line in raw.splitlines():
        values=line.split(None,5)
        if len(values)!=6:raise RuntimeError('OWNED_PROCESS_SAMPLE_UNAVAILABLE')
        pid,parent,group,uid=map(int,values[:4])
        # Darwin ps prints some valid uid_t values as signed 32-bit IDs:
        # e.g. nobody is -2. Keep the same unsigned identity as geteuid()
        # rather than rejecting an unrelated foreign process-table row.
        if min(pid,parent,group)<0 or not -(2**31)<=uid<2**32:
            raise RuntimeError('OWNED_PROCESS_SAMPLE_UNAVAILABLE')
        uid=uid % 2**32
        result.append(Process(pid,parent,group,uid,values[4],values[5].strip()))
    if not result:raise RuntimeError('OWNED_PROCESS_SAMPLE_UNAVAILABLE')
    return result


class OwnedGroup:
    """A new-session leader and only its verified descendants/group members."""
    def __init__(self,pgid,uid,owner_pid,owner_group):
        if pgid<=1 or pgid in (owner_pid,owner_group):raise ValueError('INVALID_OWNED_GROUP')
        self.group=pgid;self.uid=uid
        self.known=set();self.escaped=set();self.confirmed=False;self.session_proved=False

    def confirm(self,rows):
        leaders=[p for p in rows if p.pid==p.group==self.group and p.uid==self.uid]
        if len(leaders)!=1:raise RuntimeError('OWNED_GROUP_NOT_CONFIRMED')
        self.known.add(leaders[0].identity);self.confirmed=True
        self.observe(rows)

    def observe(self,rows):
        if not self.confirmed:raise RuntimeError('OWNED_GROUP_NOT_CONFIRMED')
        members=[p for p in rows if p.group==self.group]
        if any(p.uid!=self.uid for p in members):raise RuntimeError('OWNED_GROUP_IDENTITY_FAILED')
        # A stale/reused numeric group must never be assumed owned.
        if members and not any(p.identity in self.known for p in members):
            raise RuntimeError('OWNED_GROUP_IDENTITY_FAILED')
        self.known.update(p.identity for p in members)
        # Learn an escaping child's identity only from actual observed
        # parentage of a still-known member, NEVER from names or paths.
        parent_ids={p.pid for p in rows if p.identity in self.known}
        while True:
            children=[p for p in rows if p.parent in parent_ids and p.pid not in parent_ids]
            if not children:break
            if any(p.uid!=self.uid for p in children):raise RuntimeError('OWNED_GROUP_IDENTITY_FAILED')
            self.known.update(p.identity for p in children)
            parent_ids.update(p.pid for p in children)
        self.escaped.update(p.identity for p in rows if p.identity in self.known and p.group!=self.group)
        live_members=[p for p in members if p.live]
        live_escaped=[p for p in rows if p.identity in self.escaped and p.live]
        return live_members,live_escaped

    def signal(self,rows,sig):
        members,escaped=self.observe(rows)
        if members:
            try:os.killpg(self.group,sig)
            except ProcessLookupError:pass
        # Should be empty: preloader forces Chrome into our group. If
        # platform code escapes, signal only exact observed owned PID+start
        # identities still present, not their external process group.
        for p in escaped:
            current=next((r for r in processes() if r.identity==p.identity and r.live),None)
            if current is not None:
                try:os.kill(current.pid,sig)
                except ProcessLookupError:pass

    def empty(self,rows):
        members,escaped=self.observe(rows)
        return not members and not escaped


def peek_exit(proc):
    # Keep the direct leader unreaped until its group is drained. This pins
    # the numeric PID/PGID against reuse even if the root exits early.
    status=os.waitid(os.P_PID,proc.pid,os.WEXITED|os.WNOHANG|os.WNOWAIT)
    if status is None or status.si_pid==0:return None
    return status.si_status if status.si_code==os.CLD_EXITED else -status.si_status


def _last_resort(proc,group):
    # If process sampling itself fails, use only the direct owned session ID
    # proved by getpgid/getsid before the unreaped leader can be reused.
    # No claim of verified descendant cleanup is made in this path.
    if group.session_proved:
        for sig in (signal.SIGTERM,signal.SIGKILL):
            try:os.killpg(group.group,sig)
            except ProcessLookupError:pass
            time.sleep(.15)
    elif peek_exit(proc) is None:
        proc.terminate()
    try:proc.wait(timeout=2)
    except subprocess.TimeoutExpired:
        proc.kill();proc.wait(timeout=2)
    return False


def cleanup(proc,group):
    """Signal the confirmed owned session first; verify no live descendants."""
    if not group.confirmed:return _last_resort(proc,group)
    for sig,deadline in ((signal.SIGTERM,1.5),(signal.SIGKILL,2.0)):
        rows=processes()
        if group.empty(rows):break
        group.signal(rows,sig)
        until=time.monotonic()+deadline
        while time.monotonic()<until:
            peek_exit(proc)
            if group.empty(processes()):break
            time.sleep(.10)
        if group.empty(processes()):break
    try:proc.wait(timeout=2)
    except subprocess.TimeoutExpired:return False
    return group.empty(processes())


def marker_absent(directory):
    # Only a final orphan check; never signal by a command-line substring.
    # The unique directory contains no user files. No process args are printed.
    raw=subprocess.check_output(['/bin/ps','-axww','-o','pid=,args='],timeout=3,text=True)
    marker=str(directory)
    return all(marker not in line or int(line.split(None,1)[0])==os.getpid() for line in raw.splitlines())


def diagnostic(log):
    # Print only bounded synthetic comparison evidence, not browser stacks,
    # private temp paths, host data or arbitrary child stdout.
    for line in log.splitlines():
        m=re.search(r'Native default/hidden exact composite mismatch: differing codes=(\d+), '
                    r'channel/actual/expected counts=(\[[0-9(), ]{1,6000}\]), examples=(\[[0-9(), ]{1,2000}\])',line)
        if m:
            return {'differingCodes':int(m[1]),'counts':m[2],'examples':m[3]}
        if 'Native Chrome hidden PSD acceptance:' in line:
            m=re.search(r'Native Chrome hidden PSD acceptance: (\{[^{}]{1,2048}\})',line)
            if m:
                try:
                    result=json.loads(m[1])
                    if result=={'visibleRecords':2,'hiddenPreservedRecords':3,'hiddenFlag':2,'hiddenOpacity':191,
                                'hiddenPixels':14400,'compositePixelsExact':921600,'blueExcluded':True,'fractionalRefused':True}:return result
                except ValueError:pass
    return None


def run(command,scratch,owned,env):
    report={'stage':'native-hidden-psd-browser','status':'notStarted','guardEvidence':None,
            'browserExit':None,'diagnostic':None,'ownedGroupGone':True,'ownedTempMarkerAbsent':True,
            'preCleanupStatus':None}
    try:checkpoint(scratch,'before-start')
    except Blocked as exc:
        report.update(status='guardBlocked',guardEvidence=exc.evidence)
        return report
    with tempfile.TemporaryFile(dir=scratch) as out,tempfile.TemporaryFile(dir=scratch) as err:
        try:
            proc=subprocess.Popen(['/usr/bin/nice','-n',str(guard.NICE),*command],cwd=ROOT,env=env,
                stdin=subprocess.DEVNULL,stdout=out,stderr=err,start_new_session=True)
        except OSError:
            report['status']='runnerFailed'
            return report
        group=OwnedGroup(proc.pid,os.geteuid(),os.getpid(),os.getpgrp())
        try:
            if os.getpgid(proc.pid)!=proc.pid or os.getsid(proc.pid)!=proc.pid:
                raise RuntimeError('OWNED_GROUP_NOT_CONFIRMED')
            group.session_proved=True
            group.confirm(processes())
            start=time.monotonic()
            while peek_exit(proc) is None:
                _,escaped=group.observe(processes())
                if escaped:raise RuntimeError('OWNED_CHILD_ESCAPED_GROUP')
                if time.monotonic()-start>WALL:raise RuntimeError('QA_WALL_LIMIT')
                if max(os.fstat(out.fileno()).st_size,os.fstat(err.fileno()).st_size)>CAP:
                    raise RuntimeError('QA_OUTPUT_LIMIT')
                checkpoint(scratch,'child-active',proc.pid)
                time.sleep(.25)
            report['browserExit']=peek_exit(proc)
            if max(os.fstat(out.fileno()).st_size,os.fstat(err.fileno()).st_size)>CAP:raise RuntimeError('QA_OUTPUT_LIMIT')
            out.seek(0);err.seek(0)
            report['diagnostic']=diagnostic((out.read(CAP)+err.read(CAP)).decode(errors='replace'))
            checkpoint(scratch,'after-exit')
            report['status']='passed' if report['browserExit']==0 and report['diagnostic'] and report['diagnostic'].get('compositePixelsExact')==921600 else 'browserFailed'
        except Blocked as exc:
            report.update(status='guardBlocked',guardEvidence=exc.evidence)
        except (ValueError,RuntimeError,OSError,subprocess.SubprocessError) as exc:
            allowed={'OWNED_GROUP_NOT_CONFIRMED','OWNED_GROUP_IDENTITY_FAILED','OWNED_CHILD_ESCAPED_GROUP',
                     'OWNED_PROCESS_SAMPLE_UNAVAILABLE','QA_WALL_LIMIT','QA_OUTPUT_LIMIT','QA_INTERRUPTED'}
            report.update(status=str(exc) if str(exc) in allowed else 'runnerFailed')
        finally:
            try:
                report['ownedGroupGone']=cleanup(proc,group)
                report['ownedTempMarkerAbsent']=marker_absent(owned)
            except (ValueError,RuntimeError,OSError,subprocess.SubprocessError):
                # If the leader has not been reaped, stop the verified session
                # even when the process-table sampler is unavailable.
                if proc.returncode is None:
                    try:_last_resort(proc,group)
                    except (ValueError,RuntimeError,OSError,subprocess.SubprocessError):pass
                report.update(ownedGroupGone=False,ownedTempMarkerAbsent=False)
            if not report['ownedGroupGone'] or not report['ownedTempMarkerAbsent']:
                report['preCleanupStatus']=report['status']
                report['status']='cleanupUnverified'
        return report


def main():
    if os.environ.get('CUT_STUDIO_QA_GUARDED_HIDDEN_PSD')!='1' or os.uname().sysname!='Darwin':
        raise SystemExit('Explicit guarded Mac synthetic QA opt-in required.')
    if os.environ.get('CUT_STUDIO_QA_PARALLEL_SEATBELT')=='1':
        raise SystemExit('Separate existing parallel runner is not compatible with this fixed-group diagnostic.')
    node=shutil.which('node')
    chrome='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
    py=str(Path.home()/'workspace/projects/video-editing-studio/unified-editor/.venv-mcp/bin/python')
    if not node or not os.access(chrome,os.X_OK) or not os.access(py,os.X_OK):
        raise SystemExit('Existing local Node/Chrome/MCP interpreter unavailable.')
    with tempfile.TemporaryDirectory(prefix='hidden-psd-guard-') as scratch_name:
        # Own a separate explicit browser TMPDIR. The flat guard directory
        # holds only bounded stdout/stderr, exactly like the existing guard.
        owned=Path(tempfile.mkdtemp(prefix='hidden-psd-owned-')).resolve()
        scratch=Path(scratch_name)
        env=dict(os.environ,CUT_STUDIO_QA_LOOPBACK_ONLY='1',CUT_STUDIO_QA_HIDDEN_PSD_ACCEPT='1',
                 CUT_STUDIO_QA_OWNED_GROUP='1',CUT_STUDIO_QA_OWNED_TEMP=str(owned),
                 CUT_STUDIO_MCP_PYTHON=py,CHROME_PATH=chrome,TMPDIR=str(owned),TMP=str(owned),TEMP=str(owned))
        env.pop('NODE_OPTIONS',None)
        command=[node,'--require',str(ROOT/'qa/guarded_hidden_psd_spawn.cjs'),str(ROOT/'qa/test_psd_hidden_export_browser.cjs')]
        report=run(command,scratch,owned,env)
        # Never delete a profile if cleanup is uncertain; retain only this
        # private, uniquely-created synthetic workspace for later inspection.
        if report['ownedGroupGone'] and report['ownedTempMarkerAbsent']:
            shutil.rmtree(owned)
            report['ownedTempRemoved']=True
        else:report['ownedTempRemoved']=False
        print(json.dumps(report,ensure_ascii=True,sort_keys=True))
        raise SystemExit(0 if report['status']=='passed' else 75 if report['status']=='guardBlocked' else 1)


if __name__=='__main__':main()
