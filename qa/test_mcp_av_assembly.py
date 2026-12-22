"""Actual stdio synchronized A/V copy and exact local approval proof."""
import asyncio,json,sys,tempfile,unittest
from pathlib import Path

from mcp_read_store import snapshot_revision,SUFFIX
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,SECRET,project,stdio_client,write

PRE='preview_av_assembly'
APPLY='apply_approved_av_assembly_copy'
FLAG='--enable-av-assembly-preview'


def cli(root,req):
    return parameters(root,'--approve-av-assembly-copy',req['project_id'],req['expected_revision'],
                      json.dumps(req['assembly']))


async def approved(root,req):
    async with stdio_client(cli(root,req)) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=10) as c:
            await c.initialize()
            a=await c.call_tool(PRE,req);b=await c.call_tool(APPLY,req)
            if a.is_error or b.is_error:raise RuntimeError(f'{a} {b}')
            assert a.structured_content['video']==b.structured_content['video']
            assert a.structured_content['audio']==b.structured_content['audio']
            return b.structured_content


class AvAssemblyQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.projects=self.root/'projects';self.projects.mkdir(mode=0o700)
        self.doc=project('fixture')
        self.doc['tracks'][0]['locked']=False
        self.doc['tracks'][1]['muted']=False
        v={'id':'private-video-inventory','type':'video','duration':1,'width':320,'height':180,'hasAudio':False,
           'reverseSource':{'fps':30,'frames':30},'name':SECRET,'url':PRIVATE_PATH}
        a={'id':'private-audio-inventory','type':'audio','duration':1,'width':0,'height':0,'hasAudio':True,
           'nativeWavSamples':48000,'sourceMetadata':{'audio':[{'codec':'pcm_s16le','channels':2}]},'name':SECRET}
        self.doc['assets']=[v,a]
        self.doc['clips']=[{'id':'existing-audio','kind':'audio','trackId':'a1','assetId':a['id'],
                            'start':2,'duration':.5,'sourceIn':0}]
        self.file=write(self.projects,'fixture',self.doc);self.orig=self.file.read_bytes()
        self.req={'project_id':'fixture','expected_revision':snapshot_revision(self.doc),'assembly':{
            'video_track_id':'v1','audio_track_id':'a1','destination_start_frame':3,
            'shots':[{'source_slot':1,'source_in_frame':4,'source_out_frame_exclusive':13},
                     {'source_slot':1,'source_in_frame':16,'source_out_frame_exclusive':25}],
            'pcm_source_slot':2,'pcm_source_in_sample':3200,'pcm_source_out_sample_exclusive':32000}}

    def test_catalog_preview_guards_and_exact_approved_av_copy(self):
        async def run():
            req=self.req;assembly=req['assembly']
            async with stdio_client(parameters(self.root,FLAG)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    tools={t.name for t in (await c.list_tools()).tools}
                    self.assertTrue({'list_shot_sources','list_pcm_placement_sources',PRE}<=tools)
                    self.assertNotIn(APPLY,tools)
                    ok=await c.call_tool(PRE,req)
                    self.assertFalse(ok.is_error,ok)
                    proof=ok.structured_content
                    for alt,code in (
                        ({'pcm_source_out_sample_exclusive':30400},'AV_ASSEMBLY_SPANS_MUST_MATCH'),
                        ({'pcm_source_in_sample':3201},'PCM_SOURCE_OFF_FRAME_GRID'),
                        ({'audio_track_id':'v1'},'AV_ASSEMBLY_NEEDS_DISTINCT_TRACKS'),
                        ({'destination_start_frame':50},'PCM_AUDIO_INTERVAL_OCCUPIED')):
                        bad=await c.call_tool(PRE,req|{'assembly':assembly|alt})
                        self.assertTrue(bad.is_error,bad);self.assertIn(code,bad.model_dump_json())
            async with stdio_client(cli(self.root,req)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    async def reject(change,code):
                        bad=await c.call_tool(APPLY,req|change)
                        self.assertTrue(bad.is_error,bad);self.assertIn(code,bad.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,bad.model_dump_json())
                    await reject({'assembly':assembly|{'shots':list(reversed(assembly['shots']))}},'AV_ASSEMBLY_NOT_APPROVED')
                    await reject({'assembly':assembly|{'filename':PRIVATE_PATH}},'INVALID_AV_ASSEMBLY_ARGUMENTS')
                    self.file.write_text(json.dumps(self.doc|{'name':'updated revision'}))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.orig)
                    done=await c.call_tool(APPLY,req)
                    self.assertFalse(done.is_error,done)
                    for forbidden in ('private-video-inventory','private-audio-inventory',SECRET,PRIVATE_PATH,str(self.root)):
                        self.assertNotIn(forbidden,done.model_dump_json())
                    data=done.structured_content
                    self.assertEqual(data['video'],proof['video']);self.assertEqual(data['audio'],proof['audio'])
                    self.assertEqual(data['plannedClipCount'],4)
                    self.assertEqual((data['timelineInFrame'],data['timelineOutFrameExclusive']),(3,21))
                    dest=self.projects/(data['projectId']+SUFFIX)
                    raw=json.loads(dest.read_bytes())
                    self.assertEqual(raw['clips'][0],self.doc['clips'][0])
                    self.assertEqual([clip['start'] for clip in raw['clips'][1:]],[.1,.4,.1])
                    self.assertEqual([clip['duration'] for clip in raw['clips'][1:]],[.3,.3,.6])
                    self.assertEqual(raw['clips'][-1]['sourceIn'],3200/48000)
                    self.assertEqual(raw['assets'],self.doc['assets'])
                    self.assertEqual(raw['tracks'],self.doc['tracks'])
                    await reject({},'APPROVAL_ALREADY_USED')
            self.assertCountEqual(list(self.projects.iterdir()),[self.file,dest])
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.orig)

    def test_valid_video_cannot_publish_when_pcm_phase_rejects(self):
        req=self.req|{'assembly':self.req['assembly']|{'pcm_source_out_sample_exclusive':30400}}
        async def go():
            async with stdio_client(cli(self.root,req)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    result=await c.call_tool(APPLY,req)
                    self.assertTrue(result.is_error,result)
                    self.assertIn('AV_ASSEMBLY_SPANS_MUST_MATCH',result.model_dump_json())
        asyncio.run(go())
        self.assertEqual(list(self.projects.iterdir()),[self.file])
        self.assertEqual(self.file.read_bytes(),self.orig)


if __name__=='__main__':
    if len(sys.argv)==5 and sys.argv[1]=='--browser-bridge':
        root,ident,assembly=Path(sys.argv[2]),sys.argv[3],json.loads(sys.argv[4])
        p=json.loads((root/'projects'/(ident+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(approved(root,{'project_id':ident,'assembly':assembly,
                                                    'expected_revision':snapshot_revision(p)}))))
    else:unittest.main()
