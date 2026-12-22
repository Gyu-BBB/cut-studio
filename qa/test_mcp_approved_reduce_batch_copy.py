"""Official SDK proof for mixed guarded edits and the browser-test bridge."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from mcp.client.session import ClientSession
from mcp.client.stdio import stdio_client
from mcp_read_store import ReadFault, SUFFIX, snapshot_revision
from mcp_split_copy_store import ApprovedReduceBatchStore
from test_mcp_approved_copy import parameters
from test_mcp_readonly import PRIVATE_PATH, SECRET, project, write

APPLY='apply_approved_reduce_batch_copy'
PREVIEW='preview_reduce_edit_batch'


def args_for(root,ident,edits,rev):
    return parameters(root,'--approve-reduce-batch-copy',ident,rev,json.dumps(edits))


async def preview_and_apply(root,ident,edits,rev):
    async with stdio_client(args_for(root,ident,edits,rev)) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=10) as client:
            await client.initialize()
            request={'project_id':ident,'edits':edits,'expected_revision':rev}
            before=await client.call_tool(PREVIEW,request)
            after=await client.call_tool(APPLY,request)
            if before.is_error or after.is_error:
                raise RuntimeError(f'Expected accepted request: {before} {after}')
            return before.structured_content,after.structured_content


class ApprovedReduceBatchQA(unittest.TestCase):
    def setUp(self):
        self.data=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.projects=self.data/'projects'
        self.projects.mkdir(mode=0o700)
        self.doc=project('fixture')
        self.doc['tracks'][0]['locked']=False
        a=self.doc['clips'][0]|{'start':2/30,'duration':8/30,'sourceIn':11/30}
        self.doc['clips']=[a, a|{'id':'second','start':17/30},self.doc['clips'][1]|{'start':13/30,'duration':3/30}]
        self.file=write(self.projects,'fixture',self.doc)
        self.original=self.file.read_bytes()
        self.rev=snapshot_revision(self.doc)
        self.edits=[{'op':'delete','clip_id':'second'},
                    {'op':'trim','clip_id':'clip-video','start_frame':3,'end_frame_exclusive':8}]

    def test_mixed_exact_approval_and_preview_match(self):
        async def run():
            async with stdio_client(parameters(self.data)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as client:
                    await client.initialize()
                    self.assertNotIn(APPLY,{tool.name for tool in (await client.list_tools()).tools})
            async with stdio_client(args_for(self.data,'fixture',self.edits,self.rev)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as client:
                    await client.initialize()
                    req={'project_id':'fixture','edits':self.edits,'expected_revision':self.rev}
                    plan=await client.call_tool(PREVIEW,req)
                    self.assertFalse(plan.is_error,plan)
                    async def reject(extra,code):
                        bad=await client.call_tool(APPLY,req|extra)
                        self.assertTrue(bad.is_error,bad)
                        self.assertIn(code,bad.model_dump_json())
                        for value in (PRIVATE_PATH,SECRET,str(self.data),'"plans"'):
                            self.assertNotIn(value,bad.model_dump_json())
                    await reject({'edits':list(reversed(self.edits))},'REDUCE_BATCH_NOT_APPROVED')
                    await reject({'edits':[self.edits[0],self.edits[1]|{'start_frame':4}]},'REDUCE_BATCH_NOT_APPROVED')
                    await reject({'path':PRIVATE_PATH},'INVALID_REDUCE_BATCH_COPY_ARGUMENTS')
                    await reject({'edits':[self.edits[0],self.edits[1]|{'start_frame':True}]},'INVALID_REDUCE_BATCH_COPY_ARGUMENTS')
                    self.file.write_text(json.dumps(self.doc|{'name':'synthetic revision changed'}))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.original)
                    self.assertEqual(list(self.projects.iterdir()),[self.file])
                    ok=await client.call_tool(APPLY,req)
                    self.assertFalse(ok.is_error,ok)
                    for value in (PRIVATE_PATH,SECRET,str(self.data)):
                        self.assertNotIn(value,ok.model_dump_json())
                    saved=ok.structured_content
                    for key in ('plans','plannedClipCount','plannedDurationFrames','durationFramesBefore','fps','ripple'):
                        self.assertEqual(saved[key],plan.structured_content[key])
                    self.assertEqual(saved['sourceRevision'],self.rev)
                    dest=self.projects/(saved['projectId']+SUFFIX)
                    actual=json.loads(dest.read_bytes())
                    expected=json.loads(self.original)
                    expected['id']=saved['projectId']
                    a,_,third=expected['clips']
                    expected['clips']=[a|{'start':3/30,'duration':5/30,'sourceIn':12/30},third]
                    self.assertEqual(actual,expected)
                    self.assertEqual(snapshot_revision(actual),saved['revision'])
                    await reject({},'APPROVAL_ALREADY_USED')
                    self.assertCountEqual(self.projects.iterdir(),[self.file,dest])
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.original)

    def test_failed_second_step_no_partial_copy_and_no_overwrite(self):
        invalid=[self.edits[0],self.edits[1]|{'end_frame_exclusive':21}]
        store=ApprovedReduceBatchStore(self.data,'fixture',invalid,self.rev)
        self.addCleanup(store.close)
        with self.assertRaisesRegex(ReadFault,'^REDUCE_BATCH_ITEM_REJECTED:2:TRIM_RANGE_INVALID$'):
            store.apply_approved_reduce_batch_copy('fixture',invalid,self.rev)
        self.assertEqual(list(self.projects.iterdir()),[self.file])
        store=ApprovedReduceBatchStore(self.data,'fixture',self.edits,self.rev)
        self.addCleanup(store.close)
        target=self.projects/('a'*32+SUFFIX)
        target.write_bytes(b'unrelated fixture')
        with patch('mcp_split_copy_store.uuid4',side_effect=[SimpleNamespace(hex=ch*32) for ch in 'ab']):
            with self.assertRaisesRegex(ReadFault,'^COPY_NAME_CONFLICT$'):
                store.apply_approved_reduce_batch_copy('fixture',self.edits,self.rev)
        self.assertCountEqual(self.projects.iterdir(),[self.file,target])
        self.assertEqual(target.read_bytes(),b'unrelated fixture')
        self.assertEqual(self.file.read_bytes(),self.original)


if __name__=='__main__':
    if len(sys.argv)==5 and sys.argv[1]=='--browser-bridge':
        root,ident,edits=Path(sys.argv[2]),sys.argv[3],json.loads(sys.argv[4])
        p=json.loads((root/'projects'/(ident+SUFFIX)).read_bytes())
        expected,result=asyncio.run(preview_and_apply(root,ident,edits,snapshot_revision(p)))
        assert expected['plans']==result['plans']
        print(json.dumps(result))
    else:
        unittest.main()
