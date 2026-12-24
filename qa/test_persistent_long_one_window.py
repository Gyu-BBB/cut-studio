"""Tiny fixture/harness persistence only; no actual media child or guard sample."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from qa import long_chunk_plan as q
from qa import long_chunk_store as storage
from qa import long_chunk_worker as worker
from qa import persistent_long_one_window as h
from qa.test_long_chunk_plan import record
from qa.test_long_chunk_worker import source_probe
import chunk_export_resource_guard as guard


class OneWindow(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)/'harness'
        self.override=patch.object(h,'ROOT',self.root);self.override.start();self.addCleanup(self.override.stop)
        self.body=b'tiny-source'
        self.meta=h.actual_metadata(source_probe())
        self.gen=patch.object(h,'generate_one',return_value=(self.meta,self.body));self.generate=self.gen.start();self.addCleanup(self.gen.stop)
        self.config=patch.object(worker,'configuration',return_value='f'*64);self.config.start();self.addCleanup(self.config.stop)
        self.sample=patch.object(guard,'sample',return_value={'outsideCPU':1,'freePercent':90,'rssMiB':0,
               'diskGiB':30,'outsideWorkers':False,'childNice':None,'stageBytes':0,'maxStageFileBytes':0})
        self.sample.start();self.addCleanup(self.sample.stop)
        def prepare(store,index,current):
            self.assertEqual(index,0)
            r=record(store.plan,0,b'certified-tiny-part')
            return worker.Prepared(store.plan.binding,current,store.prospective(r,b'certified-tiny-part'),
                                   r,b'certified-tiny-part')
        self.worker=patch.object(worker,'prepare_one',side_effect=prepare)
        self.prepare_mock=self.worker.start();self.addCleanup(self.worker.stop)
        def commit(store,result,next_sha,recover=False):
            return store.commit(result.record,result.body,next_sha,recover=recover)
        self.committer=patch.object(worker,'commit_prepared',side_effect=commit)
        self.commit_mock=self.committer.start();self.addCleanup(self.committer.stop)

    def create(self):
        with h.locked_root(create=True) as fd:return h.create(fd)

    def action(self,func):
        with h.locked_root() as fd:return func(fd)

    def test_exact_one_actual_fixture_and_explicit_transactions(self):
        result=self.create()
        self.assertEqual((result['actualSourceCount'],result['absentPlanningCount'],result['state']),
                         (1,49,'source-ready'))
        self.assertEqual({p.name for p in (self.root/'media').iterdir()},{h.SOURCE+'.mp4',h.SOURCE+'.json'})
        with h.locked_root() as fd:
            p,info=h.fixture(fd)
            self.assertEqual(len(p.sources),50)
            self.assertEqual(p.sources[0].body_sha256,q.digest(self.body))
            self.assertEqual(p.sources[1].asset_id,h.ABSENT[0])
            self.assertEqual(p.sources[1].body_sha256,q.digest(('ABSENT-MEDIA:'+h.ABSENT[0]).encode()))
            self.assertEqual(p.segment(0).source_id,h.SOURCE)
        self.assertEqual(self.action(h.prepare)['state'],'prepared-pinned')
        self.assertEqual(self.action(h.status)['committedSegments'],0)
        before=(self.root/h.PREPARED_BODY).read_bytes()
        with self.assertRaisesRegex(ValueError,'QA03_PREPARE_ALREADY_ATTEMPTED'):self.action(h.prepare)
        self.assertEqual(self.prepare_mock.call_count,1)
        self.assertEqual((self.root/h.PREPARED_BODY).read_bytes(),before)
        done=self.action(h.commit)
        self.assertEqual((done['state'],done['committedSegments'],done['finalOutputVerified']),('committed-reopened',1,False))
        self.assertEqual(self.action(h.commit)['state'],'committed-reopened')
        self.assertEqual(self.commit_mock.call_count,1)
        self.generate.assert_called_once()

    def test_pin_and_absence_tamper_refused(self):
        self.create();self.action(h.prepare)
        body=self.root/h.PREPARED_BODY;raw=body.read_bytes();body.write_bytes(b'tamper')
        with self.assertRaises(ValueError):self.action(h.commit)
        self.assertFalse(self.commit_mock.called)
        body.write_bytes(raw)
        placeholder=self.root/'media'/(h.ABSENT[0]+'.mp4');placeholder.write_bytes(b'foreign')
        with self.assertRaisesRegex(ValueError,'QA03_ABSENT_FIXTURE_CHANGED'):self.action(h.status)
        self.assertEqual(placeholder.read_bytes(),b'foreign')

    def test_prepare_deferral_marker_prevents_repeat(self):
        self.create();self.prepare_mock.side_effect=ValueError(guard.ERROR)
        with self.assertRaisesRegex(ValueError,guard.ERROR):self.action(h.prepare)
        self.assertEqual(self.action(h.status)['state'],'prepare-incomplete-preserved')
        with self.assertRaisesRegex(ValueError,'QA03_PREPARE_ALREADY_ATTEMPTED'):self.action(h.prepare)
        self.prepare_mock.assert_called_once()
        self.assertFalse((self.root/h.PREPARED_PIN).exists())

    def test_startup_guard_denial_before_prepare_marker(self):
        self.create()
        with patch.object(guard,'sample',return_value={'outsideCPU':201}):
            with self.assertRaisesRegex(ValueError,guard.ERROR):self.action(h.prepare)
        self.assertFalse((self.root/h.ATTEMPT).exists())
        self.prepare_mock.assert_not_called()

    def test_interrupted_commit_reopens_next_without_new_encode(self):
        self.create();self.action(h.prepare)
        with patch.object(h,'_json_write',side_effect=OSError('synthetic stop before receipt')):
            with self.assertRaises(OSError):self.action(h.commit)
        self.assertEqual(self.action(h.status)['state'],'committed-receipt-pending')
        self.assertEqual(self.action(h.commit)['state'],'committed-reopened')
        self.commit_mock.assert_called_once()
        self.prepare_mock.assert_called_once()


if __name__=='__main__':unittest.main()
