import unittest
from program_loudness import bounds, measurement, ERROR, LIMIT


class ProgramLoudness(unittest.TestCase):
    def test_exact_sample_boundaries_and_work_limits(self):
        for fps in (24,25,30,50,60):
            p={'fps':fps,'assets':[{'id':'a','hasAudio':True}],'clips':[{'assetId':'a'}]*32}
            self.assertEqual(bounds(p,120*fps,(fps,3*fps)),(48000,144000))
            with self.assertRaisesRegex(ValueError,LIMIT):bounds(p,121*fps,None)
            p['clips'].append({'assetId':'a'})
            with self.assertRaisesRegex(ValueError,LIMIT):bounds(p,2*fps,None)

    def test_terminal_summary_and_malformed_reports(self):
        s='noise I: -1.0 LUFS\nSummary:\n I: -17.4 LUFS\n LRA: 4.2 LU\n Peak: -9.2 dBFS\n'
        self.assertEqual(measurement(s,0,200000)['integratedLufs'],-17.4)
        self.assertIsNone(measurement(s,0,96000)['loudnessRangeLu'])
        self.assertEqual(measurement(s,0,19199)['status'],'short')
        self.assertEqual(measurement(s.replace('-17.4','-70.0').replace('-9.2','-90.0'),
                                     0,200000)['status'],'belowGate')
        for broken in (s.replace('Summary:',''),s.replace('-9.2','999.9'),s.replace('4.2','nan')):
            with self.assertRaisesRegex(ValueError,ERROR):measurement(broken,0,200000)


if __name__=='__main__':
    unittest.main()
