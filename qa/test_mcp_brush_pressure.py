import asyncio,json,sys,tempfile,unittest
from pathlib import Path
from mcp_read_store import SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,stdio_client,write
FLAG='--approve-brush-pressure'
TOOL='inspect_approved_brush_pressure'
def fixture():
    tip=dict(curve='firm',hardness=1,texture='smooth',spacing=.5)
    return dict(id='fixture',version=1,width=1280,height=720,fps=30,name=PRIVATE_PATH,
        assets=[dict(id='paint',name=PRIVATE_PATH,type='image',width=1280,height=720,duration=5,hasAudio=False)],
        tracks=[dict(id='v1',type='visual')],clips=[dict(id='still',kind='image',assetId='paint',trackId='v1',start=0,
            duration=1,sourceIn=0,brushDocument=dict(version=1,width=1280,height=720,strokes=[
              dict(erase=False,width=100,color='#ff0000',points=[[150,150,.25],[350,150,.85]],tip=tip)]))])
async def sdk(root,doc,num=1,negative=False):
    clip=doc['clips'][0]
    args=dict(project_id=doc['id'],clip_id=clip['id'],track_id=clip['trackId'],stroke_number=num,expected_revision=snapshot_revision(doc))
    if negative:
        async with stdio_client(parameters(root)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=8) as c:
                await c.initialize();assert TOOL not in {x.name for x in (await c.list_tools()).tools}
    async with stdio_client(parameters(root,FLAG,args['project_id'],args['clip_id'],args['track_id'],str(num),args['expected_revision'])) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=8) as c:
            await c.initialize();tools={t.name:t for t in (await c.list_tools()).tools}
            assert tools[TOOL].annotations.read_only_hint and not tools[TOOL].annotations.open_world_hint
            if negative:
                for req,code in [(args|{'stroke_number':2},'BRUSH_PRESSURE_NOT_APPROVED'),(args|{'stroke_number':True},'INVALID_BRUSH_PRESSURE_ARGUMENTS'),
                                 (args|{'clip_id':'other'},'BRUSH_PRESSURE_NOT_APPROVED'),(args|{'path':PRIVATE_PATH},'INVALID_BRUSH_PRESSURE_ARGUMENTS')]:
                    x=await c.call_tool(TOOL,req);assert x.is_error and code in x.model_dump_json(),x
                    assert PRIVATE_PATH not in x.model_dump_json()
            result=await c.call_tool(TOOL,args)
            assert not result.is_error,result
            assert PRIVATE_PATH not in result.model_dump_json() and '#ff0000' not in result.model_dump_json()
            return result.structured_content
class BrushPressure(unittest.TestCase):
    def test_sdk(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);projects=root/'projects';projects.mkdir(mode=0o700)
            doc=fixture();file=write(projects,'fixture',doc);before=file.read_bytes()
            r=asyncio.run(sdk(root,doc,negative=True));g=r['geometry']
            self.assertEqual(g['dabCount'],5);self.assertEqual(g['spacingPx'],50)
            self.assertEqual(g['minRadiusPx'],10.156);self.assertEqual(g['maxRadiusPx'],38.206)
            self.assertEqual(g['minPressure'],.25);self.assertEqual(g['maxPressure'],.85)
            self.assertFalse(g['truncated']);self.assertFalse(r['filesVerified'])
            self.assertEqual(file.read_bytes(),before);self.assertFalse((root/'media').exists())
if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--browser':
        root=Path(sys.argv[2]);doc=json.loads((root/'projects'/(sys.argv[3]+SUFFIX)).read_bytes())
        async def all_strokes():return [await sdk(root,doc,n) for n in range(1,len(doc['clips'][0]['brushDocument']['strokes'])+1)]
        print(json.dumps(asyncio.run(all_strokes())))
    else:unittest.main()
