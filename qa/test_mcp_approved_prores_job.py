"""Real 720p30 SDK-approved ProRes job versus the ordinary native range route."""
import asyncio
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.request import ProxyHandler, Request, build_opener

from test_mcp_approved_render import FFPROBE, FFMPEG, SECRET, cli, fixture
from test_mcp_approved_render_job import START, STATUS, CANCEL, args
from test_mcp_readonly import ClientSession, ROOT, stdio_client
from mcp_approved_render import ApprovedRangeRenderJobStore, ApprovedRangeRenderStore, _verify_job_prores_output
from mcp_read_store import ReadFault


def ordinary(root, project, request):
    env={**os.environ,'CUT_STUDIO_DATA':str(root),'PYTHONDONTWRITEBYTECODE':'1'}
    baseline=subprocess.Popen([sys.executable,'-B',str(ROOT/'server.py'),'--port','0'],
                              cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
    try:
        import select
        ready,_,_=select.select([baseline.stdout],[],[],15)
        if not ready:raise AssertionError('baseline startup timed out')
        origin=baseline.stdout.readline().strip()
        if not re.fullmatch(r'http://127\.0\.0\.1:\d+/',origin):raise AssertionError('missing private baseline URL')
        client=build_opener(ProxyHandler({}))
        def call(path,data=None):
            req=Request(origin+path,data=json.dumps(data).encode() if data is not None else None,
                        headers={'X-Cut-Studio':'local','Content-Type':'application/json'})
            with client.open(req,timeout=6) as answer:return json.load(answer)
        region={'in':request['start_frame']/30,'out':request['end_frame_exclusive']/30}
        started=call('api/render-range',project|{'exportFormat':request['preset'],'exportRange':region})
        until=time.monotonic()+20
        while time.monotonic()<until:
            current=call('api/render/'+started['id'])
            if current['state']=='complete':
                return root/'exports'/current['filename']
            if current['state'] in ('error','failed','cancelled'):raise AssertionError(current)
            time.sleep(.03)
        raise AssertionError('ordinary native range timed out')
    finally:
        baseline.terminate()
        baseline.wait(timeout=10)
        baseline.stdout.close()


def decode(file, pixel_format="yuv422p10le"):
    vid=subprocess.check_output([FFMPEG,'-v','error','-threads','1','-i',str(file),'-an','-c:v','rawvideo',
        '-pix_fmt',pixel_format,'-threads','1','-f','framehash','pipe:1'],timeout=8)
    pcm=subprocess.check_output([FFMPEG,'-v','error','-threads','1','-i',str(file),'-vn','-f','s24le','pipe:1'],timeout=8)
    return vid,pcm


class ProResProof(unittest.TestCase):
    def test_explicit_sdk_approval_and_actual_native_range_parity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            source,saved,project,request=fixture(root)
            request|={'start_frame':24,'end_frame_exclusive':39,'preset':'prores422'}
            guarded={f:f.read_bytes() for f in (source,saved,root/'media'/'native-test.json')}
            dest=root/'mcp-render-output'
            baseline=ordinary(root,project,request)
            baseline_bytes=baseline.read_bytes()
            async def sdk():
                async with stdio_client(cli(root)) as (recv,send):
                    async with ClientSession(recv,send,read_timeout_seconds=6) as client:
                        await client.initialize()
                        listed={tool.name for tool in (await client.list_tools()).tools}
                        self.assertFalse({START,STATUS,CANCEL}&listed)
                async with stdio_client(args(root,request)) as (recv,send):
                    async with ClientSession(recv,send,read_timeout_seconds=12) as client:
                        await client.initialize()
                        tools={row.name:row for row in (await client.list_tools()).tools}
                        self.assertNotIn('render_approved_range',tools)
                        self.assertFalse(tools[START].annotations.open_world_hint)
                        self.assertTrue(tools[STATUS].annotations.read_only_hint)
                        self.assertIn('prores422',tools[START].input_schema['properties']['preset']['enum'])
                        async def invoke(tool,body,error=None):
                            r=await client.call_tool(tool,body)
                            for hint in (SECRET,str(root),'native-test.mp4','/private/example'):
                                self.assertNotIn(hint,r.model_dump_json())
                            if error:self.assertTrue(r.is_error,r);self.assertIn(error,r.model_dump_json())
                            else:self.assertFalse(r.is_error,r)
                            return r.structured_content
                        await invoke(START,request|{'preset':'mp4'},'RENDER_NOT_APPROVED')
                        await invoke(START,request|{'start_frame':23},'RENDER_NOT_APPROVED')
                        await invoke(START,request|{'destination':'/private/example'},'INVALID_RENDER_JOB_ARGUMENTS')
                        self.assertEqual(list(dest.iterdir()),[])
                        job=await invoke(START,request)
                        self.assertIsNone(job['receipt'])
                        query=request|{'job_id':job['jobId']}
                        await invoke(STATUS,query|{'preset':'wavPcm24'},'RENDER_NOT_APPROVED')
                        await invoke(START,request,'APPROVAL_ALREADY_USED')
                        until=time.monotonic()+18
                        while time.monotonic()<until:
                            state=await invoke(STATUS,query)
                            if state['state']=='published':
                                self.assertEqual(await invoke(CANCEL,query),state)
                                return state
                            self.assertNotIn(state['state'],('failed','cancelled'),state)
                            await asyncio.sleep(.03)
                        self.fail('approved ProRes render timed out')
            completed=asyncio.run(sdk())
            receipt=completed['receipt']
            self.assertEqual((completed['preset'],completed['percent']),('prores422',100))
            out=dest/(receipt['outputId']+'.mov')
            self.assertEqual(list(dest.iterdir()),[out])
            self.assertEqual(stat.S_IMODE(out.stat().st_mode),0o600)
            self.assertEqual(receipt['sizeBytes'],out.stat().st_size)
            video,pcm=decode(out)
            self.assertEqual((video,pcm),decode(baseline))
            rows=[x for x in video.splitlines() if not x.startswith(b'#')]
            self.assertEqual(len(rows),15)
            self.assertEqual(len({row.split(b',')[-1] for row in rows}),2)
            self.assertEqual(len(pcm),15*1600*6)
            self.assertNotEqual(pcm,bytes(len(pcm)))
            self.assertEqual(baseline.read_bytes(),baseline_bytes)
            self.assertEqual({f:f.read_bytes() for f in guarded},guarded)
            with self.assertRaisesRegex(ReadFault,'RENDER_OUTPUT_VERIFICATION_FAILED'):
                _verify_job_prores_output(source,15)
            with self.assertRaisesRegex(ReadFault,'RENDER_OUTPUT_VERIFICATION_FAILED'):
                _verify_job_prores_output(out,14)
            longer=request|{'start_frame':0,'end_frame_exclusive':61}
            with self.assertRaisesRegex(ReadFault,'INVALID_RENDER_APPROVAL'):
                ApprovedRangeRenderJobStore(root,tuple(longer.values()))
            with self.assertRaisesRegex(ReadFault,'INVALID_RENDER_APPROVAL'):
                ApprovedRangeRenderStore(root,tuple(request.values()))
            print('Approved ProRes 422: 15 decoded 10-bit frame hashes and 24,000 stereo PCM24 samples identical to ordinary range, one private MOV.')
