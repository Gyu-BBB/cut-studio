"""Actual official SDK acquisition of saved source slots and guarded silent shot assembly."""
import asyncio,json,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from mcp_read_store import ReadFault,SUFFIX,snapshot_revision
from mcp_shot_assembly import ApprovedShotSequenceStore
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,SECRET,project,stdio_client,write

CATALOG='list_shot_sources'
PREVIEW='preview_shot_sequence'
APPLY='apply_approved_shot_sequence_copy'
FLAG='--enable-shot-sequence-preview'


def cli(root,request):
    return parameters(root,'--approve-shot-sequence-copy',request['project_id'],request['track_id'],
        str(request['destination_start_frame']),request['expected_revision'],json.dumps(request['shots']))


async def preview_apply(root,req):
    async with stdio_client(cli(root,req)) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=10) as client:
            await client.initialize()
            a=await client.call_tool(PREVIEW,req);b=await client.call_tool(APPLY,req)
            if a.is_error or b.is_error:raise RuntimeError(f'{a} {b}')
            assert a.structured_content['shots']==b.structured_content['shots']
            return b.structured_content


class ShotAssemblyQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects';self.folder.mkdir(mode=0o700)
        self.doc=project('fixture')
        self.doc['tracks'][0]['locked']=False
        self.doc['tracks'].append({'id':'v2','type':'visual'})
        self.doc['clips']=[self.doc['clips'][0]|{'start':4,'duration':1,'sourceIn':0,'trackId':'v2'}]
        a=self.doc['assets'][0]|{'id':'logical-secret-source-one','duration':2,
           'hasAudio':False,'reverseSource':{'fps':30,'frames':60},'width':320,'height':180}
        self.doc['clips'][0]['assetId']=a['id']
        self.doc['assets']=[a,a|{'id':'logical-secret-with-audio','hasAudio':True},
            a|{'id':'logical-secret-unused-source','reverseSource':{'fps':30,'frames':60}},
            a|{'id':'logical-secret-different-fps','reverseSource':{'fps':25,'frames':50}}]
        self.file=write(self.folder,'fixture',self.doc);self.original=self.file.read_bytes()
        self.req={'project_id':'fixture','track_id':'v1','destination_start_frame':6,
                  'shots':[{'source_slot':3,'source_in_frame':18,'source_out_frame_exclusive':30},
                           {'source_slot':1,'source_in_frame':7,'source_out_frame_exclusive':17}],
                  'expected_revision':snapshot_revision(self.doc)}

    def test_exact_sdk_plan_unused_sources_and_approval(self):
        async def run():
            async with stdio_client(parameters(self.root,FLAG)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    self.assertNotIn(APPLY,{t.name for t in (await c.list_tools()).tools})
                    meta={k:v for k,v in self.req.items() if k in ('project_id','expected_revision')}
                    async def good(tool,payload):
                        r=await c.call_tool(tool,payload)
                        self.assertFalse(r.is_error,r)
                        for value in ('logical-secret',SECRET,PRIVATE_PATH,str(self.root)):
                            self.assertNotIn(value,r.model_dump_json())
                        return r.structured_content
                    first=await good(CATALOG,meta|{'limit':1})
                    second=await good(CATALOG,meta|{'limit':1,'offset':first['nextOffset']})
                    self.assertEqual([first['sources'][0]['sourceSlot'],second['sources'][0]['sourceSlot']],[1,3])
                    self.assertIsNone(second['nextOffset'])
                    self.assertFalse(first['filesVerified'])
                    before=await good(PREVIEW,self.req)
                    self.assertEqual([(r['timelineInFrame'],r['timelineOutFrameExclusive']) for r in before['shots']],[(6,18),(18,28)])
                    self.assertEqual(before['plannedDurationFrames'],150)
                    for alt,code in (
                        ({'destination_start_frame':119},'SHOT_PROGRAM_INTERVAL_OCCUPIED'),
                        ({'track_id':'a1'},'SHOT_TARGET_NOT_VISUAL'),
                        ({'shots':[self.req['shots'][0]|{'source_slot':2}]},'SHOT_STEP_REJECTED:1:SOURCE_NOT_ELIGIBLE'),
                        ({'shots':[self.req['shots'][0]|{'source_slot':4}]},'SHOT_STEP_REJECTED:1:SOURCE_NOT_ELIGIBLE'),
                        ({'shots':[self.req['shots'][0]|{'source_out_frame_exclusive':61}]},'SHOT_STEP_REJECTED:1:SOURCE_RANGE_INVALID')):
                        r=await c.call_tool(PREVIEW,self.req|alt)
                        self.assertTrue(r.is_error,r)
                        self.assertIn(code,r.model_dump_json())
            async with stdio_client(cli(self.root,self.req)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    async def reject(change,code):
                        r=await c.call_tool(APPLY,self.req|change)
                        self.assertTrue(r.is_error,r);self.assertIn(code,r.model_dump_json())
                    await reject({'shots':list(reversed(self.req['shots']))},'SHOT_SEQUENCE_NOT_APPROVED')
                    await reject({'path':PRIVATE_PATH},'INVALID_SHOT_SEQUENCE_ARGUMENTS')
                    await reject({'destination_start_frame':True},'INVALID_SHOT_SEQUENCE_ARGUMENTS')
                    self.file.write_text(json.dumps(self.doc|{'name':'different saved revision'}))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.original)
                    reply=await c.call_tool(APPLY,self.req)
                    self.assertFalse(reply.is_error,reply)
                    self.assertNotIn('logical-secret',reply.model_dump_json())
                    result=reply.structured_content
                    self.assertEqual(result['shots'],before['shots'])
                    dest=self.folder/(result['projectId']+SUFFIX)
                    actual=json.loads(dest.read_bytes())
                    expected=json.loads(self.original)
                    expected['id']=result['projectId']
                    for new,row in zip(result['createdClipIds'],before['shots']):
                        expected['clips'].append({'id':new,'kind':'video','trackId':'v1',
                          'assetId':self.doc['assets'][row['sourceSlot']-1]['id'],'start':row['timelineInFrame']/30,
                          'duration':(row['timelineOutFrameExclusive']-row['timelineInFrame'])/30,
                          'sourceIn':row['sourceInFrame']/30})
                    self.assertEqual(actual,expected)
                    self.assertEqual(result['revision'],snapshot_revision(actual))
                    await reject({},'APPROVAL_ALREADY_USED')
            self.assertCountEqual(self.folder.iterdir(),[self.file,dest])
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.original)

    def test_failed_second_shot_and_conflicts_leave_directory_unchanged(self):
        invalid=self.req|{'shots':[self.req['shots'][0],self.req['shots'][1]|{'source_out_frame_exclusive':61}]}
        store=ApprovedShotSequenceStore(self.root,**invalid)
        self.addCleanup(store.close)
        with self.assertRaisesRegex(ReadFault,'^SHOT_STEP_REJECTED:2:SOURCE_RANGE_INVALID$'):
            store.apply_approved_shot_sequence_copy(**invalid)
        self.assertEqual(list(self.folder.iterdir()),[self.file])
        store=ApprovedShotSequenceStore(self.root,**self.req)
        self.addCleanup(store.close)
        conflict=self.folder/('a'*32+SUFFIX)
        conflict.write_bytes(b'preserved copy')
        with patch('mcp_shot_assembly.uuid4',side_effect=[SimpleNamespace(hex=ch*32) for ch in 'abc']), \
             patch('mcp_split_copy_store.uuid4',return_value=SimpleNamespace(hex='d'*32)):
            with self.assertRaisesRegex(ReadFault,'^COPY_NAME_CONFLICT$'):
                store.apply_approved_shot_sequence_copy(**self.req)
        self.assertCountEqual(self.folder.iterdir(),[self.file,conflict])
        self.assertEqual(conflict.read_bytes(),b'preserved copy')
        self.assertEqual(self.file.read_bytes(),self.original)


if __name__=='__main__':
    if len(sys.argv)==5 and sys.argv[1]=='--browser-bridge':
        root,ident,shots=Path(sys.argv[2]),sys.argv[3],json.loads(sys.argv[4])
        p=json.loads((root/'projects'/(ident+SUFFIX)).read_bytes())
        req={'project_id':ident,'track_id':'v1','destination_start_frame':3,
             'shots':shots,'expected_revision':snapshot_revision(p)}
        print(json.dumps(asyncio.run(preview_apply(root,req))))
    else:unittest.main()
