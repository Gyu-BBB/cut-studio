"""CUT-19 exact approved independent source insertion over official stdio."""
import asyncio,json,sys,tempfile,unittest
from pathlib import Path

from mcp_read_store import SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,project,stdio_client,write

PRE='preview_three_point_insert'
APPLY='apply_approved_three_point_insert_copy'


def request(doc,slot=2):
    return {'project_id':doc['id'],'track_id':'v1','source_slot':slot,
            'marks':{'source_in_frame':None,'source_out_frame_exclusive':12,
                     'sequence_in_frame':12,'sequence_out_frame_exclusive':18},
            'expected_revision':snapshot_revision(doc)}


def cli(root,req):
    return parameters(root,'--approve-three-point-insert-copy',req['project_id'],req['track_id'],
                      str(req['source_slot']),json.dumps(req['marks']),req['expected_revision'])


async def approved(root,req):
    async with stdio_client(cli(root,req)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as c:
            await c.initialize()
            prev=await c.call_tool(PRE,req);out=await c.call_tool(APPLY,req)
            if prev.is_error or out.is_error:raise RuntimeError(f'{prev} {out}')
            for key in ('inserted','shifted','shiftByFrames'):
                assert prev.structured_content[key]==out.structured_content[key]
            return out.structured_content


class ThreePointInsertQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.projects=self.root/'projects';self.projects.mkdir(mode=0o700)
        self.doc=project('fixture')
        self.doc['tracks'][0]['locked']=False
        self.doc['assets'].append({'id':'private-source','type':'video','duration':3,'width':160,'height':90,
                                   'hasAudio':False,'reverseSource':{'fps':30,'frames':90}})
        base=self.doc['clips'][0]|{'start':0,'duration':.4}
        self.doc['clips']=[base, base|{'id':'tail','start':.4},self.doc['clips'][-1]]
        self.file=write(self.projects,'fixture',self.doc);self.before=self.file.read_bytes()

    def test_exact_scope_preserves_original_and_irrelevant_clips(self):
        async def run():
            req=request(self.doc)
            async with stdio_client(cli(self.root,req)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    async def reject(edit,code):
                        out=await c.call_tool(APPLY,req|edit)
                        self.assertTrue(out.is_error,out);self.assertIn(code,out.model_dump_json())
                    await reject({'marks':req['marks']|{'sequence_in_frame':13}},'THREE_POINT_INSERT_NOT_APPROVED')
                    await reject({'track_id':'a1'},'THREE_POINT_INSERT_NOT_APPROVED')
                    await reject({'source_slot':1},'THREE_POINT_INSERT_NOT_APPROVED')
                    await reject({'marks':req['marks']|{'path':'private-path'}},'INVALID_THREE_POINT_INSERT_ARGUMENTS')
                    # The same resolved geometry with a different missing mark
                    # is a different operator approval.
                    await reject({'marks':req['marks']|{'source_in_frame':6,'sequence_out_frame_exclusive':None}},
                                 'THREE_POINT_INSERT_NOT_APPROVED')
                    self.file.write_text(json.dumps(self.doc|{'name':'changed'}))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.before)
                    pre=await c.call_tool(PRE,req);out=await c.call_tool(APPLY,req)
                    self.assertFalse(pre.is_error,pre);self.assertFalse(out.is_error,out)
                    self.assertNotIn('private-source',pre.model_dump_json()+out.model_dump_json())
                    item=out.structured_content
                    self.assertEqual(item['computedMark'],'source_in_frame')
                    self.assertEqual(item['inserted'],{'sourceSlot':2,'sourceInFrame':6,'sourceOutFrameExclusive':12,
                                                       'timelineInFrame':12,'timelineOutFrameExclusive':18})
                    self.assertEqual(item['shifted'],[{'clipId':'tail','fromFrame':12,'toFrame':18,
                        'endFrameExclusive':30,'sourceInFrame':30,'sourceOutFrameExclusive':42}])
                    expected=json.loads(self.before);expected['id']=item['projectId']
                    expected['clips'][1]['start']=.6
                    expected['clips'].append({'id':item['createdClipId'],'kind':'video','assetId':'private-source',
                        'trackId':'v1','start':.4,'duration':.2,'sourceIn':.2})
                    saved=json.loads((self.projects/(item['projectId']+SUFFIX)).read_bytes())
                    self.assertEqual(saved,expected)
                    await reject({},'APPROVAL_ALREADY_USED')
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.before)
        self.assertEqual(len(list(self.projects.iterdir())),2)

    def test_fail_closed_preview_and_unsafe_later_edit_not_published(self):
        async def run():
            async with stdio_client(parameters(self.root,'--enable-three-point-insert-preview')) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    tools={t.name:t for t in (await c.list_tools()).tools}
                    self.assertNotIn(APPLY,tools);self.assertTrue(tools[PRE].annotations.read_only_hint)
                    async def reject(doc,code,**edit):
                        self.file.write_text(json.dumps(doc))
                        out=await c.call_tool(PRE,request(doc)|edit)
                        self.assertTrue(out.is_error,out);self.assertIn(code,out.model_dump_json())
                    known={'source_in_frame':6,'source_out_frame_exclusive':12,
                           'sequence_in_frame':12,'sequence_out_frame_exclusive':18}
                    for omitted in known:
                        solved=await c.call_tool(PRE,request(self.doc)|{'marks':known|{omitted:None}})
                        self.assertFalse(solved.is_error,solved)
                        self.assertEqual(solved.structured_content['computedMark'],omitted)
                        self.assertEqual(solved.structured_content['inserted'],
                            {'sourceSlot':2,'sourceInFrame':6,'sourceOutFrameExclusive':12,
                             'timelineInFrame':12,'timelineOutFrameExclusive':18})
                    await reject(self.doc,'THREE_POINT_NEEDS_EXACTLY_THREE',marks=known)
                    await reject(self.doc,'THREE_POINT_NEEDS_EXACTLY_THREE',
                                 marks=known|{'source_in_frame':None,'sequence_in_frame':None})
                    await reject(self.doc,'THREE_POINT_WINDOW_INVALID',
                                 marks=known|{'source_in_frame':None,'source_out_frame_exclusive':4})
                    await reject(self.doc,'INSERT_REQUIRES_BOUNDARY',
                                 marks=known|{'sequence_in_frame':11,'sequence_out_frame_exclusive':None})
                    await reject(self.doc,'INSERT_TARGET_NOT_ORDINARY_VISUAL',track_id='a1')
                    await reject(self.doc,'INSERT_SOURCE_NOT_ELIGIBLE',source_slot=1)
                    await reject(self.doc,'INSERT_SOURCE_RANGE_INVALID',
                                 marks=known|{'source_out_frame_exclusive':91,'sequence_out_frame_exclusive':None})
                    for field,idx,patch,code in (
                        ('tracks',0,{'locked':True},'TRACK_LOCKED'),
                        ('clips',1,{'start':.3},'INSERT_TARGET_OVERLAP'),
                        ('clips',1,{'avPeerId':'clip-audio'},'LINKED_MEDIA'),
                        ('clips',1,{'transition':{'fromId':'clip-video'}},'TRANSITION_UNSUPPORTED'),
                        ('clips',1,{'trackMatte':{'track':'v1'}},'INSERT_MATTE_DEPENDENCY')):
                        doc=json.loads(self.before);doc[field][idx].update(patch)
                        await reject(doc,code)
            doc=json.loads(self.before);doc['clips'][1]['avPeerId']='clip-audio'
            self.file.write_text(json.dumps(doc))
            req=request(doc)
            async with stdio_client(cli(self.root,req)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    out=await c.call_tool(APPLY,req)
                    self.assertTrue(out.is_error,out);self.assertIn('LINKED_MEDIA',out.model_dump_json())
        asyncio.run(run())
        self.assertEqual(list(self.projects.iterdir()),[self.file])


if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--browser-bridge':
        root,ident=Path(sys.argv[2]),sys.argv[3]
        doc=json.loads((root/'projects'/(ident+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(approved(root,request(doc)))))
    else:unittest.main()
