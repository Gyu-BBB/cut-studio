import shutil
import subprocess
import unittest

import clip_retime as cr


class OpticalInterpolation(unittest.TestCase):
    def test_validation_rejects_wrong_modes_and_bounds(self):
        asset={'width':160,'height':90,'reverseSource':{'fps':30,'frames':100}}
        clip={'kind':'video','ratePercent':50,'frameInterpolation':'motion'}
        cr.validate_interpolation(clip,asset,30,37,40)
        for patch in ({'frameInterpolation':'duplicate'},{'ratePercent':100},{'kind':'audio'},{'reverseVideo':True},
                      {'speedCurve':cr.LINEAR_CURVE},{'freezeAt':0},{'maskShape':'rectangle'},{'avPeerId':'linked'}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                cr.validate_interpolation({**clip,**patch},asset,30,37,40)
        for a,fps,source,length in [(asset,30,2,39),(asset,30,2,62),(asset,25,2,40),(asset,30,90,40),
                                   ({**asset,'width':1920,'height':1080},30,0,40)]:
            with self.subTest(asset=a,fps=fps,source=source,length=length), self.assertRaises(ValueError):
                cr.validate_interpolation(clip,a,fps,source,length)

    def test_supported_output_is_bounded_to_two_video_profiles_and_sequence_fps(self):
        for format_ in ('mp4','prores422'):
            for output_fps in (None,30):
                cr.validate_interpolation_output(format_,output_fps,30)
            for output_fps in (24,60):
                with self.assertRaises(ValueError):
                    cr.validate_interpolation_output(format_,output_fps,30)
            with self.assertRaises(ValueError):
                cr.validate_interpolation_output(format_,None,30,isolated=True)
        for format_ in ('hevc','prores4444Alpha','pngSequence'):
            with self.assertRaises(ValueError):
                cr.validate_interpolation_output(format_,None,30)

    def test_exact_half_speed_length_and_even_anchors_with_padding(self):
        ff=shutil.which('ffmpeg')
        if not ff or not cr.have_motion_interpolation(ff):
            self.skipTest('FFmpeg/minterpolate unavailable')
        w,h=160,90; size=w*h*3
        for fps in (24,25,30,50,60):
            for source,duration in ((0,8),(3,40),(7,12)):
                with self.subTest(fps=fps,source=source,duration=duration):
                    count=duration//2
                    c={'start':0,'duration':duration/fps,'sourceIn':source/fps}
                    # Brightness anchors have no motion to compensate. Use
                    # out-of-span sentinel values to catch any endpoint leak.
                    samples=[250]*source+[40+4*i for i in range(count)]+[220]*4
                    raw=b''.join(bytes([v])*size for v in samples)
                    chain=','.join(cr.interpolation_filters('[0:v]',c,fps))+'[out]'
                    r=subprocess.run([ff,'-v','error','-nostdin','-f','rawvideo','-pix_fmt','rgb24','-s','160x90','-r',str(fps),
                                      '-i','-','-filter_complex',chain,'-map','[out]','-threads','1','-fps_mode','passthrough',
                                      '-f','rawvideo','-pix_fmt','rgb24','-'],input=raw,capture_output=True,check=True,timeout=10)
                    self.assertEqual(len(r.stdout),duration*size)
                    got=r.stdout[::size]
                    self.assertEqual(got[-2],got[-1])
                    for i in range(count):
                        self.assertLessEqual(abs(got[2*i]-samples[source+i]),3)
