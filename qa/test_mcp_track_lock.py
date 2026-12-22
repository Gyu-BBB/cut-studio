"""CUT-12 track editor lock/unlock through real official MCP SDK."""
import asyncio,json,sys,tempfile,unittest
from pathlib import Path

from mcp_read_store import SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,project,stdio_client,write

PRE='preview_track_lock'
APPLY='apply_approved_track_lock_copy'


def request(doc,locked):
    return {'project_id':doc['id'],'track_id':'v1','locked':locked,'expected_revision':snapshot_revision(doc)}


def cli(root,req):
    return parameters(root,'--approve-track-lock-copy',req['project_id'],req['track_id'],
                      'true' if req['locked'] else 'false',req['expected_revision'])


async def approved(root,req):
    async with stdio_client(cli(root,req)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as c:
            await c.initialize()
            p=await c.call_tool(PRE,req)
            out=await c.call_tool(APPLY,req)
            if p.is_error or out.is_error:raise RuntimeError(f'{p} {out}')
            for k in ('beforeLocked','targetLocked','trackKind','trackId'):
                assert p.structured_content[k]==out.structured_content[k]
            return out.structured_content


class TrackLockQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.projects=self.root/'projects';self.projects.mkdir(mode=0o700)
        self.doc=project('fixture')
        self.doc['tracks'][0].pop('locked',None)
        self.doc['tracks'][0]['name']='PRIVATE_TRACK_NAME'
        self.file=write(self.projects,'fixture',self.doc);self.before=self.file.read_bytes()

    def test_copy_exact_scope_then_locked_and_unlocked_editor_behavior(self):
        async def run():
            req=request(self.doc,True)
            async with stdio_client(cli(self.root,req)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    async def reject(change,code):
                        out=await c.call_tool(APPLY,req|change)
                        self.assertTrue(out.is_error,out);self.assertIn(code,out.model_dump_json())
                    await reject({'locked':False},'TRACK_LOCK_NOT_APPROVED')
                    await reject({'locked':1},'INVALID_TRACK_LOCK')
                    await reject({'track_id':'a1'},'TRACK_LOCK_NOT_APPROVED')
                    await reject({'path':'new-local-path'},'INVALID_TRACK_LOCK')
                    self.file.write_text(json.dumps(self.doc|{'name':'changed'}))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.before)
                    before=await c.call_tool(PRE,req)
                    out=await c.call_tool(APPLY,req)
                    self.assertFalse(before.is_error,before);self.assertFalse(out.is_error,out)
                    self.assertNotIn('PRIVATE_TRACK_NAME',out.model_dump_json()+before.model_dump_json())
                    await reject({},'APPROVAL_ALREADY_USED')
                    item=out.structured_content
                    self.assertEqual((item['beforeLocked'],item['targetLocked']),(False,True))
            saved=self.projects/(item['projectId']+SUFFIX)
            locked_bytes=saved.read_bytes()
            copy=json.loads(locked_bytes)
            expected=json.loads(self.before);expected['id']=copy['id'];expected['tracks'][0]['locked']=True
            self.assertEqual(copy,expected)
            un=await approved(self.root,request(copy,False))
            other=json.loads((self.projects/(un['projectId']+SUFFIX)).read_bytes())
            expected['id']=other['id'];expected['tracks'][0]['locked']=False
            self.assertEqual(other,expected)
            async with stdio_client(parameters(self.root)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    for doc,is_locked in ((copy,True),(other,False)):
                        out=await c.call_tool('preview_trim',{'project_id':doc['id'],'clip_id':'clip-video',
                            'start_frame':3,'end_frame_exclusive':12,'expected_revision':snapshot_revision(doc)})
                        self.assertEqual(out.is_error,is_locked,out)
                        if is_locked:self.assertIn('TRACK_LOCKED',out.model_dump_json())
            self.assertEqual(saved.read_bytes(),locked_bytes)
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.before)
        self.assertEqual(len(list(self.projects.iterdir())),3)

    def test_preview_only_noop_and_unknown(self):
        async def run():
            async with stdio_client(parameters(self.root,'--enable-track-lock-preview')) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    tools={t.name:t for t in (await c.list_tools()).tools}
                    self.assertNotIn(APPLY,tools);self.assertTrue(tools[PRE].annotations.read_only_hint)
                    req=request(self.doc,False)
                    for edit,code in (({},'TRACK_LOCK_NO_CHANGE'),({'track_id':'missing'},'TRACK_UNAVAILABLE')):
                        out=await c.call_tool(PRE,req|edit)
                        self.assertTrue(out.is_error,out);self.assertIn(code,out.model_dump_json())
        asyncio.run(run())
        self.assertEqual(list(self.projects.iterdir()),[self.file])


if __name__=='__main__':
    if len(sys.argv)==5 and sys.argv[1]=='--browser-bridge':
        root,ident,state=Path(sys.argv[2]),sys.argv[3],sys.argv[4]
        doc=json.loads((root/'projects'/(ident+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(approved(root,request(doc,state=='true')))))
    else:unittest.main()
