"""Official MCP one-step ATN posterize preflight with synthetic fixtures only."""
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

TOOL='get_approved_atn_posterize'
TOKEN='a'*32


def fixture(*,gray=False,dialog=False,levels=4):
    def u(n):return pack('>I',n)
    def txt(s):return u(len(s)+1)+(s+'\0').encode('utf-16-be')
    label=b'Synthetic preview only'
    desc=txt('')+u(0)+b'null'+u(1)+u(0)+b'Lvlslong'+u(levels)
    step=bytes((0,1,dialog,0))+b'long'+(b'Dstt' if gray else b'Pstr')+u(len(label))+label
    step+=u(0) if gray else u(0xffffffff)+desc
    return u(16)+txt('Private synthetic action set')+b'\x01'+u(1)+bytes(6)+txt('Private synthetic action')+bytes(1)+u(1)+step


def staged(root):
    return root/'mcp-media-import'/(TOKEN+'.atn')


def flags(raw):
    return ('--approve-atn-posterize',TOKEN,sha256(raw).hexdigest())


EXPECTED=dict(kind='approved_atn_posterize_preflight',version=16,nativeEffect='posterize',levels=4,applied=False)


class AtnPosterizeQA(unittest.TestCase):
    def test_sdk_exact_source_and_private_no_apply(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        (root/'projects').mkdir(mode=0o700);(root/'mcp-media-import').mkdir(mode=0o700)
        p=staged(root)
        def stage(raw):
            p.write_bytes(raw);p.chmod(0o600)
        raw=fixture();stage(raw)
        async def run():
            async with stdio_client(parameters(root,*flags(raw))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    tool=next(t for t in (await c.list_tools()).tools if t.name==TOOL)
                    self.assertTrue(tool.annotations.read_only_hint)
                    r=await c.call_tool(TOOL,{'approval_id':TOKEN})
                    self.assertFalse(r.is_error,r);self.assertEqual(r.structured_content,EXPECTED)
                    for private in ('Private synthetic','Synthetic preview only','Pstr',str(p),sha256(raw).hexdigest(),TOKEN):
                        self.assertNotIn(private,r.model_dump_json())
                    for args,code in (({'approval_id':'b'*32},'ATN_POSTERIZE_NOT_APPROVED'),
                                      ({'approval_id':TOKEN,'path':PRIVATE_PATH},'INVALID_ATN_POSTERIZE_ARGUMENTS')):
                        r=await c.call_tool(TOOL,args);self.assertTrue(r.is_error,r)
                        self.assertIn(code,r.model_dump_json());self.assertNotIn(PRIVATE_PATH,r.model_dump_json())
                    stage(fixture(levels=5))
                    r=await c.call_tool(TOOL,{'approval_id':TOKEN});self.assertIn('ATN_POSTERIZE_DIGEST_MISMATCH',r.model_dump_json())
            for unsupported in (fixture(gray=True),fixture(dialog=True),fixture(levels=33)):
                stage(unsupported)
                async with stdio_client(parameters(root,*flags(unsupported))) as (recv,send):
                    async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                        await c.initialize();r=await c.call_tool(TOOL,{'approval_id':TOKEN})
                        self.assertTrue(r.is_error,r);self.assertIn('ATN_POSTERIZE_SINGLE_NATIVE_STEP_REQUIRED',r.model_dump_json())
            stage(raw)
        asyncio.run(run())
        self.assertEqual(p.read_bytes(),raw);self.assertFalse((root/'media').exists());self.assertFalse(list((root/'projects').iterdir()))


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--browser-fixture':
        root=Path(sys.argv[2]);(root/'mcp-media-import').mkdir(mode=0o700)
        raw=fixture();p=staged(root);p.write_bytes(raw);p.chmod(0o600)
        async def run():
            async with stdio_client(parameters(root,*flags(raw))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize();r=await c.call_tool(TOOL,{'approval_id':TOKEN});assert not r.is_error,r
                    print(json.dumps(r.structured_content))
        asyncio.run(run())
    else:unittest.main()
