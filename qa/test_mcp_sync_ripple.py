"""CUT-08: exact official SDK ripple shortening and immutable original."""
import asyncio,json,sys,tempfile,unittest
from pathlib import Path
from mcp_read_store import SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,project,stdio_client,write

PRE='preview_sync_ripple_trim'
APPLY='apply_approved_sync_ripple_trim_copy'


def request(doc):
    return {'project_id':doc['id'],'clip_id':'remove','track_id':'v1',
            'end_frame_exclusive':18,'sync_track_ids':['a1'],'expected_revision':snapshot_revision(doc)}


def cli(root,req):
    return parameters(root,'--approve-sync-ripple-trim-copy',*(str(req[k]) for k in ('project_id','clip_id','track_id','end_frame_exclusive')),
        json.dumps(req['sync_track_ids']),req['expected_revision'])


async def approved(root,req):
    async with stdio_client(cli(root,req)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as c:
            await c.initialize()
            before=await c.call_tool(PRE,req)
            out=await c.call_tool(APPLY,req)
            if before.is_error or out.is_error:raise RuntimeError(f'{before} {out}')
            assert before.structured_content['shifted']==out.structured_content['shifted']
            return out.structured_content


class SyncRippleTrimQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.projects=self.root/'projects';self.projects.mkdir(mode=0o700)
        self.doc=project('fixture')
        self.doc['tracks'][0]['locked']=False
        self.doc['tracks'][1].update(syncRipple=True,muted=False)
        audio=self.doc['clips'][2]|{'start':.8,'duration':.4,'assetId':'synthetic-tone'}
        self.doc['assets'].append({'id':'synthetic-tone','type':'audio','duration':3})
        base=self.doc['clips'][0]|{'duration':.4}
        self.doc['clips']=[base,base|{'id':'remove','start':.4},base|{'id':'tail','start':.8},audio]
        self.file=write(self.projects,'fixture',self.doc);self.before=self.file.read_bytes()

    def test_exact_scope_original_and_preview_geometry(self):
        async def run():
            req=request(self.doc)
            async with stdio_client(cli(self.root,req)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    async def reject(patch,code):
                        out=await c.call_tool(APPLY,req|patch)
                        self.assertTrue(out.is_error,out);self.assertIn(code,out.model_dump_json())
                    await reject({'end_frame_exclusive':19},'SYNC_RIPPLE_NOT_APPROVED')
                    await reject({'end_frame_exclusive':18.0},'INVALID_SYNC_RIPPLE_ARGUMENTS')
                    await reject({'sync_track_ids':['foreign']},'SYNC_RIPPLE_NOT_APPROVED')
                    await reject({'clip_id':'tail'},'SYNC_RIPPLE_NOT_APPROVED')
                    await reject({'track_id':'v2'},'SYNC_RIPPLE_NOT_APPROVED')
                    await reject({'path':'new-local-name'},'INVALID_SYNC_RIPPLE_ARGUMENTS')
                    self.file.write_text(json.dumps(self.doc|{'name':'changed'}))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.before)
                    prev=await c.call_tool(PRE,req)
                    out=await c.call_tool(APPLY,req)
                    self.assertFalse(prev.is_error,prev);self.assertFalse(out.is_error,out)
                    a,b=prev.structured_content,out.structured_content
                    self.assertEqual(a['shifted'],b['shifted'])
                    self.assertEqual((a['startFrame'],a['previousEndFrameExclusive'],a['targetEndFrameExclusive'],a['shiftByFrames']),(12,24,18,-6))
                    self.assertEqual(a['syncTrackIds'],['a1'])
                    self.assertEqual({(row['clipId'],row['trackId'],row['fromFrame'],row['toFrame'])
                                      for row in a['shifted']},{('tail','v1',24,18),('clip-audio','a1',24,18)})
                    expected=json.loads(self.before);expected['id']=b['projectId']
                    expected['clips'][1]['duration']=.2;expected['clips'][2]['start']=.6;expected['clips'][3]['start']=.6
                    actual=json.loads((self.projects/(b['projectId']+SUFFIX)).read_bytes())
                    self.assertEqual(expected,actual)
                    await reject({},'APPROVAL_ALREADY_USED')
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.before)
        self.assertEqual(len(list(self.projects.iterdir())),2)

    def test_no_partial_publication_for_rejected_downstream_move(self):
        async def run():
            failed=json.loads(self.before)
            failed['clips'][3]['avPeerId']='tail'
            self.file.write_text(json.dumps(failed));failed_bytes=self.file.read_bytes()
            req=request(failed)
            async with stdio_client(cli(self.root,req)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    out=await c.call_tool(APPLY,req)
                    self.assertTrue(out.is_error,out);self.assertIn('LINKED_MEDIA',out.model_dump_json())
            self.assertEqual(self.file.read_bytes(),failed_bytes)
            async with stdio_client(parameters(self.root,'--enable-sync-ripple-trim-preview')) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    self.assertNotIn(APPLY,{t.name for t in (await c.list_tools()).tools})
                    for frame in (1,12,24,25):
                        out=await c.call_tool(PRE,request(self.doc)|{'end_frame_exclusive':frame,
                             'expected_revision':snapshot_revision(failed)})
                        self.assertTrue(out.is_error,out);self.assertIn('RIPPLE_TRIM_RANGE_INVALID',out.model_dump_json())
                    for field,idx,key,val,code in (
                        ('tracks',0,'locked',True,'TRACK_LOCKED'),
                        ('tracks',1,'locked',True,'TRACK_LOCKED'),
                        ('tracks',1,'syncRipple',False,'SYNC_RIPPLE_TRACK_SET_MISMATCH'),
                        ('tracks',1,'syncRipple','yes','SYNC_RIPPLE_TRACK_STATE_INVALID'),
                        ('clips',2,'start',.6,'SYNC_RIPPLE_OVERLAP'),
                        ('clips',3,'start',.6,'SYNC_RIPPLE_OVERLAP'),
                        ('clips',2,'trackMatte',{'track':'v1'},'SYNC_RIPPLE_MATTE'),
                        ('clips',2,'transition',{'fromId':'remove'},'TRANSITION_UNSUPPORTED')):
                        doc=json.loads(self.before);doc[field][idx][key]=val
                        self.file.write_text(json.dumps(doc))
                        out=await c.call_tool(PRE,request(doc))
                        self.assertTrue(out.is_error,out);self.assertIn(code,out.model_dump_json())
                    doc=json.loads(self.before)
                    doc['tracks'].append({'id':'additional','type':'audio','syncRipple':True})
                    self.file.write_text(json.dumps(doc))
                    out=await c.call_tool(PRE,request(doc))
                    self.assertTrue(out.is_error,out);self.assertIn('SYNC_RIPPLE_TRACK_SET_MISMATCH',out.model_dump_json())
                    doc=json.loads(self.before)
                    for i in range(8):doc['clips'].append(doc['clips'][2]|{'id':f'later-{i}','start':2+i})
                    self.file.write_text(json.dumps(doc))
                    out=await c.call_tool(PRE,request(doc))
                    self.assertTrue(out.is_error,out);self.assertIn('SYNC_RIPPLE_LIMIT',out.model_dump_json())
        asyncio.run(run())
        self.assertEqual(list(self.projects.iterdir()),[self.file])


if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--browser-bridge':
        root,ident=Path(sys.argv[2]),sys.argv[3]
        doc=json.loads((root/'projects'/(ident+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(approved(root,request(doc)))))
    else:unittest.main()
