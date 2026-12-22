import unittest
from pathlib import Path
from loudness_export import apply,measurement,peak_limit,target

PASS='{"input_i":"-26.44","input_tp":"-16.00","input_lra":"0.00","input_thresh":"-36.60","target_offset":"0.12"}'
ACTUAL=PASS.replace('-26.44','-16.0')
class LoudnessTest(unittest.TestCase):
    def test_allowlist(self):
        for v in (-24,-23,-16,-14):self.assertEqual(target(v),v)
        for v in ('-14',-14.0,True,-99,{},[],float('nan')):
            with self.assertRaises(ValueError):target(v)
        for v in (-1,-2,-3):self.assertEqual(peak_limit(v,-16),v)
        for v in (True,-1.0,'-1',-9,{}):
            with self.assertRaises(ValueError):peak_limit(v,-16)
        self.assertEqual(peak_limit(None,-16),-1)
        with self.assertRaises(ValueError):peak_limit(-1,None)
        with self.assertRaises(ValueError):target(-16,True)
    def test_measurement(self):
        self.assertEqual(measurement("other {x}"+PASS),(-26.44,-16,0,-36.6,.12))
        with self.assertRaises(ValueError):measurement(PASS.replace('-26.44','-inf'))
        with self.assertRaises(ValueError):measurement(PASS.replace('-16.00','NaN'))
    def test_verify_rejects_target_or_peak_failure(self):
        for actual in (PASS,ACTUAL.replace('-16.00','-1.0')):
            with self.assertRaises(ValueError):
                apply('ffmpeg',Path('/input'),Path('/output.mp4'),-16,-3,
                    lambda stage,args:PASS if stage=='loudnessMeasure' else actual)
        calls=[]
        def run(stage,args):
            calls.append((stage,args))
            return ACTUAL if stage=='loudnessVerify' else PASS
        apply('ffmpeg',Path('/input'),Path('/output.mov'),-16,-3,run)
        self.assertEqual([k for k,_ in calls],['loudnessMeasure','loudnessApply','loudnessVerify'])
        args=calls[1][1]
        self.assertIn('pcm_s24le',args);self.assertIn('copy',args)
        self.assertIn('file',args)
        self.assertTrue(any('I=-16:TP=-3.5:' in arg and 'measured_I=-26.44' in arg for arg in args))
