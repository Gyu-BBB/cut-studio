"""Exercise the explicit frame-map mode through the pinned official SDK."""
import asyncio
from importlib.metadata import version
from pathlib import Path
import sys
import tempfile
import unittest

try:
    from mcp.client.session import ClientSession
    from mcp.client.stdio import StdioServerParameters,stdio_client
except ModuleNotFoundError as exc:
    if exc.name != 'mcp':
        raise
    raise unittest.SkipTest('Opt-in MCP tests require requirements-mcp.txt.') from None

from mcp_read_store import snapshot_revision
from qa.test_mcp_readonly import ROOT, SECRET, PRIVATE_PATH, project, write


class FrameAddressTest(unittest.TestCase):
    def test_stdio_local_frame_addresses(self):
        self.assertEqual(version('mcp'),'2.4.0')
        with tempfile.TemporaryDirectory() as td:
            data=Path(td)
            projects=data/'projects';projects.mkdir()
            indexed={}
            for fps in (24,30,60):
                ident=f'frame{fps}'
                p=project(ident);p['fps']=fps
                p['tracks'] += [{'id':'mute','type':'visual','muted':True}]
                p['assets'][0]['reverseSource']={'fps':fps,'frames':75}
                p['assets'].extend([
                    {'id':'technical-unready','type':'video','reverseSource':{'fps':25,'frames':200}},
                    {'id':'technical-still','type':'image'}])
                def clip(cid,start,length,source,asset='synthetic-asset',**extra):
                    return dict(id=cid,trackId='v1',kind='video',start=start/fps,duration=length/fps,
                                sourceIn=source/fps,assetId=asset,**extra)
                p['clips']=[
                    clip('base',2,7,8),clip('second',9,4,30),
                    clip('overlap',10,1,40),
                    clip('rerate',13,3,10,ratePercent=200),
                    clip('masked',16,1,10,maskShape='ellipse'),
                    clip('weak',17,3,10,'technical-unready'),
                    clip('gone',21,4,74),
                    clip('photo',25,2,0,'technical-still')|{'kind':'image'},
                    clip('hidden',0,30,0)|{'trackId':'mute'},
                ]
                f=write(projects,ident,p)
                indexed[ident]=(snapshot_revision(p),f,f.read_bytes())
            def params(opt):
                return StdioServerParameters(command=sys.executable,
                    args=['-B',str(ROOT/'cutstudio_mcp.py'),'--data-root',str(data),*opt])
            async def run():
                name='get_frame_source_addresses'
                async with stdio_client(params([])) as (read,send):
                    async with ClientSession(read,send,read_timeout_seconds=5) as sdk:
                        await sdk.initialize()
                        self.assertNotIn(name,[t.name for t in (await sdk.list_tools()).tools])
                async with stdio_client(params(['--enable-frame-addresses'])) as (read,send):
                    async with ClientSession(read,send,read_timeout_seconds=5) as sdk:
                        self.assertEqual((await sdk.initialize()).protocol_version,'2025-11-25')
                        tool=next(t for t in (await sdk.list_tools()).tools if t.name==name)
                        self.assertTrue(tool.annotations.read_only_hint)
                        self.assertFalse(tool.annotations.open_world_hint)
                        async def call(ident,frames,error=None,**extra):
                            wire_args=dict(project_id=ident,track_id='v1',frames=frames,
                                           expected_revision=indexed[ident][0])|extra
                            r=await sdk.call_tool(name,wire_args)
                            wire=r.model_dump_json()
                            for sentinel in (SECRET,PRIVATE_PATH,str(data),'synthetic-asset','technical-unready','technical-still'):
                                self.assertNotIn(sentinel,wire)
                            if error:
                                self.assertTrue(r.is_error,r)
                                self.assertIn(error,wire)
                                return
                            self.assertFalse(r.is_error,r)
                            value=r.structured_content
                            self.assertEqual(value['basis'],'saved_source_metadata')
                            self.assertFalse(value['mediaOpened'])
                            return value
                        frames=[8,2,1,9,10,11,13,16,17,20,21,22,25]
                        for fps in (24,30,60):
                            ident=f'frame{fps}'
                            result=await call(ident,frames)
                            self.assertEqual(result['fps'],fps)
                            self.assertEqual([x['timelineFrame'] for x in result['frames']],frames)
                            self.assertEqual([(x['state'],x.get('clipId'),x.get('sourceFrame')) for x in result['frames']],[
                                ('source_frame','base',14),('source_frame','base',8),('gap',None,None),
                                ('source_frame','second',30),('overlap',None,None),('source_frame','second',32),
                                ('unsupported_clip',None,None),('unsupported_clip',None,None),
                                ('source_metadata_unavailable',None,None),('gap',None,None),
                                ('source_frame','gone',74),('source_metadata_out_of_range',None,None),
                                ('not_video',None,None)])
                            muted=await call(ident,[2],track_id='mute')
                            self.assertEqual(muted['frames'],[dict(timelineFrame=2,state='muted')])
                        await call('frame30',[30],'FRAME_OUTSIDE_TIMELINE')
                        await call('frame30',[1,1],'INVALID_FRAME_LIST')
                        await call('frame30',[True],'INVALID_FRAME_SOURCE_ADDRESS_ARGUMENTS')
                        await call('frame30',list(range(17)),'INVALID_FRAME_SOURCE_ADDRESS_ARGUMENTS')
                        await call('frame30',[1],'VISUAL_TRACK_UNAVAILABLE',track_id='a1')
                        await call('frame30',[1],'INVALID_FRAME_SOURCE_ADDRESS_ARGUMENTS',asset_path=PRIVATE_PATH)
                        await call('frame30',[1],'REVISION_MISMATCH',expected_revision='sha256:'+'0'*64)
            asyncio.run(run())
            self.assertEqual(set(data.iterdir()),{projects})
            self.assertEqual(set(projects.iterdir()),{f for _,f,_ in indexed.values()})
            for _,f,body in indexed.values():
                self.assertEqual(f.read_bytes(),body)
