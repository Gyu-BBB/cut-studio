"""Exact native fixed speed or freeze accessed over the pinned official SDK."""
import asyncio,json,sys,tempfile,unittest
from pathlib import Path

from mcp_read_store import SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,SECRET,project,stdio_client,write

PRE='preview_video_clip_retime'
APPLY='apply_approved_video_clip_retime_copy'
FLAG='--enable-video-clip-retime-preview'


def cli(root,req):
    return parameters(root,'--approve-video-clip-retime-copy',req['project_id'],req['clip_id'],req['track_id'],
                      req['expected_revision'],json.dumps(req['setting']))


async def approved(root,req):
    async with stdio_client(cli(root,req)) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=10) as c:
            await c.initialize()
            prev=await c.call_tool(PRE,req);after=await c.call_tool(APPLY,req)
            if prev.is_error or after.is_error:raise RuntimeError(f'{prev} {after}')
            for key in ('mode','timelineInFrame','timelineOutFrameExclusive','sourceInFrame','readInFrame','readOutFrameExclusive','audioPolicy'):
                assert prev.structured_content[key]==after.structured_content[key]
            return after.structured_content


class RetimeQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.projects=self.root/'projects';self.projects.mkdir(mode=0o700)
        self.doc=project('fixture')
        self.doc['tracks'][0]['locked']=False
        self.doc['assets'][0].update(reverseSource={'fps':30,'frames':90},width=320,height=180,hasAudio=True)
        self.doc['clips']=[self.doc['clips'][0]|{'start':0,'duration':1.5,'sourceIn':1}]
        self.file=write(self.projects,'fixture',self.doc);self.before=self.file.read_bytes()
        self.req={'project_id':'fixture','clip_id':'clip-video','track_id':'v1',
                  'expected_revision':snapshot_revision(self.doc)}

    def test_sdk_exact_speed_freeze_geometry_and_wrong_approvals(self):
        async def run():
            async with stdio_client(parameters(self.root,FLAG)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    tools={t.name:t for t in (await c.list_tools()).tools}
                    self.assertTrue(tools[PRE].annotations.read_only_hint)
                    self.assertNotIn(APPLY,tools)
                    for setting,code in (({'mode':'speed','rate_percent':200},'RETIME_SOURCE_RANGE_INVALID'),
                        ({'mode':'speed','rate_percent':125.0},'INVALID_CLIP_RETIME_ARGUMENTS'),
                        ({'mode':'speed','rate_percent':130},'INVALID_CLIP_RETIME_ARGUMENTS'),
                        ({'mode':'freeze','timeline_frame':45},'RETIME_FREEZE_OUTSIDE_CLIP')):
                        r=await c.call_tool(PRE,self.req|{'setting':setting})
                        self.assertTrue(r.is_error,r);self.assertIn(code,r.model_dump_json())
            req=self.req|{'setting':{'mode':'speed','rate_percent':125}}
            async with stdio_client(cli(self.root,req)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    async def reject(change,code):
                        r=await c.call_tool(APPLY,req|change)
                        self.assertTrue(r.is_error,r);self.assertIn(code,r.model_dump_json())
                    await reject({'setting':{'mode':'freeze','timeline_frame':5}},'CLIP_RETIME_NOT_APPROVED')
                    await reject({'track_id':'a1'},'CLIP_RETIME_NOT_APPROVED')
                    await reject({'setting':{'mode':'speed','rate_percent':125,'path':PRIVATE_PATH}},'INVALID_CLIP_RETIME_ARGUMENTS')
                    self.file.write_text(json.dumps(self.doc|{'name':'changed saved revision'}))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.before)
                    speed=await c.call_tool(APPLY,req);self.assertFalse(speed.is_error,speed)
                    for value in (PRIVATE_PATH,SECRET,str(self.root),'synthetic-asset'):
                        self.assertNotIn(value,speed.model_dump_json())
                    data=speed.structured_content
                    self.assertEqual((data['ratePercent'],data['readInFrame'],data['readOutFrameExclusive'],data['audioPolicy']),
                                     (125,30,87,'native_tempo'))
                    native=json.loads((self.projects/(data['projectId']+SUFFIX)).read_bytes())
                    expected=json.loads(self.before);expected['id']=data['projectId'];expected['clips'][0]['ratePercent']=125
                    self.assertEqual(native,expected)
                    await reject({},'APPROVAL_ALREADY_USED')
            freeze=await approved(self.root,self.req|{'setting':{'mode':'freeze','timeline_frame':9}})
            self.assertEqual((freeze['freezeSourceFrame'],freeze['readOutFrameExclusive'],freeze['audioPolicy']),(39,40,'silent'))
            native=json.loads((self.projects/(freeze['projectId']+SUFFIX)).read_bytes())
            expected=json.loads(self.before);expected['id']=freeze['projectId'];expected['clips'][0]['freezeAt']=39/30
            self.assertEqual(native,expected)
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.before)

    def test_complex_and_unknown_clock_stay_unmodified(self):
        async def run():
            async with stdio_client(parameters(self.root,FLAG)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    for change,code in (({'freezeAt':1},'RETIME_UNSUPPORTED'),
                                        ({'audioFadeIn':.2},'RETIME_COMPOSITE_UNSUPPORTED'),
                                        ({'avPeerId':'private-link'},'LINKED_MEDIA')):
                        self.doc['clips'][0].update(change)
                        self.file.write_text(json.dumps(self.doc))
                        req=self.req|{'expected_revision':snapshot_revision(self.doc),'setting':{'mode':'freeze','timeline_frame':9}}
                        bad=await c.call_tool(PRE,req)
                        self.assertTrue(bad.is_error,bad);self.assertIn(code,bad.model_dump_json())
                        self.doc['clips'][0].pop(next(iter(change)))
                    self.doc['assets'][0]['reverseSource']['fps']=25
                    self.file.write_text(json.dumps(self.doc))
                    r=await c.call_tool(PRE,req|{'expected_revision':snapshot_revision(self.doc)})
                    self.assertTrue(r.is_error,r);self.assertIn('RETIME_SAVED_CLOCK_UNAVAILABLE',r.model_dump_json())
            self.file.write_bytes(self.before)
        asyncio.run(run())
        self.assertEqual(list(self.projects.iterdir()),[self.file])


if __name__=='__main__':
    if len(sys.argv)==5 and sys.argv[1]=='--browser-bridge':
        root,ident,setting=Path(sys.argv[2]),sys.argv[3],json.loads(sys.argv[4])
        p=json.loads((root/'projects'/(ident+SUFFIX)).read_bytes())
        req={'project_id':ident,'clip_id':'video','track_id':'v1','setting':setting,'expected_revision':snapshot_revision(p)}
        print(json.dumps(asyncio.run(approved(root,req))))
    else:unittest.main()
