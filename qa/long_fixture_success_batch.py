"""Explicit bounded conditional approvals for an unchanged QA03 full fixture.

Not a render engine, scheduler, retry, recovery, or ordinary app route.
The fixed frozen CLI owns every invariant and actual media operation.
"""
import argparse
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile

FROZEN=Path('/private/tmp/cut-long-full-fixture-156')
FROZEN_HEAD='7a230dab388052d621e0f6d26056c102dede29d6'
PYTHON='/opt/homebrew/bin/python3'
GIT='/opt/homebrew/bin/git'
CAP=32*1024
MAX_BATCH=3
TOTAL=600
MODE='CUT_STUDIO_QA_FULL_WINDOW_BATCH'
REQUIRED_MODES=('CUT_STUDIO_QA_LONG_CHECKPOINT','CUT_STUDIO_QA_LOOPBACK_ONLY','CUT_STUDIO_QA_FULL_FIXTURE',MODE)
HEX=re.compile('[0-9a-f]{64}')
SCOPE='actual-full50-sealed'
SOURCE_KEYS={'scope','actualCommittedSources','requiredSources','sourceStateSha256','sealed','renderSubmitted'}
WINDOW_KEYS={'scope','actualSources','plannedWindows','externallyPinnedWindows','windowStateSha256',
             'finalOutputVerified','committedWindows','innerPending'}
PREPARED_KEYS=WINDOW_KEYS|{'pendingIndex','pendingPrepared','prospectiveWindowSha256'}


class Refusal(ValueError):
    """Only fixed stage/reason codes. Never expose child stderr or a path."""
    def __init__(self,reason,*,deferred=False):
        super().__init__(reason)
        self.reason=reason
        self.deferred=deferred


def need(ok,reason='STATE_MISMATCH'):
    if not ok:
        raise Refusal(reason)


def digest(value):
    return type(value) is str and HEX.fullmatch(value) is not None


def number(value):
    return type(value) is int


def strict_json(raw):
    def pairs(items):
        obj={}
        for key,value in items:
            if key in obj:
                raise Refusal('CHILD_PROTOCOL')
            obj[key]=value
        return obj
    def constant(_):
        raise Refusal('CHILD_PROTOCOL')
    try:
        need(type(raw) is bytes and 0<len(raw)<=CAP,'CHILD_PROTOCOL')
        value=json.loads(raw.decode('utf-8'),object_pairs_hook=pairs,parse_constant=constant)
        need(type(value) is dict,'CHILD_PROTOCOL')
        return value
    except (UnicodeError,ValueError,RecursionError) as exc:
        if isinstance(exc,Refusal):
            raise
        raise Refusal('CHILD_PROTOCOL') from None


def source_state(value,source_sha):
    need(type(value) is dict and set(value)==SOURCE_KEYS)
    need(value['scope']=='full50-synthetic-fixtures'
        and number(value['actualCommittedSources']) and value['actualCommittedSources']==50
        and number(value['requiredSources']) and value['requiredSources']==50
        and value['sourceStateSha256']==source_sha and value['sealed'] is True
        and value['renderSubmitted'] is False)


def window_state(value,index,sha,prepared=False):
    need(type(value) is dict and set(value)==(PREPARED_KEYS if prepared else WINDOW_KEYS))
    need(value['scope']==SCOPE and number(value['actualSources']) and value['actualSources']==50
        and number(value['plannedWindows']) and value['plannedWindows']==TOTAL
        and number(value['externallyPinnedWindows']) and value['externallyPinnedWindows']==index
        and number(value['committedWindows']) and value['committedWindows']==index
        and value['windowStateSha256']==sha and value['finalOutputVerified'] is False
        and value['innerPending'] is False)
    if prepared:
        prospective=value['prospectiveWindowSha256']
        need(value['pendingPrepared'] is True and number(value['pendingIndex'])
             and value['pendingIndex']==index and digest(prospective) and prospective!=sha)
        return prospective


def enabled(approved):
    need(approved is True and sys.platform=='darwin'
         and all(os.environ.get(k)=='1' for k in REQUIRED_MODES),'BATCH_DISABLED')


def child_env():
    # No inherited PYTHONPATH, DYLD, credential or git config injection.
    return {'PATH':'/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin',
            'LC_ALL':'C','LANG':'C','GIT_CONFIG_NOSYSTEM':'1',
            'GIT_CONFIG_GLOBAL':'/dev/null','GIT_OPTIONAL_LOCKS':'0',
            'GIT_TERMINAL_PROMPT':'0',**{k:'1' for k in REQUIRED_MODES}}


class FrozenCLI:
    """Only exact commands, no path/command arguments exposed through CLI."""
    def run(self,args):
        # The frozen worker imposes its own per-tool deadlines and cleanup.
        # Do not kill the harness at an additional arbitrary aggregate timeout.
        # This synchronous child has regular output files, no pipe-drain wait.
        try:
            with tempfile.TemporaryFile() as out,tempfile.TemporaryFile() as err:
                proc=subprocess.Popen(args,cwd=FROZEN,env=child_env(),stdin=subprocess.DEVNULL,
                                      stdout=out,stderr=err)
                try:
                    code=proc.wait()
                except KeyboardInterrupt:
                    # Request interruption only of this child. Its own finally
                    # kills/waits any active media child. Do not resume.
                    if proc.poll() is None:
                        proc.send_signal(signal.SIGINT)
                        proc.wait()
                    raise
                need(os.fstat(out.fileno()).st_size<=CAP and os.fstat(err.fileno()).st_size<=CAP,
                     'CHILD_PROTOCOL')
                out.seek(0)
                return code,out.read(CAP+1)
        except OSError:
            raise Refusal('CHILD_UNAVAILABLE') from None

    def tree(self):
        need(FROZEN.resolve(strict=True)==FROZEN,'FROZEN_TREE_MISMATCH')
        for args,expected in (
            (['rev-parse','--show-toplevel'],str(FROZEN).encode()+b'\n'),
            (['rev-parse','HEAD'],FROZEN_HEAD.encode()+b'\n'),
            (['status','--porcelain=v1','--untracked-files=all','--ignored=matching'],b'')):
            code,body=self.run([GIT,*args])
            need(code==0 and body==expected,'FROZEN_TREE_MISMATCH')

    def preflight(self):
        self.tree()
        code,body=self.run(['/usr/sbin/ioreg','-r','-d','1','-c','IOHIDSystem'])
        idle=re.findall(rb'"HIDIdleTime"\s*=\s*([0-9]+)',body)
        if code!=0 or len(idle)!=1 or len(idle[0])>20 or int(idle[0])<90_000_000_000:
            raise Refusal('USER_IDLE_UNAVAILABLE',deferred=True)
        code,body=self.run([PYTHON,'-I','-B','qa/check_chunk_export_4k_ready.py'])
        if code==75:
            raise Refusal('RESOURCE_DEFERRED',deferred=True)
        need(code==0,'PREFLIGHT_FAILED')
        strict_json(body)

    def request(self,*args):
        self.tree()
        code,body=self.run([PYTHON,'-I','-B','qa/persistent_long_full_fixture.py',*args])
        if code==75:
            value=strict_json(body)
            need(set(value)=={'scope','deferred','retryScheduled'}
                 and value['scope']=='full50-synthetic-fixtures' and value['deferred'] is True
                 and value['retryScheduled'] is False,'CHILD_PROTOCOL')
            raise Refusal('RESOURCE_DEFERRED',deferred=True)
        need(code==0,'FROZEN_OPERATION_FAILED')
        return strict_json(body)

    def source(self):
        return self.request('--status')

    def window(self):
        return self.request('--window-status')

    def prepare(self,index,prior):
        return self.request('--prepare-window',str(index),'--expected-window-sha',prior)

    def commit(self,index,prior,prospective):
        return self.request('--commit-window',str(index),'--expected-window-sha',prior,
                            '--expected-next-sha',prospective)


def batch(cli,source_sha,start,prior,limit,*,approved):
    # Pure tests supply a scripted CLI. No machine or global state needed.
    need(approved is True and digest(source_sha) and digest(prior)
         and number(start) and 0<=start<TOTAL and number(limit) and 1<=limit<=MAX_BATCH
         and start+limit<=TOTAL,'INVALID_APPROVAL')
    last=None
    prospective=None
    index=start
    sha=prior
    completed=0
    phase='initial-source'
    try:
        source_state(cli.source(),source_sha)
        phase='initial-window'
        window_state(cli.window(),index,sha)
        last={'committedWindows':index,'windowStateSha256':sha}
        for _ in range(limit):
            prospective=None
            phase='prepare-preflight'
            cli.preflight()
            phase='prepare'
            prospective=window_state(cli.prepare(index,sha),index,sha,True)
            # A separate frozen CLI read revalidates pending bytes and pin.
            phase='prepared-source'
            source_state(cli.source(),source_sha)
            phase='prepared-window'
            need(window_state(cli.window(),index,sha,True)==prospective)
            phase='commit-preflight'
            cli.preflight()
            phase='commit'
            window_state(cli.commit(index,sha,prospective),index+1,prospective)
            # Not counted until independently re-opened with no pending state.
            phase='committed-source'
            source_state(cli.source(),source_sha)
            phase='committed-window'
            window_state(cli.window(),index+1,prospective)
            index+=1
            sha=prospective
            completed+=1
            last={'committedWindows':index,'windowStateSha256':sha}
            prospective=None
    except (Refusal,KeyboardInterrupt,OSError) as exc:
        # No extra operation, not even a status retry, after a failure.
        # A commit may have succeeded but remain unverified; last is historical.
        reason=exc.reason if isinstance(exc,Refusal) else ('INTERRUPTED' if isinstance(exc,KeyboardInterrupt) else 'CHILD_UNAVAILABLE')
        deferred=isinstance(exc,Refusal) and exc.deferred
        return (75 if deferred else 1),{
            'scope':'qa03-conditional-window-batch','status':'stopped','stage':phase,
            'reason':reason,'verifiedThisBatch':completed,'lastVerified':last,
            'lastPreparedProspectiveSha256':prospective,'manualStatusRequired':True,
            'retryScheduled':False,'finalOutputVerified':False}
    return 0,{'scope':'qa03-conditional-window-batch','status':'completed-requested-batch',
              'verifiedThisBatch':completed,'lastVerified':last,'retryScheduled':False,
              'finalOutputVerified':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expected-source-sha',required=True)
    parser.add_argument('--start-window',type=int,required=True)
    parser.add_argument('--expected-window-sha',required=True)
    parser.add_argument('--limit',type=int,required=True)
    parser.add_argument('--approve-conditional-next-commits',action='store_true',
                        help='Approve only the specified next N verified prepare/conditional commits from exact initial pins.')
    args=parser.parse_args()
    try:
        enabled(args.approve_conditional_next_commits)
        code,report=batch(FrozenCLI(),args.expected_source_sha,args.start_window,
                          args.expected_window_sha,args.limit,approved=args.approve_conditional_next_commits)
    except Refusal as exc:
        code=1
        report={'scope':'qa03-conditional-window-batch','status':'refused','reason':exc.reason,
                'retryScheduled':False,'finalOutputVerified':False}
    print(json.dumps(report,sort_keys=True),flush=True)
    raise SystemExit(code)


if __name__=='__main__':
    main()
