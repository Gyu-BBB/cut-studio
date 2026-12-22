"""PST-08: official SDK and independently encoded bounded two-stop GRD."""
import asyncio,hashlib,json,struct,sys,tempfile,unittest
from pathlib import Path
from pydantic import TypeAdapter
from mcp_capability_report import CapabilityReport,capability_report
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

TOKEN='e'*32
FLAG='--approve-grd-preview'
TOOL='get_approved_grd_preview'
REQ={'approval_id':TOKEN,'width':720,'height':720,'angle':90,'opacity_percent':80}


def n(fmt,*x):return struct.pack('>'+fmt,*x)
def i(s):return n('I',0)+s
def s(text):
    b=text.encode('utf-16-be')+b'\0\0'
    return n('I',len(b)//2)+b
def f(k,t,value):return i(k)+t+value
def o(cls,*fields):return s('')+i(cls)+n('I',len(fields))+b''.join(fields)
def li(*rows):return n('I',len(rows))+b''.join(b'Objc'+row for row in rows)
def en(a,b):return i(a)+i(b)
def at(v):return f(b'Lctn',b'long',n('i',v))
def mid(v):return f(b'Mdpn',b'long',n('i',v))
def color(loc,colors,mp):
    rgb=o(b'RGBC',*(f(channel,b'doub',n('d',value)) for channel,value in zip((b'Rd  ',b'Grn ',b'Bl  '),colors)))
    return o(b'Clrt',f(b'Type',b'enum',en(b'Clry',b'UsrS')),at(loc),mid(mp),f(b'Clr ',b'Objc',rgb))
def alpha(loc,amount):
    return o(b'TrnS',at(loc),mid(50),f(b'Opct',b'UntF',b'#Prc'+n('d',amount)))


def fixture(*,smooth=0,midpoint=50,end=4096):
    grad=o(b'Grdn',f(b'Nm  ',b'TEXT',s('PRIVATE custom gradient 🌈')),
        f(b'GrdF',b'enum',en(b'GrdF',b'CstS')),f(b'Intr',b'doub',n('d',smooth)),
        f(b'Clrs',b'VlLs',li(color(0,(255,0,0),midpoint),color(end,(0,0,255),50))),
        f(b'Trns',b'VlLs',li(alpha(0,100),alpha(4096,50))))
    return b'8BGR'+n('HI',5,16)+o(b'null',f(b'GrdL',b'VlLs',li(o(b'Grdn',f(b'Grad',b'Objc',grad)))))


RAW=fixture()


def seed(root,data=RAW):
    for name in ('projects','mcp-media-import'):(root/name).mkdir(mode=0o700,exist_ok=True)
    path=root/'mcp-media-import'/(TOKEN+'.grd')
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


class ApprovedGRDPreviewQA(unittest.TestCase):
    def test_official_private_readonly_and_exact_approval(self):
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
                    for patch,code in (({'approval_id':'f'*32},'GRD_PREVIEW_NOT_APPROVED'),
                       ({'path':'private.grd'},'INVALID_GRD_PREVIEW_ARGUMENTS'),
                       ({'opacity_percent':True},'INVALID_GRD_PREVIEW_ARGUMENTS'),
                       ({'angle':360},'INVALID_GRD_PREVIEW_ARGUMENTS')):
                        bad=await c.call_tool(TOOL,REQ|patch)
                        self.assertTrue(bad.is_error,bad);self.assertIn(code,bad.model_dump_json())
                    path.write_bytes(RAW+b' ')
                    bad=await c.call_tool(TOOL,REQ);self.assertTrue(bad.is_error,bad)
                    self.assertIn('GRD_PREVIEW_DIGEST_MISMATCH',bad.model_dump_json())
                    path.write_bytes(RAW)
                    out=await c.call_tool(TOOL,REQ)
                    self.assertFalse(out.is_error,out)
                    self.assertEqual(out.structured_content,{'kind':'approved_grd_two_endpoint_preview',
                        'width':720,'height':720,'angle':90,'opacityPercent':80,
                        'colors':[{'at':0,'value':'#ff0000'},{'at':4096,'value':'#0000ff'}],
                        'alphas':[{'at':0,'value':100.0},{'at':4096,'value':50.0}],
                        'namesIncluded':False,'registeredInEditor':False})
                    self.assertNotIn('PRIVATE',out.model_dump_json());self.assertNotIn(str(root),out.model_dump_json())
            self.assertEqual(path.read_bytes(),RAW);self.assertEqual(list(path.parent.iterdir()),[path])
        asyncio.run(run())

    def test_unsupported_smoothing_midpoints_or_bad_structure(self):
        async def run():
            root=Path(self.enterContext(tempfile.TemporaryDirectory()))
            for data in (fixture(smooth=3),fixture(midpoint=20),fixture(end=4000),RAW[:-1]):
                seed(root,data)
                async with stdio_client(scoped(root,data)) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=10) as c:
                        await c.initialize()
                        result=await c.call_tool(TOOL,REQ)
                        self.assertTrue(result.is_error,result);self.assertIn('GRD_TWO_ENDPOINT_LINEAR_REQUIRED',result.model_dump_json())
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
