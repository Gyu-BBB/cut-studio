"""Pure mocks for owned process identity, cleanup, and exact guard evidence."""
import json
from pathlib import Path
import signal
import tempfile
import unittest
from unittest.mock import Mock,patch

import guarded_hidden_psd_browser as runner

ROOT_PID=5000
UID=23

def proc(pid,parent,group=ROOT_PID,uid=UID,started='start',state='S'):
    return runner.Process(pid,parent,group,uid,state,started)

ROOT_ROW=proc(ROOT_PID,100)
CHROME=proc(5001,ROOT_PID)
SERVER=proc(5002,ROOT_PID)
FOREIGN=proc(6000,100,6000)
BASE=[ROOT_ROW,CHROME,SERVER,FOREIGN]
GOOD=dict(outsideCPU=20,freePercent=80,rssMiB=10,outsideWorkers=False,childNice=15,
          diskGiB=20,stageBytes=0,maxStageFileBytes=0)

class GuardedBrowserQA(unittest.TestCase):
    def test_exact_guard_field_and_sanitized_aggregates(self):
        with patch.object(runner.guard,'sample',return_value=GOOD|{'rssMiB':3073,'path':'private'}):
            with self.assertRaises(runner.Blocked) as ctx:runner.checkpoint(Path('/not-opened'),'child-active',ROOT_PID)
        e=ctx.exception.evidence
        self.assertEqual(e['violatedField'],'rssMiB')
        self.assertEqual(e['sample']['rssMiB'],3073)
        self.assertNotIn('private',json.dumps(e))
        with patch.object(runner.guard,'sample',return_value=GOOD|{'childNice':11}):
            with self.assertRaises(runner.Blocked) as ctx:runner.checkpoint(Path('/not-opened'),'child-active',ROOT_PID)
        self.assertEqual(ctx.exception.evidence['violatedField'],'childNice')
        with patch.object(runner.guard,'sample',side_effect=OSError('private path')):
            with self.assertRaises(runner.Blocked) as ctx:runner.checkpoint(Path('/not-opened'),'before-start')
        self.assertEqual(ctx.exception.evidence['violatedField'],'sampleUnavailable')
        self.assertIsNone(ctx.exception.evidence['sample'])
        for stage in ('before-start','child-active','after-exit'):
            with patch.object(runner.guard,'sample',return_value=GOOD):runner.checkpoint(Path('/not-opened'),stage)

    def test_darwin_signed_foreign_uid_does_not_prevent_ownership_proof(self):
        raw=('5000 100 5000 23 S Mon Dec 21 11:07:52 2026\n'
             '5001 5000 5000 23 S Mon Dec 21 11:07:52 2026\n'
             '6000 1 6000 -2 Ss Mon Dec 21 11:07:52 2026\n')
        with patch.object(runner.subprocess,'check_output',return_value=raw):
            rows=runner.processes()
        self.assertEqual(rows[-1].uid,2**32-2)
        group=runner.OwnedGroup(ROOT_PID,UID,100,100)
        group.confirm(rows)
        self.assertNotIn(rows[-1].identity,group.known)
        with patch.object(runner.os,'killpg') as pg,patch.object(runner.os,'kill') as one:
            group.signal(rows,signal.SIGTERM)
        pg.assert_called_once_with(ROOT_PID,signal.SIGTERM);one.assert_not_called()
        # A foreign identity in the owned group still fails closed.
        with self.assertRaisesRegex(RuntimeError,'IDENTITY_FAILED'):
            group.observe(rows+[proc(6001,ROOT_PID,uid=2**32-2)])
        with patch.object(runner.subprocess,'check_output',return_value=raw.replace('-2','-2147483649')):
            with self.assertRaisesRegex(RuntimeError,'SAMPLE_UNAVAILABLE'):runner.processes()

    def test_group_only_and_exact_owned_escape_identity(self):
        group=runner.OwnedGroup(ROOT_PID,UID,100,100)
        group.confirm(BASE)
        escaped=proc(5003,5001,group=5003,started='escaped')
        supplied=BASE+[escaped]
        members,escape=group.observe(supplied)
        self.assertEqual({p.pid for p in members},{ROOT_PID,5001,5002})
        self.assertEqual([p.pid for p in escape],[5003])
        with patch.object(runner.os,'killpg') as pg,patch.object(runner.os,'kill') as one,patch.object(runner,'processes',return_value=supplied):
            group.signal(supplied,signal.SIGTERM)
        pg.assert_called_once_with(ROOT_PID,signal.SIGTERM)
        one.assert_called_once_with(5003,signal.SIGTERM)
        # If exact tracked PID has been reused, never signal that PID or group.
        replacement=proc(5003,123,group=5003,started='different')
        with patch.object(runner.os,'killpg') as pg,patch.object(runner.os,'kill') as one,patch.object(runner,'processes',return_value=BASE+[replacement]):
            group.signal(supplied,signal.SIGKILL)
        pg.assert_called_once_with(ROOT_PID,signal.SIGKILL);one.assert_not_called()
        with self.assertRaisesRegex(RuntimeError,'IDENTITY_FAILED'):
            group.observe([proc(ROOT_PID,100,started='reused')])
        with self.assertRaises(ValueError):runner.OwnedGroup(100,UID,100,100)

    def test_cleanup_drains_group_of_unreaped_leader(self):
        group=runner.OwnedGroup(ROOT_PID,UID,100,100);group.confirm(BASE)
        # Leader stays present as zombie; process group members are still
        # identified and can be stopped without reaping/reusing group ID.
        zombie=proc(ROOT_PID,100,state='Z')
        before=[zombie,SERVER,FOREIGN]
        after=[zombie,FOREIGN]
        process=Mock(pid=ROOT_PID)
        with patch.object(runner,'processes',side_effect=[before,after,after,[FOREIGN]]) as sample,\
             patch.object(runner,'peek_exit',return_value=1),patch.object(runner.os,'killpg') as pg,\
             patch.object(runner.os,'kill') as one,patch.object(runner.time,'sleep'):
            self.assertTrue(runner.cleanup(process,group))
        pg.assert_called_once_with(ROOT_PID,signal.SIGTERM);one.assert_not_called()
        process.wait.assert_called_once_with(timeout=2)

    def test_active_guard_denial_still_enters_cleanup_and_reports_field(self):
        process=Mock(pid=ROOT_PID,returncode=None)
        block=runner.Blocked('child-active','outsideCPU',GOOD|{'outsideCPU':201})
        with tempfile.TemporaryDirectory() as td,\
             patch.object(runner,'checkpoint',side_effect=[None,block]),\
             patch.object(runner.subprocess,'Popen',return_value=process) as launch,\
             patch.object(runner.os,'getpgid',return_value=ROOT_PID),\
             patch.object(runner.os,'getsid',return_value=ROOT_PID),\
             patch.object(runner.os,'geteuid',return_value=UID),\
             patch.object(runner,'processes',return_value=BASE),\
             patch.object(runner,'peek_exit',return_value=None),\
             patch.object(runner,'cleanup',return_value=True) as cleanup,\
             patch.object(runner,'marker_absent',return_value=True):
            result=runner.run(['fixed-qa-command'],Path(td),Path(td),{})
        self.assertTrue(launch.call_args.kwargs['start_new_session'])
        cleanup.assert_called_once()
        self.assertEqual(result['status'],'guardBlocked')
        self.assertEqual(result['guardEvidence']['violatedField'],'outsideCPU')
        self.assertTrue(result['ownedGroupGone'])
        self.assertIsNone(result['preCleanupStatus'])

    def test_cleanup_failure_retains_original_sanitized_status(self):
        process=Mock(pid=ROOT_PID,returncode=None)
        with tempfile.TemporaryDirectory() as td,\
             patch.object(runner,'checkpoint'),\
             patch.object(runner.subprocess,'Popen',return_value=process),\
             patch.object(runner.os,'getpgid',return_value=ROOT_PID),\
             patch.object(runner.os,'getsid',return_value=ROOT_PID),\
             patch.object(runner.os,'geteuid',return_value=UID),\
             patch.object(runner,'processes',side_effect=RuntimeError('OWNED_PROCESS_SAMPLE_UNAVAILABLE')),\
             patch.object(runner,'cleanup',return_value=False),\
             patch.object(runner,'marker_absent',return_value=True):
            result=runner.run(['fixed-qa-command'],Path(td),Path(td),{})
        self.assertEqual(result['status'],'cleanupUnverified')
        self.assertEqual(result['preCleanupStatus'],'OWNED_PROCESS_SAMPLE_UNAVAILABLE')

    def test_peek_exit_never_reaps_leader(self):
        process=Mock(pid=ROOT_PID)
        done=Mock(si_pid=ROOT_PID,si_status=7,si_code=runner.os.CLD_EXITED)
        with patch.object(runner.os,'waitid',side_effect=[None,done]) as waitid:
            self.assertIsNone(runner.peek_exit(process))
            self.assertEqual(runner.peek_exit(process),7)
        for call in waitid.call_args_list:
            self.assertTrue(call.args[2]&runner.os.WNOWAIT)
        process.poll.assert_not_called()
        process.wait.assert_not_called()

    def test_bounded_synthetic_only_diagnostic(self):
        report=runner.diagnostic('private /secret/path\nAssertionError: Native default/hidden exact composite mismatch: differing codes=120, channel/actual/expected counts=[(0, 128, 127)], examples=[(640, 315, 0, 128, 127)]\nother private')
        self.assertEqual(report['differingCodes'],120)
        self.assertNotIn('private',json.dumps(report))
        self.assertIsNone(runner.diagnostic('private project text'))
        proof={'visibleRecords':2,'hiddenPreservedRecords':3,'hiddenFlag':2,'hiddenOpacity':191,
               'hiddenPixels':14400,'compositePixelsExact':921600,'blueExcluded':True}
        self.assertIsNone(runner.diagnostic('Native Chrome hidden PSD acceptance: '+json.dumps(proof)))
        proof['fractionalRefused']=True
        self.assertEqual(runner.diagnostic('Native Chrome hidden PSD acceptance: '+json.dumps(proof)),proof)

if __name__=='__main__':unittest.main()
