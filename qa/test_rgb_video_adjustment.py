import json
from pathlib import Path
from unittest import TestCase,mock
import rgb_video_adjustment as module

class RGBVideoAdjustmentTest(TestCase):
    def setUp(self):
        self.asset=dict(id='source',duration=.4,width=96,height=64,rgbVideoSource=dict(fps=30,frames=12))
        self.clip=dict(id='clip',assetId='source',trackId='lower',kind='video',duration=.4,start=0,sourceIn=0,
                       scale=.4,x=.5,y=.5,opacity=1)
        self.rgb=dict(version=3,ownerId='top',targetIds=['lower'],enabled=True,rgb=[30,-20,10],
                      bounds=[.25,.25,.5,.5],includeVideo=True)
        self.project=dict(fps=30,width=1280,height=720,tracks=[dict(id='lower',muted=False),dict(id='top',muted=False)],
                          assets=[self.asset],clips=[self.clip],trackColorAdjustment=self.rgb)

    def test_accept_only_basic_geometry_and_explicit_opt_in(self):
        self.assertEqual(module.plan(self.project),{'clip'})
        for patch in (dict(sourceIn=1/30),dict(ratePercent=200),dict(multicamGroup={'id':'angles'}),
                      dict(stabilization={'offsets':[[0,0]]}),dict(maskShape='ellipse'),dict(cropLeft=.25),dict(scale=1),
                      dict(x=.5001),dict(fadeIn=.1),dict(opacity=.8),dict(endX=.7)):
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                module.plan(dict(self.project,clips=[dict(self.clip,**patch)]))
        self.assertEqual(module.plan(self.project,(12,15)),set())
        self.assertEqual(module.plan(dict(self.project,trackColorAdjustment=dict(self.rgb,includeVideo=False))),set())

    def test_certification_checks_presentation_intervals_not_only_rate(self):
        stream=dict(pix_fmt='yuv420p',color_range='tv',color_space='bt709',color_transfer='bt709',
                    color_primaries='bt709',field_order='progressive',sample_aspect_ratio='1:1')
        info=dict(streams=[dict(start_pts=0,avg_frame_rate='30/1',r_frame_rate='30/1',time_base='1/15360')],
                  packets=[dict(pts=p,duration=512) for p in (0,1024,512)])
        args=(self.asset,dict(fps=30,frames=3),1,'ffprobe',lambda _:[])
        with mock.patch.object(module.subprocess,'run') as exec_:
            exec_.return_value=mock.Mock(stdout=json.dumps(info).encode(),stderr=b'')
            self.assertEqual(module.proof(Path('small.mp4'),stream,*args),dict(fps=30,frames=3))
            info['packets'][2]['pts']=513
            exec_.return_value.stdout=json.dumps(info).encode()
            self.assertIsNone(module.proof(Path('small.mp4'),stream,*args))
            count=exec_.call_count
            self.assertIsNone(module.proof(Path('small.mp4'),dict(stream,color_transfer='smpte2084'),*args))
            self.assertIsNone(module.proof(Path('small.mp4'),dict(stream,pix_fmt='yuva420p'),*args))
            self.assertEqual(exec_.call_count,count)
