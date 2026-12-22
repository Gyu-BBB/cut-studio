"""PST-12: signed-off local bytes, native check, and redacted per-file reasons."""
import asyncio,hashlib,json,sys,tempfile,unittest
from pathlib import Path
from pydantic import TypeAdapter
from mcp_capability_report import CapabilityReport,capability_report
from mcp_visual_preset_batch import SCHEMA
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

TOKEN='f'*32
FLAG='--approve-visual-preset-batch'
TOOL='get_approved_visual_preset_batch'
CUBE='LUT_3D_SIZE 2\n'+'\n'.join(f'{r} {g} {b}' for b in range(2) for g in range(2) for r in range(2))+'\n'
BASE={'schema':'cut-studio.visual-preset','version':1,'name':'Private sample Title','release':2,
      'settings':{'effects':[{'type':'posterize','enabled':True,'levels':8}]}}
TEXTS=[json.dumps(p) if isinstance(p,dict) else p for p in (
    BASE,BASE|{'version':42},BASE|{'lut':{'name':'Private LUT Label','cube':CUBE}},
    BASE|{'lut':{'name':'Private missing','cube':''}},
    BASE|{'lut':{'name':'Private invalid','cube':'LUT_3D_SIZE 2\nNaN 0 0\n'}},'{')]


def bundle(entries):return json.dumps({'schema':SCHEMA,'version':1,'entries':entries}).encode()


RAW=bundle(TEXTS)


def seed(root,data=RAW):
    for name in ('projects','mcp-media-import'):(root/name).mkdir(mode=0o700,exist_ok=True)
    path=root/'mcp-media-import'/(TOKEN+'.cutpreset-batch.json')
    path.write_bytes(data);path.chmod(0o600)
    return path


def scoped(root,data=RAW):
    return parameters(root,FLAG,TOKEN,hashlib.sha256(data).hexdigest())


async def bridge(root):
    path=seed(root);before=path.read_bytes()
    async with stdio_client(scoped(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as c:
            await c.initialize()
            result=await c.call_tool(TOOL,{'approval_id':TOKEN})
            if result.is_error:raise RuntimeError(result)
            assert path.read_bytes()==before
            return result.structured_content


class VisualPresetBatchQA(unittest.TestCase):
    def test_exact_official_scope_and_redacted_dependency_status(self):
        async def run():
            root=Path(self.enterContext(tempfile.TemporaryDirectory()));path=seed(root)
            async with stdio_client(parameters(root)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize();default={t.name for t in (await c.list_tools()).tools}
                    self.assertNotIn(TOOL,default)
            async with stdio_client(scoped(root)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    tools={t.name:t for t in (await c.list_tools()).tools}
                    self.assertEqual(set(tools),default|{TOOL})
                    self.assertTrue(tools[TOOL].annotations.read_only_hint);self.assertFalse(tools[TOOL].annotations.open_world_hint)
                    for patch,error in (({'approval_id':'e'*32},'VISUAL_PRESET_BATCH_NOT_APPROVED'),
                                         ({'approval_id':TOKEN,'path':'private.json'},'INVALID_VISUAL_PRESET_BATCH_ARGUMENTS')):
                        bad=await c.call_tool(TOOL,patch);self.assertTrue(bad.is_error,bad)
                        self.assertIn(error,bad.model_dump_json())
                    path.write_bytes(RAW+b' ')
                    bad=await c.call_tool(TOOL,{'approval_id':TOKEN});self.assertTrue(bad.is_error,bad)
                    self.assertIn('VISUAL_PRESET_BATCH_DIGEST_MISMATCH',bad.model_dump_json())
                    path.write_bytes(RAW)
                    result=await c.call_tool(TOOL,{'approval_id':TOKEN})
                    self.assertFalse(result.is_error,result)
                    out=result.structured_content;rows=out['rows']
                    self.assertEqual((out['validCount'],out['rejectedCount'],out['installed'],out['libraryChecked']),(2,4,False,False))
                    self.assertEqual([(row['slot'],row['status'],row.get('reason')) for row in rows],
                        [(1,'valid',None),(2,'invalid','unsupported_format'),(3,'valid',None),
                         (4,'invalid','missing_embedded_lut'),(5,'invalid','invalid_embedded_lut'),(6,'invalid','invalid_json')])
                    self.assertEqual(rows[2],{'slot':3,'status':'valid','selectableByNativePicker':True,'effectCount':1,
                                     'motionCount':0,'transformCount':0,'hasEmbeddedLut':True,'release':2})
                    for private in ('Private','LUT_3D_SIZE',str(root)):
                        self.assertNotIn(private,result.model_dump_json())
            self.assertEqual(path.read_bytes(),RAW);self.assertFalse((root/'luts').exists())
        asyncio.run(run())

    def test_bundle_cap_and_catalog_schema(self):
        row=next(x for x in TypeAdapter(CapabilityReport).validate_python(capability_report())['availableModes']
                 if x['startupFlag']==FLAG)
        self.assertEqual(row['additionalTools'],[TOOL]);self.assertTrue(row['opensMedia'])
        async def run():
            root=Path(self.enterContext(tempfile.TemporaryDirectory()));data=bundle(TEXTS+['{}']);seed(root,data)
            async with stdio_client(scoped(root,data)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    result=await c.call_tool(TOOL,{'approval_id':TOKEN})
                    self.assertTrue(result.is_error,result);self.assertIn('VISUAL_PRESET_BATCH_UNSUPPORTED_ENVELOPE',result.model_dump_json())
        asyncio.run(run())


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--browser-bridge':
        print(json.dumps(asyncio.run(bridge(Path(sys.argv[2])))))
    else:unittest.main()
