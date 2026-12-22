"""PRJ-03 official SDK native autosave restoration, exact two-revision scope."""
import asyncio,json,sys,tempfile,unittest
from pathlib import Path
from mcp_read_store import SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,project,stdio_client,write

PRE='preview_native_recovery'
APPLY='apply_approved_native_recovery_copy'


def request(doc,draft,slot):
    return {'project_id':doc['id'],'slot':slot,'expected_revision':snapshot_revision(doc),
            'draft_revision':snapshot_revision(draft)}


def cli(root,req):
    return parameters(root,'--approve-native-recovery-copy',*(req[k] for k in
                      ('project_id','slot','expected_revision','draft_revision')))


async def approved(root,req):
    async with stdio_client(cli(root,req)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as c:
            await c.initialize()
            p=await c.call_tool(PRE,req);out=await c.call_tool(APPLY,req)
            if p.is_error or out.is_error:raise RuntimeError(f'{p} {out}')
            for key in ('draftRevision','durationFrames','clipCount','trackCount'):
                assert p.structured_content[key]==out.structured_content[key]
            return out.structured_content


class NativeRecoveryQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name in ('projects','media','recovery'):(self.root/name).mkdir(mode=0o700)
        self.project=self.root/'projects'
        p=project('fixture')
        self.doc={k:p[k] for k in ('id','version','width','height','fps','tracks','assets','markers','name')}
        self.doc['tracks']=[self.doc['tracks'][0]|{'locked':False}]
        self.doc['exportRange']={}
        self.doc['clips']=p['clips'][:1]
        self.doc['assets'][0].update(hasAudio=True,width=160,height=90)
        aid=self.doc['assets'][0]['id']
        (self.root/'media'/(aid+'.mp4')).write_bytes(b'Not decoded in metadata-only recovery.')
        (self.root/'media'/(aid+'.json')).write_text(json.dumps(self.doc['assets'][0]|{'filename':aid+'.mp4'}))
        self.saved=write(self.project,'fixture',self.doc);self.saved_bytes=self.saved.read_bytes()
        self.slot='a'*32+'-fixture';self.draft=self.root/'recovery'/(self.slot+'.json')
        draft=json.loads(self.saved_bytes)
        draft['name']='PRIVATE_DRAFT_TITLE'
        draft['clips'][0].update(start=.2,duration=.4,sourceIn=.4)
        self.draft_doc=draft
        self.store_draft(draft)
        self.draft_bytes=self.draft.read_bytes()

    def store_draft(self,doc):
        self.draft.write_text(json.dumps({'project':doc}))
        self.draft.chmod(0o600)

    def test_exact_approval_restore_and_source_are_unchanged(self):
        async def go():
            req=request(self.doc,self.draft_doc,self.slot)
            async with stdio_client(cli(self.root,req)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    async def reject(tool,edit,code):
                        out=await c.call_tool(tool,req|edit)
                        self.assertTrue(out.is_error,out);self.assertIn(code,out.model_dump_json())
                    for tool in (PRE,APPLY):
                        await reject(tool,{'slot':'b'*32+'-fixture'},'RECOVERY_NOT_APPROVED')
                    await reject(APPLY,{'slot':'../draft'},'INVALID_NATIVE_RECOVERY_ARGUMENTS')
                    self.store_draft(self.draft_doc|{'name':'new draft'})
                    await reject(APPLY,{},'RECOVERY_REVISION_MISMATCH')
                    self.draft.write_bytes(self.draft_bytes)
                    self.saved.write_text(json.dumps(self.doc|{'name':'saved again'}))
                    await reject(APPLY,{},'REVISION_MISMATCH')
                    self.saved.write_bytes(self.saved_bytes)
                    preview=await c.call_tool(PRE,req);out=await c.call_tool(APPLY,req)
                    self.assertFalse(preview.is_error,preview);self.assertFalse(out.is_error,out)
                    for token in (self.slot,'PRIVATE_DRAFT_TITLE','synthetic-asset','clip-video',str(self.root)):
                        self.assertNotIn(token,preview.model_dump_json()+out.model_dump_json())
                    result=out.structured_content
                    self.assertEqual((result['clipCount'],result['durationFrames']),(1,18))
                    self.assertEqual(result['draftRevision'],req['draft_revision'])
                    self.assertFalse(result['mediaDecoded'])
                    want=self.draft_doc|{'id':result['projectId'],'name':'PRIVATE_DRAFT_TITLE (복구본)'}
                    self.assertEqual(json.loads((self.project/(result['projectId']+SUFFIX)).read_bytes()),want)
                    await reject(APPLY,{},'APPROVAL_ALREADY_USED')
        asyncio.run(go())
        self.assertEqual(self.saved.read_bytes(),self.saved_bytes)
        self.assertEqual(self.draft.read_bytes(),self.draft_bytes)
        self.assertEqual(len(list(self.project.iterdir())),2)

    def test_typed_catalog_declares_metadata_only_one_copy(self):
        from pydantic import TypeAdapter
        from mcp_capability_report import CapabilityReport,capability_report
        report=TypeAdapter(CapabilityReport).validate_python(capability_report())
        [row]=[r for r in report['availableModes'] if r['startupFlag']=='--approve-native-recovery-copy']
        self.assertEqual((row['access'],row['opensMedia'],row['requiresExactOperatorApproval']),
                         ('approved_copy_only',False,True))
        self.assertEqual(row['additionalTools'],[PRE,APPLY])

    def test_invalid_privacy_and_unsupported_draft_no_copy(self):
        async def go():
            async def reject(draft,code,mode=0o600):
                self.store_draft(draft);self.draft.chmod(mode)
                req=request(self.doc,draft,self.slot)
                async with stdio_client(cli(self.root,req)) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=10) as c:
                        await c.initialize()
                        out=await c.call_tool(APPLY,req)
                        self.assertTrue(out.is_error,out);self.assertIn(code,out.model_dump_json())
            await reject(self.draft_doc,'RECOVERY_SLOT_NOT_PRIVATE',0o644)
            await reject(self.doc,'RECOVERY_NO_CHANGE')
            invalid=json.loads(self.draft_bytes)['project']
            invalid['clips'][0]['lutId']='not-looked-up'
            await reject(invalid,'RECOVERY_UNSUPPORTED_SNAPSHOT')
            invalid=json.loads(self.draft_bytes)['project']
            invalid['clips'][0]['sourceIn']=3
            await reject(invalid,'SOURCE_WINDOW_INVALID')
            self.draft.write_bytes(self.draft_bytes)
        asyncio.run(go())
        self.assertEqual(list(self.project.iterdir()),[self.saved])
        self.assertEqual(self.saved.read_bytes(),self.saved_bytes)
        self.assertEqual(self.draft.read_bytes(),self.draft_bytes)


if __name__=='__main__':
    if len(sys.argv)==5 and sys.argv[1]=='--browser-bridge':
        root,ident,slot=Path(sys.argv[2]),sys.argv[3],sys.argv[4]
        saved=json.loads((root/'projects'/(ident+SUFFIX)).read_bytes())
        draft=json.loads((root/'recovery'/(slot+'.json')).read_bytes())['project']
        print(json.dumps(asyncio.run(approved(root,request(saved,draft,slot)))))
    else:unittest.main()
