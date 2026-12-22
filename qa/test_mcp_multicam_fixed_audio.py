"""MC-05 fixed-audio topology through the pinned official SDK."""
import asyncio,json,sys,tempfile,unittest
from pathlib import Path
from pydantic import TypeAdapter
from mcp_capability_report import CapabilityReport,capability_report
from mcp_read_store import snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client,write

FLAG='--approve-multicam-fixed-audio'
TOOL='get_approved_multicam_fixed_audio'
ID='mc-fixed-audio-project'
GROUP='private-mc-group'
AUDIO='private-fixed-audio'


def fixture():
    angles=[{'assetId':'cam-a','offsetFrame':2},{'assetId':'cam-b','offsetFrame':3}]
    group={'version':1,'groupId':GROUP,'fps':30,'angles':angles}
    media=[{'id':i,'type':kind,'hasAudio':True,'duration':2,'name':'PRIVATE NAME '+i}
           for i,kind in (('cam-a','video'),('cam-b','video'),('audio-src','audio'))]
    return {'id':ID,'version':1,'name':'PRIVATE PROJECT','width':1280,'height':720,'fps':30,
            'tracks':[{'id':'a','type':'audio'},{'id':'v','type':'visual'}],'assets':media,'clips':[
              {'id':'c1','assetId':'cam-a','kind':'video','trackId':'v','start':0,'duration':.6,'sourceIn':2/30,'volume':0,'multicamGroup':group},
              {'id':'c2','assetId':'cam-b','kind':'video','trackId':'v','start':.6,'duration':.6,'sourceIn':21/30,'volume':0,'multicamGroup':group},
              {'id':AUDIO,'assetId':'audio-src','kind':'audio','trackId':'a','start':0,'duration':1.2,'sourceIn':.2}]}


async def bridge(root,pid,group,audio):
    path=root/'projects'/(pid+'.cutstudio.json');before=path.read_bytes()
    rev=snapshot_revision(json.loads(before))
    async with stdio_client(parameters(root,FLAG,pid,group,audio,rev)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as c:
            await c.initialize()
            result=await c.call_tool(TOOL,dict(project_id=pid,group_id=group,audio_clip_id=audio,expected_revision=rev))
            if result.is_error:raise RuntimeError(result)
    assert path.read_bytes()==before
    return result.structured_content


class MulticamFixedAudioQA(unittest.TestCase):
    def test_focused_official_readonly_scope_and_stale(self):
        async def run():
            root=Path(self.enterContext(tempfile.TemporaryDirectory()))
            (root/'projects').mkdir(mode=0o700)
            d=fixture();file=write(root/'projects',ID,d);before=file.read_bytes();rev=snapshot_revision(d)
            args=dict(project_id=ID,group_id=GROUP,audio_clip_id=AUDIO,expected_revision=rev)
            async with stdio_client(parameters(root)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize();default={t.name for t in (await c.list_tools()).tools}
                    self.assertNotIn(TOOL,default)
            async with stdio_client(parameters(root,FLAG,ID,GROUP,AUDIO,rev)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    tools={t.name:t for t in (await c.list_tools()).tools}
                    self.assertEqual(set(tools),default|{TOOL})
                    self.assertTrue(tools[TOOL].annotations.read_only_hint)
                    self.assertFalse(tools[TOOL].annotations.open_world_hint)
                    for patch,code in (({'audio_clip_id':'other-audio'},'MULTICAM_FIXED_AUDIO_NOT_APPROVED'),
                                       ({'group_id':'other-group'},'MULTICAM_FIXED_AUDIO_NOT_APPROVED'),
                                       ({'path':str(root)},'INVALID_MULTICAM_FIXED_AUDIO_ARGUMENTS')):
                        result=await c.call_tool(TOOL,args|patch)
                        self.assertTrue(result.is_error,result)
                        self.assertIn(code,result.model_dump_json())
                    file.write_text(json.dumps(d|{'name':'changed name'}))
                    stale=await c.call_tool(TOOL,args);self.assertTrue(stale.is_error,stale)
                    self.assertIn('REVISION_MISMATCH',stale.model_dump_json())
                    file.write_bytes(before)
                    result=await c.call_tool(TOOL,args)
                    self.assertFalse(result.is_error,result)
                    for secret in (AUDIO,GROUP,'PRIVATE NAME','cam-a','audio-src',str(root)):
                        self.assertNotIn(secret,result.model_dump_json())
                    self.assertEqual(result.structured_content,{'kind':'approved_multicam_fixed_audio','fps':30,
                        'groupStartFrame':0,'groupEndFrameExclusive':36,'cutCount':2,'sourceInFrame':6,
                        'sourceOutFrameExclusive':42,'sourceKind':'audio_asset','basis':'saved_native_topology',
                        'pictureAudioMuted':True,'mediaChecked':False})
            self.assertEqual(file.read_bytes(),before)
        asyncio.run(run())

    def test_spans_overlap_and_mixer(self):
        async def run():
            root=Path(self.enterContext(tempfile.TemporaryDirectory()));folder=root/'projects'
            folder.mkdir(mode=0o700)
            for test in ('short','solo','double','hot'):
                d=fixture()
                if test=='short':d['clips'][-1]['duration']=1.1
                elif test=='solo':d['tracks'][0]['audioSolo']=True
                elif test=='hot':d['clips'][1]['volume']=1
                else:d['clips'].append(d['clips'][-1]|{'id':'another'})
                expected={'short':'MULTICAM_FIXED_AUDIO_SPAN_MISMATCH','solo':'MULTICAM_FIXED_AUDIO_MIXER_UNSUPPORTED',
                          'double':'MULTICAM_FIXED_AUDIO_OTHER_OVERLAP','hot':'MULTICAM_ALIGNMENT_SCOPE'}[test]
                write(folder,ID,d);rev=snapshot_revision(d)
                async with stdio_client(parameters(root,FLAG,ID,GROUP,AUDIO,rev)) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=10) as c:
                        await c.initialize()
                        bad=await c.call_tool(TOOL,dict(project_id=ID,group_id=GROUP,audio_clip_id=AUDIO,expected_revision=rev))
                        self.assertTrue(bad.is_error,bad);self.assertIn(expected,bad.model_dump_json())
        asyncio.run(run())

    def test_catalog(self):
        row=next(x for x in TypeAdapter(CapabilityReport).validate_python(capability_report())['availableModes']
                 if x['startupFlag']==FLAG)
        self.assertEqual(row['additionalTools'],[TOOL]);self.assertFalse(row['opensMedia'])


if __name__=='__main__':
    if len(sys.argv)==6 and sys.argv[1]=='--browser-bridge':
        print(json.dumps(asyncio.run(bridge(Path(sys.argv[2]),*sys.argv[3:]))))
    else:unittest.main()
