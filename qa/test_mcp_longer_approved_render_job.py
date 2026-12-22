"""Real official SDK proof for a 300-frame, three-shot approved MP4 job."""
import asyncio
import array
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from mcp_approved_render import ApprovedRangeRenderJobStore, ApprovedRangeRenderStore, JOB_LIMITS, SYNC_LIMITS
from mcp_read_store import ReadFault, snapshot_revision
from test_mcp_approved_render import FFPROBE, FFMPEG
from test_mcp_approved_render_job import START, STATUS, args
from test_mcp_readonly import ClientSession, stdio_client


def fixture(root):
    for entry in ('projects','media','mcp-render-output'):
        (root/entry).mkdir(mode=0o700)
    source=root/'media/three-shots.mp4'
    # Trusted synthetic footage (no downloads). The scene and tone identify
    # all three independent source windows, including the exact hard cuts.
    cmd=[FFMPEG,'-hide_banner','-loglevel','error','-nostdin']
    for color in ('red','lime','blue'):
        cmd+=['-f','lavfi','-i',f'color={color}:s=320x180:r=30:d=4']
    for hz in (440,660,880):
        cmd+=['-f','lavfi','-i',f'sine=frequency={hz}:sample_rate=48000:duration=4']
    cmd+=['-filter_complex','[0:v][3:a][1:v][4:a][2:v][5:a]concat=n=3:v=1:a=1[v][a]',
          '-map','[v]','-map','[a]','-c:v','libx264','-c:a','aac','-threads','2','-pix_fmt','yuv420p',str(source)]
    subprocess.run(cmd,check=True,timeout=12)
    asset={'id':'three-shots','name':'SYNTHETIC_SOURCE','type':'video','width':320,'height':180,
           'duration':12,'hasAudio':True}
    metadata=root/'media/three-shots.json'
    metadata.write_text(json.dumps(asset|{'filename':'three-shots.mp4'}))
    clip=lambda ident,start,duration,source_in:{'id':ident,'trackId':'v1','kind':'video','assetId':asset['id'],
                                                'start':start,'duration':duration,'sourceIn':source_in}
    document={'id':'long-proof','name':'Long Proof','version':1,'width':1280,'height':720,'fps':30,
              'tracks':[{'id':'v1','type':'visual','muted':False}],
              'clips':[clip('one',0,3,0),clip('two',3,4,4),clip('three',7,4,8)],'assets':[asset]}
    saved=root/'projects/long-proof.cutstudio.json'
    saved.write_text(json.dumps(document))
    req={'project_id':'long-proof','start_frame':30,'end_frame_exclusive':330,'preset':'mp4',
         'expected_revision':snapshot_revision(document)}
    return source,metadata,saved,document,req


class LongerJobQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.src,self.sidecar,self.saved,self.doc,self.req=fixture(self.root)
        self.dest=self.root/'mcp-render-output'

    def test_300_frame_three_shot_output_with_audio_and_exact_cut_boundaries(self):
        source_files=(self.src,self.sidecar,self.saved)
        original={p:p.read_bytes() for p in source_files}
        async def run():
            async with stdio_client(args(self.root,self.req)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    wrong=await c.call_tool(START,self.req|{'end_frame_exclusive':329})
                    self.assertTrue(wrong.is_error)
                    self.assertIn('RENDER_NOT_APPROVED',wrong.model_dump_json())
                    job=await c.call_tool(START,self.req)
                    self.assertFalse(job.is_error,job)
                    query=self.req|{'job_id':job.structured_content['jobId']}
                    deadline=asyncio.get_running_loop().time()+26
                    while asyncio.get_running_loop().time()<deadline:
                        reply=await c.call_tool(STATUS,query)
                        self.assertFalse(reply.is_error,reply)
                        wire=reply.model_dump_json()
                        for s in ('SYNTHETIC_SOURCE','three-shots.mp4',str(self.root)):
                            self.assertNotIn(s,wire)
                        row=reply.structured_content
                        if row['state']=='published':
                            self.assertEqual(row['percent'],100)
                            return row['receipt']
                        self.assertNotIn(row['state'],('failed','cancelled'),row)
                        await asyncio.sleep(.05)
                    self.fail('No terminal render state')
        receipt=asyncio.run(run())
        output=self.dest/(receipt['outputId']+'.mp4')
        self.assertEqual(list(self.dest.iterdir()),[output])
        self.assertEqual(receipt['sizeBytes'],output.stat().st_size)
        self.assertEqual(original,{p:p.read_bytes() for p in source_files})
        probe=json.loads(subprocess.check_output([FFPROBE,'-v','error','-show_streams','-of','json',str(output)],timeout=6))
        video,audio=probe['streams']
        self.assertEqual([video[k] for k in ('codec_name','width','height','nb_frames','duration')],
                         ['h264',1280,720,'300','10.000000'])
        self.assertEqual(audio['codec_name'],'aac')
        rgb=subprocess.check_output([FFMPEG,'-v','error','-i',str(output),'-map','0:v:0','-vf','scale=1:1',
            '-pix_fmt','rgb24','-f','rawvideo','pipe:1'],timeout=10)
        self.assertEqual(len(rgb),300*3)
        for frame,channel in ((0,0),(59,0),(60,1),(179,1),(180,2),(299,2)):
            sample=rgb[frame*3:frame*3+3]
            self.assertGreater(sample[channel],235,(frame,sample))
            self.assertLess(max(x for i,x in enumerate(sample) if i!=channel),20,(frame,sample))
        pcm=array.array('h')
        pcm.frombytes(subprocess.check_output([FFMPEG,'-v','error','-i',str(output),'-map','0:a:0','-ac','1',
                                               '-ar','48000','-f','s16le','pipe:1'],timeout=6))
        for t,hz in ((.5,440),(3,660),(8,880)):
            section=pcm[int(t*48000):int(t*48000)+12000]
            crossings=sum(a<=0<b for a,b in zip(section,section[1:]))
            self.assertLess(abs(crossings*4-hz),16,(t,crossings*4))

    def test_legacy_and_exact_profile_bounds(self):
        self.assertEqual((SYNC_LIMITS.project_frames,SYNC_LIMITS.range_frames,SYNC_LIMITS.asset_seconds),(90,60,6))
        self.assertEqual((JOB_LIMITS.project_frames,JOB_LIMITS.range_frames,JOB_LIMITS.asset_seconds),(360,300,12))
        with self.assertRaisesRegex(ReadFault,'^INVALID_RENDER_APPROVAL$'):
            ApprovedRangeRenderStore(self.root,tuple(self.req.values()))
        for change in ({'end_frame_exclusive':331},{'start_frame':65,'end_frame_exclusive':361}):
            with self.assertRaisesRegex(ReadFault,'^INVALID_RENDER_APPROVAL$'):
                ApprovedRangeRenderJobStore(self.root,tuple((self.req|change).values()))
        self.doc['clips'][2]['duration']=5.1
        self.saved.write_text(json.dumps(self.doc))
        self.req['expected_revision']=snapshot_revision(self.doc)
        too_long=ApprovedRangeRenderJobStore(self.root,tuple(self.req.values()))
        self.addCleanup(too_long.close)
        with self.assertRaisesRegex(ReadFault,'^RENDER_PROTOTYPE_SCOPE$'):
            too_long.start_approved_range_render_job(**self.req)
        self.assertEqual(list(self.dest.iterdir()),[])

    def test_reject_overlong_registered_source_without_publication(self):
        # Metadata duration exceeds the allowed real source budget, even if the
        # requested timeline stays at 11s and the source packet count is small.
        self.doc['assets'][0]['duration']=12.1
        self.saved.write_text(json.dumps(self.doc))
        self.sidecar.write_text(json.dumps(self.doc['assets'][0]|{'filename':self.src.name}))
        self.req['expected_revision']=snapshot_revision(self.doc)
        store=ApprovedRangeRenderJobStore(self.root,tuple(self.req.values()))
        self.addCleanup(store.close)
        job=store.start_approved_range_render_job(**self.req)
        store._worker.join(timeout=8)
        self.assertFalse(store._worker.is_alive())
        result=store.get_approved_range_render_job(**self.req,job_id=job['jobId'])
        self.assertEqual((result['state'],result['failureCode'],result['receipt']),('failed','RENDER_PROTOTYPE_SCOPE',None))
        self.assertEqual(list(self.dest.iterdir()),[])
