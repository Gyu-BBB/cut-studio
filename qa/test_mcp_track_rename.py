"""CUT-12: exact native rename, redacted outcomes and UTF-16 input bounds."""
import asyncio,json,sys,tempfile,unittest
from pathlib import Path
from mcp_read_store import SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,project,stdio_client,write

PRE='preview_track_rename'
APPLY='apply_approved_track_rename_copy'
NEW='메인 영상 🎬'
OLD='private-original-label'


def request(doc,label=NEW):
    return {'project_id':doc['id'],'track_id':'v1','label':label,'expected_revision':snapshot_revision(doc)}


def cli(root,req):
    return parameters(root,'--approve-track-rename-copy',req['project_id'],req['track_id'],
                      req['expected_revision'],json.dumps(req['label']))


async def approved(root,req):
    async with stdio_client(cli(root,req)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as c:
            await c.initialize()
            p=await c.call_tool(PRE,req);out=await c.call_tool(APPLY,req)
            if p.is_error or out.is_error:raise RuntimeError(f'{p} {out}')
            for token in (OLD,NEW,str(root)):
                assert token not in p.model_dump_json()+out.model_dump_json()
            return out.structured_content


class TrackRenameQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.projects=self.root/'projects';self.projects.mkdir(mode=0o700)
        self.doc=project('fixture')
        self.doc['tracks'][0]['name']=OLD
        self.file=write(self.projects,'fixture',self.doc);self.before=self.file.read_bytes()

    def test_exact_approval_no_visible_labels_and_locked_state_preserved(self):
        async def run():
            req=request(self.doc)
            async with stdio_client(cli(self.root,req)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    async def reject(edit,code):
                        out=await c.call_tool(APPLY,req|edit)
                        self.assertTrue(out.is_error,out);self.assertIn(code,out.model_dump_json())
                        for token in (OLD,NEW,str(self.root)):self.assertNotIn(token,out.model_dump_json())
                    await reject({'label':OLD},'TRACK_RENAME_NOT_APPROVED')
                    await reject({'track_id':'a1'},'TRACK_RENAME_NOT_APPROVED')
                    await reject({'path':'ignored-secret'},'INVALID_TRACK_RENAME_ARGUMENTS')
                    self.file.write_text(json.dumps(self.doc|{'name':'changed'}))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.before)
                    pre=await c.call_tool(PRE,req);out=await c.call_tool(APPLY,req)
                    self.assertFalse(pre.is_error,pre);self.assertFalse(out.is_error,out)
                    for token in (OLD,NEW,str(self.root)):self.assertNotIn(token,pre.model_dump_json()+out.model_dump_json())
                    item=out.structured_content
                    await reject({},'APPROVAL_ALREADY_USED')
            actual=json.loads((self.projects/(item['projectId']+SUFFIX)).read_bytes())
            expected=json.loads(self.before);expected['id']=actual['id'];expected['tracks'][0]['name']=NEW
            self.assertEqual(actual,expected)
            self.assertTrue(actual['tracks'][0]['locked'])
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.before)
        self.assertEqual(len(list(self.projects.iterdir())),2)

    def test_preview_no_saved_label_or_equality_leak_strict_utf16(self):
        async def run():
            async with stdio_client(parameters(self.root,'--enable-track-rename-preview')) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    tools={t.name:t for t in (await c.list_tools()).tools}
                    self.assertNotIn(APPLY,tools);self.assertTrue(tools[PRE].annotations.read_only_hint)
                    same=await c.call_tool(PRE,request(self.doc,OLD))
                    new=await c.call_tool(PRE,request(self.doc,NEW))
                    self.assertFalse(same.is_error,same);self.assertFalse(new.is_error,new)
                    self.assertEqual(same.model_dump(),new.model_dump())
                    for label,valid in (('🎬'*40,True),('한'*80,True),('🎬'*41,False),('한'*81,False),
                        (' a',False),('a ',False),('a\tb',False),('a\nb',False),('a\u202eb',False),
                        ('a\u2028b',False),('',False),('a\u0000b',False)):
                        out=await c.call_tool(PRE,request(self.doc,label))
                        self.assertEqual(out.is_error,not valid,out)
            req=request(self.doc,OLD)
            async with stdio_client(cli(self.root,req)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    out=await c.call_tool(APPLY,req)
                    self.assertTrue(out.is_error,out);self.assertIn('TRACK_RENAME_NO_CHANGE',out.model_dump_json())
                    self.assertNotIn(OLD,out.model_dump_json())
        asyncio.run(run())
        self.assertEqual(list(self.projects.iterdir()),[self.file])
        self.assertEqual(self.file.read_bytes(),self.before)


if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--browser-bridge':
        root,ident=Path(sys.argv[2]),sys.argv[3]
        doc=json.loads((root/'projects'/(ident+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(approved(root,request(doc)))))
    else:unittest.main()
