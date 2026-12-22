import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import range_prefix
import server


class PrefixPlanTests(unittest.TestCase):
    def setUp(self):
        self.project = {'fps': 30, 'tracks': [{'id':'v'}],
                        'assets': [{'id':'asset', 'hasAudio':True, 'reverseSource':{'fps':30}}], 'clips': [self.clip('past',0,3),self.clip('a',294,6),self.clip('b',300,8)]}

    def clip(self,name,start,duration):
        return dict(id=name,kind='video',start=start,duration=duration,trackId='v',assetId='asset',volume=1,sourceIn=.2)

    def test_keeps_source_timing_and_does_not_mutate(self):
        p = range_prefix.plan(self.project,(8993,9008),'mp4')
        self.assertEqual(p.offset_frames,8820)
        self.assertEqual(p.region,(173,188))
        self.assertEqual([(c['id'],c['start'],c['sourceIn'],c['duration']) for c in p.clips],[('a',0,.2,6),('b',6,.2,8)])
        self.assertEqual(self.project['clips'][1]['start'],294)
        before_cut = range_prefix.plan(self.project,(8993,9000),'mp4')
        self.assertEqual([c['id'] for c in before_cut.clips],['a','b'])

    def test_falls_back_for_timing_and_graph_features(self):
        for field,value in [('transition',{}),('effects',[]),('motionKeys',[]),('audioFX',{}),('ratePercent',100),('trackMatte',{}),
                            ('fadeIn',.1),('endX',.7),('maskShape','ellipse'),('futureTemporalEffect',True),('kind','image'),('start',299),('start',300.1)]:
            with self.subTest(field=field), patch.dict(self.project['clips'][2],{field:value}):
                self.assertIsNone(range_prefix.plan(self.project,(8993,9008),'mp4'))
        with patch.dict(self.project['assets'][0],{'reverseSource':None}):
            self.assertIsNone(range_prefix.plan(self.project,(8993,9008),'mp4'))
        for fmt in ('pngSequence','prores4444Alpha'):
            self.assertIsNone(range_prefix.plan(self.project,(8993,9008),fmt))
        self.assertIsNone(range_prefix.plan(self.project,(1,8),'mp4'))
        self.assertIsNone(range_prefix.plan(self.project,(601,608),'hevc'))


class RealRenderParity(unittest.TestCase):
    def test_whole_render_crop_equals_rebased_and_legacy_ranges(self):
        # Override only final encoding for a bytewise comparison. Exercise the
        # same application-scale compositor and output audio chain as MP4.
        ff = Path(server.FFMPEG)
        if not ff.is_file():
            self.skipTest('FFmpeg unavailable')
        run=lambda args: subprocess.check_output([str(ff),'-v','error','-nostdin',*args],timeout=60)
        with tempfile.TemporaryDirectory(prefix='cut-range-parity-') as folder:
            root=Path(folder)
            for name,offset in [('a',0),('b',170),('past',300)]:
                run(['-f','lavfi','-i','testsrc2=s=320x180:r=30','-f','lavfi','-i',f'sine=f={420+offset}:sample_rate=48000',
                     '-af','volume=7','-t','2','-c:v','libx264','-threads','1','-preset','ultrafast','-c:a','aac',str(root/(name+'.mp4'))])
            sample_rate=48_000
            for fps in (25,30):
                with self.subTest(fps=fps), patch.multiple(server,MEDIA=root,EXPORTS=root):
                    assets=[server.store_media(root/(name+'.mp4'),'id-'+name,name+'.mp4') for name in ('a','b','past')] if fps==25 else [server.asset_public(server.read_asset('id-'+name)[0]) for name in ('a','b','past')]
                    def clip(name,start,source,duration):
                        a=next(a for a in assets if a['id']=='id-'+name)
                        return dict(id=name,kind='video',trackId='v',assetId=a['id'],start=start/fps,sourceIn=source/fps,duration=duration/fps,volume=2 if name=='b' else 1)
                    cut=5*fps
                    d=server.validate(dict(version=1,name='parity',width=720,height=720,fps=fps,tracks=[dict(id='v',type='visual')],assets=assets,
                        clips=[clip('past',0,0,12),clip('a',cut-fps,3,fps),clip('b',cut,4,fps)]))
                    def render(token, bounds):
                        with patch.dict(server.TASKS,{token:{'state':'queued'}}),patch.dict(server.EXPORT_PROFILES,{
                                'mp4':('.mkv','yuv420p',('-c:v','ffv1','-threads','1','-c:a','pcm_s16le'))}):
                            server.render(d,token,bounds,'mp4')
                            status=server.TASKS[token].copy()
                        self.assertEqual(status['state'],'complete',status)
                        return root/status['filename'],status
                    whole,_=render('whole'+str(fps),None)
                    for selection in [(cut-3,cut+7),(cut-3,cut)]:
                        with patch('server.range_prefix.plan',return_value=None):legacy,_=render('legacy'+str(fps),selection)
                        sliced,status=render('sliced'+str(fps),selection)
                        self.assertGreater(status['rangePrefixSkippedFrames'],0)
                        lo,hi=selection; frame_count=hi-lo
                        def video(file,vf):
                            return run(['-i',str(file),'-an','-vf',vf,'-fps_mode','passthrough','-f','rawvideo','-pix_fmt','yuv420p','-'])
                        def audio(file,af):
                            return run(['-i',str(file),'-vn','-af',af,'-f','s16le','-'])
                        wanted_v=video(whole,f'trim=start_frame={lo}:end_frame={hi},setpts=PTS-STARTPTS')
                        wanted_a=audio(whole,f'atrim=start_sample={lo*sample_rate//fps}:end_sample={hi*sample_rate//fps}')
                        self.assertEqual(len(wanted_v),frame_count*720*720*3//2)
                        self.assertEqual(len(wanted_a),frame_count*sample_rate//fps*4)
                        self.assertNotEqual(wanted_a,bytes(len(wanted_a)))
                        self.assertTrue(video(legacy,'null')==wanted_v,'legacy compositor visual output differs from full-render crop')
                        self.assertTrue(video(sliced,'null')==wanted_v,'rebased compositor visual output differs from full-render crop')
                        self.assertTrue(audio(legacy,'anull')==wanted_a,'legacy output audio differs from full-render crop')
                        self.assertTrue(audio(sliced,'anull')==wanted_a,'rebased output audio differs from full-render crop')
