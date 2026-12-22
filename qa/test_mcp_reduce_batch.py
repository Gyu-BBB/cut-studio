"""Real local MCP client test for atomic read-only mixed independent plan validation."""
import asyncio
from pathlib import Path
import sys
import tempfile
import unittest

try:
    from mcp.client.session import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client
except ModuleNotFoundError as exc:
    if exc.name != 'mcp':raise
    raise unittest.SkipTest('Opt-in MCP tests require requirements-mcp.txt.') from None

from mcp_read_store import snapshot_revision
from qa.test_mcp_readonly import ROOT, SECRET, PRIVATE_PATH, project, write


class ReduceBatchTest(unittest.TestCase):
    def test_atomic_validation_in_sdk(self):
        with tempfile.TemporaryDirectory() as td:
            data=Path(td);projects=data/'projects';projects.mkdir()
            rows={}
            for ident,fps,locked in [('sample24',24,False),('sample30',30,False),('sample60',60,False),('locked',30,True)]:
                p=project(ident);p['fps']=fps
                p['tracks'][0]['locked']=False
                p['tracks'].append({'id':'v2','type':'visual','locked':locked})
                a=p['clips'][0]|{'start':2/fps,'duration':8/fps,'sourceIn':11/fps}
                p['clips']=[a,a|{'id':'second','trackId':'v2','start':17/fps,'sourceIn':5/fps},
                    p['clips'][1]|{'start':13/fps,'duration':3/fps}]
                f=write(projects,ident,p);rows[ident]=(snapshot_revision(p),f,f.read_bytes())
            args=StdioServerParameters(command=sys.executable,
                   args=['-B',str(ROOT/'cutstudio_mcp.py'),'--data-root',str(data)])
            good=[{'op':'delete','clip_id':'second'},
                  {'op':'trim','clip_id':'clip-video','start_frame':2,'end_frame_exclusive':8}]

            async def run():
                async with stdio_client(args) as (read,send):
                    async with ClientSession(read,send,read_timeout_seconds=5) as client:
                        await client.initialize()
                        tool=next(t for t in (await client.list_tools()).tools if t.name=='preview_reduce_edit_batch')
                        self.assertTrue(tool.annotations.read_only_hint)
                        self.assertFalse(tool.annotations.open_world_hint)
                        self.assertEqual(tool.input_schema['properties']['edits']['maxItems'],8)
                        async def call(ident,edits,code=None,**extra):
                            requested={'project_id':ident,'edits':edits,'expected_revision':rows[ident][0]}|extra
                            r=await client.call_tool(tool.name,requested);wire=r.model_dump_json()
                            for private in (SECRET,PRIVATE_PATH,'synthetic-asset',str(data)):
                                self.assertNotIn(private,wire)
                            if code:
                                self.assertTrue(r.is_error,r)
                                self.assertIn(code,wire)
                                self.assertNotIn('"plans"',wire)
                                return
                            self.assertFalse(r.is_error,r)
                            return r.structured_content
                        fields=['sequenceInFrame','sequenceOutFrame','sourceInFrame','sourceOutFrame']
                        for fps in (24,30,60):
                            ident=f'sample{fps}';r=await call(ident,good)
                            self.assertEqual(r['fps'],fps)
                            self.assertEqual(r['revision'],rows[ident][0])
                            self.assertFalse(r['ripple']);self.assertEqual(r['clipCountBefore'],3)
                            self.assertEqual(r['plannedClipCount'],2)
                            self.assertEqual(r['durationFramesBefore'],25)
                            self.assertEqual(r['plannedDurationFrames'],16)
                            self.assertEqual([p['clipId'] for p in r['plans']],['second','clip-video'])
                            self.assertEqual([p['kind'] for p in r['plans']],['delete_clip_preview','trim_preview'])
                            self.assertEqual(r['plans'][0]['changes'],[])
                            self.assertEqual([r['plans'][1]['changes'][0][f] for f in fields],[2,8,11,17])
                            inverted=await call(ident,list(reversed(good)))
                            self.assertEqual(inverted['plannedDurationFrames'],16)
                            self.assertEqual(inverted['plans'],list(reversed(r['plans'])))
                        await call('sample30',[good[0],good[1]|{'clip_id':'second'}],'REDUCE_BATCH_ITEM_REJECTED:2:DUPLICATE_CLIP')
                        await call('sample30',[good[0],good[1]|{'end_frame_exclusive':20}],
                                   'REDUCE_BATCH_ITEM_REJECTED:2:TRIM_RANGE_INVALID')
                        await call('locked',list(reversed(good)),'REDUCE_BATCH_ITEM_REJECTED:2:TRACK_LOCKED')
                        await call('sample30',[good[0],good[1]|{'clip_id':'missing'}],'REDUCE_BATCH_ITEM_REJECTED:2:CLIP_UNKNOWN')
                        for malformed in ([],good*5,[good[0]|{'path':PRIVATE_PATH}],[good[1]|{'start_frame':True}],[good[0]|{'op':'move'}],[good[0]|{'end_frame_exclusive':1}]):
                            await call('sample30',malformed,'INVALID_REDUCE_BATCH_ARGUMENTS')
                        await call('sample30',good,'REVISION_MISMATCH',expected_revision='sha256:'+'0'*64)
            asyncio.run(run())
            self.assertEqual(set(data.iterdir()),{projects})
            self.assertEqual(set(projects.iterdir()),{row[1] for row in rows.values()})
            for _,f,b in rows.values():self.assertEqual(f.read_bytes(),b)
