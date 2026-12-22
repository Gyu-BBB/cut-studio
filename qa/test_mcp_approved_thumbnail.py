"""Live official SDK test of one-shot private synthetic thumbnail proof."""
import asyncio
import base64
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

try:
    from mcp.client.session import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client
except ModuleNotFoundError as exc:
    if exc.name!='mcp':
        raise
    raise unittest.SkipTest('Opt-in MCP tests require requirements-mcp.txt.') from None

from qa.test_mcp_readonly import ROOT, SECRET, PRIVATE_PATH, write
from mcp_read_store import snapshot_revision

FF='/opt/homebrew/bin/ffmpeg'
NAME='get_approved_source_thumbnail'


class ThumbnailTest(unittest.TestCase):
    def test_fixture_scope_and_png_native_window_through_stdio(self):
        self.assertEqual(version('mcp'),'2.4.0')
        with tempfile.TemporaryDirectory() as name:
            data=Path(name)
            projects=data/'projects';projects.mkdir(mode=0o700)
            media=data/'media';media.mkdir(mode=0o700)
            mid='private-asset'
            src=media/(mid+'.mp4')
            # A unique green fourth frame between red and blue neighbors.
            colors=[(240,4,4)]*4+[(1,235,4)]+[(4,4,240)]*7
            raw=b''.join(bytes(rgb)*160*90 for rgb in colors)
            subprocess.run([FF,'-v','error','-f','rawvideo','-pixel_format','rgb24','-video_size','160x90',
                            '-framerate','30','-i','pipe:0','-an','-c:v','libx264','-pix_fmt','yuv420p',
                            '-preset','medium','-bf','2','-threads','1',str(src)],input=raw,
                           capture_output=True,check=True,timeout=12)
            source_bytes=src.read_bytes()
            digest=hashlib.sha256(source_bytes).hexdigest()
            asset={'id':mid,'type':'video','duration':.4,'hasAudio':False,'width':160,'height':90,
                   'reverseSource':{'fps':30,'frames':12},'name':SECRET,'url':PRIVATE_PATH}
            side=media/(mid+'.json')
            side.write_text(json.dumps(asset|{'filename':mid+'.mp4'}))
            pid='fixture'
            p={'version':1,'id':pid,'name':SECRET,'fps':30,'width':1280,'height':720,'assets':[asset],
               'tracks':[{'id':'v','type':'visual','name':SECRET}],
               'clips':[{'id':'cut','assetId':mid,'kind':'video','trackId':'v','start':3/30,'duration':7/30,'sourceIn':2/30}]}
            project=write(projects,pid,p)
            rev=snapshot_revision(p)
            before={x:x.read_bytes() for x in (src,side,project)}
            correct={'project_id':pid,'track_id':'v','timeline_frame':5,'expected_revision':rev}
            def params(approve, checksum=digest):
                args=['-B',str(ROOT/'cutstudio_mcp.py'),'--data-root',str(data)]
                if approve:
                    args+=['--approve-source-thumbnail',pid,'v','5',mid,'4',rev,checksum]
                return StdioServerParameters(command=sys.executable,args=args)
            def private(result):
                wire=result.model_dump_json()
                for withheld in (str(data),PRIVATE_PATH,SECRET,mid,digest):
                    self.assertNotIn(withheld,wire)
                return wire
            async def run():
                async with stdio_client(params(False)) as (read,send):
                    async with ClientSession(read,send,read_timeout_seconds=8) as sdk:
                        await sdk.initialize()
                        self.assertNotIn(NAME,[tool.name for tool in (await sdk.list_tools()).tools])
                async with stdio_client(params(True)) as (read,send):
                    async with ClientSession(read,send,read_timeout_seconds=8) as sdk:
                        self.assertEqual((await sdk.initialize()).protocol_version,'2025-11-25')
                        tools={t.name:t for t in (await sdk.list_tools()).tools}
                        self.assertIn(NAME,tools)
                        self.assertFalse(tools[NAME].annotations.open_world_hint)
                        self.assertFalse(tools[NAME].annotations.idempotent_hint)
                        self.assertNotIn('render_approved_range',tools)
                        async def reject(changes,code):
                            result=await sdk.call_tool(NAME,correct|changes)
                            self.assertTrue(result.is_error,result)
                            self.assertIn(code,private(result))
                            self.assertTrue(all(c.type!='image' for c in result.content))
                        await reject({'timeline_frame':4},'THUMBNAIL_NOT_APPROVED')
                        await reject({'timeline_frame':True},'INVALID_THUMBNAIL_ARGUMENTS')
                        await reject({'path':PRIVATE_PATH},'INVALID_THUMBNAIL_ARGUMENTS')
                        await reject({'track_id':'other'},'THUMBNAIL_NOT_APPROVED')
                        await reject({'expected_revision':'sha256:'+'0'*64},'THUMBNAIL_NOT_APPROVED')
                        write(projects,pid,p|{'name':'unapproved change'})
                        await reject({},'REVISION_MISMATCH')
                        project.write_bytes(before[project])
                        result=await sdk.call_tool(NAME,correct)
                        self.assertFalse(result.is_error,result)
                        private(result)
                        text,image=result.content
                        self.assertEqual(image.mime_type,'image/png')
                        self.assertEqual(json.loads(text.text),{
                            'kind':'approved_source_thumbnail','projectId':pid,'revision':rev,'trackId':'v',
                            'timelineFrame':5,'sourceFrame':4,'width':160,'height':90,'fps':30,
                            'basis':'decoded_original_source'})
                        png=base64.b64decode(image.data,validate=True)
                        rgb=subprocess.check_output([FF,'-v','error','-f','png_pipe','-i','pipe:0','-vf','format=rgb24,crop=1:1',
                                                     '-f','rawvideo','pipe:1'],input=png,timeout=6)
                        self.assertEqual(len(rgb),3)
                        self.assertGreater(rgb[1],220)
                        self.assertLess(max(rgb[0],rgb[2]),15)
                        await reject({},'APPROVAL_ALREADY_USED')

                async with stdio_client(params(True,'f'*64)) as (read,send):
                    async with ClientSession(read,send,read_timeout_seconds=8) as sdk:
                        await sdk.initialize()
                        result=await sdk.call_tool(NAME,correct)
                        self.assertTrue(result.is_error,result)
                        self.assertIn('THUMBNAIL_SOURCE_DIGEST_MISMATCH',private(result))
                        result=await sdk.call_tool(NAME,correct)
                        self.assertTrue(result.is_error,result)
                        self.assertIn('APPROVAL_ALREADY_USED',private(result))
                other=data/'outside.mp4'
                src.rename(other);src.symlink_to(other)
                try:
                    async with stdio_client(params(True)) as (read,send):
                        async with ClientSession(read,send,read_timeout_seconds=8) as sdk:
                            await sdk.initialize()
                            result=await sdk.call_tool(NAME,correct)
                            self.assertTrue(result.is_error,result)
                            self.assertIn('THUMBNAIL_SOURCE_UNAVAILABLE',private(result))
                finally:
                    src.unlink();other.rename(src)
            asyncio.run(run())
            self.assertEqual(set(data.iterdir()),{projects,media})
            self.assertEqual(set(projects.iterdir()),{project})
            self.assertEqual(set(media.iterdir()),{src,side})
            for f,body in before.items():self.assertEqual(f.read_bytes(),body)
