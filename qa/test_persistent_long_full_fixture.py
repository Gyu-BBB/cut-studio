"""Mocked child/probe/config; actual tiny private fixture/manifest files only."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from qa import persistent_long_full_fixture as h
from qa import long_chunk_plan as q
from qa import long_chunk_store as storage
from qa import long_chunk_worker as worker
from qa.test_long_chunk_worker import source_probe
from qa.test_long_chunk_plan import record
import chunk_export_resource_guard as guard


class FullFixture(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/'full'
        self.override=patch.object(h,'ROOT',self.root);self.override.start();self.addCleanup(self.override.stop)
        self.sample=patch.object(guard,'sample',return_value={'outsideCPU':0,'freePercent':95,
            'rssMiB':0,'outsideWorkers':False,'childNice':None,'diskGiB':20,'stageBytes':0,'maxStageFileBytes':0})
        self.sample.start();self.addCleanup(self.sample.stop)
        def generate(stage,i):
            (stage/'source.mp4').write_bytes(f'tiny-media-{i}'.encode())
        self.generate=patch.object(h,'generate_source',side_effect=generate)
        self.gen=self.generate.start();self.addCleanup(self.generate.stop)
        self.config=patch.object(worker,'_config',return_value='f'*64)
        self.config.start();self.addCleanup(self.config.stop)
        self.configuration=patch.object(worker,'configuration',return_value='f'*64)
        self.configuration.start();self.addCleanup(self.configuration.stop)
        self.probe=patch.object(worker,'_probe',return_value=source_probe())
        self.mockprobe=self.probe.start();self.addCleanup(self.probe.stop)
        with h.root_lock(create=True) as fd:self.state=h.init(fd,'f'*64)

    def call(self,func,*args):
        with h.root_lock() as fd:return func(fd,*args)

    def one(self,i):
        self.state=self.call(h.create_one,i,self.state['sourceStateSha256'])
        return self.state

    def test_order_stale_and_exact_source_pin(self):
        old=self.state['sourceStateSha256']
        with self.assertRaises(ValueError):self.call(h.create_one,1,old)
        self.assertFalse(self.gen.called)
        result=self.one(0)
        self.assertEqual(result['actualCommittedSources'],1)
        self.assertNotEqual(result['sourceStateSha256'],old)
        self.assertFalse((self.root/h.SPENDING).exists())
        self.assertEqual({p.name for p in (self.root/'media').iterdir()},{h.ident(0)+'.mp4',h.ident(0)+'.json'})
        with self.assertRaises(ValueError):self.call(h.create_one,1,old)
        with self.assertRaises(ValueError):self.call(h.seal,result['sourceStateSha256'])
        self.gen.assert_called_once()

    def test_interrupted_registration_recovers_existing_without_generation(self):
        prior=self.state['sourceStateSha256']
        with patch.object(h,'_publish_pin',side_effect=OSError('synthetic stop')):
            with self.assertRaises(OSError):self.call(h.create_one,0,prior)
        pending=self.call(h.source_status)
        self.assertEqual(pending['actualCommittedSources'],0);self.assertTrue(pending['pendingPrepared'])
        self.assertEqual(self.call(h.recover_source,0,prior)['actualCommittedSources'],1)
        self.gen.assert_called_once()
        self.assertFalse((self.root/h.SPENDING).exists())

    def test_guard_denial_before_generation_and_explicit_discard(self):
        old=self.state['sourceStateSha256']
        with patch.object(guard,'sample',return_value={'outsideCPU':201}):
            with self.assertRaisesRegex(ValueError,guard.ERROR):self.call(h.create_one,0,old)
        self.assertFalse(self.gen.called)
        self.assertFalse((self.root/h.SPENDING).exists())
        self.mockprobe.side_effect=ValueError(guard.ERROR)
        with self.assertRaisesRegex(ValueError,guard.ERROR):self.call(h.create_one,0,old)
        status=self.call(h.source_status)
        self.assertTrue(status['pendingOutputPresent']);self.assertFalse(status['pendingPrepared'])
        with self.assertRaises(ValueError):self.call(h.create_one,0,old)
        self.assertEqual(self.call(h.discard_incomplete_source,0,old)['sourceStateSha256'],old)
        self.assertFalse((self.root/h.SPENDING).exists())

    def test_pending_pin_link_crash_exact_recovery_and_tamper(self):
        prior=self.state['sourceStateSha256'];real=h.remove_exact
        def stop(fd,name,*args,**kw):
            if name==h.PIN_STAGE:raise OSError('synthetic stop after pin link')
            return real(fd,name,*args,**kw)
        with patch.object(h,'remove_exact',side_effect=stop):
            with self.assertRaises(OSError):self.call(h.create_one,0,prior)
        current=self.call(h.source_status)
        self.assertEqual(current['actualCommittedSources'],1)
        self.assertEqual((self.root/h.SPINS/h.name_for(0)).stat().st_nlink,2)
        self.assertEqual(self.call(h.recover_source,0,current['sourceStateSha256'])['actualCommittedSources'],1)
        self.assertEqual((self.root/h.SPINS/h.name_for(0)).stat().st_nlink,1)
        self.gen.assert_called_once()
        path=self.root/'media'/(h.ident(0)+'.mp4');path.write_bytes(b'tamper')
        with self.assertRaisesRegex(ValueError,'QA03_SOURCE_CHANGED'):self.call(h.source_status)

    def test_full50_actual_tiny_pins_seal_and_explicit_window(self):
        for i in range(50):
            self.assertEqual(self.one(i)['actualCommittedSources'],i+1)
        self.assertEqual(self.gen.call_count,50)
        info=self.call(h.seal,self.state['sourceStateSha256'])
        self.assertTrue(info['sealed'])
        with h.root_lock() as fd:
            p,receipt=h.sealed_plan(fd,verify_media=True)
            self.assertEqual(len(p.sources),50)
            self.assertTrue(all(not s.asset_id.startswith('absent') for s in p.sources))
            self.assertEqual(p.sources[-1].body_sha256,q.digest(b'tiny-media-49'))
            with h.opened(fd,'media') as media:self.assertEqual(len(h.names(media)),100)
        window=self.call(h.window_status)
        self.assertEqual(window['committedWindows'],0)
        def prepared(store,i,prior):
            r=record(store.plan,i,b'tiny-video-window')
            return worker.Prepared(store.plan.binding,prior,store.prospective(r,b'tiny-video-window'),r,b'tiny-video-window')
        def committed(store,result,next_sha,recover=False):
            return store.commit(result.record,result.body,next_sha,recover=recover)
        with patch.object(worker,'prepare_one',side_effect=prepared) as prep,patch.object(worker,'commit_prepared',side_effect=committed) as commit:
            ready=self.call(h.prepare_window,0,window['windowStateSha256'])
            self.assertEqual(ready['committedWindows'],0)
            self.assertTrue(ready['pendingPrepared'])
            with self.assertRaises(ValueError):self.call(h.prepare_window,0,window['windowStateSha256'])
            done=self.call(h.commit_window,0,window['windowStateSha256'],ready['prospectiveWindowSha256'])
            self.assertEqual((done['committedWindows'],done['externallyPinnedWindows']),(1,1))
            prep.assert_called_once();commit.assert_called_once()
            self.assertFalse((self.root/h.WPENDING).exists())
        self.assertFalse(done['finalOutputVerified'])
        # Next actual-fixture-bound window: simulate crash after inner commit
        # but before publishing external pin, then recover without rerender.
        with patch.object(worker,'prepare_one',side_effect=prepared) as prep,patch.object(worker,'commit_prepared',side_effect=committed) as commit:
            ready=self.call(h.prepare_window,1,done['windowStateSha256'])
            with patch.object(h,'_publish_pin',side_effect=OSError('synthetic stop after inner commit')):
                with self.assertRaises(OSError):self.call(h.commit_window,1,done['windowStateSha256'],ready['prospectiveWindowSha256'])
            interrupted=self.call(h.window_status)
            self.assertEqual((interrupted['committedWindows'],interrupted['externallyPinnedWindows']),(2,1))
            resumed=self.call(h.commit_window,1,done['windowStateSha256'],ready['prospectiveWindowSha256'])
            self.assertEqual((resumed['committedWindows'],resumed['externallyPinnedWindows']),(2,2))
            prep.assert_called_once();commit.assert_called_once()

    def test_partial_registered_media_prefix_recovered(self):
        prior=self.state['sourceStateSha256'];real=h.recover_copy
        def stop(fd,name,body,cap):
            if name==h.ident(0)+'.mp4':
                h.write(fd,name,body[:3],cap)
                raise OSError('synthetic stop during publication')
            return real(fd,name,body,cap)
        with patch.object(h,'recover_copy',side_effect=stop):
            with self.assertRaises(OSError):self.call(h.create_one,0,prior)
        self.assertEqual(self.call(h.source_status)['actualCommittedSources'],0)
        self.assertEqual(self.call(h.recover_source,0,prior)['actualCommittedSources'],1)
        self.assertEqual((self.root/'media'/(h.ident(0)+'.mp4')).read_bytes(),b'tiny-media-0')
        self.gen.assert_called_once()


if __name__=='__main__':unittest.main()
