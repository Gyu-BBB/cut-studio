"""Verify bounded track gap queries via the official local stdio SDK."""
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


class TrackGapsTest(unittest.TestCase):
    def test_real_stdio_gap_union_limits_and_boundaries(self):
        with tempfile.TemporaryDirectory() as td:
            data=Path(td);projects=data/'projects';projects.mkdir()
            rows={}
            for ident,fps,more in [('sample24',24,False),('sample30',30,False),('sample60',60,False),('many',30,True)]:
                p=project(ident);p['fps']=fps
                p['tracks'][0]['muted']=True
                p['tracks'].append({'id':'empty','type':'visual','name':SECRET})
                a=p['clips'][0]
                def clip(id,start,duration):
                    return a|{'id':id,'start':start/fps,'duration':duration/fps,'sourceIn':0}
                p['clips']=(
                    [clip(f'nonpublic{i}',2+i*2,1) for i in range(26)] if more else
                    [clip('nonpublic-visual3',18,3),clip('nonpublic-visual2',6,5),clip('nonpublic-visual1',2,5),
                     p['clips'][2]|{'id':'nonpublic-audio','start':10/fps,'duration':20/fps,'sourceIn':0}]
                )
                f=write(projects,ident,p);rows[ident]=(snapshot_revision(p),f,f.read_bytes())
            args=StdioServerParameters(command=sys.executable,
                   args=['-B',str(ROOT/'cutstudio_mcp.py'),'--data-root',str(data)])

            async def run():
                async with stdio_client(args) as (read,send):
                    async with ClientSession(read,send,read_timeout_seconds=5) as client:
                        await client.initialize()
                        tool=next(t for t in (await client.list_tools()).tools if t.name=='get_track_gaps')
                        self.assertTrue(tool.annotations.read_only_hint)
                        self.assertFalse(tool.annotations.open_world_hint)
                        async def call(ident,code=None,**extra):
                            requested={'project_id':ident,'track_id':'v1','start_frame':1,
                                       'end_frame_exclusive':25,'min_gap_frames':1,
                                       'expected_revision':rows[ident][0]}|extra
                            result=await client.call_tool(tool.name,requested);wire=result.model_dump_json()
                            for private in (SECRET,PRIVATE_PATH,'synthetic-asset','nonpublic',str(data)):
                                self.assertNotIn(private,wire)
                            if code:
                                self.assertTrue(result.is_error,result);self.assertIn(code,wire);return
                            self.assertFalse(result.is_error,result)
                            return result.structured_content
                        ends=lambda result:[(g['startFrame'],g['endFrameExclusive'],g['durationFrames']) for g in result['gaps']]
                        for fps in (24,30,60):
                            ident=f'sample{fps}';r=await call(ident)
                            self.assertEqual(r['fps'],fps)
                            self.assertTrue(r['trackLocked']);self.assertFalse(r['truncated'])
                            self.assertEqual(r['totalMatchingGapCount'],3)
                            self.assertEqual(r['timelineDurationFrames'],30)
                            self.assertEqual(ends(r),[(1,2,1),(11,18,7),(21,25,4)])
                            r=await call(ident,start_frame=8,end_frame_exclusive=19,min_gap_frames=2)
                            self.assertEqual(ends(r),[(11,18,7)])
                            r=await call(ident,track_id='empty',end_frame_exclusive=45)
                            self.assertEqual(ends(r),[(1,45,44)]);self.assertFalse(r['trackLocked'])
                        r=await call('many',start_frame=0,end_frame_exclusive=56)
                        self.assertEqual(r['totalMatchingGapCount'],27)
                        self.assertTrue(r['truncated']);self.assertEqual(len(r['gaps']),20)
                        await call('sample30','TRACK_UNAVAILABLE',track_id='unknown')
                        await call('sample30','INVALID_RANGE',start_frame=25)
                        await call('sample30','INVALID_RANGE',end_frame_exclusive=54001)
                        await call('sample30','INVALID_TRACK_GAPS_ARGUMENTS',min_gap_frames=True)
                        await call('sample30','INVALID_TRACK_GAPS_ARGUMENTS',path=PRIVATE_PATH)
                        await call('sample30','REVISION_MISMATCH',expected_revision='sha256:'+'0'*64)
            asyncio.run(run())
            self.assertEqual(set(data.iterdir()),{projects})
            self.assertEqual(set(projects.iterdir()),{row[1] for row in rows.values()})
            for _,f,body in rows.values():self.assertEqual(f.read_bytes(),body)
