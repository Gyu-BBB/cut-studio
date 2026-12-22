"""CUT-03 bounded MCP move: true SDK, private copy, immutable original."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest

from mcp_read_store import SUFFIX, snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, project, stdio_client, write

PRE='preview_cross_track_move'
APPLY='apply_approved_cross_track_move_copy'


def request(doc,frame=9):
    return {'project_id':doc['id'],'clip_id':'clip-video','source_track_id':'v1',
            'target_track_id':'v2','target_start_frame':frame,'expected_revision':snapshot_revision(doc)}


def cli(root,req):
    args=[str(req[key]) for key in ('project_id','clip_id','source_track_id','target_track_id','target_start_frame','expected_revision')]
    return parameters(root,'--approve-cross-track-move-copy',*args)


async def approved(root,req):
    async with stdio_client(cli(root,req)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as c:
            await c.initialize()
            p=await c.call_tool(PRE,req)
            out=await c.call_tool(APPLY,req)
            if p.is_error or out.is_error:raise RuntimeError(f'{p} {out}')
            return p.structured_content,out.structured_content


class CrossTrackMoveQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.projects=self.root/'projects'
        self.projects.mkdir(mode=0o700)
        self.doc=project('fixture')
        self.doc['tracks'][0]['locked']=False
        self.doc['tracks'].append({'id':'v2','type':'visual'})
        self.file=write(self.projects,'fixture',self.doc)
        self.before=self.file.read_bytes()

    def test_exact_copy_then_no_reuse(self):
        async def run():
            req=request(self.doc)
            async with stdio_client(cli(self.root,req)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    async def reject(overrides,code):
                        a=await c.call_tool(APPLY,req|overrides)
                        self.assertTrue(a.is_error,a)
                        self.assertIn(code,a.model_dump_json())
                    await reject({'target_start_frame':3},'CROSS_TRACK_NOT_APPROVED')
                    await reject({'target_start_frame':9.0},'INVALID_CROSS_TRACK_ARGUMENTS')
                    await reject({'source_track_id':'a1'},'CROSS_TRACK_NOT_APPROVED')
                    await reject({'target_track_id':'a1'},'CROSS_TRACK_NOT_APPROVED')
                    self.file.write_text(json.dumps(self.doc|{'name':'changed'}))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.before)
                    p=await c.call_tool(PRE,req)
                    out=await c.call_tool(APPLY,req)
                    self.assertFalse(p.is_error,p)
                    self.assertFalse(out.is_error,out)
                    self.assertNotIn('synthetic-asset',p.model_dump_json()+out.model_dump_json())
                    a,b=p.structured_content,out.structured_content
                    for key in ('sourceInFrame','sourceOutFrameExclusive','targetStartFrame','targetEndFrameExclusive','targetTrackId'):
                        self.assertEqual(a[key],b[key])
                    self.assertEqual((a['targetStartFrame'],a['targetEndFrameExclusive'],a['sourceInFrame'],a['sourceOutFrameExclusive']),(9,24,30,45))
                    expected=json.loads(self.before)
                    expected['id']=b['projectId']
                    expected['clips'][0].update(trackId='v2',start=.3)
                    actual=json.loads((self.projects/(b['projectId']+SUFFIX)).read_bytes())
                    self.assertEqual(actual,expected)
                    await reject({},'APPROVAL_ALREADY_USED')
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.before)
        self.assertEqual(len(list(self.projects.iterdir())),2)

    def test_closed_placements_and_native_guards(self):
        async def run():
            async with stdio_client(parameters(self.root,'--enable-cross-track-move-preview')) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    tools={t.name:t for t in (await c.list_tools()).tools}
                    self.assertNotIn(APPLY,tools)
                    self.assertTrue(tools[PRE].annotations.read_only_hint)
                    async def probe(doc,code=None,**kwargs):
                        self.file.write_text(json.dumps(doc))
                        result=await c.call_tool(PRE,request(doc)|kwargs)
                        self.assertEqual(result.is_error,bool(code),result)
                        if code:self.assertIn(code,result.model_dump_json())
                        return result.structured_content
                    await probe(self.doc,'CROSS_TRACK_KIND_MISMATCH',target_track_id='a1')
                    await probe(self.doc,'CROSS_TRACK_DISTINCT_REQUIRED',target_track_id='v1')
                    await probe(self.doc,'CROSS_TRACK_SOURCE_MISMATCH',source_track_id='other')
                    await probe(self.doc,target_start_frame=0)
                    for index,patch,error in ((0,{'locked':True},'TRACK_LOCKED'),(2,{'locked':True},'TRACK_LOCKED'),
                            (2,{'role':'caption'},'CROSS_TRACK_SPECIAL_ROLE'),(2,{'audioGainDb':3},'CROSS_TRACK_MIXER_MISMATCH')):
                        data=json.loads(self.before)
                        data['tracks'][index].update(patch)
                        await probe(data,error)
                    for patch,error in (({'avPeerId':'clip-audio'},'LINKED_MEDIA'),
                            ({'transition':{'fromId':'clip-title'}},'TRANSITION_UNSUPPORTED'),
                            ({'trackMatte':{'track':'v2'}},'CROSS_TRACK_MATTE_DEPENDENCY')):
                        data=json.loads(self.before)
                        data['clips'][0].update(patch)
                        await probe(data,error)
                    data=json.loads(self.before)
                    data['clips'].append({'id':'block','kind':'text','trackId':'v2','start':.5,'duration':.2})
                    await probe(data,'CROSS_TRACK_OVERLAP')
                    await probe(data,target_start_frame=21)
                    data=json.loads(self.before)
                    data['tracks'][1]['muted']=False
                    data['tracks'].append({'id':'a2','type':'audio'})
                    data['assets'].append({'id':'audio-fixture','type':'audio','duration':4})
                    data['clips'][2]['assetId']='audio-fixture'
                    plan=await probe(data,clip_id='clip-audio',source_track_id='a1',target_track_id='a2')
                    self.assertEqual(plan['clipKind'],'audio')
            self.file.write_bytes(self.before)
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.before)
        self.assertEqual(len(list(self.projects.iterdir())),1)


if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--browser-bridge':
        root,ident=Path(sys.argv[2]),sys.argv[3]
        doc=json.loads((root/'projects'/(ident+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(approved(root,request(doc)))[1]))
    else:
        unittest.main()
