"""Real official MCP SDK test of the metadata-only format diagnostics opt-in."""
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
from render_preflight import plan_range_render
from qa.test_mcp_readonly import ROOT,SECRET,PRIVATE_PATH,project,write

TOOL='inspect_range_export_compatibility'
FLAG='--enable-range-compatibility'


class RangeCompatibilityTest(unittest.TestCase):
    def test_sdk_matrix_never_attests_sources(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);projects=root/'projects';projects.mkdir()
            rows={}
            for name,fps in [('sample24',24),('sample30',30),('sample60',60),('muted',30),
                             ('missing',30),('lut',30),('source-window',30),('invalid-opacity',30)]:
                p=project(name);p['fps']=fps
                p['tracks'][0]['muted']=name=='muted'
                p['clips']=[p['clips'][0]|{'duration':15/fps,'sourceIn':0}]
                if name=='missing':p['assets']=[]
                if name=='lut':p['clips'][0]['lutId']='fixture-lut'
                if name=='source-window':p['assets'][0]['duration']=1/fps
                if name=='invalid-opacity':p['clips'][0]['opacity']=2
                f=write(projects,name,p)
                revision=snapshot_revision(p);rows[name]=(revision,f,f.read_bytes())
                if name.startswith('sample'):
                    requested={'projectId':name,'expectedRevision':revision,'startFrame':0,
                               'endFrameExclusive':5,'preset':'mp4'}
                    attested=plan_range_render(p,requested)
                    self.assertEqual(attested['error']['code'],'SOURCE_VERIFICATION_REQUIRED')
            base=['-B',str(ROOT/'cutstudio_mcp.py'),'--data-root',str(root)]
            async def run():
                for flags in ([],[FLAG]):
                    args=StdioServerParameters(command=sys.executable,args=base+flags)
                    async with stdio_client(args) as (read,send):
                        async with ClientSession(read,send,read_timeout_seconds=5) as client:
                            await client.initialize()
                            tools={t.name:t for t in (await client.list_tools()).tools}
                            self.assertNotIn('preview_range_render',tools)
                            self.assertNotIn('render_approved_range',tools)
                            if not flags:
                                self.assertNotIn(TOOL,tools);continue
                            self.assertTrue(tools[TOOL].annotations.read_only_hint)
                            self.assertFalse(tools[TOOL].annotations.open_world_hint)
                            async def call(name,code=None,**extra):
                                inputs={'project_id':name,'start_frame':0,'end_frame_exclusive':5,
                                        'expected_revision':rows[name][0]}|extra
                                r=await client.call_tool(TOOL,inputs);wire=r.model_dump_json()
                                for private in (SECRET,PRIVATE_PATH,'synthetic-asset','fixture-lut',str(root)):
                                    self.assertNotIn(private,wire)
                                if code:
                                    self.assertTrue(r.is_error,r);self.assertIn(code,wire);return
                                self.assertFalse(r.is_error,r)
                                return r.structured_content
                            for name,reason in [('sample24',None),('sample30',None),('sample60',None),
                                               ('muted','EMPTY_RANGE'),('missing','SAVED_SOURCE_REFERENCE_MISSING'),
                                               ('lut','UNSUPPORTED_CLIP_FEATURE'),('source-window','SOURCE_WINDOW_INVALID'),
                                               ('invalid-opacity','INVALID_SAVED_LAYOUT')]:
                                r=await call(name)
                                self.assertEqual(r['revision'],rows[name][0])
                                self.assertFalse(r['createdJob'] or r['sourceFilesChecked'] or r['codecAvailabilityChecked'])
                                self.assertEqual([x['format'] for x in r['formats']],['mp4','prores422','hevc','prores4444Alpha'])
                                self.assertEqual([x['status'] for x in r['formats']],
                                                 [*(['metadata_match' if reason is None else 'blocked']*2),'not_checked','not_checked'])
                                self.assertEqual([x['reason'] for x in r['formats']],[reason,reason,
                                                  'OUTSIDE_VALIDATED_FORMATS','OUTSIDE_VALIDATED_FORMATS'])
                            await call('sample30','INVALID_RANGE',end_frame_exclusive=16)
                            await call('sample30','REVISION_MISMATCH',expected_revision='sha256:'+'1'*64)
                            await call('sample30','INVALID_RANGE_COMPATIBILITY_ARGUMENTS',path=PRIVATE_PATH)
            asyncio.run(run())
            self.assertEqual(set(root.iterdir()),{projects})
            self.assertEqual(set(projects.iterdir()),{row[1] for row in rows.values()})
            for _,f,body in rows.values():self.assertEqual(f.read_bytes(),body)
