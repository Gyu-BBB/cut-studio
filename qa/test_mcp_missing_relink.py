"""PRJ-04 exact private relink with official SDK and pinned metadata only."""
import asyncio,json,sys,tempfile,unittest
from pathlib import Path
from mcp_read_store import SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,project,stdio_client,write

PRE='preview_missing_media_relink'
APPLY='apply_approved_missing_media_relink_copy'


def request(doc,replacement='replacement'):
    return {'project_id':doc['id'],'missing_asset_id':doc['assets'][0]['id'],
            'replacement_asset_id':replacement,'expected_revision':snapshot_revision(doc)}


def cli(root,req):
    return parameters(root,'--approve-missing-media-relink-copy',*(req[k] for k in
                      ('project_id','missing_asset_id','replacement_asset_id','expected_revision')))


async def approved(root,req):
    async with stdio_client(cli(root,req)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as c:
            await c.initialize()
            p=await c.call_tool(PRE,req);out=await c.call_tool(APPLY,req)
            if p.is_error or out.is_error:raise RuntimeError(f'{p} {out}')
            assert p.structured_content['affected']==out.structured_content['affected']
            return out.structured_content


class MissingRelinkQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.projects=self.root/'projects';self.projects.mkdir(mode=0o700)
        self.media=self.root/'media';self.media.mkdir(mode=0o700)
        self.doc=project('fixture')
        self.doc['tracks'][0]['locked']=False
        self.doc['clips']=self.doc['clips'][:1]
        asset=self.doc['assets'][0]
        asset.update(width=160,height=90,hasAudio=True,reverseSource={'fps':30,'frames':90})
        self.record=asset|{'id':'replacement','filename':'replacement.mp4','name':'PRIVATE_REPLACEMENT_NAME'}
        self.meta=self.media/'replacement.json';self.meta.write_text(json.dumps(self.record))
        self.file_replacement=self.media/'replacement.mp4'
        self.payload=b'Not a decodable MP4: intentional proves this mode never probes media bytes.'
        self.file_replacement.write_bytes(self.payload)
        self.file=write(self.projects,'fixture',self.doc);self.before=self.file.read_bytes()

    def test_scope_replacement_immutable_and_no_decode(self):
        async def run():
            req=request(self.doc)
            async with stdio_client(parameters(self.root)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    modes={t.name for t in (await c.list_tools()).tools}
                    self.assertFalse({PRE,APPLY}&modes)
            async with stdio_client(cli(self.root,req)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    async def reject(name,edit,code):
                        out=await c.call_tool(name,req|edit)
                        self.assertTrue(out.is_error,out);self.assertIn(code,out.model_dump_json())
                    for name in (PRE,APPLY):
                        await reject(name,{'replacement_asset_id':'unapproved'},'RELINK_NOT_APPROVED')
                    await reject(APPLY,{'path':'unapproved'},'INVALID_MISSING_RELINK_ARGUMENTS')
                    self.file.write_text(json.dumps(self.doc|{'name':'changed'}))
                    await reject(APPLY,{},'REVISION_MISMATCH')
                    self.file.write_bytes(self.before)
                    p=await c.call_tool(PRE,req);out=await c.call_tool(APPLY,req)
                    self.assertFalse(p.is_error,p);self.assertFalse(out.is_error,out)
                    wire=p.model_dump_json()+out.model_dump_json()
                    for token in ('replacement','synthetic-asset','PRIVATE_REPLACEMENT_NAME',str(self.root)):
                        self.assertNotIn(token,wire)
                    item=out.structured_content
                    self.assertFalse(item['mediaDecoded'])
                    self.assertEqual(item['affected'],[{'clipId':'clip-video','trackId':'v1','timelineInFrame':0,
                        'timelineOutFrameExclusive':15,'sourceInFrame':30,'sourceOutFrameExclusive':45}])
                    copy=json.loads((self.projects/(item['projectId']+SUFFIX)).read_bytes())
                    want=json.loads(self.before);want['id']=item['projectId']
                    want['assets'][0]['id']='replacement';want['clips'][0]['assetId']='replacement'
                    self.assertEqual(copy,want)
                    await reject(APPLY,{},'APPROVAL_ALREADY_USED')
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.before)
        self.assertEqual(self.file_replacement.read_bytes(),self.payload)
        self.assertEqual(len(list(self.projects.iterdir())),2)

    def test_incompatible_missing_or_present_and_dependent_states_refused(self):
        async def run():
            async def reject(doc,code):
                self.file.write_text(json.dumps(doc))
                req=request(doc)
                async with stdio_client(cli(self.root,req)) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=10) as c:
                        await c.initialize()
                        out=await c.call_tool(APPLY,req)
                        self.assertTrue(out.is_error,out);self.assertIn(code,out.model_dump_json())
            self.file_replacement.unlink()
            await reject(self.doc,'RELINK_REPLACEMENT_MISSING')
            self.file_replacement.write_bytes(self.payload)
            self.meta.write_text(json.dumps(self.record|{'width':320}))
            await reject(self.doc,'RELINK_MEDIA_INCOMPATIBLE')
            self.meta.write_text(json.dumps(self.record|{'reverseSource':{'fps':25,'frames':75}}))
            await reject(self.doc,'RELINK_CLOCK_UNVERIFIED')
            self.meta.write_text(json.dumps(self.record))
            old=self.doc['assets'][0]
            original_meta=self.media/(old['id']+'.json');original_meta.write_text(json.dumps(old|{'filename':old['id']+'.mp4'}))
            original_media=self.media/(old['id']+'.mp4');original_media.write_bytes(self.payload)
            await reject(self.doc,'RELINK_ORIGINAL_PRESENT')
            original_media.unlink()
            dep=json.loads(self.before);dep['clips'][0]['avPeerId']='elsewhere'
            await reject(dep,'RELINK_DEPENDENCY_UNSUPPORTED')
            dep=json.loads(self.before);dep['tracks'][0]['locked']=True
            await reject(dep,'TRACK_LOCKED')
        asyncio.run(run())
        self.assertEqual(list(self.projects.iterdir()),[self.file])


if __name__=='__main__':
    if len(sys.argv)==5 and sys.argv[1]=='--browser-bridge':
        root,ident,replacement=Path(sys.argv[2]),sys.argv[3],sys.argv[4]
        doc=json.loads((root/'projects'/(ident+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(approved(root,request(doc,replacement)))))
    else:unittest.main()
