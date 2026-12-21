import sys
import unittest
from collections import deque
from concurrent.futures import Future
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server


class DeferredExecutor:
    def __init__(self):
        self.enqueued=[]
    def submit(self, fn, *args):
        future=Future()
        self.enqueued.append((fn,args,future))
        return future


class Batch(unittest.TestCase):
    def setUp(self):
        self.executor=DeferredExecutor()
        for patcher in (
            patch.object(server,'PROXY_POOL',self.executor),
            patch.object(server,'PROXY_PENDING',deque()),
            patch.object(server,'PROXY_DRAINING',False),
            patch.object(server,'_proxy_available',return_value=False),
            patch.object(server,'_proxy_source'),
            patch.dict(server.PROXY_TASKS,clear=True),
            patch.dict(server.PROXY_BATCHES,clear=True),
            patch.dict(server.PROXY_FAILURES,clear=True),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_hard_limits_atomic_admission_and_legacy_status(self):
        for input_ in ({'assetIds':[]},{'assetIds':['a']*7},{'assetIds':['a','a']},
                      {'assetIds':['../outside']},{'assetIds':[['a']]},{'assetIds':['a'],'path':'a'}):
            with self.subTest(input_=input_),self.assertRaises(ValueError):
                server.queue_proxy_batch(input_)
        self.assertFalse(self.executor.enqueued)
        server.queue_proxy_batch({'assetIds':list('abcdef')})
        with self.assertRaisesRegex(ValueError,'이미 대기'):
            server.queue_proxy_batch({'assetIds':['b','extra']})
        with self.assertRaisesRegex(ValueError,'대기열'):
            server.queue_proxy_batch({'assetIds':list('ghi')})
        self.assertEqual(len(server.PROXY_PENDING),6)
        self.assertEqual(len(self.executor.enqueued),1)
        server.queue_proxy_batch({'assetIds':list('gh')})
        self.assertEqual(len(server.PROXY_TASKS),8)
        self.assertEqual(len(server.PROXY_PENDING),8)
        self.assertEqual(server.get_proxy('h'),{'state':'running'})
        self.assertEqual(server.queue_proxy('h'),{'state':'running'})
        with self.assertRaisesRegex(ValueError,'다른 프록시'):
            server.queue_proxy('i')

    def test_queued_cancel_preserves_running_and_stale_worker_is_noop(self):
        batch=server.queue_proxy_batch({'assetIds':['running','waiting']})
        # One worker is already in the running section; it must not be touched.
        server.PROXY_PENDING.popleft()['state']='running'
        stale=server.PROXY_TASKS['waiting']
        reply=server.cancel_proxy_batch({'id':batch['id']})
        self.assertEqual([c['state'] for c in reply['items']],['running','cancelled'])
        self.assertFalse(server.PROXY_PENDING)
        self.assertNotIn('waiting',server.PROXY_TASKS)
        self.assertEqual(reply,server.cancel_proxy_batch({'id':batch['id']}))
        self.assertEqual(server.get_proxy('waiting'),{'state':'absent'})
        retry=server.queue_proxy_batch({'assetIds':['waiting']})
        with patch.object(server,'read_asset',side_effect=AssertionError('stale job cannot start FFmpeg')):
            server.render_proxy('waiting',stale)
        self.assertEqual(server.proxy_batch(retry['id'])['items'][0]['state'],'queued')
        for i in range(30):
            another=server.queue_proxy_batch({'assetIds':['transient']})
            server.cancel_proxy_batch({'id':another['id']})
        self.assertEqual(len(server.PROXY_PENDING),1,'cancelled work was removed from physical queue')
        self.assertEqual(len(self.executor.enqueued),1,'only one underlying drain future')

    def test_cancel_one_waiting_leaves_other_member_and_rejects_foreign_id(self):
        batch=server.queue_proxy_batch({'assetIds':['first','cancel','keep']})
        server.PROXY_PENDING.popleft()['state']='running'
        with self.assertRaisesRegex(ValueError,'취소할 영상'):
            server.cancel_proxy_batch({'id':batch['id'],'assetId':'foreign'})
        result=server.cancel_proxy_batch({'id':batch['id'],'assetId':'cancel'})
        self.assertEqual([c['state'] for c in result['items']],['running','cancelled','queued'])
        self.assertEqual([c['assetId'] for c in server.PROXY_PENDING],['keep'])
        self.assertEqual(server.cancel_proxy_batch({'id':batch['id'],'assetId':'first'}),result)

    def test_completed_assets_are_skipped_and_history_is_bounded(self):
        with patch.object(server,'_proxy_available',return_value=True):
            old=server.queue_proxy_batch({'assetIds':['ready']})
            self.assertEqual(old['items'],[{'assetId':'ready','state':'complete','proxyUrl':'/proxy/ready'}])
            for i in range(25):server.queue_proxy_batch({'assetIds':['ready']})
        self.assertFalse(self.executor.enqueued)
        self.assertEqual(len(server.PROXY_BATCHES),server.PROXY_HISTORY_LIMIT)
        with self.assertRaisesRegex(ValueError,'찾지 못했어요'):
            server.proxy_batch(old['id'])


if __name__=='__main__':
    unittest.main()
