"""PST-10 read-only fixed RGB palette parity and exact owner approval."""
import asyncio,hashlib,json,struct,sys,tempfile,unittest
from pathlib import Path
from pydantic import TypeAdapter
from mcp_capability_report import CapabilityReport,capability_report
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

TOOL='get_approved_ase_palette'
FLAG='--approve-ase-palette'
TOKEN='a'*32
EXPECTED=['#0080ff','#80bf40','#010203']


def body(text,values,kind=2):
    name=text.encode('utf-16-be')+b'\0\0'
    return struct.pack('>H',len(name)//2)+name+struct.pack('>4sfffH',b'RGB ',*values,kind)


def fixture(*blocks):
    return struct.pack('>4sHHI',b'ASEF',1,0,len(blocks))+b''.join(
        struct.pack('>HI',tag,len(raw))+raw for tag,raw in blocks)


RAW=fixture((1,body('Private name 한글 🎨',(0,.5,1))),(1,body('Private second',(.5,.75,.25))),
            (1,body('Private third',(1/255,2/255,3/255))))


def seed(root,data=RAW):
    for name in ('projects','mcp-media-import'):(root/name).mkdir(mode=0o700,exist_ok=True)
    path=root/'mcp-media-import'/(TOKEN+'.ase')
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


class ApprovedASEPaletteQA(unittest.TestCase):
    def test_official_approved_rgb_and_mismatch(self):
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
                    self.assertEqual(set(tools),default|{TOOL});self.assertTrue(tools[TOOL].annotations.read_only_hint)
                    self.assertFalse(tools[TOOL].annotations.open_world_hint)
                    for q,error in (({'approval_id':'b'*32},'ASE_PALETTE_NOT_APPROVED'),
                                    ({'approval_id':TOKEN,'path':'private.ase'},'INVALID_ASE_PALETTE_ARGUMENTS')):
                        bad=await c.call_tool(TOOL,q);self.assertTrue(bad.is_error,bad);self.assertIn(error,bad.model_dump_json())
                    path.write_bytes(RAW+b' ')
                    bad=await c.call_tool(TOOL,{'approval_id':TOKEN});self.assertTrue(bad.is_error,bad)
                    self.assertIn('ASE_PALETTE_DIGEST_MISMATCH',bad.model_dump_json())
                    path.write_bytes(RAW);path.chmod(0o644)
                    bad=await c.call_tool(TOOL,{'approval_id':TOKEN});self.assertTrue(bad.is_error,bad)
                    self.assertIn('ASE_PALETTE_SOURCE_UNAVAILABLE',bad.model_dump_json())
                    path.chmod(0o600)
                    out=await c.call_tool(TOOL,{'approval_id':TOKEN})
                    self.assertFalse(out.is_error,out)
                    self.assertEqual(out.structured_content,{'kind':'approved_ase_fixed_rgb_palette','version':'1.0',
                        'colors':EXPECTED,'colorCount':3,'namesIncluded':False,'storedInEditor':False})
                    self.assertNotIn('Private name',out.model_dump_json());self.assertNotIn(str(root),out.model_dump_json())
                    self.assertEqual((await c.call_tool(TOOL,{'approval_id':TOKEN})).structured_content,out.structured_content)
            self.assertEqual(path.read_bytes(),RAW)
            self.assertEqual(list(path.parent.iterdir()),[path])
        asyncio.run(run())

    def test_non_rgb_modes_and_bad_data_are_rejected(self):
        async def run():
            root=Path(self.enterContext(tempfile.TemporaryDirectory()))
            for data in (RAW[:-1],fixture((1,body('spot',(0,1,0),1))),
                         fixture((1,body('nan',(0,float('nan'),1)))),fixture((0xc001,b'\0\0'))):
                seed(root,data)
                async with stdio_client(scoped(root,data)) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=10) as c:
                        await c.initialize()
                        bad=await c.call_tool(TOOL,{'approval_id':TOKEN})
                        self.assertTrue(bad.is_error,bad);self.assertIn('ASE_RGB_FIXED_PALETTE_REQUIRED',bad.model_dump_json())
        asyncio.run(run())

    def test_catalog(self):
        row=next(x for x in TypeAdapter(CapabilityReport).validate_python(capability_report())['availableModes']
                 if x['startupFlag']==FLAG)
        self.assertEqual(row['additionalTools'],[TOOL]);self.assertTrue(row['opensMedia'])
        self.assertEqual(row['access'],'read_only')


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--browser-bridge':
        print(json.dumps(asyncio.run(bridge(Path(sys.argv[2])))))
    else:unittest.main()
