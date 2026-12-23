import asyncio,json,sys,tempfile,unittest
from pathlib import Path
from mcp_read_store import SUFFIX,snapshot_revision
from test_mcp_readonly import ClientSession,stdio_client,write,PRIVATE_PATH
from test_mcp_approved_copy import parameters
from mcp_4k_output_plan import plan
import output_size
FLAG='--approve-4k-output-plan'
TOOL='inspect_approved_4k_output_plan'
def fixture():
    return dict(id='fixture',version=1,name=PRIVATE_PATH,width=720,height=1280,fps=30,assets=[],
        tracks=[dict(id='v1',type='visual')],clips=[dict(id='title',trackId='v1',kind='text',start=0,duration=2,text=PRIVATE_PATH)],
        exportRange={'in':.5,'out':1.5})
async def sdk(root,doc,negative=False):
    a=dict(project_id=doc['id'],expected_revision=snapshot_revision(doc),scope='marked',output_fps=60)
    if negative:
        async with stdio_client(parameters(root)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=8) as c:
                await c.initialize();assert TOOL not in {t.name for t in (await c.list_tools()).tools}
    async with stdio_client(parameters(root,FLAG,a['project_id'],a['expected_revision'])) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=8) as c:
            await c.initialize();tools={t.name:t for t in (await c.list_tools()).tools}
            assert tools[TOOL].annotations.read_only_hint and not tools[TOOL].annotations.open_world_hint
            if negative:
                for req,code in [(a|{'project_id':'other'},'4K_PLAN_NOT_APPROVED'),(a|{'expected_revision':'sha256:'+'0'*64},'4K_PLAN_NOT_APPROVED'),
                                 (a|{'output_fps':True},'INVALID_4K_PLAN_ARGUMENTS'),(a|{'output_fps':29},'4K_PLAN_INVALID_CADENCE'),
                                 (a|{'output_fps':'30000/1001'},'4K_PLAN_INVALID_CADENCE'),(a|{'path':PRIVATE_PATH},'INVALID_4K_PLAN_ARGUMENTS')]:
                    x=await c.call_tool(TOOL,req);assert x.is_error and code in x.model_dump_json(),x;assert PRIVATE_PATH not in x.model_dump_json()
                f=root/'projects'/(doc['id']+SUFFIX);before=f.read_bytes();f.write_text(json.dumps(doc|{'name':'stale'}))
                x=await c.call_tool(TOOL,a);assert x.is_error and 'REVISION_MISMATCH' in x.model_dump_json();f.write_bytes(before)
            out=[]
            for req in [a,a|{'scope':'whole','output_fps':None}]:
                x=await c.call_tool(TOOL,req);assert not x.is_error,x
                assert PRIVATE_PATH not in x.model_dump_json();out.append(x.structured_content)
            return out
class Output4kPlan(unittest.TestCase):
    def test_geometry_and_cadence(self):
        doc=fixture();summary=dict(revision=snapshot_revision(doc),durationFrames=60)
        r=plan(doc,summary,'marked',60)
        self.assertEqual((r['startFrame'],r['endFrameExclusive'],r['outputFrameCount']),(15,45,60))
        self.assertEqual((r['contentWidth'],r['contentHeight'],r['padLeft'],r['padRight']),(1212,2160,1314,1314))
        self.assertEqual(output_size.video_filters((3840,2160),(720,1280),False),'scale=1212:2160:flags=bicubic,pad=3840:2160:1314:0:color=black,setsar=1,')
        doc.update(width=3840,height=2160);r=plan(doc,summary,'whole',None)
        self.assertEqual((r['contentWidth'],r['contentHeight'],r['padLeft'],r['padTop']),(3840,2160,0,0))
        doc.update(width=720,height=720);r=plan(doc,summary,'whole',None);self.assertEqual(r['padLeft'],840)
        doc['clips'][0]['duration']=1001/30;summary['durationFrames']=1001
        self.assertEqual(plan(doc,summary,'whole','30000/1001')['outputFrameCount'],1000)
    def test_sdk(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);projects=root/'projects';projects.mkdir(mode=0o700);doc=fixture()
            f=write(projects,'fixture',doc);before=f.read_bytes()
            a,b=asyncio.run(sdk(root,doc,True));self.assertEqual(a['outputFrameCount'],60);self.assertEqual(b['outputFrameCount'],60)
            self.assertFalse(a['renderSubmitted']);self.assertFalse(a['resourceAvailabilityChecked'])
            self.assertEqual(f.read_bytes(),before);self.assertEqual(list(root.iterdir()),[projects])
if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--browser':
        root=Path(sys.argv[2]);doc=json.loads((root/'projects'/(sys.argv[3]+SUFFIX)).read_bytes());print(json.dumps(asyncio.run(sdk(root,doc))))
    else:unittest.main()
