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
