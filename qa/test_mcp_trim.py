"""Official local SDK verification of one read-only trim preview."""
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


class TrimTest(unittest.TestCase):
    def test_real_stdio_trim_geometry_and_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            data=Path(td); projects=data/'projects';projects.mkdir()
            rows={}
            for fps in (24,30,60):
                ident=f'video{fps}';p=project(ident);p['fps']=fps
                p['tracks'][0]['locked']=False
                p['clips']=[p['clips'][0]];p['clips'][0].update(start=6/fps,duration=13/fps,sourceIn=11/fps)
                rows[ident]=(write(projects,ident,p),snapshot_revision(p))
            for name,key,value,code in (
                ('locked','locked',True,'TRACK_LOCKED'),
                ('linked','avPeerId','av-private','LINKED_MEDIA'),
                ('retime','ratePercent',125,'RETIME_UNSUPPORTED'),
                ('effect','audioFX',{'deesser':{'enabled':True}},'AUDIO_EFFECT_UNSUPPORTED'),
                ('fade','fadeIn',.10,'FADES_UNSUPPORTED'),
                ('transition','transition',{'fromId':'x'},'TRANSITION_UNSUPPORTED'),
                ('animated','endX',100,'KEYFRAMES_UNSUPPORTED'),
            ):
                p=project(name);p['tracks'][0]['locked']=key=='locked'
                if key!='locked':p['clips'][0][key]=value
                rows[name]=(write(projects,name,p),snapshot_revision(p))
            originals={f:f.read_bytes() for f,_ in rows.values()}
            args=StdioServerParameters(command=sys.executable,
                   args=['-B',str(ROOT/'cutstudio_mcp.py'),'--data-root',str(data)])

            async def run():
                async with stdio_client(args) as (read,send):
                    async with ClientSession(read,send,read_timeout_seconds=5) as client:
                        await client.initialize()
                        tool=next(t for t in (await client.list_tools()).tools if t.name=='preview_trim')
                        self.assertTrue(tool.annotations.read_only_hint)
                        self.assertFalse(tool.annotations.open_world_hint)
                        async def call(id,start,end,code=None,**extra):
                            inputs={'project_id':id,'clip_id':'clip-video','start_frame':start,
                                    'end_frame_exclusive':end,'expected_revision':rows[id][1]} | extra
                            result=await client.call_tool(tool.name,inputs)
                            wire=result.model_dump_json()
                            for value in (SECRET,PRIVATE_PATH,'synthetic-asset',str(data)):
                                self.assertNotIn(value,wire)
                            if code:
                                self.assertTrue(result.is_error,result)
                                self.assertIn(code,wire);return
                            self.assertFalse(result.is_error,result)
                            return result.structured_content
                        names=('sequenceInFrame','sequenceOutFrame','sourceInFrame','sourceOutFrame')
                        for fps in (24,30,60):
                            id=f'video{fps}'
                            for a,b in ((6,9),(11,19),(7,18),(11,12)):
                                r=await call(id,a,b)
                                self.assertEqual(r['fps'],fps)
                                self.assertFalse(r['ripple'])
                                self.assertEqual(tuple(r['before'][n] for n in names),(6,19,11,24))
                                self.assertEqual(tuple(r['changes'][0][n] for n in names),(a,b,11+a-6,11+b-6))
                            for a,b in ((6,19),(9,9),(8,7),(5,18),(7,20)):
                                await call(id,a,b,'TRIM_RANGE_INVALID')
                            await call(id,7,18,'REVISION_MISMATCH',expected_revision='sha256:'+'0'*64)
                            await call(id,7,18,'INVALID_TRIM_ARGUMENTS',path=PRIVATE_PATH)
                            await call(id,True,18,'INVALID_TRIM_ARGUMENTS')
                        for name,code in (('locked','TRACK_LOCKED'),('linked','LINKED_MEDIA'),
                          ('retime','RETIME_UNSUPPORTED'),('effect','AUDIO_EFFECT_UNSUPPORTED'),
                          ('fade','FADES_UNSUPPORTED'),('transition','TRANSITION_UNSUPPORTED'),
                          ('animated','KEYFRAMES_UNSUPPORTED')):
                            await call(name,1,12,code)
            asyncio.run(run())
            self.assertEqual(set(data.iterdir()),{projects})
            self.assertEqual(set(projects.iterdir()),set(originals))
            for f,original in originals.items():self.assertEqual(f.read_bytes(),original)
