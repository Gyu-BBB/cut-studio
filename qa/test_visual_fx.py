"""Check the actual FFmpeg RGB/alpha filter against known edge and flat pixels."""
import shutil
import subprocess
import unittest

from server import normalize_effects, sharpen_filter


class VisualEffectsTests(unittest.TestCase):
    def test_sharpen_normalization(self):
        self.assertEqual(normalize_effects([{'type':'sharpen','radius':99,'amount':-4,'threshold':float('nan')}]),
                         [{'type':'sharpen','enabled':True,'radius':6,'amount':0,'threshold':4}])

    def test_sharpen_pixels_and_alpha(self):
        ffmpeg=shutil.which('ffmpeg')
        if not ffmpeg:
            self.skipTest('FFmpeg is not installed')
        w,h=24,16
        src=bytes(c for y in range(h) for x in range(w)
                  for c in ([60]*3+[0] if x<2 else [60 if x<10 else 140]*3+[255]))
        def render(**fields):
            fx=normalize_effects([{'type':'sharpen',**fields}])[0]
            data=subprocess.run([ffmpeg,'-v','error','-f','rawvideo','-pixel_format','rgba',
                '-video_size',f'{w}x{h}','-i','-','-vf',sharpen_filter(fx),'-frames:v','1',
                '-f','rawvideo','-pix_fmt','rgba','-'],input=src,capture_output=True,check=True).stdout
            self.assertEqual(data[3::4],src[3::4])
            return [data[(8*w+x)*4] for x in range(w)]
        edge=render(amount=100,radius=1,threshold=4)
        self.assertEqual(edge[7:13],[60,60,40,160,140,140])
        self.assertEqual(edge[2],60)
        self.assertEqual(render(amount=100,radius=2,threshold=4)[7:13],[60,40,40,160,160,140])
        self.assertEqual(render(amount=100,radius=1,threshold=30)[7:13],[60,60,60,140,140,140])
