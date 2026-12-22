"""Official SDK one-title availability, private labels, and exact revision."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from mcp_read_store import SUFFIX,snapshot_revision
from mcp_title_font_availability import ApprovedTitleFontAvailabilityStore
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,stdio_client,write
from title_typography import available_fonts

TOOL='inspect_approved_title_font_availability'
MISSING='Portable Demo Serif'


def request(doc):
    c=doc['clips'][0]
    return dict(project_id=doc['id'],clip_id=c['id'],track_id=c['trackId'],expected_revision=snapshot_revision(doc))


def flags(a):
    return ('--approve-title-font-availability',a['project_id'],a['clip_id'],a['track_id'],a['expected_revision'])


class TitleFontAvailabilityQA(unittest.TestCase):
    def test_exact_saved_missing_and_local_without_family_or_text_disclosure(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()));projects=root/'projects';projects.mkdir(mode=0o700)
        clip=dict(id='title',kind='text',trackId='v1',start=0,duration=.5,fontFamily=MISSING,text='Private title text')
        d=dict(id='font',name=PRIVATE_PATH,version=1,width=1280,height=720,fps=30,assets=[],
               tracks=[dict(id='v1',type='visual',locked=True)],clips=[clip])
        f=write(projects,d['id'],d);original=f.read_bytes();args=request(d)
        async def run():
            async with stdio_client(parameters(root,*flags(args))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    r=await c.call_tool(TOOL,args);self.assertFalse(r.is_error,r)
                    result=r.structured_content
                    self.assertEqual(result['status'],'outside_native_catalog')
                    self.assertEqual(result['outputWhenVisible'],'requires_explicit_replacement')
                    self.assertFalse(result['fontFileImported']);self.assertFalse(result['rendered'])
                    for private in (PRIVATE_PATH,MISSING,'Private title text',str(root)):
                        self.assertNotIn(private,r.model_dump_json())
                    for extra,code in (({'clip_id':'other'},'TITLE_FONT_AVAILABILITY_NOT_APPROVED'),
                                       ({'font_path':PRIVATE_PATH},'INVALID_TITLE_FONT_AVAILABILITY_ARGUMENTS')):
                        r=await c.call_tool(TOOL,args|extra);self.assertTrue(r.is_error,r)
                        self.assertIn(code,r.model_dump_json());self.assertNotIn(PRIVATE_PATH,r.model_dump_json())
                    f.write_text(json.dumps(d|{'name':'stale'}))
                    r=await c.call_tool(TOOL,args);self.assertIn('REVISION_MISMATCH',r.model_dump_json());f.write_bytes(original)
            local=d|{'clips':[clip|{'fontFamily':available_fonts()[0]}]}
            f.write_text(json.dumps(local));local_args=request(local)
            async with stdio_client(parameters(root,*flags(local_args))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize();r=await c.call_tool(TOOL,local_args);self.assertFalse(r.is_error,r)
                    self.assertEqual(r.structured_content['status'],'available')
                    self.assertEqual(r.structured_content['outputWhenVisible'],'available_for_this_title')
            scope=(local_args['project_id'],local_args['clip_id'],local_args['track_id'],local_args['expected_revision'])
            store=ApprovedTitleFontAvailabilityStore(root,scope)
            try:
                with patch('mcp_title_font_availability.resolve_font',return_value=None):
                    self.assertEqual(store.inspect(*scope)['status'],'native_font_file_missing')
            finally:store.close()
            f.write_bytes(original)
        asyncio.run(run())
        self.assertEqual(f.read_bytes(),original)
        self.assertEqual(list(projects.iterdir()),[f]);self.assertFalse((root/'media').exists())


if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--browser-inspect':
        root=Path(sys.argv[2]);doc=json.loads((root/'projects'/(sys.argv[3]+SUFFIX)).read_bytes());args=request(doc)
        async def run():
            async with stdio_client(parameters(root,*flags(args))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize();r=await c.call_tool(TOOL,args);assert not r.is_error,r
                    print(json.dumps(r.structured_content))
        asyncio.run(run())
    else:unittest.main()
