"""Actual official SDK jobs, real FFmpeg success and pacing-only active-cancel fixture."""
import asyncio
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from test_mcp_approved_render import FFPROBE, FFMPEG, SECRET, fixture
from test_mcp_readonly import ClientSession, ROOT, StdioServerParameters, stdio_client

START='start_approved_range_render_job'
STATUS='get_approved_range_render_job'
CANCEL='cancel_approved_range_render_job'


def args(root,request,paced=False):
    flags=['--approve-range-render-job',request['project_id'],str(request['start_frame']),
           str(request['end_frame_exclusive']),request['preset'],request['expected_revision']]
    script=['-m','qa.test_mcp_approved_render_job','--pace-test-render'] if paced else [str(ROOT/'cutstudio_mcp.py')]
    return StdioServerParameters(command=sys.executable,args=['-B',*script,'--data-root',str(root),*flags],
                                 env={'PYTHONPATH':f'{ROOT}:{ROOT}/qa','PYTHONDONTWRITEBYTECODE':'1'})


def pace_test_server():
    # Pace the same native FFmpeg encoding inputs to obtain a deterministic
    # cancellation window while the real child is producing progress. Native
    # production code receives no test option or alternate command facility.
    import server
    import cutstudio_mcp
    original=subprocess.Popen
    def start(command,*a,**kw):
        if command[0]==FFMPEG and '-progress' in command:
            raw=list(command)
            first_input=raw.index('-i')
            raw[first_input:first_input]=['-readrate','0.25']
            command=raw
        return original(command,*a,**kw)
    sys.argv.pop(1)
    with patch.object(server.subprocess,'Popen',side_effect=start):
        return cutstudio_mcp.main()


class RenderJobTest(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source,self.saved,self.project,self.req=fixture(self.root)
        # Whole two second approved range for paced cancellation; decoded
        # half-second in success case inherits the existing exact range.
        self.dest=self.root/'mcp-render-output'
        self.original={p:p.read_bytes() for p in (self.source,self.saved,self.root/'media/native-test.json')}

    async def invoke(self,client,tool,req,fail=None):
        reply=await client.call_tool(tool,req)
        for value in (SECRET,str(self.root),'/private/example','native-test.mp4'):
            self.assertNotIn(value,reply.model_dump_json())
        if fail:
            self.assertTrue(reply.is_error,reply)
            self.assertIn(fail,reply.model_dump_json())
            return None
        self.assertFalse(reply.is_error,reply)
        return reply.structured_content

    async def until(self,client,query,condition):
        loop=asyncio.get_running_loop()
        stop=loop.time()+16
        seen=[]
        while loop.time()<stop:
            status=await self.invoke(client,STATUS,query)
            seen.append((status['state'],status['percent']))
            if condition(status):return status,seen
            await asyncio.sleep(.02)
        self.fail(f'No observed matching job state: {seen[-12:]}')

    def test_actual_output_final_receipt_and_completed_cancel(self):
        async def run():
            async with stdio_client(args(self.root,self.req)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as client:
                    await client.initialize()
                    modes={t.name:t for t in (await client.list_tools()).tools}
                    self.assertTrue(modes[STATUS].annotations.read_only_hint)
                    self.assertFalse(modes[START].annotations.read_only_hint)
                    self.assertTrue(modes[CANCEL].annotations.idempotent_hint)
                    self.assertNotIn('render_approved_range',modes)
                    await self.invoke(client,START,self.req|{'start_frame':29},'RENDER_NOT_APPROVED')
                    await self.invoke(client,START,self.req|{'filename':'/private/example'},'INVALID_RENDER_JOB_ARGUMENTS')
                    started=await self.invoke(client,START,self.req)
                    self.assertEqual((started['state'],started['percent'],started['receipt']),('queued',0,None))
                    query=self.req|{'job_id':started['jobId']}
                    await self.invoke(client,STATUS,query|{'job_id':'a'*32},'RENDER_JOB_NOT_FOUND')
                    await self.invoke(client,START,self.req,'APPROVAL_ALREADY_USED')
                    final,seen=await self.until(client,query,lambda row:row['state'] in ('published','failed'))
                    self.assertEqual(final['state'],'published',final)
                    self.assertEqual(final['percent'],100)
                    self.assertEqual([value for _,value in seen],sorted(value for _,value in seen))
                    self.assertEqual(await self.invoke(client,CANCEL,query),final)
                    return final['receipt']
        receipt=asyncio.run(run())
        out=self.dest/(receipt['outputId']+'.mp4')
        self.assertEqual(list(self.dest.iterdir()),[out])
        self.assertEqual(stat.S_IMODE(out.stat().st_mode),0o600)
        self.assertEqual(out.stat().st_size,receipt['sizeBytes'])
        probe=json.loads(subprocess.check_output([FFPROBE,'-v','error','-show_streams','-of','json',str(out)],timeout=6))
        video,audio=probe['streams']
        self.assertEqual((video['codec_name'],video['nb_frames'],audio['codec_name']),('h264','15','aac'))
        frame=subprocess.check_output([FFMPEG,'-v','error','-i',str(out),'-vf','scale=1:1',
            '-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','pipe:1'],timeout=6)
        self.assertLess(frame[0],10)
        self.assertGreater(min(frame[1:]),240)
        self.assertEqual(self.original,{p:p.read_bytes() for p in self.original})

    def test_cancel_active_real_ffmpeg_via_sdk_without_publication(self):
        self.req|={'start_frame':0,'end_frame_exclusive':60}
        async def run():
            async with stdio_client(args(self.root,self.req,paced=True)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as client:
                    await client.initialize()
                    started=await self.invoke(client,START,self.req)
                    query=self.req|{'job_id':started['jobId']}
                    await self.invoke(client,CANCEL,query|{'job_id':'a'*32},'RENDER_JOB_NOT_FOUND')
                    active,_=await self.until(client,query,lambda row:row['state']=='encoding' and row['percent']>0)
                    self.assertIsNone(active['receipt'])
                    sent=await self.invoke(client,CANCEL,query)
                    self.assertIn(sent['state'],('cancelling','cancelled'))
                    final,_=await self.until(client,query,lambda row:row['state']=='cancelled')
                    self.assertEqual(await self.invoke(client,CANCEL,query),final)
                    self.assertIsNone(final['receipt'])
                    self.assertIsNone(final['failureCode'])
                    await self.invoke(client,START,self.req,'APPROVAL_ALREADY_USED')
        asyncio.run(run())
        self.assertEqual(list(self.dest.iterdir()),[])
        self.assertEqual(self.original,{p:p.read_bytes() for p in self.original})

    def test_no_publish_after_revision_changes_or_output_fails_verification(self):
        from mcp_approved_render import ApprovedRangeRenderJobStore, _verify_job_output
        for condition,code in (('stale','REVISION_MISMATCH'),('invalid','RENDER_OUTPUT_VERIFICATION_FAILED')):
            with self.subTest(condition=condition):
                store=ApprovedRangeRenderJobStore(self.root,tuple(self.req.values()))
                done=threading.Event()
                def verify(path,frame_count):
                    if condition=='stale':
                        _verify_job_output(path,frame_count)
                        self.saved.write_text(json.dumps(self.project|{'name':'changed after encoding'}))
                    else:
                        path.write_bytes(b'invalid synthetic output')
                        _verify_job_output(path,frame_count)
                def finished(target):
                    def wrapper(project):
                        try:target(project)
                        finally:done.set()
                    return wrapper
                try:
                    with patch('mcp_approved_render._verify_job_output',side_effect=verify), patch.object(store,'_run_job',side_effect=finished(store._run_job)):
                        job=store.start_approved_range_render_job(**self.req)
                        self.assertTrue(done.wait(16))
                        status=store.get_approved_range_render_job(**self.req,job_id=job['jobId'])
                    self.assertEqual((status['state'],status['failureCode'],status['receipt']),('failed',code,None))
                    self.assertEqual(list(self.dest.iterdir()),[])
                finally:
                    store.close()
                    self.saved.write_bytes(self.original[self.saved])

    def test_close_cancels_and_reaps_gated_staging_worker(self):
        from mcp_approved_render import ApprovedRangeRenderJobStore
        store=ApprovedRangeRenderJobStore(self.root,tuple(self.req.values()))
        entered=threading.Event();release=threading.Event()
        def gate(assets,folder,checkpoint):
            entered.set();self.assertTrue(release.wait(4));checkpoint()
        with patch.object(store,'_stage_inputs',side_effect=gate):
            job=store.start_approved_range_render_job(**self.req)
            self.assertTrue(entered.wait(4))
            self.assertEqual(store.cancel_approved_range_render_job(**self.req,job_id=job['jobId'])['state'],'cancelling')
            release.set()
            store.close()
        self.assertFalse(store._worker.is_alive())
        self.assertEqual(list(self.dest.iterdir()),[])


if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='--pace-test-render':raise SystemExit(pace_test_server())
    unittest.main()
