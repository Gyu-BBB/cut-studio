"""Verify saved-track state projection through the actual local MCP SDK."""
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


class TrackStatesTest(unittest.TestCase):
    def test_revision_pinned_real_sdk(self):
        with tempfile.TemporaryDirectory() as td:
            data=Path(td);projects=data/'projects';projects.mkdir()
            rows={}
            for ident,active in [('mixed',True),('muted_only',False)]:
                p=project(ident);p['clips']=[]
                p['tracks']=[
                    {'id':'v','type':'visual','audioGainDb':-12.3,'locked':True,'syncRipple':True,'name':SECRET},
                    {'id':'a','type':'audio','audioSolo':True,'muted':not active},
                    {'id':'hidden','type':'visual','audioSolo':True,'muted':True},
                    {'id':'cc','type':'visual','role':'caption','audioGainDb':5,'audioSolo':True},
                    {'id':'spare','type':'audio','name':PRIVATE_PATH},
                ]
                rows[ident]=(write(projects,ident,p),snapshot_revision(p))
            for i,invalid in enumerate([{'audioGainDb':True},{'audioGainDb':12.1},{'audioGainDb':'-12'},
                                       {'audioGainDb':1.234},{'audioSolo':1},{'syncRipple':'true'}]):
                ident=f'invalid{i}';p=project(ident);p['tracks'][0].update(invalid)
                rows[ident]=(write(projects,ident,p),snapshot_revision(p))
            originals={f:f.read_bytes() for f,_ in rows.values()}
            args=StdioServerParameters(command=sys.executable,
                   args=['-B',str(ROOT/'cutstudio_mcp.py'),'--data-root',str(data)])

            async def run():
                async with stdio_client(args) as (read,send):
                    async with ClientSession(read,send,read_timeout_seconds=5) as client:
                        await client.initialize()
                        tool=next(t for t in (await client.list_tools()).tools if t.name=='get_track_states')
                        self.assertTrue(tool.annotations.read_only_hint)
                        self.assertFalse(tool.annotations.open_world_hint)
                        async def call(ident,code=None,**extra):
                            requested={'project_id':ident,'expected_revision':rows[ident][1]} | extra
                            result=await client.call_tool(tool.name,requested)
                            wire=result.model_dump_json()
                            for private in (SECRET,PRIVATE_PATH,'synthetic-asset',str(data)):
                                self.assertNotIn(private,wire)
                            if code:
                                self.assertTrue(result.is_error,result)
                                self.assertIn(code,wire);return
                            self.assertFalse(result.is_error,result)
                            return result.structured_content
                        for ident,active in [('mixed',True),('muted_only',False)]:
                            r=await call(ident)
                            self.assertEqual(r['audioSoloActive'],active)
                            self.assertEqual(r['revision'],rows[ident][1])
                            tracks=r['tracks']
                            self.assertEqual([t['trackId'] for t in tracks],['v','a','hidden','cc','spare'])
                            self.assertEqual([t['visualLayerEnabled'] for t in tracks],[True,False,False,True,False])
                            self.assertEqual([t['audioMixEnabled'] for t in tracks],[not active,active,False,False,not active])
                            self.assertEqual([t['audioSolo'] for t in tracks],[False,True,True,False,False])
                            self.assertEqual(tracks[0]['audioGainDb'],-12.3)
                            self.assertTrue(tracks[0]['locked'] and tracks[0]['syncRipple'])
                            self.assertTrue(tracks[3]['isCaption'])
                            self.assertEqual(tracks[3]['audioGainDb'],0)
                        for i in range(6):
                            await call(f'invalid{i}','INVALID_PROJECT')
                        await call('mixed','REVISION_MISMATCH',expected_revision='sha256:'+'0'*64)
                        await call('mixed','INVALID_TRACK_STATES_ARGUMENTS',media_path=PRIVATE_PATH)
            asyncio.run(run())
            self.assertEqual(set(data.iterdir()),{projects})
            self.assertEqual(set(projects.iterdir()),set(originals))
            for f,original in originals.items():self.assertEqual(f.read_bytes(),original)
