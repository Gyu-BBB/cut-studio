"""Official local stdio coverage of all-or-none duplicate placement planning."""
import asyncio
from pathlib import Path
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
from qa.test_mcp_readonly import ROOT, SECRET, PRIVATE_PATH, project, write


class DuplicateClipBatchTest(unittest.TestCase):
    def test_actual_stdio_collision_and_limits(self):
        with tempfile.TemporaryDirectory() as td:
            data=Path(td);projects=data/'projects';projects.mkdir()
            rows={}
            for ident,fps,cap in [('a24',24,False),('a30',30,False),('a60',60,False),('cap',30,True)]:
                p=project(ident);p['fps']=fps;p['tracks'][0]['locked']=False
                p['tracks'].append({'id':'v2','type':'visual'})
                a=p['clips'][0]|{'start':2/fps,'duration':6/fps,'sourceIn':4/fps}
                p['clips']=[a,p['clips'][1]|{'start':14/fps,'duration':5/fps},
                            a|{'id':'second','trackId':'v2','start':4/fps,'sourceIn':10/fps}]
                if cap:
                    p['clips'] += [p['clips'][1]|{'id':f'more{i}'} for i in range(176)]
                f=write(projects,ident,p);rows[ident]=(snapshot_revision(p),f,f.read_bytes())
            args=StdioServerParameters(command=sys.executable,
                   args=['-B',str(ROOT/'cutstudio_mcp.py'),'--data-root',str(data)])
            a={'clip_id':'clip-video','target_start_frame':20}
            b={'clip_id':'clip-video','target_start_frame':26}
            c={'clip_id':'second','target_start_frame':20}

            async def run():
                async with stdio_client(args) as (read,send):
                    async with ClientSession(read,send,read_timeout_seconds=5) as client:
                        await client.initialize()
                        tool=next(t for t in (await client.list_tools()).tools if t.name=='preview_duplicate_clip_batch')
                        self.assertTrue(tool.annotations.read_only_hint)
                        self.assertFalse(tool.annotations.open_world_hint)
                        self.assertEqual(tool.input_schema['properties']['copies']['maxItems'],8)
                        async def call(ident,copies,code=None,**extra):
                            requested={'project_id':ident,'copies':copies,'expected_revision':rows[ident][0]}|extra
                            r=await client.call_tool(tool.name,requested);wire=r.model_dump_json()
                            for private in (SECRET,PRIVATE_PATH,'synthetic-asset',str(data)):
                                self.assertNotIn(private,wire)
                            if code:
                                self.assertTrue(r.is_error,r)
                                self.assertIn(code,wire);self.assertNotIn('"plans"',wire);return
                            self.assertFalse(r.is_error,r)
                            return r.structured_content
                        names=('sequenceInFrame','sequenceOutFrame','sourceInFrame','sourceOutFrame')
                        for fps in (24,30,60):
                            r=await call(f'a{fps}',[a,b,c])
                            self.assertEqual(r['fps'],fps)
                            self.assertFalse(r['ripple'])
                            self.assertEqual(r['clipCountBefore'],3)
                            self.assertEqual(r['plannedClipCount'],6)
                            self.assertEqual(r['durationFramesBefore'],19)
                            self.assertEqual(r['plannedDurationFrames'],32)
                            self.assertEqual([p['before']['clipId'] for p in r['plans']],['clip-video','clip-video','second'])
                            proposed=[p['changes'][0] for p in r['plans']]
                            self.assertEqual([row['clipId'] for row in proposed],[None]*3)
                            self.assertEqual([[row[f] for f in names] for row in proposed],[[20,26,4,10],[26,32,4,10],[20,26,10,16]])
                        await call('a30',[a,b|{'target_start_frame':25}],'DUPLICATE_BATCH_ITEM_REJECTED:2:PROPOSED_OVERLAP')
                        await call('a30',[a,b|{'target_start_frame':18}],'DUPLICATE_BATCH_ITEM_REJECTED:2:DUPLICATE_OVERLAP')
                        await call('cap',[a,b],'DUPLICATE_BATCH_CLIP_LIMIT')
                        r=await call('cap',[a]);self.assertEqual(r['plannedClipCount'],180)
                        for malformed in ([],[a]*9,[a|{'path':PRIVATE_PATH}],[a|{'target_start_frame':True}]):
                            await call('a30',malformed,'INVALID_DUPLICATE_BATCH_ARGUMENTS')
                        await call('a30',[a],'REVISION_MISMATCH',expected_revision='sha256:'+'0'*64)
            asyncio.run(run())
            self.assertEqual(set(data.iterdir()),{projects})
            self.assertEqual(set(projects.iterdir()),{row[1] for row in rows.values()})
            for _,f,b in rows.values():self.assertEqual(f.read_bytes(),b)
