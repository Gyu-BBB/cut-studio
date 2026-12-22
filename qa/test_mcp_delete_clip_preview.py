"""Official SDK proof that one clip removal preview never applies."""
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


class DeleteClipPreviewTest(unittest.TestCase):
    def test_real_stdio_non_ripple_and_no_mutation(self):
        with tempfile.TemporaryDirectory() as td:
            data=Path(td);projects=data/'projects';projects.mkdir()
            rows={}
            for ident in ('overlap','solo','locked','linked','transition'):
                p=project(ident);p['tracks'][0]['locked']=ident=='locked'
                p['clips'][0]['duration']=1.5
                p['clips'][1]['start']=.4
                if ident=='solo':p['clips']=p['clips'][:1]
                if ident=='linked':p['clips'][0]['avPeerId']='clip-audio'
                if ident=='transition':p['clips'][1]['transition']={'fromId':'clip-video'}
                rows[ident]=(write(projects,ident,p),snapshot_revision(p))
            originals={file:file.read_bytes() for file,_ in rows.values()}
            args=StdioServerParameters(command=sys.executable,
                    args=['-B',str(ROOT/'cutstudio_mcp.py'),'--data-root',str(data)])

            async def run():
                async with stdio_client(args) as (read,send):
                    async with ClientSession(read,send,read_timeout_seconds=5) as client:
                        await client.initialize()
                        tool=next(t for t in (await client.list_tools()).tools if t.name=='preview_delete_clip')
                        self.assertTrue(tool.annotations.read_only_hint)
                        self.assertFalse(tool.annotations.open_world_hint)
                        async def call(ident,code=None,**extra):
                            inputs={'project_id':ident,'clip_id':'clip-video','expected_revision':rows[ident][1]}|extra
                            res=await client.call_tool(tool.name,inputs)
                            wire=res.model_dump_json()
                            for private in (SECRET,PRIVATE_PATH,'synthetic-asset',str(data)):
                                self.assertNotIn(private,wire)
                            if code:
                                self.assertTrue(res.is_error,res)
                                self.assertIn(code,wire);return
                            self.assertFalse(res.is_error,res)
                            return res.structured_content
                        for ident in ('overlap','solo'):
                            keep=ident!='solo'
                            r=await call(ident)
                            self.assertEqual(r['kind'],'delete_clip_preview')
                            self.assertFalse(r['ripple']);self.assertEqual(r['changes'],[])
                            self.assertEqual(r['durationFramesBefore'],45)
                            self.assertEqual(r['plannedDurationFrames'],27 if keep else 0)
                            self.assertEqual(r['clipCountBefore'],3 if keep else 1)
                            self.assertEqual(r['plannedClipCount'],2 if keep else 0)
                            self.assertEqual(r['remainingSameTrackOverlapCount'],1 if keep else 0)
                            keys=['sequenceInFrame','sequenceOutFrame','sourceInFrame','sourceOutFrame']
                            self.assertEqual([r['before'][key] for key in keys],[0,45,30,75])
                        await call('locked','TRACK_LOCKED')
                        await call('linked','LINKED_MEDIA')
                        await call('transition','TRANSITION_UNSUPPORTED')
                        await call('overlap','UNSUPPORTED_KIND',clip_id='clip-title')
                        await call('overlap','CLIP_UNKNOWN',clip_id='missing')
                        await call('overlap','REVISION_MISMATCH',expected_revision='sha256:'+'0'*64)
                        await call('overlap','INVALID_DELETE_PREVIEW_ARGUMENTS',path=PRIVATE_PATH)
            asyncio.run(run())
            self.assertEqual(set(data.iterdir()),{projects})
            self.assertEqual(set(projects.iterdir()),set(originals))
            for f,original in originals.items():self.assertEqual(f.read_bytes(),original)
