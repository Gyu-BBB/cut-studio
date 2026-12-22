"""Official SDK proof for exact private synthetic native ABR layout."""
import asyncio
from hashlib import sha256
import json
from pathlib import Path
from struct import pack
import sys
import tempfile
import unittest

from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,stdio_client

TOOL='get_approved_abr_layout'
TOKEN='a'*32


def fixture(*,dynamic=False,nonbar=False):
    def text(s):return pack('>I',len(s)+1)+(s+'\0').encode('utf-16-be')
    def ident(s):return pack('>I',0 if len(s)==4 else len(s))+s.encode('ascii')
    def field(k,t,value):return ident(k)+t.encode('ascii')+value
    def obj(k,*fields):return text('')+ident(k)+pack('>I',len(fields))+b''.join(fields)
    def unit(k,u,n):return field(k,'UntF',u.encode('ascii')+pack('>d',n))
    def string(k,s):return field(k,'TEXT',text(s))
    def boolean(k,v):return field(k,'bool',bytes([v]))
    def sect(key,body):return b'8BIM'+key.encode('ascii')+pack('>I',len(body))+body
    guid='12345678-90ab-cdef-0123-123456789abc'
    mask=bytearray(0 if y<2 or y>5 else 255 if 5<=x<=10 else 128 if 3<=x<=12 else 0 for y in range(8) for x in range(16))
    if nonbar:mask[3*16+5]=0
    payload=bytes([len(guid)])+guid.encode('ascii')+bytes(264)+pack('>iiiiHB',0,0,8,16,8,0)+mask
    sample=pack('>I',len(payload))+payload+bytes(-len(payload)%4)
    tip=obj('sampledBrush',string('sampledData',guid),unit('Dmtr','#Pxl',16),unit('Angl','#Ang',0),
            unit('Rndn','#Prc',100),unit('Spcn','#Prc',100),boolean('Intr',True),boolean('flipX',False),boolean('flipY',False))
    preset=obj('brushPreset',string('Nm  ','Private geometric sample'),field('Brsh','Objc',tip),boolean('useTipDynamics',dynamic))
    desc=pack('>I',16)+obj('null',field('Brsh','VlLs',pack('>I',1)+b'Objc'+preset))
    return pack('>HH',6,2)+sect('samp',sample)+sect('desc',desc)


def staged(root):
    return root/'mcp-media-import'/(TOKEN+'.abr')


async def report(root,raw):
    async with stdio_client(parameters(root,'--approve-abr-layout',TOKEN,sha256(raw).hexdigest())) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=10) as c:
            await c.initialize()
            r=await c.call_tool(TOOL,{'approval_id':TOKEN});assert not r.is_error,r
            return r.structured_content


EXPECTED={'kind':'approved_abr_geometric_layout','tipWidth':16,'tipHeight':8,'diameterPx':16,'spacingPercent':100,
          'dabWidth':16,'dabHeight':8,'visibleWidth':10,'visibleHeight':4,'installedInEditor':False}


class AbrLayoutQA(unittest.TestCase):
    def test_sdk_reads_exact_shape_without_install_or_disclosure(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        (root/'projects').mkdir(mode=0o700);(root/'mcp-media-import').mkdir(mode=0o700)
        p=staged(root)
        def stage(raw):
            p.write_bytes(raw);p.chmod(0o600)
        raw=fixture();stage(raw)
        async def run():
            async with stdio_client(parameters(root,'--approve-abr-layout',TOKEN,sha256(raw).hexdigest())) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    tool=next(t for t in (await c.list_tools()).tools if t.name==TOOL)
                    self.assertTrue(tool.annotations.read_only_hint)
                    r=await c.call_tool(TOOL,{'approval_id':TOKEN})
                    self.assertFalse(r.is_error,r);self.assertEqual(r.structured_content,EXPECTED)
                    for private in ('Private geometric sample',str(p),sha256(raw).hexdigest(),TOKEN):
                        self.assertNotIn(private,r.model_dump_json())
                    for args,code in (({'approval_id':'b'*32},'ABR_LAYOUT_NOT_APPROVED'),
                                      ({'approval_id':TOKEN,'path':PRIVATE_PATH},'INVALID_ABR_LAYOUT_ARGUMENTS')):
                        r=await c.call_tool(TOOL,args);self.assertTrue(r.is_error,r)
                        self.assertIn(code,r.model_dump_json());self.assertNotIn(PRIVATE_PATH,r.model_dump_json())
                    stage(fixture(dynamic=True))
                    r=await c.call_tool(TOOL,{'approval_id':TOKEN});self.assertIn('ABR_LAYOUT_DIGEST_MISMATCH',r.model_dump_json())
            for unsupported in (fixture(dynamic=True),fixture(nonbar=True)):
                stage(unsupported)
                async with stdio_client(parameters(root,'--approve-abr-layout',TOKEN,sha256(unsupported).hexdigest())) as (recv,send):
                    async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                        await c.initialize()
                        r=await c.call_tool(TOOL,{'approval_id':TOKEN})
                        self.assertTrue(r.is_error,r);self.assertIn('ABR_LAYOUT_GEOMETRIC_TIP_REQUIRED',r.model_dump_json())
            stage(raw)
        asyncio.run(run())
        self.assertEqual(p.read_bytes(),raw);self.assertFalse((root/'media').exists());self.assertFalse(list((root/'projects').iterdir()))


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--browser-fixture':
        root=Path(sys.argv[2]);staging=root/'mcp-media-import';staging.mkdir(mode=0o700)
        raw=fixture();p=staged(root);p.write_bytes(raw);p.chmod(0o600)
        print(json.dumps(asyncio.run(report(root,raw))))
    else:unittest.main()
