"""Measured clip grade behavior in the actual FFmpeg LUT/alpha path."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from lut_io import parse_cube
from sdr_grade import Grade, active, get_cube, key, SIZE
from server import normalize_effects
from visual_presets import export_preset, apply_preset


class SDRGradeTests(unittest.TestCase):
    def test_bounds_identity_preset_and_cache(self):
        clean,gauss=normalize_effects([
            {'type':'sdrGrade','exposure':'1:bad','temperature':350,'tint':-500,'highlights':float('nan')},
            {'type':'gaussianBlur','x':3,'y':0},
        ])
        self.assertEqual(key(clean),(0,100,-100,0))
        self.assertTrue(active(clean))
        self.assertFalse(active(dict(clean,enabled=False)))
        self.assertFalse(active({'type':'sdrGrade','enabled':True}))
        self.assertAlmostEqual(Grade(1).rgb(128/255,128/255,128/255)[0]*255,175.56,places=1)
        with tempfile.TemporaryDirectory() as d:
            data=Path(d);cache={}
            initial=get_cube(clean,data,cache)
            self.assertEqual(initial,get_cube(dict(clean),data,cache))
            self.assertEqual(len(cache),1)
            self.assertEqual(parse_cube(initial.read_text(encoding='ascii'))[0],SIZE)
            preset=export_preset({'clip':{'kind':'image','effects':[gauss,clean]}},data,normalize_effects)
            self.assertEqual(apply_preset(preset,data,normalize_effects)['effects'],[gauss,clean])

    def test_real_ffmpeg_color_controls_and_passthrough_alpha(self):
        ff=shutil.which('ffmpeg')
        if not ff:self.skipTest('FFmpeg unavailable')
        points=[(64,64,64,255),(128,128,128,180),(192,192,192,255),(222,222,222,255)]
        rgba=bytes(ch for point in points for ch in point)*2
        with tempfile.TemporaryDirectory() as d:
            data=Path(d);cache={}
            def run(**fields):
                settings=normalize_effects([{'type':'sdrGrade',**fields}])[0]
                cube=get_cube(settings,data,cache)
                out=subprocess.run([ff,'-nostdin','-v','error','-f','rawvideo','-pixel_format','rgba','-video_size','4x2','-i','-',
                    '-vf',f'lut3d=file={cube}:interp=trilinear,format=rgba','-frames:v','1','-f','rawvideo','-pix_fmt','rgba','-'],
                    input=rgba,capture_output=True,check=True).stdout
                samples=[tuple(out[i*4:i*4+4]) for i in range(4)]
                self.assertEqual([p[3] for p in samples],[p[3] for p in points])
                return samples
            exposure=run(exposure=1)
            self.assertTrue(173<=exposure[1][0]<=178,exposure)
            warm=run(temperature=75)[1]
            cool=run(temperature=-75)[1]
            self.assertGreater(warm[0]-warm[2],30)
            self.assertGreater(cool[2]-cool[0],30)
            magenta=run(tint=75)[1]
            green=run(tint=-75)[1]
            self.assertGreater(magenta[0]-magenta[1],18)
            self.assertGreater(green[1]-green[0],18)
            high=run(highlights=-80)
            self.assertLess(abs(high[0][0]-64),2)
            self.assertLess(high[-1][0],185)

if __name__=='__main__':unittest.main()
