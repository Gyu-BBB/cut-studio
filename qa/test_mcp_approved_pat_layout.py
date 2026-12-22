"""PST-09: exact PAT preflight over official local SDK, no pixel return."""
import asyncio,hashlib,json,struct,sys,tempfile,unittest
from pathlib import Path
from pydantic import TypeAdapter
from mcp_capability_report import CapabilityReport,capability_report
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

TOKEN='c'*32
FLAG='--approve-pat-layout'
TOOL='get_approved_pat_layout'
REQ={'approval_id':TOKEN,'scale':2,'columns':3,'rows':2}


def fixture(w=3,h=2,*,compression=0):
    rect=struct.pack('>IIII',0,0,h,w)
    name='PRIVATE PAT 🎨'.encode('utf-16-be')
    body=rect+struct.pack('>I',3)
    for chan in range(3):
        plane=struct.pack('>I',8)+rect+struct.pack('>HB',8,compression)
        plane+=bytes((20+x*25+y*15+chan*37)%256 for y in range(h) for x in range(w))
        body+=struct.pack('>II',1,len(plane))+plane
    body+=b'\0'*8
    return (struct.pack('>4sHIIIHHI',b'8BPT',1,1,1,3,h,w,len(name)//2)+name
            +b'\x03abc'+struct.pack('>II',3,len(body))+body)


RAW=fixture()


def seed(root,data=RAW):
    for name in ('projects','mcp-media-import'):(root/name).mkdir(mode=0o700,exist_ok=True)
    path=root/'mcp-media-import'/(TOKEN+'.pat')
    path.write_bytes(data);path.chmod(0o600)
    return path


def scoped(root,data=RAW):
    return parameters(root,FLAG,TOKEN,hashlib.sha256(data).hexdigest())


async def bridge(root):
    path=seed(root);before=path.read_bytes()
    async with stdio_client(scoped(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as c:
            await c.initialize()
            result=await c.call_tool(TOOL,REQ)
            if result.is_error:raise RuntimeError(result)
            assert path.read_bytes()==before
            return result.structured_content


class ApprovedPATLayoutQA(unittest.TestCase):
    def test_private_scoped_tile_geometry_and_digest(self):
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
                    for patch,code in (({'approval_id':'d'*32},'PAT_LAYOUT_NOT_APPROVED'),
                                       ({'path':'private.pat'},'INVALID_PAT_LAYOUT_ARGUMENTS'),
                                       ({'scale':True},'INVALID_PAT_LAYOUT_ARGUMENTS')):
                        bad=await c.call_tool(TOOL,REQ|patch)
                        self.assertTrue(bad.is_error,bad);self.assertIn(code,bad.model_dump_json())
                    path.write_bytes(RAW+b' ')
                    bad=await c.call_tool(TOOL,REQ);self.assertTrue(bad.is_error,bad)
                    self.assertIn('PAT_LAYOUT_DIGEST_MISMATCH',bad.model_dump_json())
                    path.write_bytes(RAW)
                    out=await c.call_tool(TOOL,REQ)
                    self.assertFalse(out.is_error,out)
                    self.assertEqual(out.structured_content,{'kind':'approved_pat_raw_rgb8_layout','tileWidth':3,
                        'tileHeight':2,'scale':2,'columns':3,'rows':2,'outputWidth':18,'outputHeight':8,
                        'acceptedByNativeLayout':True,'opaque':True,'registeredInEditor':False})
                    self.assertNotIn('PRIVATE PAT',out.model_dump_json());self.assertNotIn(str(root),out.model_dump_json())
            self.assertEqual(path.read_bytes(),RAW);self.assertEqual(list(path.parent.iterdir()),[path])
        asyncio.run(run())

    def test_geometry_limits_and_unsupported_variants(self):
        async def run():
            root=Path(self.enterContext(tempfile.TemporaryDirectory()))
            for data in (RAW[:-1],fixture(compression=1),RAW+b'blob',fixture(64,4)):
                seed(root,data)
                async with stdio_client(scoped(root,data)) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=10) as c:
                        await c.initialize()
                        result=await c.call_tool(TOOL,REQ|{'scale':8,'columns':4})
                        if data!=fixture(64,4):
                            self.assertTrue(result.is_error,result);self.assertIn('PAT_RAW_RGB8_REQUIRED',result.model_dump_json())
                        else:
                            self.assertFalse(result.is_error,result)
                            self.assertEqual(result.structured_content['outputWidth'],2048)
                            self.assertFalse(result.structured_content['acceptedByNativeLayout'])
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
