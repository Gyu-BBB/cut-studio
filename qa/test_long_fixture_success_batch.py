import json
import unittest
from unittest.mock import patch
from qa import long_fixture_success_batch as b

SOURCE='a'*64
PRIOR='b'*64
NEXT='c'*64
LAST='d'*64


def source(sha=SOURCE,**updates):
    return {'scope':'full50-synthetic-fixtures','actualCommittedSources':50,
            'requiredSources':50,'sourceStateSha256':sha,'sealed':True,
            'renderSubmitted':False}|updates


def window(index=8,sha=PRIOR,**updates):
    return {'scope':'actual-full50-sealed','actualSources':50,'plannedWindows':600,
            'externallyPinnedWindows':index,'windowStateSha256':sha,
            'finalOutputVerified':False,'committedWindows':index,'innerPending':False}|updates


def prepared(index=8,sha=PRIOR,prospective=NEXT,**updates):
    return window(index,sha,pendingIndex=index,pendingPrepared=True,
                  prospectiveWindowSha256=prospective)|updates


class Scripted:
    def __init__(self,script):
        self.script=list(script)
        self.calls=[]
    def __getattr__(self,name):
        def call(*args):
            self.calls.append((name,*args))
            assert self.script,('unexpected action',name,args)
            expected,value=self.script.pop(0)
            assert expected==(name,*args),(expected,name,args)
            if isinstance(value,BaseException):
                raise value
            return value
        return call


def beginning():
    return [(('source',),source()),(('window',),window())]


def cycle(i,prior,next_sha):
    pending=prepared(i,prior,next_sha)
    after=window(i+1,next_sha)
    return [(('preflight',),None),(('prepare',i,prior),pending),
            (('source',),source()),(('window',),pending),
            (('preflight',),None),(('commit',i,prior,next_sha),after),
            (('source',),source()),(('window',),after)]


class Batch(unittest.TestCase):
    def run_script(self,script,limit=1):
        cli=Scripted(script)
        code,report=b.batch(cli,SOURCE,8,PRIOR,limit,approved=True)
        self.assertFalse(cli.script)
        return code,report,cli.calls

    def test_two_successes_exact_every_commit(self):
        code,report,calls=self.run_script(beginning()+cycle(8,PRIOR,NEXT)+cycle(9,NEXT,LAST),2)
        self.assertEqual(code,0)
        self.assertEqual(report['lastVerified'],{'committedWindows':10,'windowStateSha256':LAST})
        self.assertEqual(report['verifiedThisBatch'],2)
        self.assertEqual([c for c in calls if c[0]=='commit'],
                         [('commit',8,PRIOR,NEXT),('commit',9,NEXT,LAST)])
        self.assertFalse(report['finalOutputVerified'])

    def test_requires_explicit_bounded_approval_before_io(self):
        for start,limit,sha,approved in [(8,1,PRIOR,False),(8,4,PRIOR,True),(8,0,PRIOR,True),
                                         (599,2,PRIOR,True),(8,True,PRIOR,True),(True,1,PRIOR,True),
                                         (8,1,'x'*64,True),(8,1,PRIOR,1)]:
            cli=Scripted([])
            with self.assertRaises(b.Refusal):
                b.batch(cli,SOURCE,start,sha,limit,approved=approved)
            self.assertEqual(cli.calls,[])

    def test_initial_any_pending_or_mismatched_source_refused(self):
        for value in (window(pendingCleanupOnly=True),prepared(),window(innerPending=True),
                      window(sha=NEXT),window(committedWindows=True),
                      window(externallyPinnedWindows=9),window(finalOutputVerified=True)):
            code,report,calls=self.run_script([( ('source',),source()),(('window',),value)])
            self.assertEqual(code,1)
            self.assertEqual(len(calls),2)
            self.assertIsNone(report['lastVerified'])
        for value in (source(sha=NEXT),source(pendingOutputPresent=False),source(sealed=1)):
            code,report,calls=self.run_script([(('source',),value)])
            self.assertEqual(code,1)
            self.assertEqual(len(calls),1)

    def test_deferred_prepare_or_pin_mismatch_stops_without_commit(self):
        script=beginning()+[(('preflight',),None),
            (('prepare',8,PRIOR),b.Refusal('RESOURCE_DEFERRED',deferred=True))]
        code,report,calls=self.run_script(script)
        self.assertEqual(code,75)
        self.assertEqual(report['stage'],'prepare')
        self.assertEqual(report['verifiedThisBatch'],0)
        self.assertTrue(report['manualStatusRequired'])
        self.assertFalse(report['retryScheduled'])
        self.assertNotIn('commit',[c[0] for c in calls])
        for bad in (prepared(prospective=PRIOR),prepared(prospective='INVALID'),
                    prepared(pendingPrepared=1),prepared(innerPending=True)):
            code,report,calls=self.run_script(beginning()+[(('preflight',),None),
                                                            (('prepare',8,PRIOR),bad)])
            self.assertEqual(code,1)
            self.assertNotIn('commit',[c[0] for c in calls])

    def test_independent_prepared_status_mismatch_no_commit(self):
        script=beginning()+[(('preflight',),None),(('prepare',8,PRIOR),prepared()),
                            (('source',),source()),(('window',),prepared(prospective=LAST))]
        code,report,calls=self.run_script(script)
        self.assertEqual(code,1)
        self.assertEqual(report['stage'],'prepared-window')
        self.assertEqual(report['lastPreparedProspectiveSha256'],NEXT)
        self.assertNotIn('commit',[c[0] for c in calls])

    def test_even_prepared_window_is_not_committed_after_guard_denial(self):
        script=beginning()+cycle(8,PRIOR,NEXT)[:4]+[
            (('preflight',),b.Refusal('USER_IDLE_UNAVAILABLE',deferred=True))]
        code,report,calls=self.run_script(script)
        self.assertEqual(code,75)
        self.assertEqual(report['stage'],'commit-preflight')
        self.assertEqual(report['lastPreparedProspectiveSha256'],NEXT)
        self.assertNotIn('commit',[c[0] for c in calls])

    def test_postcommit_cleanup_or_mismatch_not_counted_not_retried(self):
        script=beginning()+cycle(8,PRIOR,NEXT)[:7]+[
            (('window',),window(9,NEXT,pendingCleanupOnly=True))]
        code,report,calls=self.run_script(script,2)
        self.assertEqual(code,1)
        self.assertEqual(report['verifiedThisBatch'],0)
        self.assertEqual(report['lastVerified']['committedWindows'],8)
        self.assertEqual(report['stage'],'committed-window')
        self.assertEqual([v[0] for v in calls].count('commit'),1)

    def test_first_success_then_stop_without_retry(self):
        script=beginning()+cycle(8,PRIOR,NEXT)+[
            (('preflight',),b.Refusal('RESOURCE_DEFERRED',deferred=True))]
        code,report,calls=self.run_script(script,3)
        self.assertEqual(code,75)
        self.assertEqual(report['verifiedThisBatch'],1)
        self.assertEqual(report['lastVerified'],{'committedWindows':9,'windowStateSha256':NEXT})
        self.assertEqual([v[0] for v in calls].count('prepare'),1)

    def test_keyboard_interrupt_no_retry(self):
        code,report,_=self.run_script(beginning()+[(('preflight',),KeyboardInterrupt())])
        self.assertEqual(code,1)
        self.assertEqual(report['reason'],'INTERRUPTED')


class FixedProtocol(unittest.TestCase):
    def test_json_duplicate_nonfinite_and_nonobject_rejected(self):
        for raw in (b'{"a":1,"a":2}',b'{"a":NaN}',b'[]',b'garbage',b'{}'+b' '*b.CAP):
            with self.assertRaises(b.Refusal):
                b.strict_json(raw)

    def test_frozen_request_args_and_fail_closed(self):
        cli=b.FrozenCLI()
        with patch.object(cli,'tree') as tree,patch.object(cli,'run',return_value=(0,b'{}')) as run:
            self.assertEqual(cli.commit(8,PRIOR,NEXT),{})
            tree.assert_called_once_with()
            run.assert_called_once_with([b.PYTHON,'-I','-B','qa/persistent_long_full_fixture.py',
                                         '--commit-window','8','--expected-window-sha',PRIOR,
                                         '--expected-next-sha',NEXT])
        with patch.object(cli,'tree'),patch.object(cli,'run',return_value=(75,b'{"scope":"full50-synthetic-fixtures","deferred":true,"retryScheduled":false}')):
            with self.assertRaises(b.Refusal) as e:
                cli.prepare(8,PRIOR)
            self.assertTrue(e.exception.deferred)
        with patch.object(cli,'tree'),patch.object(cli,'run',return_value=(75,b'{"scope":"full50-synthetic-fixtures","deferred":1,"retryScheduled":false}')):
            with self.assertRaises(b.Refusal) as e:
                cli.prepare(8,PRIOR)
            self.assertFalse(e.exception.deferred)

    def test_idle_and_guard_once_each(self):
        cli=b.FrozenCLI()
        with patch.object(cli,'tree'),patch.object(cli,'run',side_effect=[
                (0,b'"HIDIdleTime" = 90000000000'),(0,b'{}')]) as run:
            cli.preflight()
            self.assertEqual(run.call_count,2)
        with patch.object(cli,'tree'),patch.object(cli,'run',return_value=(0,b'"HIDIdleTime" = 89999999999')) as run:
            with self.assertRaises(b.Refusal) as e:
                cli.preflight()
            self.assertTrue(e.exception.deferred)
            self.assertEqual(run.call_count,1)
        with patch.object(cli,'tree'),patch.object(cli,'run',side_effect=[
                (0,b'"HIDIdleTime" = 90000000000'),(75,b'{}')]) as run:
            with self.assertRaises(b.Refusal):
                cli.preflight()
            self.assertEqual(run.call_count,2)

    def test_frozen_tree_clean_and_exact_head_required(self):
        cli=b.FrozenCLI()
        for dirty in (b' M file\n',b'!! ignored.pyc\n',b'?? extra\n'):
            with patch.object(b.Path,'resolve',return_value=b.FROZEN),patch.object(cli,'run',side_effect=[
                (0,str(b.FROZEN).encode()+b'\n'),(0,b.FROZEN_HEAD.encode()+b'\n'),(0,dirty)]):
                with self.assertRaises(b.Refusal):
                    cli.tree()

    def test_child_env_drops_untrusted_inheritance(self):
        with patch.dict('os.environ',{'PYTHONPATH':'bad','DYLD_INSERT_LIBRARIES':'bad','TOKEN':'bad'}):
            self.assertFalse({'PYTHONPATH','DYLD_INSERT_LIBRARIES','TOKEN'}&set(b.child_env()))
            self.assertTrue(all(b.child_env()[k]=='1' for k in b.REQUIRED_MODES))


if __name__=='__main__':
    unittest.main()
