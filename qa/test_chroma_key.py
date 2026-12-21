import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from server import chroma_key_filter, normalize_effects
from visual_presets import apply_preset, export_preset


def config(**values):
    return normalize_effects([{'type':'chromaKey',**values}])[0]


class ChromaKeyTests(unittest.TestCase):
    def test_preset_roundtrip(self):
        self.assertEqual(config(keyColor="green:bad='x",tolerance=0,softness=150,spill=float('nan')),
                         dict(type='chromaKey',enabled=True,keyColor='#00ff00',tolerance=1,softness=100,spill=40))
        fx=config(keyColor='#1122FF',softness=7,spill=63,enabled=False)
        with tempfile.TemporaryDirectory() as d:
            data=Path(d)
            preset=export_preset({'clip':{'kind':'video','effects':[fx]}},data,normalize_effects)
            self.assertEqual(apply_preset(preset,data,normalize_effects)['effects'],[fx])

    def test_rgb_matte_soft_edge_and_spill(self):
        ffmpeg=shutil.which('ffmpeg')
        if not ffmpeg:
            self.skipTest('FFmpeg unavailable')
        def run(colors,**values):
            rgba=subprocess.run([ffmpeg,'-v','error','-f','rawvideo','-pixel_format','rgba',
                '-video_size','4x2','-i','-','-vf',chroma_key_filter(config(**values)),
                '-frames:v','1','-f','rawvideo','-pix_fmt','rgba','-'],
                input=bytes(x for p in colors for x in p)*2,capture_output=True,check=True).stdout
            return [tuple(rgba[i:i+4]) for i in range(0,16,4)]
        colors=[(0,255,0,255),(90,210,50,128),(230,110,85,180),(25,200,45,128)]
        def compare(actual,expected):
            for a,b in zip(actual,expected):
                self.assertEqual(a[:3],b[:3])
                self.assertLessEqual(abs(a[3]-b[3]),1)  # packed/planar conversion rounds alpha
        a=run(colors,tolerance=20,softness=30,spill=50)
        compare(a,[(0,128,0,0),(90,150,50,65),(230,110,85,180),(25,123,45,7)])
        compare(run(colors,tolerance=20,softness=0,spill=0),
                         [(0,255,0,0),colors[1],colors[2],colors[3]])
        blue=[(0,0,255,255),(50,100,210,255),(200,90,70,200),(20,40,30,0)]
        compare(run(blue,keyColor='#0000ff',tolerance=10,softness=0,spill=50),
                         [(0,0,128,0),(50,100,155,255),blue[2],blue[3]])
