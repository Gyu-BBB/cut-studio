"""Verify same-track no-overwrite duplicate previews through real stdio."""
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


class DuplicateClipPreviewTest(unittest.TestCase):
    def test_actual_sdk_same_track_geometry_no_mutation(self):
        with tempfile.TemporaryDirectory() as td:
            data=Path(td);projects=data/'projects';projects.mkdir()
            rows={}
            for ident,fps in [('ntsc24',24),('normal',30),('locked',30),('linked',30),('retime',30),('high60',60),('cap',30)]:
                p=project(ident);p['fps']=fps
                p['tracks'][0]['locked']=ident=='locked'
                p['clips'][0].update(start=2/fps,duration=6/fps,sourceIn=4/fps)
                p['clips'][1].update(start=14/fps,duration=5/fps)
                p['clips'][2].update(start=19/fps,duration=6/fps,sourceIn=0)
                if ident=='linked':p['clips'][0]['avPeerId']='clip-audio'
                if ident=='retime':p['clips'][0]['ratePercent']=120
                if ident=='cap':p['clips'] += [p['clips'][1]|{'id':f'more{i}'} for i in range(177)]
                file=write(projects,ident,p);rows[ident]=(snapshot_revision(p),file,file.read_bytes())
            args=StdioServerParameters(command=sys.executable,
                   args=['-B',str(ROOT/'cutstudio_mcp.py'),'--data-root',str(data)])
            async def run():
                async with stdio_client(args) as (read,send):
                    async with ClientSession(read,send,read_timeout_seconds=5) as client:
                        await client.initialize()
                        tool=next(t for t in (await client.list_tools()).tools if t.name=='preview_duplicate_clip')
                        self.assertTrue(tool.annotations.read_only_hint)
                        self.assertFalse(tool.annotations.open_world_hint)
                        async def call(ident,target,code=None,**extra):
                            requested={'project_id':ident,'clip_id':'clip-video','target_start_frame':target,
                                       'expected_revision':rows[ident][0]}|extra
                            r=await client.call_tool(tool.name,requested);wire=r.model_dump_json()
                            for private in (SECRET,PRIVATE_PATH,'synthetic-asset',str(data)):
                                self.assertNotIn(private,wire)
                            if code:
                                self.assertTrue(r.is_error,r)
                                self.assertIn(code,wire);return
                            self.assertFalse(r.is_error,r)
                            return r.structured_content
                        fields=['sequenceInFrame','sequenceOutFrame','sourceInFrame','sourceOutFrame']
                        for ident,fps in [('ntsc24',24),('normal',30),('high60',60)]:
                            for at,planned in ((8,25),(19,25),(23,29)):
                                r=await call(ident,at)
                                self.assertEqual(r['fps'],fps)
                                self.assertEqual(r['revision'],rows[ident][0])
                                self.assertFalse(r['ripple'])
                                self.assertEqual(r['clipCountBefore'],3)
                                self.assertEqual(r['plannedClipCount'],4)
                                self.assertEqual(r['before']['clipId'],'clip-video')
                                self.assertIsNone(r['changes'][0]['clipId'])
                                self.assertEqual(r['durationFramesBefore'],25)
                                self.assertEqual(r['plannedDurationFrames'],planned)
                                self.assertEqual([r['before'][k] for k in fields],[2,8,4,10])
                                self.assertEqual([r['changes'][0][k] for k in fields],[at,at+6,4,10])
                                self.assertEqual(r['changes'][0]['trackId'],'v1')
                            for blocked in (0,2,7,9,13,14,18):
                                await call(ident,blocked,'DUPLICATE_OVERLAP')
                            await call(ident,1800*fps-5,'DUPLICATE_RANGE_INVALID')
                        for ident,code in (('locked','TRACK_LOCKED'),('linked','LINKED_MEDIA'),('retime','RETIME_UNSUPPORTED')):
                            await call(ident,19,code)
                        await call('cap',19,'CLIP_LIMIT')
                        await call('normal',19,'REVISION_MISMATCH',expected_revision='sha256:'+'0'*64)
                        await call('normal',19,'INVALID_DUPLICATE_PREVIEW_ARGUMENTS',target_track_id='a1')
                        await call('normal',True,'INVALID_DUPLICATE_PREVIEW_ARGUMENTS')
            asyncio.run(run())
            self.assertEqual(set(data.iterdir()),{projects})
            self.assertEqual(set(projects.iterdir()),{row[1] for row in rows.values()})
            for _,file,body in rows.values():self.assertEqual(file.read_bytes(),body)
