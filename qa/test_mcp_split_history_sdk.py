"""Held actual official SDK test, only synthetic saved snapshots."""
import asyncio
import json
import sys
import unittest
from pathlib import Path

try:
    from mcp.client.session import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client
except ModuleNotFoundError as exc:
    if exc.name!='mcp':raise
    raise unittest.SkipTest('Opt-in actual official SDK required') from None

import test_mcp_split_history_unit
from mcp_read_store import snapshot_revision

ROOT=Path(__file__).resolve().parents[1]
PREVIEW='preview_split_history'
APPLY='apply_approved_split_history_copy'

class SplitHistoryProtocol(unittest.TestCase):
    def test_real_sdk_split_history_pair(self):
        # Reuse only synthetic fixture setup, not inherited unit test methods.
        fixture=test_mcp_split_history_unit.SplitHistoryUnit()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        base=fixture.entries()
        async def run():
            params=lambda *args:StdioServerParameters(command=sys.executable,
                args=['-B',str(ROOT/'cutstudio_mcp.py'),'--data-root',str(fixture.root),*args],
                env={'PYTHONDONTWRITEBYTECODE':'1'})
            async with stdio_client(params()) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=8) as c:
                    await c.initialize()
                    names={t.name for t in (await c.list_tools()).tools}
                    self.assertNotIn(PREVIEW,names);self.assertNotIn(APPLY,names)
            for direction,source in [('undo',fixture.before),('redo',fixture.after)]:
                args=fixture.approval[:-1]+(direction,)
                fields=('before_project_id','after_project_id','clip_id','right_clip_id','track_id',
                        'split_frame','before_revision','after_revision','direction')
                req=dict(zip(fields,args)); before=fixture.entries()
                async with stdio_client(params('--approve-split-history-copy',*map(str,args))) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=8) as c:
                        await c.initialize();tools={t.name:t for t in (await c.list_tools()).tools}
                        self.assertTrue(tools[PREVIEW].annotations.read_only_hint)
                        self.assertFalse(tools[APPLY].annotations.read_only_hint)
                        for invalid,code in ((req|{'right_clip_id':'wrong'},'SPLIT_HISTORY_NOT_APPROVED'),
                                             (req|{'split_frame':True},'INVALID_SPLIT_HISTORY_ARGUMENTS'),
                                             (req|{'path':'private'},'INVALID_SPLIT_HISTORY_ARGUMENTS')):
                            response=await c.call_tool(APPLY,invalid)
                            self.assertTrue(response.is_error,response)
                            self.assertIn(code,response.model_dump_json())
                        p=await c.call_tool(PREVIEW,req);self.assertFalse(p.is_error,p)
                        self.assertEqual(fixture.entries(),before)
                        response=await c.call_tool(APPLY,req);self.assertFalse(response.is_error,response)
                        out=response.structured_content
                        self.assertTrue(out['createdProject'])
                        self.assertFalse(out['filesVerified'] or out['nativeBrowserHistoryAccessed'])
                        self.assertEqual(out['after'],p.structured_content['after'])
                        self.assertNotIn('/private/',response.model_dump_json()+p.model_dump_json())
                        copied=json.loads((fixture.folder/(out['projectId']+'.cutstudio.json')).read_bytes())
                        self.assertEqual(copied,source|{'id':out['projectId']})
                        self.assertEqual(snapshot_revision(copied),out['revision'])
                        self.assertEqual({k:fixture.entries()[k] for k in before},before)
                        self.assertEqual(len(fixture.entries()),len(before)+1)
                        repeat=await c.call_tool(APPLY,req)
                        self.assertTrue(repeat.is_error);self.assertIn('APPROVAL_ALREADY_USED',repeat.model_dump_json())
            self.assertEqual({k:fixture.entries()[k] for k in base},base)
        asyncio.run(run())

if __name__=='__main__':unittest.main()
