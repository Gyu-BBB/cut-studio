"""SDK read-only long-program plan with no media directory or renderer."""
import asyncio,json,sys,tempfile,unittest
from pathlib import Path
from mcp_read_store import snapshot_revision,ReadFault,SUFFIX
from mcp_long_output_plan import plan
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

TOOL='inspect_approved_long_output_plan'

async def invoke(root,pid,fmt,size,rate):
    file=root/'projects'/(pid+SUFFIX);original=file.read_bytes();p=json.loads(original)
    rev=snapshot_revision(p)
    req=dict(project_id=pid,expected_revision=rev,format=fmt,output_size=size,output_rate=rate)
    async with stdio_client(parameters(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as c:
            await c.initialize();assert TOOL not in {t.name for t in (await c.list_tools()).tools}
    async with stdio_client(parameters(root,'--approve-long-output-plan',pid,rev,fmt,size,rate)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as c:
            await c.initialize();tools={t.name:t for t in (await c.list_tools()).tools}
            assert tools[TOOL].annotations.read_only_hint
            for bad,code in ((req|{'path':'DO_NOT_ECHO'},'INVALID_LONG_OUTPUT_ARGUMENTS'),
                (req|{'output_rate':'60' if rate!='60' else '50'},'LONG_OUTPUT_NOT_APPROVED'),
                (req|{'expected_revision':'sha256:'+'0'*64},'LONG_OUTPUT_NOT_APPROVED')):
                x=await c.call_tool(TOOL,bad);assert x.is_error and code in x.model_dump_json() and 'DO_NOT_ECHO' not in x.model_dump_json(),x
            x=await c.call_tool(TOOL,req);assert not x.is_error,x
            out=x.structured_content;assert out==plan(p,fmt,size,rate)
            assert not any(s in x.model_dump_json() for s in (str(root),'PRIVATE_LABEL','PRIVATE_ASSET','PRIVATE_CLIP',rev))
            assert not any(out[k] for k in ('renderCreated','sourceFilesChecked','effectResourceChecked','codecAvailabilityChecked'))
            modified=p|{'name':'changed'};file.write_text(json.dumps(modified))
            try:
                bad=await c.call_tool(TOOL,req);assert bad.is_error and 'REVISION_MISMATCH' in bad.model_dump_json(),bad
            finally:file.write_bytes(original)
    assert file.read_bytes()==original
    return out

def fixture():
    return dict(id='fixture',version=1,name='PRIVATE_LABEL',width=3840,height=2160,fps=30,
                tracks=[dict(id='v',type='visual',muted=False)],
                assets=[dict(id='PRIVATE_ASSET',type='video',duration=600,width=3840,height=2160,hasAudio=True,name='PRIVATE_LABEL')],
                clips=[dict(id='PRIVATE_CLIP',kind='video',assetId='PRIVATE_ASSET',trackId='v',start=0,duration=600,sourceIn=0)])

class LongPlanQA(unittest.TestCase):
    def test_exact_600_second_metadata_without_media(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);(root/'projects').mkdir(mode=0o700)
            (root/'projects'/'fixture.cutstudio.json').write_text(json.dumps(fixture()))
            result=asyncio.run(invoke(root,'fixture','hevc','native','native'))
            self.assertEqual((result['programFrames'],result['outputFrames'],result['outputWidth'],result['outputHeight'],result['nominalAudioSamples']),(18000,18000,3840,2160,28800000))
            self.assertEqual(list(root.iterdir()),[root/'projects'])
    def test_native_timing_bounds_and_profile(self):
        p=fixture()
        self.assertEqual(plan(p,'mp4','720x720','60')['outputFrames'],36000)
        with self.assertRaisesRegex(ReadFault,'LONG_OUTPUT_PROFILE_INCOMPATIBLE'):plan(p,'hevc','native','24000/1001')
        p['clips'][0]['sourceIn']=1
        with self.assertRaisesRegex(ReadFault,'LONG_OUTPUT_SAVED_BOUNDS'):plan(p,'mp4','native','native')

if __name__=='__main__':
    if len(sys.argv)==6:print(json.dumps(asyncio.run(invoke(Path(sys.argv[1]),*sys.argv[2:]))))
    else:unittest.main()
