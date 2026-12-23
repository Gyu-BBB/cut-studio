"""Actual SDK on one tiny synthetic VFR source and approved saved clip."""
import asyncio
import hashlib
import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

from mcp_read_store import SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client
from mp4_source_clock import read_clock
from mcp_approved_vfr_frame_map import ApprovedVFRFrameMapStore,source_map

TOOL='inspect_approved_vfr_frame_map'
FLAG='--approve-vfr-frame-map'
PID='vfr-frame-map'
CID='cut'
QUERY=[2,3,4,5,6,7,8,9]
NAME='PRIVATE_SYNTHETIC_VFR'
FF='/opt/homebrew/bin/ffmpeg'


def make_source(path):
    subprocess.run([FF,'-v','error','-nostdin','-f','lavfi','-i','testsrc2=s=160x90:r=30:d=3',
                    '-f','lavfi','-i','sine=frequency=421:sample_rate=48000:duration=3',
                    '-vf','select=not(eq(mod(n\\,5)\\,1))','-fps_mode','vfr','-c:v','libx264',
                    '-preset','ultrafast','-threads','1','-pix_fmt','yuv420p','-c:a','aac','-movflags','+faststart',str(path)],
                   check=True,timeout=12,capture_output=True)


async def sdk(root,doc,negative=False):
    aid=doc['clips'][0]['assetId'];rev=snapshot_revision(doc);source=root/'media'/(aid+'.mp4')
    raw=source.read_bytes();digest=hashlib.sha256(raw).hexdigest()
    args=dict(project_id=doc['id'],clip_id=CID,asset_id=aid,expected_revision=rev,query_frames=QUERY)
    if negative:
        async with stdio_client(parameters(root)) as (recv,send):
            async with ClientSession(recv,send,read_timeout_seconds=10) as client:
                await client.initialize()
                assert TOOL not in {x.name for x in (await client.list_tools()).tools}
    async with stdio_client(parameters(root,FLAG,doc['id'],CID,aid,rev,digest)) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=10) as client:
            await client.initialize()
            tools={t.name:t for t in (await client.list_tools()).tools}
            assert tools[TOOL].annotations.read_only_hint and not tools[TOOL].annotations.open_world_hint
            assert all(t.annotations.read_only_hint for t in tools.values())
            async def call(body,code=None):
                response=await client.call_tool(TOOL,body);report=response.model_dump_json()
                for secret in (NAME,str(root),digest,rev,'/private/noecho'):
                    assert secret not in report
                if code:assert response.is_error and code in report,response
                else:assert not response.is_error,response
                return response.structured_content
            result=await call(args)
            assert result['sourceDigestVerified'] and not result['mediaDecoded'] and not result['audioSyncCertified']
            if negative:
                await call(args|{'asset_id':'other'},'VFR_FRAME_MAP_NOT_APPROVED')
                await call(args|{'expected_revision':'sha256:'+'0'*64},'VFR_FRAME_MAP_NOT_APPROVED')
                await call(args|{'path':'/private/noecho'},'INVALID_VFR_FRAME_MAP_ARGUMENTS')
                await call(args|{'query_frames':[2,2]},'INVALID_VFR_FRAME_MAP_QUERY')
                await call(args|{'query_frames':[0]},'VFR_FRAME_MAP_CLIP_SCOPE')
                try:
                    source.write_bytes(raw+b'x')
                    await call(args,'VFR_FRAME_MAP_DIGEST_MISMATCH')
                finally:source.write_bytes(raw)
                p=root/'projects'/(doc['id']+SUFFIX);before=p.read_bytes()
                try:
                    p.write_text(json.dumps(doc|{'name':'other'}))
                    await call(args,'REVISION_MISMATCH')
                finally:p.write_bytes(before)
            assert source.read_bytes()==raw
            return result


class VFRFrameMapQA(unittest.TestCase):
    def test_actual_sdk_and_tiny_original(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);projects=root/'projects';media=root/'media'
            projects.mkdir(mode=0o700);media.mkdir(mode=0o700)
            source=media/'tiny.mp4';make_source(source);source.chmod(0o600)
            # Use the app's own registration metadata in an isolated folder.
            asset=json.loads(subprocess.run([sys.executable,'-B','-c',
                'import json,sys; from pathlib import Path; import server; print(json.dumps(server.store_media(Path(sys.argv[1]),"registered",sys.argv[2],media_dir=Path(sys.argv[3]))))',
                str(source),NAME+'.mp4',str(media)],env={**os.environ,'CUT_STUDIO_DATA':str(root)},
                check=True,capture_output=True,text=True,timeout=20).stdout)
            doc={'id':PID,'name':NAME,'version':1,'width':1280,'height':720,'fps':30,
                 'tracks':[{'id':'v1','type':'visual'}],'assets':[asset],
                 'clips':[{'id':CID,'kind':'video','trackId':'v1','assetId':asset['id'],'start':2/30,
                           'sourceIn':3/30,'duration':1}]}
            p=projects/(PID+SUFFIX);p.write_text(json.dumps(doc))
            before=p.read_bytes();result=asyncio.run(sdk(root,doc,True))
            self.assertTrue(result['variableIntervals'])
            self.assertEqual(len(result['points']),8)
            self.assertEqual([x['timelineFrame'] for x in result['points']],QUERY)
            self.assertEqual(result['points'][0]['sourceTime'],'1/10')
            self.assertTrue(any(a['sourceFrameIndex']==b['sourceFrameIndex'] for a,b in zip(result['points'],result['points'][1:])))
            self.assertEqual(p.read_bytes(),before)


if __name__=='__main__':
    if len(sys.argv)==2:
        root=Path(sys.argv[1]);doc=json.loads((root/'projects'/(PID+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(sdk(root,doc))))
    else:unittest.main()
