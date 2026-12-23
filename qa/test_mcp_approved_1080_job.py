"""Actual local SDK 1080p30 H.264/AAC proof and ordinary decoded parity."""
import asyncio
import json
from pathlib import Path
import stat
import subprocess
import tempfile
import time
import unittest

from test_mcp_approved_render import FFPROBE, FFMPEG, SECRET, cli
from test_mcp_approved_render_job import START, STATUS, CANCEL, args
from test_mcp_approved_prores_job import decode, ordinary
from test_mcp_readonly import ClientSession, stdio_client
from mcp_approved_render import ApprovedRangeRenderJobStore, ApprovedRangeRenderStore, _verify_job_hd_output
from mcp_read_store import ReadFault, snapshot_revision


def fixture(root):
    for sub in ('projects','media','mcp-render-output'):(root/sub).mkdir(mode=0o700)
    source=root/'media'/'native-test.mp4'
    subprocess.run([FFMPEG,'-v','error','-nostdin',
        '-f','lavfi','-i','color=0x1060e0:s=1920x1080:r=30:d=0.6',
        '-f','lavfi','-i','color=0xe0a010:s=1920x1080:r=30:d=0.6',
        '-f','lavfi','-i','sine=frequency=667:sample_rate=48000:duration=1.2',
        '-filter_complex_threads','1','-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0[v]',
        '-map','[v]','-map','2:a','-threads','1','-c:v','libx264','-preset','ultrafast',
        '-pix_fmt','yuv420p','-c:a','aac','-movflags','+faststart',str(source)],
        capture_output=True,check=True,timeout=10)
    asset={'id':'native-test','type':'video','duration':1.2,'width':1920,'height':1080,'hasAudio':True,'name':SECRET}
    meta=root/'media'/'native-test.json'
    meta.write_text(json.dumps(asset|{'filename':'native-test.mp4'}))
    project={'id':'fixture','version':1,'name':SECRET,'width':1920,'height':1080,'fps':30,
             'tracks':[{'id':'v1','type':'visual','muted':False}],
             'clips':[{'id':'c1','trackId':'v1','kind':'video','assetId':'native-test','start':0,'duration':1.2,'sourceIn':0}],
             'assets':[asset]}
    saved=root/'projects'/'fixture.cutstudio.json'
    saved.write_text(json.dumps(project))
    return source,meta,saved,project


class HDProof(unittest.TestCase):
    def test_exact_1080p_sdk_job_and_decoded_native_parity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            source,meta,saved,project=fixture(root)
            request=dict(project_id='fixture',start_frame=11,end_frame_exclusive=29,preset='mp4Hd1080',
                         expected_revision=snapshot_revision(project))
            original={f:f.read_bytes() for f in (source,meta,saved)}
            dest=root/'mcp-render-output'
            baseline=ordinary(root,project,request|{'preset':'mp4'})
            async def sdk():
                async with stdio_client(cli(root)) as (recv,send):
                    async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                        await client.initialize()
                        self.assertFalse({START,STATUS,CANCEL}&{x.name for x in (await client.list_tools()).tools})
                for preset in ('mp4','mp4Hd1080'):
                    async with stdio_client(args(root,request|{'preset':preset})) as (recv,send):
                        async with ClientSession(recv,send,read_timeout_seconds=12) as client:
                            await client.initialize()
                            tools={t.name:t for t in (await client.list_tools()).tools}
                            self.assertTrue(tools[STATUS].annotations.read_only_hint)
                            self.assertFalse(tools[START].annotations.open_world_hint)
                            self.assertIn('mp4Hd1080',tools[START].input_schema['properties']['preset']['enum'])
                            async def item(tool,body,error=None):
                                r=await client.call_tool(tool,body)
                                for hint in (SECRET,str(root),'native-test.mp4','/private/example'):
                                    self.assertNotIn(hint,r.model_dump_json())
                                if error:self.assertTrue(r.is_error,r);self.assertIn(error,r.model_dump_json())
                                else:self.assertFalse(r.is_error,r)
                                return r.structured_content
                            if preset=='mp4':
                                await item(START, request|{'preset':'mp4'},'RENDER_PROTOTYPE_SCOPE')
                                self.assertEqual(list(dest.iterdir()),[])
                                continue
                            await item(START,request|{'preset':'mp4'},'RENDER_NOT_APPROVED')
                            await item(START,request|{'end_frame_exclusive':28},'RENDER_NOT_APPROVED')
                            await item(START,request|{'destination':'/private/example'},'INVALID_RENDER_JOB_ARGUMENTS')
                            await item(START,request|{'expected_revision':'sha256:'+'0'*64},'RENDER_NOT_APPROVED')
                            self.assertEqual(list(dest.iterdir()),[])
                            started=await item(START,request)
                            self.assertIsNone(started['receipt'])
                            poll=request|{'job_id':started['jobId']}
                            await item(START,request,'APPROVAL_ALREADY_USED')
                            await item(STATUS,poll|{'preset':'mp4'},'RENDER_NOT_APPROVED')
                            until=time.monotonic()+18
                            while time.monotonic()<until:
                                reply=await item(STATUS,poll)
                                if reply['state']=='published':
                                    self.assertEqual(await item(CANCEL,poll),reply)
                                    return reply
                                self.assertNotIn(reply['state'],('failed','cancelled'),reply)
                                await asyncio.sleep(.03)
                            self.fail('1080p approved render timed out')
            result=asyncio.run(sdk())
            self.assertEqual((result['preset'],result['percent']),('mp4Hd1080',100))
            receipt=result['receipt']
            self.assertEqual(set(receipt),{'outputId','sizeBytes'})
            out=dest/(receipt['outputId']+'.mp4')
            self.assertEqual(list(dest.iterdir()),[out])
            self.assertEqual((stat.S_IMODE(out.stat().st_mode),receipt['sizeBytes']),(0o600,out.stat().st_size))
            streams=json.loads(subprocess.check_output([FFPROBE,'-v','error','-show_streams','-of','json',str(out)],timeout=6))['streams']
            v,a=streams
            self.assertEqual((v['codec_name'],v['width'],v['height'],v['avg_frame_rate'],v['nb_frames']),
                             ('h264',1920,1080,'30/1','18'))
            self.assertEqual((a['codec_name'],a['sample_rate'],a['channels'],a['duration_ts']),('aac','48000',2,28800))
            frames,pcm=decode(out,'yuv420p')
            self.assertEqual((frames,pcm),decode(baseline,'yuv420p'))
            rows=[line.split(b',')[-1] for line in frames.splitlines() if not line.startswith(b'#')]
            self.assertEqual(len(rows),18)
            self.assertEqual((len(set(rows[:7])),len(set(rows[7:]))),(1,1))
            self.assertNotEqual(rows[6],rows[7])
            self.assertGreaterEqual(len(pcm),28800*6)
            self.assertTrue(any(pcm[:28800*6]))
            self.assertEqual({f:f.read_bytes() for f in original},original)
            with self.assertRaisesRegex(ReadFault,'INVALID_RENDER_APPROVAL'):
                ApprovedRangeRenderJobStore(root,tuple((request|{'start_frame':0,'end_frame_exclusive':31}).values()))
            with self.assertRaisesRegex(ReadFault,'INVALID_RENDER_APPROVAL'):
                ApprovedRangeRenderStore(root,tuple(request.values()))
            with self.assertRaisesRegex(ReadFault,'RENDER_OUTPUT_VERIFICATION_FAILED'):
                _verify_job_hd_output(out,17)
            print('Approved 1080p30 H.264: 18 entire decoded frame hashes, 28,800 declared stereo AAC samples and all decoded PCM exactly match ordinary export.')
