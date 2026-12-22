"""Targeted official SDK queue/cancel and deterministic running-item protection."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys
import threading
import unittest

from mcp_approved_proxy_batch import ApprovedProxyBatchStore
from mcp_read_store import ReadFault,SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

QUEUE='queue_approved_proxy_batch'
START='start_approved_proxy_batch'
STATUS='get_approved_proxy_batch_status'
CANCEL='cancel_approved_proxy_batch_item'


async def qa(root,pid,a,b):
    proj=root/'projects'/(pid+SUFFIX)
    media=root/'media'
    source=[media/(aid+'.mp4') for aid in (a,b)]
    proxies=[media/(aid+'.proxy.mp4') for aid in (a,b)]
    unchanged={p:p.read_bytes() for p in [proj,*source,*(p.with_suffix('.json') for p in source)]}
    hashes=[hashlib.sha256(unchanged[p]).hexdigest() for p in source]
    revision=snapshot_revision(json.loads(unchanged[proj]))
    args={'project_id':pid,'expected_revision':revision}
    async with stdio_client(parameters(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            assert not {QUEUE,START,STATUS,CANCEL}&{t.name for t in (await c.list_tools()).tools}
    def approved(first=hashes[0]):
        return stdio_client(parameters(root,'--approve-proxy-batch',pid,revision,a,first,b,hashes[1]))
    async def call(c,name,value):
        out=await c.call_tool(name,value)
        assert not out.is_error,out
        assert all(h not in out.model_dump_json() for h in hashes) and str(root) not in out.model_dump_json()
        return out.structured_content
    def states(state):
        return [(x['assetId'],x['state']) for x in state['items']]
    async def complete(c,key):
        for _ in range(120):
            state=await call(c,STATUS,key)
            if state['phase']=='complete':return state
            await asyncio.sleep(.1)
        raise AssertionError('Proxy worker did not complete promptly')
    async with approved('1'*64) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            for invalid,code in ((args|{'asset_id':b},'INVALID_PROXY_BATCH_ARGUMENTS'),
                                 (args|{'expected_revision':'sha256:'+'1'*64},'PROXY_BATCH_NOT_APPROVED')):
                fail=await c.call_tool(QUEUE,invalid)
                assert fail.is_error and code in fail.model_dump_json(),fail
            result=await call(c,QUEUE,args);key={'batch_id':result['batchId']}
            assert result['phase']=='held' and states(result)==[(a,'queued'),(b,'queued')]
            assert not any(p.exists() for p in proxies)
            await call(c,START,key)
            terminal=await complete(c,key)
            assert states(terminal)==[(a,'failed'),(b,'complete')]
    # Retain the second generated proxy and prove a later authorized session cannot replace it.
    old=proxies[1].read_bytes()
    async with approved() as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            result=await call(c,QUEUE,args);key={'batch_id':result['batchId']}
            assert result['phase']=='held'
            fail=await c.call_tool(STATUS,{'batch_id':'f'*32})
            assert fail.is_error and 'PROXY_BATCH_UNAVAILABLE' in fail.model_dump_json()
            fail=await c.call_tool(CANCEL,key|{'asset_id':'unapproved'})
            assert fail.is_error and 'PROXY_BATCH_NOT_APPROVED' in fail.model_dump_json()
            await call(c,START,key)
            terminal=await complete(c,key)
            assert states(terminal)==[(a,'complete'),(b,'failed')]
            fail=await c.call_tool(CANCEL,key|{'asset_id':a})
            assert fail.is_error and 'PROXY_BATCH_ITEM_NOT_QUEUED' in fail.model_dump_json()
    assert proxies[1].read_bytes()==old
    # Reset only this test's synthetic outputs to demonstrate real held-item cancellation.
    for p in proxies:p.unlink()
    async with approved() as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            result=await call(c,QUEUE,args);key={'batch_id':result['batchId']}
            cancel=await call(c,CANCEL,key|{'asset_id':b})
            assert cancel['phase']=='held' and states(cancel)==[(a,'queued'),(b,'cancelled')]
            await call(c,START,key)
            terminal=await complete(c,key)
            assert states(terminal)==[(a,'complete'),(b,'cancelled')]
            again=await c.call_tool(QUEUE,args)
            assert again.is_error and 'APPROVAL_ALREADY_USED' in again.model_dump_json()
    assert proxies[0].stat().st_mode&0o777==0o600 and not proxies[1].exists()
    assert all(p.read_bytes()==raw for p,raw in unchanged.items())
    print(json.dumps(terminal))


class RunningProtectionQA(unittest.TestCase):
    def test_started_item_refuses_cancel_while_next_is_removed(self):
        from collections import deque
        entered=threading.Event();release=threading.Event()
        calls=[]
        class Child:
            def apply_approved_short_proxy(self,project,aid,revision):
                calls.append(aid)
                entered.set()
                assert release.wait(5)
        store=object.__new__(ApprovedProxyBatchStore)
        store._lock=threading.Lock()
        store._closed=False;store._id='batch';store._approval=('project','rev')
        store._start_requested=False;store._worker=None
        store._children={'a':Child(),'b':Child()}
        store._rows=[dict(assetId=x,state='queued') for x in store._children]
        store._tasks={r['assetId']:r for r in store._rows}
        store._pending=deque(store._rows)
        store.start('batch')
        try:
            self.assertTrue(entered.wait(5))
            with self.assertRaisesRegex(ReadFault,'NOT_QUEUED'):store.cancel('batch','a')
            state=store.cancel('batch','b')
            self.assertEqual([r['state'] for r in state['items']],['running','cancelled'])
        finally:
            release.set()
            store._worker.join()
        self.assertEqual(calls,['a'])
        self.assertEqual([r['state'] for r in store.status('batch')['items']],['complete','cancelled'])


if __name__=='__main__':
    asyncio.run(qa(Path(sys.argv[1]),*sys.argv[2:]))
