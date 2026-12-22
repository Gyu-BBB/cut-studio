"""Verify actual stdio preview cannot confer an approval or write output."""
import asyncio
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

try:
    from mcp.client.session import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client
except ModuleNotFoundError as exc:
    if exc.name!='mcp':raise
    raise unittest.SkipTest('Opt-in MCP tests require requirements-mcp.txt.') from None

from mcp_read_store import snapshot_revision
from qa.test_mcp_readonly import ROOT,SECRET,PRIVATE_PATH,project,write

FLAG='--enable-split-copy-approval-preview'
TOOL='preview_split_copy_approval'


class SplitApprovalPreviewTest(unittest.TestCase):
    def test_read_only_scope_exact_request_and_shared_checks(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);projects=root/'projects';projects.mkdir()
            rows={}
            for name in ('ok','locked','too_large'):
                p=project(name);p['tracks'][0]['locked']=name=='locked'
                if name=='too_large':p['clips'][0]['privatePadding']=SECRET*(1_050_000//len(SECRET)+1)
                f=write(projects,name,p);rows[name]=(snapshot_revision(p),f,f.read_bytes())
            base=['-B',str(ROOT/'cutstudio_mcp.py'),'--data-root',str(root)]
            async def run():
                for flags in ([],[FLAG]):
                    args=StdioServerParameters(command=sys.executable,args=base+flags)
                    async with stdio_client(args) as (read,send):
                        async with ClientSession(read,send,read_timeout_seconds=5) as client:
                            await client.initialize()
                            tools={t.name:t for t in (await client.list_tools()).tools}
                            self.assertNotIn('apply_approved_split_copy',tools)
                            self.assertNotIn('render_approved_range',tools)
                            if not flags:
                                self.assertNotIn(TOOL,tools);continue
                            self.assertTrue(tools[TOOL].annotations.read_only_hint)
                            self.assertFalse(tools[TOOL].annotations.open_world_hint)
                            async def call(id,code=None,**extra):
                                inputs={'project_id':id,'clip_id':'clip-video','at_frame':7,
                                        'expected_revision':rows[id][0]}|extra
                                result=await client.call_tool(TOOL,inputs);wire=result.model_dump_json()
                                for private in (SECRET,PRIVATE_PATH,'synthetic-asset',str(root),'0'*32):
                                    self.assertNotIn(private,wire)
                                if code:
                                    self.assertTrue(result.is_error,result);self.assertIn(code,wire);return
                                self.assertFalse(result.is_error,result)
                                return result.structured_content
                            ready=await call('ok');self.assertEqual(ready,await call('ok'))
                            self.assertEqual(ready['destination'],'new_project_only')
                            self.assertTrue(ready['operatorApprovalRequired'])
                            for forbidden in ('approvalGranted','overwriteAllowed','sourceMutationAllowed','createdProject'):
                                self.assertFalse(ready[forbidden])
                            self.assertEqual(ready['before']['clipId'],'clip-video')
                            self.assertIsNone(ready['changes'][1]['clipId'])
                            self.assertEqual([x['sequenceOutFrame'] for x in ready['changes']],[7,15])
                            self.assertEqual([x['sourceInFrame'] for x in ready['changes']],[30,37])
                            await call('locked','TRACK_LOCKED')
                            await call('too_large','COPY_TOO_LARGE')
                            await call('ok','FRAME_NOT_INTERIOR',at_frame=15)
                            await call('ok','REVISION_MISMATCH',expected_revision='sha256:'+'1'*64)
                            await call('ok','INVALID_COPY_APPROVAL_PREVIEW_ARGUMENTS',approval=True)
                            os.chmod(projects,0o777)
                            try:await call('ok','COPY_ROOT_NOT_PRIVATE')
                            finally:os.chmod(projects,0o755)
            asyncio.run(run())
            args=[sys.executable,*base,FLAG,'--approve-split-copy','ok','clip-video','7',rows['ok'][0]]
            r=subprocess.run(args,capture_output=True,timeout=5)
            self.assertNotEqual(r.returncode,0)
            self.assertEqual(set(root.iterdir()),{projects})
            self.assertEqual(set(projects.iterdir()),{row[1] for row in rows.values()})
            for _,f,body in rows.values():self.assertEqual(f.read_bytes(),body)
