"""XCH-14: actual private native FCPXML timing-only output via official SDK."""
import asyncio,hashlib,json,sys,tempfile,unittest
from pathlib import Path
from xml.etree import ElementTree as ET
from pydantic import TypeAdapter
from edit_preflight import snapshot_revision
from mcp_capability_report import CapabilityReport,capability_report
from test_mcp_approved_copy import parameters
from test_mcp_approved_edl import fixture,ID
from test_mcp_readonly import ClientSession,stdio_client

FLAG='--approve-offline-fcpxml-export'
TOOL='apply_approved_offline_fcpxml_export'


async def bridge(root,identifier):
    path=root/'projects'/(identifier+'.cutstudio.json');rev=snapshot_revision(json.loads(path.read_bytes()))
    async with stdio_client(parameters(root,FLAG,identifier,rev)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as c:
            await c.initialize()
            result=await c.call_tool(TOOL,{'project_id':identifier,'expected_revision':rev})
            if result.is_error:raise RuntimeError(result)
            return result.structured_content


class ScopedOfflineFCPXMLQA(unittest.TestCase):
    def test_official_exact_snapshot_private_relink_only(self):
        async def run():
            root=Path(self.enterContext(tempfile.TemporaryDirectory()))
            doc,path=fixture(root);before=path.read_bytes();rev=snapshot_revision(doc)
            req={'project_id':ID,'expected_revision':rev}
            async with stdio_client(parameters(root)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    self.assertNotIn(TOOL,{t.name for t in (await c.list_tools()).tools})
            dst=root/'mcp-package-output'
            async with stdio_client(parameters(root,FLAG,ID,rev)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    tools={t.name:t for t in (await c.list_tools()).tools}
                    self.assertFalse(tools[TOOL].annotations.read_only_hint)
                    self.assertFalse(tools[TOOL].annotations.open_world_hint)
                    forbidden=await c.call_tool(TOOL,req|{'path':'should-not-exist'})
                    self.assertTrue(forbidden.is_error,forbidden)
                    self.assertIn('INVALID_OFFLINE_FCPXML_ARGUMENTS',forbidden.model_dump_json())
                    path.write_text(json.dumps(doc|{'name':'different'}))
                    stale=await c.call_tool(TOOL,req)
                    self.assertTrue(stale.is_error,stale);self.assertIn('REVISION_MISMATCH',stale.model_dump_json())
                    self.assertEqual(list(dst.iterdir()),[])
                    path.write_bytes(before)
                    valid=await c.call_tool(TOOL,req);self.assertFalse(valid.is_error,valid)
                    receipt=valid.structured_content
                    self.assertTrue(receipt['requiresManualRelink']);self.assertFalse(receipt['physicalSourcesProbed'])
                    output=dst/(receipt['artifactId']+'.fcpxml')
                    data=output.read_bytes()
                    self.assertEqual(hashlib.sha256(data).hexdigest(),receipt['sha256'])
                    self.assertNotIn(b'PRIVATE',data)
                    parsed=ET.fromstring(data)
                    self.assertEqual(parsed.attrib,{'version':'1.14'})
                    self.assertEqual([e.get('src') for e in parsed.findall('.//media-rep')],
                        ['file:///__cut_studio_offline_relink__/SOURCE_001.mp4',
                         'file:///__cut_studio_offline_relink__/SOURCE_002.mp4'])
                    self.assertEqual([(n.tag,n.get('offset'),n.get('start'),n.get('duration')) for n in parsed.findall('.//spine/*')],
                        [('asset-clip','0s','2/25s','12/25s'),('gap','12/25s','0s','2/25s'),
                         ('asset-clip','14/25s','3/25s','8/25s')])
                    replay=await c.call_tool(TOOL,req)
                    self.assertTrue(replay.is_error,replay);self.assertIn('APPROVAL_ALREADY_USED',replay.model_dump_json())
                    self.assertEqual(list(dst.iterdir()),[output]);self.assertEqual(path.read_bytes(),before)
        asyncio.run(run())

    def test_effects_rejected_and_catalog_contract(self):
        report=TypeAdapter(CapabilityReport).validate_python(capability_report())
        row=next(x for x in report['availableModes'] if x['startupFlag']==FLAG)
        self.assertEqual(row['additionalTools'],[TOOL]);self.assertFalse(row['opensMedia'])
        async def run():
            root=Path(self.enterContext(tempfile.TemporaryDirectory()));doc,path=fixture(root)
            doc['clips'][1]['brightness']=0.1
            path.write_text(json.dumps(doc));rev=snapshot_revision(doc)
            async with stdio_client(parameters(root,FLAG,ID,rev)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    result=await c.call_tool(TOOL,{'project_id':ID,'expected_revision':rev})
                    self.assertTrue(result.is_error);self.assertIn('FCPXML_PLAIN_PROGRAM_REQUIRED',result.model_dump_json())
            self.assertEqual(list((root/'mcp-package-output').iterdir()),[])
        asyncio.run(run())


if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--browser-bridge':
        print(json.dumps(asyncio.run(bridge(Path(sys.argv[2]),sys.argv[3]))))
    else:unittest.main()
