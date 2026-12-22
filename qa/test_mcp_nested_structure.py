"""CUT-17: exact redacted protected native graph metadata via the official SDK."""
import asyncio,json,sys,tempfile,unittest
from pathlib import Path
from pydantic import TypeAdapter
from mcp_capability_report import CapabilityReport,capability_report
from mcp_read_store import SUFFIX
from nested_project_store import revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client,write

TOOL='inspect_native_nested_structure'
ID='nest-native-private-graph'


def fixture():
    return {'id':ID,'version':1,'name':'PRIVATE_GRAPH_TITLE','width':1280,'height':720,'fps':30,
        'assets':[{'id':'private-still','type':'image','hasAudio':False,'width':160,'height':90}],
        'tracks':[{'id':'private-lane','type':'visual','name':'PRIVATE_LANE_NAME'}],'clips':[],
        'nestedTimeline':{'version':1,'projectId':ID,'trackId':'private-lane','fps':30,'instances':[
          {'id':'private-left','kind':'sequence','sequenceId':'private-toplevel','startFrame':2,'sourceFrame':1,'lengthFrames':2},
          {'id':'private-right','kind':'sequence','sequenceId':'private-toplevel','startFrame':7,'sourceFrame':0,'lengthFrames':3}],
        'children':[{'id':'private-toplevel','durationFrames':3,'items':[
          {'id':'private-middle','kind':'sequence','sequenceId':'private-inner','startFrame':0,'sourceFrame':0,'lengthFrames':3}]},
        {'id':'private-inner','durationFrames':3,'items':[
          {'id':'private-leaf','kind':'media','assetId':'private-still','startFrame':0,'sourceFrame':0,'lengthFrames':3}]}]}}


def cli(root,doc):
    return parameters(root,'--scope-native-nested-structure',doc['id'],revision(doc))


async def scoped(root,doc):
    async with stdio_client(cli(root,doc)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as c:
            await c.initialize()
            out=await c.call_tool(TOOL,{'project_id':doc['id'],'expected_revision':revision(doc)})
            if out.is_error:raise RuntimeError(out)
            return out.structured_content


class NestedStructureQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects';self.folder.mkdir(mode=0o700)
        self.doc=fixture()
        self.file=write(self.folder,ID,self.doc);self.before=self.file.read_bytes()

    def test_scoped_official_structure_is_private_and_has_no_media_access(self):
        async def run():
            async with stdio_client(parameters(self.root)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    self.assertNotIn(TOOL,{t.name for t in (await c.list_tools()).tools})
            async with stdio_client(cli(self.root,self.doc)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    tools={t.name:t for t in (await c.list_tools()).tools}
                    self.assertTrue(all(t.annotations.read_only_hint for t in tools.values()))
                    self.assertFalse(tools[TOOL].annotations.open_world_hint)
                    req={'project_id':ID,'expected_revision':revision(self.doc)}
                    for patch,code in (({'project_id':'nest-native-other'},'NESTED_STRUCTURE_OUTSIDE_SCOPE'),
                                       ({'expected_revision':'0'*64},'NESTED_STRUCTURE_OUTSIDE_SCOPE'),
                                       ({'path':'external-path'},'INVALID_NESTED_STRUCTURE_ARGUMENTS')):
                        out=await c.call_tool(TOOL,req|patch)
                        self.assertTrue(out.is_error,out);self.assertIn(code,out.model_dump_json())
                    legacy=await c.call_tool('get_timeline',{'project_id':ID})
                    self.assertTrue(legacy.is_error,legacy)
                    self.file.write_text(json.dumps(self.doc|{'name':'new revision'}))
                    stale=await c.call_tool(TOOL,req)
                    self.assertTrue(stale.is_error,stale);self.assertIn('REVISION_MISMATCH',stale.model_dump_json())
                    self.file.write_bytes(self.before)
                    good=await c.call_tool(TOOL,req)
                    self.assertFalse(good.is_error,good)
                    for token in ('PRIVATE_GRAPH_TITLE','PRIVATE_LANE_NAME','private-still','private-inner','private-left',str(self.root)):
                        self.assertNotIn(token,good.model_dump_json())
                    data=good.structured_content
                    self.assertFalse(data['physicalSourcesChecked'])
                    self.assertEqual((data['childSequenceCount'],data['placementCount'],data['resolvedLeafCount'],
                                      data['maximumExpandedLeafDepth']),(2,2,2,2))
                    self.assertEqual(data['placements'],[{'startFrame':2,'endFrameExclusive':4,'sourceInFrame':1,'sourceOutFrameExclusive':3},
                        {'startFrame':7,'endFrameExclusive':10,'sourceInFrame':0,'sourceOutFrameExclusive':3}])
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.before)
        self.assertEqual(list(self.root.iterdir()),[self.folder])

    def test_native_graph_rejects_cycle_reference_and_collision(self):
        async def run():
            async def reject(doc,code):
                self.file.write_text(json.dumps(doc))
                async with stdio_client(cli(self.root,doc)) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=10) as c:
                        await c.initialize()
                        out=await c.call_tool(TOOL,{'project_id':ID,'expected_revision':revision(doc)})
                        self.assertTrue(out.is_error,out);self.assertIn(code,out.model_dump_json())
                        self.assertIsNone(out.structured_content)
            d=fixture()
            d['nestedTimeline']['children'][0]['items'][0]['sequenceId']='private-toplevel'
            await reject(d,'NESTED_GRAPH_INVALID')
            d=fixture()
            d['assets']=[]
            await reject(d,'NESTED_GRAPH_INVALID')
            d=fixture()
            d['tracks'][0]['locked']=True
            await reject(d,'NESTED_GRAPH_INVALID')
            d=fixture()
            d['clips']=[{'id':'overlap','kind':'image','assetId':'private-still','trackId':'private-lane','start':0,'duration':.2}]
            await reject(d,'NESTED_GRAPH_INVALID')
        asyncio.run(run())

    def test_typed_catalog_reports_readonly_without_media_access(self):
        report=TypeAdapter(CapabilityReport).validate_python(capability_report())
        [mode]=[r for r in report['availableModes'] if r['startupFlag']=='--scope-native-nested-structure']
        self.assertEqual((mode['access'],mode['opensMedia'],mode['requiresExactOperatorApproval']),('read_only',False,True))
        self.assertEqual(mode['additionalTools'],[TOOL])


if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--browser-bridge':
        root,ident=Path(sys.argv[2]),sys.argv[3]
        doc=json.loads((root/'projects'/(ident+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(scoped(root,doc))))
    else:unittest.main()
