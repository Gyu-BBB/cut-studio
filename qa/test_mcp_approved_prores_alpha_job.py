"""Actual local SDK ProRes 4444 alpha proof, with independent ordinary native reference."""
import asyncio
import json
from pathlib import Path
import stat
import subprocess
import tempfile
import time
import unittest

from test_mcp_approved_render import FFPROBE, FFMPEG, SECRET, cli, fixture
from test_mcp_approved_render_job import START, STATUS, CANCEL, args
from test_mcp_approved_prores_job import decode, ordinary
from test_mcp_readonly import ClientSession, stdio_client
from mcp_approved_render import ApprovedRangeRenderJobStore, ApprovedRangeRenderStore, _verify_job_prores_output
from mcp_read_store import ReadFault, snapshot_revision


class AlphaProof(unittest.TestCase):
    def test_alpha_pcm_and_opaque_receipt_via_approved_sdk(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            source,saved,project,request=fixture(root)
            # Four transparent frames, then an offset half-opacity source.
            project['clips'][0].update(start=4/30,duration=1.8,opacity=.5,x=.67)
            saved.write_text(json.dumps(project))
            request|={'start_frame':0,'end_frame_exclusive':18,'preset':'prores4444Alpha',
                      'expected_revision':snapshot_revision(project)}
            old={f:f.read_bytes() for f in (source,saved,root/'media'/'native-test.json')}
            dest=root/'mcp-render-output'
            baseline=ordinary(root,project,request)
            async def sdk():
                async with stdio_client(cli(root)) as (recv,send):
                    async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                        await client.initialize()
                        listed={tool.name for tool in (await client.list_tools()).tools}
                        self.assertFalse({START,STATUS,CANCEL}&listed)
                async with stdio_client(args(root,request)) as (recv,send):
                    async with ClientSession(recv,send,read_timeout_seconds=12) as client:
                        await client.initialize()
                        tools={t.name:t for t in (await client.list_tools()).tools}
                        self.assertTrue(tools[STATUS].annotations.read_only_hint)
                        self.assertFalse(tools[START].annotations.open_world_hint)
                        self.assertIn('prores4444Alpha',tools[START].input_schema['properties']['preset']['enum'])
                        async def invoke(tool,body,error=None):
                            r=await client.call_tool(tool,body)
                            for hint in (SECRET,str(root),'native-test.mp4','/private/example'):
                                self.assertNotIn(hint,r.model_dump_json())
                            if error:self.assertTrue(r.is_error,r);self.assertIn(error,r.model_dump_json())
                            else:self.assertFalse(r.is_error,r)
                            return r.structured_content
                        await invoke(START,request|{'preset':'prores422'},'RENDER_NOT_APPROVED')
                        await invoke(START,request|{'end_frame_exclusive':19},'RENDER_NOT_APPROVED')
                        await invoke(START,request|{'destination':'/private/example'},'INVALID_RENDER_JOB_ARGUMENTS')
                        await invoke(START,request|{'expected_revision':'sha256:'+'0'*64},'RENDER_NOT_APPROVED')
                        self.assertEqual(list(dest.iterdir()),[])
                        job=await invoke(START,request)
                        self.assertIsNone(job['receipt'])
                        query=request|{'job_id':job['jobId']}
                        await invoke(START,request,'APPROVAL_ALREADY_USED')
                        await invoke(STATUS,query|{'preset':'mp4'},'RENDER_NOT_APPROVED')
                        until=time.monotonic()+18
                        while time.monotonic()<until:
                            state=await invoke(STATUS,query)
                            if state['state']=='published':
                                self.assertEqual(await invoke(CANCEL,query),state)
                                return state
                            self.assertNotIn(state['state'],('failed','cancelled'),state)
                            await asyncio.sleep(.03)
                        self.fail('approved ProRes alpha job did not complete')
            result=asyncio.run(sdk())
            self.assertEqual((result['preset'],result['percent']),('prores4444Alpha',100))
            receipt=result['receipt']
            self.assertEqual(set(receipt),{'outputId','sizeBytes'})
            out=dest/(receipt['outputId']+'.mov')
            self.assertEqual(list(dest.iterdir()),[out])
            self.assertEqual((stat.S_IMODE(out.stat().st_mode),receipt['sizeBytes']),(0o600,out.stat().st_size))
            streams=json.loads(subprocess.check_output([FFPROBE,'-v','error','-show_streams','-of','json',str(out)],timeout=6))['streams']
            v,a=streams
            self.assertEqual((v['codec_name'],v['profile'],v['codec_tag_string'],v['nb_frames']),('prores','4444','ap4h','18'))
            self.assertTrue(v['pix_fmt'].startswith('yuva444p'))
            self.assertEqual((a['codec_name'],a['duration_ts']),('pcm_s24le',18*1600))
            video,pcm=decode(out,'rgba64le')
            self.assertEqual((video,pcm),decode(baseline,'rgba64le'))
            self.assertEqual(len([row for row in video.splitlines() if not row.startswith(b'#')]),18)
            self.assertEqual(len(pcm),18*1600*6)
            self.assertTrue(any(pcm[4*1600*6:]))
            def samples(x,y):
                pixels=subprocess.check_output([FFMPEG,'-v','error','-threads','1','-i',str(out),'-an',
                    '-vf',f'alphaextract,format=gray16le,crop=2:2:{x}:{y}','-threads','1','-f','rawvideo','pipe:1'],timeout=8)
                self.assertEqual(len(pixels),18*8)
                return [int.from_bytes(pixels[i:i+2],'little') for i in range(0,len(pixels),8)]
            center=samples(640,360)
            left=samples(128,360)
            self.assertEqual(center[:4],[0]*4)
            self.assertEqual(left,[0]*18)
            self.assertTrue(all(28000<sample<36000 for sample in center[4:]),center)
            self.assertEqual({f:f.read_bytes() for f in old},old)
            with self.assertRaisesRegex(ReadFault,'INVALID_RENDER_APPROVAL'):
                ApprovedRangeRenderJobStore(root,tuple((request|{'end_frame_exclusive':31}).values()))
            with self.assertRaisesRegex(ReadFault,'INVALID_RENDER_APPROVAL'):
                ApprovedRangeRenderStore(root,tuple(request.values()))
            with self.assertRaisesRegex(ReadFault,'RENDER_OUTPUT_VERIFICATION_FAILED'):
                _verify_job_prores_output(out,18)
            with self.assertRaisesRegex(ReadFault,'RENDER_OUTPUT_VERIFICATION_FAILED'):
                _verify_job_prores_output(out,17,preset='prores4444Alpha')
            print('Approved alpha ProRes 4444: all 18 decoded RGBA64 frame hashes and 28,800 stereo PCM24 samples match ordinary export; verified clear/half-alpha regions.')
