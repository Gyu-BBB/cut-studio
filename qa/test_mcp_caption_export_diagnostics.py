"""Verify caption export diagnostics through the actual local stdio SDK."""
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


class CaptionDiagnosticsTest(unittest.TestCase):
    def test_real_stdio_and_no_caption_disclosure(self):
        with tempfile.TemporaryDirectory() as td:
            data=Path(td);projects=data/'projects';projects.mkdir()
            rows={}
            for ident,fps in [('cap24',24),('cap30',30),('cap60',60),('malformed',30)]:
                p=project(ident);p['fps']=fps
                p['tracks'] += [{'id':'c1','type':'visual','role':'caption','muted':True,'name':SECRET},
                                {'id':'c2','type':'visual','role':'caption','name':PRIVATE_PATH}]
                c=p['clips'][1]
                def cue(n,track,start,end,text=SECRET):
                    return c|{'id':'redacted-cue-'+n,'trackId':track,'start':start/fps,
                               'duration':(end-start)/fps,'text':text}
                p['clips']=[cue('0','c2',0,5),cue('1','c1',3,10),cue('2','c2',9,15),
                            cue('3','c2',15,25),cue('4','c2',12,14,' \u00a0\ufeff\n'),
                            cue('5','c1',20,24),cue('title','v1',5,20)]
                if ident=='malformed':p['clips'][1]['text']=42
                f=write(projects,ident,p);rows[ident]=(snapshot_revision(p),f,f.read_bytes())
            args=StdioServerParameters(command=sys.executable,
                   args=['-B',str(ROOT/'cutstudio_mcp.py'),'--data-root',str(data)])

            async def run():
                async with stdio_client(args) as (read,send):
                    async with ClientSession(read,send,read_timeout_seconds=5) as client:
                        await client.initialize()
                        tool=next(t for t in (await client.list_tools()).tools if t.name=='get_caption_export_diagnostics')
                        self.assertTrue(tool.annotations.read_only_hint)
                        self.assertFalse(tool.annotations.open_world_hint)
                        async def call(ident,code=None,**extra):
                            requested={'project_id':ident,'start_frame':5,'end_frame_exclusive':20,
                                       'expected_revision':rows[ident][0]}|extra
                            result=await client.call_tool(tool.name,requested);wire=result.model_dump_json()
                            for private in (SECRET,PRIVATE_PATH,'synthetic-asset','redacted-cue',str(data)):
                                self.assertNotIn(private,wire)
                            if code:
                                self.assertTrue(result.is_error,result);self.assertIn(code,wire);return
                            self.assertFalse(result.is_error,result)
                            return result.structured_content
                        for fps in (24,30,60):
                            ident=f'cap{fps}';r=await call(ident)
                            self.assertEqual(r['fps'],fps)
                            self.assertEqual(r['captionTrackCount'],2)
                            self.assertEqual(r['cueCount'],4)
                            self.assertEqual(r['nonblankCueCount'],3)
                            self.assertEqual(r['mutedNonblankCueCount'],1)
                            self.assertEqual(r['windowCrossingCueCount'],2)
                            self.assertEqual(r['overlappingCuePairCount'],1)
                            self.assertEqual(r['warningCodes'],['BLANK_CUES_EXCLUDED','MUTED_CUES_INCLUDED_IN_SRT',
                                                                'WINDOW_CROSSES_CUES','OVERLAPPING_CUES'])
                            r=await call(ident,start_frame=25,end_frame_exclusive=30)
                            self.assertEqual(r['cueCount'],0);self.assertEqual(r['warningCodes'],['NO_NONBLANK_CUES'])
                        await call('malformed','INVALID_PROJECT')
                        await call('cap30','INVALID_RANGE',end_frame_exclusive=5)
                        await call('cap30','INVALID_CAPTION_DIAGNOSTICS_ARGUMENTS',path=PRIVATE_PATH)
                        await call('cap30','REVISION_MISMATCH',expected_revision='sha256:'+'0'*64)
            asyncio.run(run())
            self.assertEqual(set(data.iterdir()),{projects})
            self.assertEqual(set(projects.iterdir()),{row[1] for row in rows.values()})
            for _,f,b in rows.values():self.assertEqual(f.read_bytes(),b)
