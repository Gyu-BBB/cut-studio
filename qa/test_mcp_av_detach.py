"""CUT-20 exact official SDK audio detachment into one new private audio track."""
import asyncio,json,sys,tempfile,unittest
from pathlib import Path
from mcp_read_store import SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,project,stdio_client,write

PRE='preview_av_detach'
APPLY='apply_approved_av_detach_copy'


def request(doc):
    clip=doc['clips'][0];fps=doc['fps']
    return {'project_id':doc['id'],'clip_id':clip['id'],'track_id':clip['trackId'],'window':{
        'timeline_start_frame':round(clip['start']*fps),'source_in_frame':round(clip['sourceIn']*fps),
        'source_out_frame_exclusive':round(clip['sourceIn']*fps)+round(clip['duration']*fps)},
        'expected_revision':snapshot_revision(doc)}


def cli(root,req):
    return parameters(root,'--approve-av-detach-copy',req['project_id'],req['clip_id'],req['track_id'],
                      json.dumps(req['window']),req['expected_revision'])


async def approved(root,req):
    async with stdio_client(cli(root,req)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as c:
            await c.initialize()
            p=await c.call_tool(PRE,req);out=await c.call_tool(APPLY,req)
            if p.is_error or out.is_error:raise RuntimeError(f'{p} {out}')
            for key in ('embeddedAudioDisabled','newAudioTrackIndex','sourceInFrame','sourceOutFrameExclusive'):
                assert p.structured_content[key]==out.structured_content[key]
            return out.structured_content


class AvDetachQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.projects=self.root/'projects';self.projects.mkdir(mode=0o700)
        self.doc=project('fixture')
        self.doc['tracks'][0].update(locked=False,audioGainDb=-6,audioSolo=True)
        self.doc['clips'][0].update(volume=.8)
        self.doc['assets'][0].update(hasAudio=True,reverseSource={'fps':30,'frames':90})
        self.file=write(self.projects,'fixture',self.doc);self.before=self.file.read_bytes()

    def test_exact_scope_and_reciprocal_geometry(self):
        async def run():
            req=request(self.doc)
            async with stdio_client(cli(self.root,req)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    async def reject(edit,code):
                        out=await c.call_tool(APPLY,req|edit)
                        self.assertTrue(out.is_error,out);self.assertIn(code,out.model_dump_json())
                    await reject({'track_id':'a1'},'AV_DETACH_NOT_APPROVED')
                    await reject({'window':req['window']|{'timeline_start_frame':1}},'AV_DETACH_NOT_APPROVED')
                    await reject({'window':req['window']|{'path':'private'}},'INVALID_AV_DETACH_ARGUMENTS')
                    self.file.write_text(json.dumps(self.doc|{'name':'changed'}))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.before)
                    prev=await c.call_tool(PRE,req);out=await c.call_tool(APPLY,req)
                    self.assertFalse(prev.is_error,prev);self.assertFalse(out.is_error,out)
                    self.assertNotIn('synthetic-asset',prev.model_dump_json()+out.model_dump_json())
                    item=out.structured_content
                    expected=json.loads(self.before);expected['id']=item['projectId']
                    c0=expected['clips'][0];c0.update(audioDetached=True,avPeerId=item['audioClipId'])
                    expected['tracks'].insert(0,{'id':item['audioTrackId'],'type':'audio','name':'분리 오디오',
                                    'muted':False,'audioGainDb':-6,'audioSolo':True})
                    expected['clips'].append({'id':item['audioClipId'],'kind':'audio','trackId':item['audioTrackId'],
                        'assetId':'synthetic-asset','start':0,'sourceIn':1,'duration':.5,'volume':.8,
                        'audioFadeIn':0,'audioFadeOut':0,'audioFromVideo':True,'avPeerId':c0['id'],'avOriginId':c0['id']})
                    saved=json.loads((self.projects/(item['projectId']+SUFFIX)).read_bytes())
                    self.assertEqual(saved,expected)
                    await reject({},'APPROVAL_ALREADY_USED')
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.before)
        self.assertEqual(len(list(self.projects.iterdir())),2)

    def test_refusals_and_preview_is_read_only(self):
        async def run():
            async with stdio_client(parameters(self.root,'--enable-av-detach-preview')) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    tools={t.name:t for t in (await c.list_tools()).tools}
                    self.assertNotIn(APPLY,tools);self.assertTrue(tools[PRE].annotations.read_only_hint)
                    async def reject(doc,code,**edit):
                        self.file.write_text(json.dumps(doc))
                        out=await c.call_tool(PRE,request(doc)|edit)
                        self.assertTrue(out.is_error,out);self.assertIn(code,out.model_dump_json())
                    await reject(self.doc,'AV_DETACH_WINDOW_MISMATCH',
                                 window=request(self.doc)['window']|{'source_in_frame':31})
                    for field,index,patch,code in (
                        ('tracks',0,{'locked':True},'TRACK_LOCKED'),
                        ('clips',0,{'avPeerId':'clip-audio'},'LINKED_MEDIA'),
                        ('clips',0,{'audioDetached':True},'LINKED_MEDIA'),
                        ('clips',0,{'audioFadeOut':.1},'FADES_UNSUPPORTED'),
                        ('clips',0,{'trackMatte':{'track':'v1'}},'AV_DETACH_COMPLEX_CLIP'),
                        ('assets',0,{'hasAudio':False},'AV_DETACH_SOURCE_UNAVAILABLE'),
                        ('assets',0,{'reverseSource':{'fps':25,'frames':75}},'AV_DETACH_SOURCE_UNAVAILABLE')):
                        doc=json.loads(self.before);doc[field][index].update(patch)
                        await reject(doc,code)
                    doc=json.loads(self.before)
                    doc['tracks'] += [{'id':f'added-{i}','type':'audio'} for i in range(14)]
                    await reject(doc,'AV_DETACH_PROJECT_LIMIT')
        asyncio.run(run())
        self.assertEqual(list(self.projects.iterdir()),[self.file])


if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--browser-bridge':
        root,ident=Path(sys.argv[2]),sys.argv[3]
        doc=json.loads((root/'projects'/(ident+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(approved(root,request(doc)))))
    else:unittest.main()
