"""Official SDK proof for exact one-frame native composition, not source thumbnails."""
import asyncio
import json
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest

from mcp_approved_render import ApprovedRangeRenderJobStore
from mcp_read_store import ReadFault, snapshot_revision
from test_mcp_approved_render import FFPROBE, FFMPEG, SECRET, fixture
from test_mcp_approved_render_job import START, STATUS, args
from test_mcp_readonly import ClientSession, stdio_client


class FramePngJobQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.src,self.saved,self.doc,self.req=fixture(self.root)
        self.dest=self.root/'mcp-render-output'
        self.req|={'preset':'framePng','end_frame_exclusive':31}

    def update(self):
        self.saved.write_text(json.dumps(self.doc))
        self.req['expected_revision']=snapshot_revision(self.doc)

    def run_exact_job(self,request):
        async def run():
            async with stdio_client(args(self.root,request)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as client:
                    await client.initialize()
                    for changes,error in [
                        ({'preset':'mp4'},'RENDER_NOT_APPROVED'),
                        ({'start_frame':28},'RENDER_NOT_APPROVED'),
                        ({'path':'/private/source.png'},'INVALID_RENDER_JOB_ARGUMENTS')]:
                        bad=await client.call_tool(START,request|changes)
                        self.assertTrue(bad.is_error,bad)
                        self.assertIn(error,bad.model_dump_json())
                        self.assertNotIn('/private/source.png',bad.model_dump_json())
                    job=await client.call_tool(START,request)
                    self.assertFalse(job.is_error,job)
                    query=request|{'job_id':job.structured_content['jobId']}
                    timeout=asyncio.get_running_loop().time()+22
                    while asyncio.get_running_loop().time()<timeout:
                        reply=await client.call_tool(STATUS,query)
                        wire=reply.model_dump_json()
                        for mark in (SECRET,str(self.root),'native-test','"mimeType"','"type":"image"',
                                     '/private/','rendered-frame.zip'):
                            self.assertNotIn(mark,wire)
                        self.assertFalse(reply.is_error,reply)
                        row=reply.structured_content
                        self.assertEqual(row['preset'],'framePng')
                        if row['state'] in ('published','failed','cancelled'):return row
                        await asyncio.sleep(.04)
                    self.fail('No terminal frame job status')
        return asyncio.run(run())

    def check_pixel(self,row,expected):
        self.assertEqual((row['state'],row['percent']),('published',100),row)
        result=self.dest/(row['receipt']['outputId']+'.png')
        self.assertEqual(stat.S_IMODE(result.stat().st_mode),0o600)
        self.assertEqual(result.stat().st_size,row['receipt']['sizeBytes'])
        videos=json.loads(subprocess.check_output([FFPROBE,'-v','error','-show_streams','-of','json',str(result)],timeout=6))['streams']
        self.assertEqual(len(videos),1)
        self.assertEqual([videos[0][k] for k in ('codec_name','width','height','pix_fmt')],
                         ['png',1280,720,'rgba'])
        pixel=subprocess.check_output([FFMPEG,'-v','error','-i',str(result),'-frames:v','1',
            '-vf','crop=1:1:640:360','-pix_fmt','rgba','-f','rawvideo','pipe:1'],timeout=6)
        self.assertEqual(len(pixel),4)
        self.assertTrue(all(abs(a-b)<=3 for a,b in zip(pixel,expected)),(list(pixel),expected))

    def test_exact_neighbors_and_true_two_track_composite(self):
        # Lower tracked video cuts red -> cyan at frame 30. Upper starts at
        # frame 30 and blends a separate red source window at 50% only then.
        self.doc['tracks'].append({'id':'v2','type':'visual','muted':False})
        self.doc['clips'].append(self.doc['clips'][0]|{'id':'overlay','trackId':'v2',
                                                      'start':1,'duration':1,'opacity':.5})
        self.update()
        files=(self.src,self.saved,self.root/'media'/'native-test.json')
        original={p:p.read_bytes() for p in files}
        before=self.run_exact_job(self.req|{'start_frame':29,'end_frame_exclusive':30})
        mixed=self.run_exact_job(self.req)
        self.check_pixel(before,(253,0,0,255))
        self.check_pixel(mixed,(126,127,127,255))
        self.assertCountEqual([p.suffix for p in self.dest.iterdir()],['.png','.png'])
        self.assertEqual(original,{p:p.read_bytes() for p in files})

    def test_one_frame_limit_and_no_title_or_video_hidden_readout(self):
        with self.assertRaisesRegex(ReadFault,'^INVALID_RENDER_APPROVAL$'):
            ApprovedRangeRenderJobStore(self.root,tuple((self.req|{'end_frame_exclusive':32}).values()))
        self.doc['clips'].append({'id':'private-title','trackId':'v1','kind':'text','start':0,
                                  'duration':2,'sourceIn':0,'text':SECRET})
        self.update()
        store=ApprovedRangeRenderJobStore(self.root,tuple(self.req.values()))
        self.addCleanup(store.close)
        with self.assertRaisesRegex(ReadFault,'^RENDER_PROTOTYPE_SCOPE$'):
            store.start_approved_range_render_job(**self.req)
        self.doc['clips'].pop()
        self.doc['clips'][0]['opacity']=0
        self.update()
        result=self.run_exact_job(self.req)
        self.assertEqual((result['state'],result['failureCode'],result['receipt']),
                         ('failed','RENDER_PICTURE_RANGE_EMPTY',None),result)
        self.assertEqual(list(self.dest.iterdir()),[])
