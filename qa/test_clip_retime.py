"""Source geometry and decoded frame identities for positive discrete rates."""
import math
from pathlib import Path
import subprocess
import unittest
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import clip_retime

class Retime(unittest.TestCase):
    def test_guards(self):
        for bad in (0,-50,150.1,201,True,'150'):
            with self.assertRaises(ValueError): clip_retime.spec({'ratePercent':bad},'video')
        for bad in (float('nan'),-1,'1',True):
            with self.assertRaises(ValueError): clip_retime.spec({'freezeAt':bad},'video')
        for bad in ({'avPeerId':'x'},{'audioDetached':True},{'audioFromVideo':True}):
            with self.assertRaises(ValueError): clip_retime.spec({'ratePercent':50,**bad},'video')
        with self.assertRaises(ValueError): clip_retime.spec({'freezeAt':1},'audio')
        with self.assertRaises(ValueError): clip_retime.validate_explicit({'ratePercent':200},30,0,60,70,'video',54000,6)
        self.assertEqual(clip_retime.validate_explicit({'freezeAt':.2},30,0,0,100,'video',54000,30),(30,{'freezeAt':.2}))

    def test_reverse_guards(self):
        native={'r_frame_rate':'30/1','avg_frame_rate':'30/1','codec_name':'h264',
                'pix_fmt':'yuv420p','nb_frames':'90','duration':'3','start_time':'0'}
        self.assertEqual(clip_retime.reverse_source_info(native,'.mp4',True),{'fps':30,'frames':90})
        for updates in ({'avg_frame_rate':'30000/1001'},{'duration':'2.5'},
                        {'start_time':'0.1'},{'duration':'NaN'},{'codec_name':'hevc'}):
            self.assertIsNone(clip_retime.reverse_source_info({**native,**updates},'.mp4',True))
        asset={'width':1280,'height':720,'reverseSource':{'fps':30,'frames':90}}
        clip_retime.validate_reverse(asset,30,4,65)
        for args in ((asset,25,4,30),(asset,30,80,11),(asset,30,0,91),({**asset,'width':4096},30,0,50)):
            with self.assertRaises(ValueError):clip_retime.validate_reverse(*args)
        for settings in ({'reverseVideo':1},{'reverseVideo':True,'ratePercent':125},
                         {'reverseVideo':True,'freezeAt':.1},{'reverseVideo':True,'avPeerId':'peer'},
                         {'reverseVideo':True,'maskKeys':[{}]}):
            with self.assertRaises(ValueError):clip_retime.spec(settings,'video')
        with self.assertRaises(ValueError):clip_retime.spec({'reverseVideo':True},'audio')

    def test_frame_identity(self):
        for fps in (24,25,30,50,60):
            for rate in clip_retime.RATES:
                if rate==100:continue
                with self.subTest(fps=fps,rate=rate):
                    n=17
                    frames=[12+i*5 for i in range(1,41)]
                    cmd=['ffmpeg','-v','error','-f','rawvideo','-pix_fmt','gray','-s','2x2','-framerate',str(fps),'-i','-',
                         '-filter_complex',','.join(clip_retime.video_filters('[0:v]',{'start':0,'duration':n/fps,'ratePercent':rate},fps)),
                         '-fps_mode','passthrough','-pix_fmt','gray','-f','rawvideo','-']
                    dec=subprocess.check_output(cmd,input=bytes(p for p in frames for _ in range(4)))
                    self.assertEqual(list(dec[::4]),[frames[math.floor(i*rate/100)] for i in range(n)])

if __name__=='__main__': unittest.main()
