"""PST-11: pinned small CUBE and native-convention RGB8 diagnostic via SDK."""
import asyncio,hashlib,json,sys,tempfile,unittest
from pathlib import Path
from pydantic import TypeAdapter
from mcp_capability_report import CapabilityReport,capability_report
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

TOKEN='b'*32
FLAG='--approve-cube-diagnostics'
TOOL='get_approved_cube_diagnostics'
COLORS=((255,0,255),(255,64,0),(63,192,128))
RAW=('TITLE "PRIVATE LUT NAME"\nDOMAIN_MIN 0 0 0\nDOMAIN_MAX 1 1 1\nLUT_3D_SIZE 2\n'+
     '\n'.join(f'{b} {1-r} {g}' for b in range(2) for g in range(2) for r in range(2))+'\n').encode()

def req(in_rgb):
    return dict(approval_id=TOKEN,red=in_rgb[0],green=in_rgb[1],blue=in_rgb[2])


def seed(root,data=RAW):
    for name in ('projects','mcp-media-import'):(root/name).mkdir(mode=0o700,exist_ok=True)
    path=root/'mcp-media-import'/(TOKEN+'.cube')
    path.write_bytes(data);path.chmod(0o600)
    return path


def scoped(root,data=RAW):
    return parameters(root,FLAG,TOKEN,hashlib.sha256(data).hexdigest())


async def bridge(root):
    path=seed(root);before=path.read_bytes()
    async with stdio_client(scoped(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as c:
            await c.initialize()
            results=[]
            for rgb in COLORS:
                result=await c.call_tool(TOOL,req(rgb))
                if result.is_error:raise RuntimeError(result)
                results.append(result.structured_content)
            assert path.read_bytes()==before
            return results


class CubeDiagnosticsQA(unittest.TestCase):
    def test_official_private_readonly_and_sample(self):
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
                    request=req(COLORS[0])
                    for patch,code in (({'approval_id':'d'*32},'CUBE_DIAGNOSTICS_NOT_APPROVED'),
                                      ({'path':'private.cube'},'INVALID_CUBE_DIAGNOSTICS_ARGUMENTS'),
                                      ({'red':True},'INVALID_CUBE_DIAGNOSTICS_ARGUMENTS')):
                        bad=await c.call_tool(TOOL,request|patch)
                        self.assertTrue(bad.is_error,bad);self.assertIn(code,bad.model_dump_json())
                    path.write_bytes(RAW+b' ')
                    bad=await c.call_tool(TOOL,request);self.assertTrue(bad.is_error,bad)
                    self.assertIn('CUBE_DIAGNOSTICS_DIGEST_MISMATCH',bad.model_dump_json())
                    path.write_bytes(RAW)
                    for rgb in COLORS:
                        result=await c.call_tool(TOOL,req(rgb));self.assertFalse(result.is_error,result)
                        report=result.structured_content
                        self.assertEqual(report['outputRgb8'],[rgb[2],255-rgb[0],rgb[1]])
                        self.assertEqual((report['gridSize'],report['gridPointCount']),(2,8))
                        self.assertFalse(report['registeredInEditor'])
                        self.assertNotIn('PRIVATE LUT NAME',result.model_dump_json())
                        self.assertNotIn(str(root),result.model_dump_json())
            self.assertEqual(path.read_bytes(),RAW);self.assertFalse((root/'luts').exists())
        asyncio.run(run())

    def test_non_normalized_or_incomplete_source_rejected(self):
        async def run():
            root=Path(self.enterContext(tempfile.TemporaryDirectory()))
            for data in (RAW[:-5], RAW.replace(b'DOMAIN_MAX 1 1 1',b'DOMAIN_MAX 1 1 2'), RAW.replace(b'0 1 0\n',b'NaN 1 0\n'),
                         b'LUT_3D_SIZE 5\n'+b'1 1 1\n'*125):
                seed(root,data)
                async with stdio_client(scoped(root,data)) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=10) as c:
                        await c.initialize()
                        bad=await c.call_tool(TOOL,req(COLORS[2]));self.assertTrue(bad.is_error,bad)
                        self.assertIn('CUBE_NORMALIZED_3D_REQUIRED',bad.model_dump_json())
        asyncio.run(run())

    def test_capability_schema(self):
        row=next(x for x in TypeAdapter(CapabilityReport).validate_python(capability_report())['availableModes']
                 if x['startupFlag']==FLAG)
        self.assertEqual(row['additionalTools'],[TOOL]);self.assertTrue(row['opensMedia'])
        self.assertEqual(row['access'],'read_only')


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--browser-bridge':
        print(json.dumps(asyncio.run(bridge(Path(sys.argv[2])))))
    else:unittest.main()
