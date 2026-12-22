"""CUT-22 native program clock through official MCP stdio."""
import asyncio,hashlib,json,sys,tempfile,unittest
from pathlib import Path
from pydantic import TypeAdapter
from fractional_project import ROOT,FORM,timecode_index
from mcp_capability_report import CapabilityReport,capability_report
from mcp_fractional_clock import _label
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

ID='6'*32
TOOL='inspect_native_fractional_clock'


def save(root,rate='30000/1001',start='00:00:59;29'):
    doc={'schema':FORM,'id':ID,'name':'PRIVATE_CLOCK_TITLE','frameRate':rate,'width':320,
         'height':180,'revision':5,'startTimecode':start,
         'cuts':[{'assetId':'private-source','sourceInFrame':4,'lengthFrames':5,'gapBeforeFrames':2}],
         'tailGapFrames':1}
    path=root/ROOT/(ID+'.json')
    path.write_text(json.dumps(doc))
    return path


def req(path,frame):
    return {'project_id':path.stem,'snapshot':hashlib.sha256(path.read_bytes()).hexdigest(),'frame':frame}


def scoped(root,request):
    return parameters(root,'--scope-native-fractional-clock',request['project_id'],request['snapshot'])


async def bridge(root,identifier,frame):
    request=req(root/ROOT/(identifier+'.json'),frame)
    async with stdio_client(scoped(root,request)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as c:
            await c.initialize()
            result=await c.call_tool(TOOL,request)
            if result.is_error:raise RuntimeError(result)
            return result.structured_content


class FractionClockTests(unittest.TestCase):
    def test_official_readonly_scope(self):
        async def run():
            root=Path(self.enterContext(tempfile.TemporaryDirectory()))
            (root/'projects').mkdir(mode=0o700)
            (root/ROOT).mkdir(mode=0o700)
            async with stdio_client(parameters(root)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    self.assertNotIn(TOOL,{t.name for t in (await c.list_tools()).tools})
            for rate,start,nextclock in (('30000/1001','00:00:59;29','00:01:00;02'),
                                         ('60000/1001','00:09:59;59','00:10:00;00'),
                                         ('24000/1001','23:59:59:23','00:00:00:00')):
                path=save(root,rate,start);before=path.read_bytes();request=req(path,1)
                async with stdio_client(scoped(root,request)) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=10) as c:
                        await c.initialize()
                        tools={t.name:t for t in (await c.list_tools()).tools}
                        self.assertTrue(tools[TOOL].annotations.read_only_hint)
                        self.assertFalse(tools[TOOL].annotations.open_world_hint)
                        result=await c.call_tool(TOOL,request)
                        self.assertFalse(result.is_error,result)
                        self.assertEqual(result.structured_content['timecode'],nextclock)
                        self.assertEqual(result.structured_content['endFrameExclusive'],8)
                        self.assertNotIn('PRIVATE_CLOCK_TITLE',result.model_dump_json())
                        self.assertNotIn('private-source',result.model_dump_json())
                        out=await c.call_tool(TOOL,request|{'frame':8})
                        self.assertTrue(out.structured_content['isExclusiveOut'])
                        self.assertEqual(out.structured_content['timecode'],out.structured_content['endTimecodeExclusive'])
                        for patch,code in (({'frame':9},'FRACTIONAL_FRAME_OUT_OF_RANGE'),
                                           ({'frame':True},'INVALID_FRACTIONAL_CLOCK_ARGUMENTS'),
                                           ({'project_id':'7'*32},'FRACTIONAL_CLOCK_OUTSIDE_SCOPE'),
                                           ({'path':str(path)},'INVALID_FRACTIONAL_CLOCK_ARGUMENTS')):
                            bad=await c.call_tool(TOOL,request|patch)
                            self.assertTrue(bad.is_error,bad);self.assertIn(code,bad.model_dump_json())
                        self.assertEqual(path.read_bytes(),before)
                        path.write_bytes(before+b' ')
                        bad=await c.call_tool(TOOL,request)
                        self.assertTrue(bad.is_error,bad);self.assertIn('FRACTIONAL_SNAPSHOT_MISMATCH',bad.model_dump_json())
        asyncio.run(run())

    def test_catalog_and_inverse_landmarks(self):
        report=TypeAdapter(CapabilityReport).validate_python(capability_report())
        self.assertTrue(report)
        for nominal,drop in ((24,0),(30,2),(60,4)):
            per_ten=nominal*600-9*drop
            day=per_ten*144
            indices={0,1,day-1,day,day+1}
            for minute in (1,2,9,10,11,59,60,61,719,1439):
                edge=minute*nominal*60-drop*(minute-minute//10)
                indices.update(range(edge-3,edge+4))
            for index in indices:
                self.assertEqual(timecode_index(_label(index,nominal,drop),nominal,drop),index%day)


if __name__=='__main__':
    if len(sys.argv)==5 and sys.argv[1]=='--browser-bridge':
        print(json.dumps(asyncio.run(bridge(Path(sys.argv[2]),sys.argv[3],int(sys.argv[4])))))
    else:unittest.main()
