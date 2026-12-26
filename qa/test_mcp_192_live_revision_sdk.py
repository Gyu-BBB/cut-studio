"""New official stdio regression: live revision conflicts on both saved witnesses."""
import asyncio,json,sys,unittest
from pathlib import Path
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters,stdio_client
from test_mcp_split_history_unit import SplitHistoryUnit
from mcp_read_store import snapshot_revision
ROOT=Path(__file__).resolve().parents[1]
PREVIEW='preview_split_history'
APPLY='apply_approved_split_history_copy'
class LiveRevision(unittest.TestCase):
    def test_both_stale_witnesses_refuse_without_consuming_approval(self):
        fixture=SplitHistoryUnit();fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        base=fixture.entries()
        async def run():
            for direction,selected in (('undo',fixture.before),('redo',fixture.after)):
                args=fixture.approval[:-1]+(direction,)
                request=dict(zip(('before_project_id','after_project_id','clip_id','right_clip_id','track_id','split_frame','before_revision','after_revision','direction'),args))
                before=fixture.entries()
                params=StdioServerParameters(command=sys.executable,args=['-B',str(ROOT/'cutstudio_mcp.py'),'--data-root',str(fixture.root),'--approve-split-history-copy',*map(str,args)],env={'PYTHONDONTWRITEBYTECODE':'1'})
                async with stdio_client(params) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=8) as c:
                        await c.initialize()
                        initial=await c.call_tool(PREVIEW,request)
                        self.assertFalse(initial.is_error)
                        self.assertEqual(fixture.entries(),before)
                        # Revision changes occur after the actual SDK preview,
                        # separately on before and after, for both directions.
                        # No product-side fault injection or filesystem outside
                        # the owned temporary synthetic fixture is used.
                        for witness in (fixture.before,fixture.after):
                            path=fixture.folder/(witness['id']+'.cutstudio.json')
                            fixture.write(witness|{'name':'changed synthetic witness'})
                            changed=fixture.entries()
                            self.assertNotEqual(changed[path.name],before[path.name])
                            self.assertEqual(set(changed),set(before))
                            for name in (PREVIEW,APPLY):
                                result=await c.call_tool(name,request)
                                wire=result.model_dump_json()
                                self.assertTrue(result.is_error)
                                self.assertIn('REVISION_MISMATCH',wire)
                                self.assertNotIn(str(fixture.root),wire)
                                self.assertNotIn('/private/never/',wire)
                                self.assertEqual(fixture.entries(),changed)
                            path.write_bytes(before[path.name])
                            self.assertEqual(fixture.entries(),before)
                            retry=await c.call_tool(PREVIEW,request)
                            self.assertFalse(retry.is_error)
                            self.assertEqual(retry.structured_content,initial.structured_content)
                        result=await c.call_tool(APPLY,request)
                        self.assertFalse(result.is_error)
                        out=result.structured_content
                        copied=json.loads((fixture.folder/(out['projectId']+'.cutstudio.json')).read_bytes())
                        self.assertEqual(copied,selected|{'id':out['projectId']})
                        self.assertEqual(snapshot_revision(copied),out['revision'])
                        self.assertEqual({k:fixture.entries()[k] for k in before},before)
                        self.assertEqual(len(fixture.entries()),len(before)+1)
                        repeat=await c.call_tool(APPLY,request)
                        self.assertTrue(repeat.is_error)
                        self.assertIn('APPROVAL_ALREADY_USED',repeat.model_dump_json())
            self.assertEqual({k:fixture.entries()[k] for k in base},base)
        asyncio.run(run())
