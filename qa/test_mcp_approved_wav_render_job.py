"""Official MCP SDK proof for approved audio-only PCM24 jobs and exact sample counts."""
import array
import asyncio
import json
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest

from mcp_read_store import snapshot_revision
from test_mcp_approved_render import FFMPEG, FFPROBE
from test_mcp_approved_render_job import START, STATUS, args
from test_mcp_longer_approved_render_job import fixture
from test_mcp_readonly import ClientSession, stdio_client


class ApprovedWavJobQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.src,self.sidecar,self.saved,self.doc,self.req=fixture(self.root)
        # 30..330 within the 11-second timeline; trim produces a 10s WAV.
        self.req['preset']='wavPcm24'
        self.dest=self.root/'mcp-render-output'

    def run_exact_job(self):
        async def run():
            async with stdio_client(args(self.root,self.req)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as client:
                    await client.initialize()
                    tools={t.name:t for t in (await client.list_tools()).tools}
                    self.assertNotIn('render_approved_range',tools)
                    self.assertEqual(set(tools[START].input_schema['properties']['preset']['enum']),{'mp4','wavPcm24','framePng','prores422','prores4444Alpha','mp4Hd1080'})
                    for altered,expected in [
                        ({'preset':'mp4'},'RENDER_NOT_APPROVED'),
                        ({'preset':'wav'},'INVALID_RENDER_JOB_ARGUMENTS'),
                        ({'filename':'/private/example'},'INVALID_RENDER_JOB_ARGUMENTS')]:
                        denied=await client.call_tool(START,self.req|altered)
                        self.assertTrue(denied.is_error,denied)
                        self.assertIn(expected,denied.model_dump_json())
                        self.assertNotIn('/private/example',denied.model_dump_json())
                    start=await client.call_tool(START,self.req)
                    self.assertFalse(start.is_error,start)
                    query=self.req|{'job_id':start.structured_content['jobId']}
                    until=asyncio.get_running_loop().time()+26
                    while asyncio.get_running_loop().time()<until:
                        reply=await client.call_tool(STATUS,query)
                        self.assertFalse(reply.is_error,reply)
                        self.assertNotIn(str(self.root),reply.model_dump_json())
                        result=reply.structured_content
                        self.assertEqual(result['preset'],'wavPcm24')
                        if result['state'] in ('published','failed','cancelled'):
                            return result
                        await asyncio.sleep(.05)
                    self.fail('No terminal render status')
        return asyncio.run(run())

    def test_real_stereo_pcm24_sample_count_and_source_cut_audibility(self):
        paths=(self.src,self.sidecar,self.saved)
        originals={p:p.read_bytes() for p in paths}
        result=self.run_exact_job()
        self.assertEqual((result['state'],result['percent']),('published',100),result)
        receipt=result['receipt']
        output=self.dest/(receipt['outputId']+'.wav')
        self.assertEqual(list(self.dest.iterdir()),[output])
        self.assertEqual(stat.S_IMODE(output.stat().st_mode),0o600)
        self.assertEqual(output.stat().st_size,receipt['sizeBytes'])
        streams=json.loads(subprocess.check_output([FFPROBE,'-v','error','-show_streams','-of','json',str(output)],timeout=6))['streams']
        self.assertEqual(len(streams),1)
        a=streams[0]
        self.assertEqual([a[k] for k in ('codec_type','codec_name','sample_rate','channels','bits_per_sample','duration_ts')],
                         ['audio','pcm_s24le','48000',2,24,480000])
        samples=array.array('h')
        samples.frombytes(subprocess.check_output([FFMPEG,'-v','error','-i',str(output),
                                                  '-ac','1','-f','s16le','pipe:1'],timeout=6))
        self.assertEqual(len(samples),480000)
        for when,hz in ((.5,440),(1.7,440),(2.1,660),(5.8,660),(6.1,880),(9.6,880)):
            n=int(when*48000)
            section=samples[n:n+9600]
            measured=sum(a<=0<b for a,b in zip(section,section[1:]))*5
            self.assertLess(abs(measured-hz),12,(when,measured))
        self.assertEqual(originals,{p:p.read_bytes() for p in paths})

    def test_video_only_audibility_mismatch_does_not_publish(self):
        # Native video remains visible with volume zero, so MP4 preflight can
        # pass; WAV has to reject a selected range that would only be silent.
        for clip in self.doc['clips']:clip['volume']=0
        self.saved.write_text(json.dumps(self.doc))
        self.req['expected_revision']=snapshot_revision(self.doc)
        result=self.run_exact_job()
        self.assertEqual((result['state'],result['failureCode'],result['receipt']),
                         ('failed','RENDER_AUDIO_RANGE_EMPTY',None),result)
        self.assertEqual(list(self.dest.iterdir()),[])
