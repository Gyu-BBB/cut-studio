"""OUT-03 exact native portrait 4K whole-program geometry/cadence via SDK."""
import asyncio,json,sys,tempfile,unittest
from pathlib import Path
from pydantic import TypeAdapter
from mcp_read_store import snapshot_revision
from mcp_capability_report import CapabilityReport,capability_report
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,project,stdio_client,write
import portrait_output_plan as native
import output_size

TOOL='get_approved_portrait_output_plan'
FLAG='--scope-portrait-output-plan'

def fixture():
    d=project('fixture')
    d['assets']=[];d['clips']=[{'id':'title','kind':'text','trackId':'v1','start':0,'duration':.5,'text':'PRIVATE'}]
    return d

def req(doc,fmt,fps):
    return {'project_id':doc['id'],'expected_revision':snapshot_revision(doc),'format':fmt,'output_fps':fps}

def scoped(root,q):
    return parameters(root,FLAG,q['project_id'],q['expected_revision'],q['format'],str(q['output_fps']))

async def bridge(root,project_id):
    path=root/'projects'/(project_id+'.cutstudio.json')
    before=path.read_bytes();doc=json.loads(before)
    results={}
    for fmt,fps in [('mp4',30),('hevc',60),('prores4444Alpha',60)]:
        q=req(doc,fmt,fps)
        async with stdio_client(scoped(root,q)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=10) as c:
                await c.initialize()
                result=await c.call_tool(TOOL,q)
                if result.is_error:raise RuntimeError(result)
                results[fmt+'-'+str(fps)]=result.structured_content
    assert path.read_bytes()==before
    return results

class PortraitPlanQA(unittest.TestCase):
    def test_sdk_scope_and_revision(self):
        async def run():
            root=Path(self.enterContext(tempfile.TemporaryDirectory()));(root/'projects').mkdir(mode=0o700)
            doc=fixture();path=write(root/'projects','fixture',doc);before=path.read_bytes();q=req(doc,'mp4',60)
            async with stdio_client(parameters(root)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize();default={t.name for t in (await c.list_tools()).tools}
                    self.assertNotIn(TOOL,default)
            async with stdio_client(scoped(root,q)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    tools={t.name:t for t in (await c.list_tools()).tools}
                    self.assertEqual(set(tools),default|{TOOL});self.assertTrue(tools[TOOL].annotations.read_only_hint)
                    for args,err in ((q|{'format':'hevc'},'PORTRAIT_PROFILE_OUTSIDE_SCOPE'),
                                     (q|{'output_fps':30},'PORTRAIT_PROFILE_OUTSIDE_SCOPE'),
                                     (q|{'path':'private.mp4'},'INVALID_PORTRAIT_PROFILE_ARGUMENTS')):
                        result=await c.call_tool(TOOL,args);self.assertTrue(result.is_error);self.assertIn(err,result.model_dump_json())
                    path.write_text(json.dumps(doc|{'name':'changed'}))
                    result=await c.call_tool(TOOL,q);self.assertTrue(result.is_error);self.assertIn('REVISION_MISMATCH',result.model_dump_json())
                    path.write_bytes(before)
                    result=await c.call_tool(TOOL,q);self.assertFalse(result.is_error,result)
                    data=result.structured_content
                    self.assertEqual(data,native.plan(1280,720,30,15,'mp4',60))
                    self.assertEqual((data['scaledWidth'],data['scaledHeight'],data['padLeft'],data['padTop'],data['outputFrames']),(2160,1212,0,1314,30))
                    self.assertFalse(data['mediaInspected']);self.assertFalse(data['rendered'])
                    self.assertNotIn('PRIVATE',result.model_dump_json())
            self.assertEqual(path.read_bytes(),before)
        asyncio.run(run())

    def test_native_geometry_and_exact_cadence(self):
        for fps in (30,60):
            data=native.plan(1080,1920,30,15,'hevc',fps)
            self.assertEqual((data['scaledWidth'],data['scaledHeight'],data['padLeft'],data['padTop']),(2160,3840,0,0))
            self.assertEqual(data['outputFrames'],fps//2)
        data=native.plan(1280,720,25,1,'prores4444Alpha',30)
        self.assertEqual(data['status'],'inexact_duration');self.assertIsNone(data['outputFrames'])
        self.assertEqual(data['padding'],'transparent')
        self.assertIn('scale=2160:1212',output_size.video_filters((2160,3840),(1280,720),False))
        for bad in ((1280,720,30,0,'mp4',60),(1280,720,30,1,'pngSequence',60),(1280,720,30,1,'mp4',24)):
            with self.assertRaises(ValueError):native.plan(*bad)

    def test_catalog(self):
        row=next(x for x in TypeAdapter(CapabilityReport).validate_python(capability_report())['availableModes'] if x['startupFlag']==FLAG)
        self.assertEqual(row['additionalTools'],[TOOL]);self.assertFalse(row['opensMedia'])

if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--browser-bridge':print(json.dumps(asyncio.run(bridge(Path(sys.argv[2]),sys.argv[3]))))
    else:unittest.main()
