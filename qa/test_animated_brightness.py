import os
import subprocess
import unittest

from transform_keys import animated_brightness_filter, animated_saturation_filter, animated_soft_focus_filter, normalize_transform_keys


class AnimatedBrightnessTest(unittest.TestCase):
    def test_rgba_and_nonzero_timeline_pts(self):
        keys=normalize_transform_keys({'brightness':[
            {'t':0,'v':0,'ease':'linear'},
            {'t':.5,'v':.5,'ease':'hold'},
            {'t':1,'v':-.5},
        ]})['brightness']
        data=bytes([100,120,140,91]*4*3)
        ffmpeg=os.environ.get('FFMPEG') or 'ffmpeg'
        out=subprocess.run([ffmpeg,'-v','error','-f','rawvideo','-pixel_format','rgba',
                            '-video_size','2x2','-framerate','2','-i','-',
                            '-vf','setpts=PTS+1/TB,'+animated_brightness_filter(keys,1,1),
                            '-threads','1','-fps_mode','passthrough','-f','rawvideo','-pix_fmt','rgba','-'],
                           input=data,capture_output=True,check=True).stdout
        expect=[(100,120,140,91),(150,180,210,91),(50,60,70,91)]
        self.assertEqual(len(out),len(data))
        for i,rgba in enumerate(expect):
            self.assertEqual(out[i*16:(i+1)*16],bytes(rgba*4))

    def test_saturation_clamps_and_keeps_alpha(self):
        keys=normalize_transform_keys({'saturation':[
            {'t':0,'v':0,'ease':'linear'}, {'t':1,'v':2},
        ]})['saturation']
        data=bytes([255,20,10,61]*4*3)
        ffmpeg=os.environ.get('FFMPEG') or 'ffmpeg'
        out=subprocess.run([ffmpeg,'-v','error','-f','rawvideo','-pixel_format','rgba',
                            '-video_size','2x2','-framerate','2','-i','-',
                            '-vf','setpts=PTS+1/TB,'+animated_saturation_filter(keys,1,1),
                            '-threads','1','-fps_mode','passthrough','-f','rawvideo','-pix_fmt','rgba','-'],
                           input=data,capture_output=True,check=True).stdout
        expected=[(69,69,69,61),(255,20,10,61),(255,0,0,61)]
        self.assertEqual(len(out),len(data))
        for i,rgba in enumerate(expected):
            self.assertEqual(out[i*16:(i+1)*16],bytes(rgba*4))

    def test_soft_focus_ignores_hidden_pixel_rgb_and_preserves_alpha(self):
        keys=normalize_transform_keys({'softFocus':[{'t':0,'v':1}]})['softFocus']
        # Inspect pixel 4 at the center of a 9px row: x-4 is hidden white, x+4 opaque white.
        data=bytes([255,255,255,0]+[40,40,40,90]*7+[240,240,240,255])
        ffmpeg=os.environ.get('FFMPEG') or 'ffmpeg'
        out=subprocess.run([ffmpeg,'-v','error','-f','rawvideo','-pixel_format','rgba',
                            '-video_size','9x1','-i','-','-vf',animated_soft_focus_filter(keys,0,1),
                            '-threads','1','-fps_mode','passthrough','-f','rawvideo','-pix_fmt','rgba','-'],
                           input=data,capture_output=True,check=True).stdout
        self.assertEqual(out[16:20],bytes([65,65,65,90]))
        self.assertEqual(out[3::4],data[3::4])
