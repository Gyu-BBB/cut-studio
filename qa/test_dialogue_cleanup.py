import unittest
from audio_fx import filter_suffix, normalize
from qa.test_audio_fx import render, freq

class DialogueCleanupTests(unittest.TestCase):
    def test_sanitize_options_and_bypass(self):
        data={'dehum':{'enabled':'true','frequency':'60'},'deesser':{'enabled':True,
              'frequency':'600;eval=0','threshold':float('inf'),'depth':500}}
        got=normalize(data)
        self.assertEqual(got['dehum'],{'enabled':False,'frequency':50})
        self.assertEqual(got['deesser'],{'enabled':True,'frequency':6500,'threshold':-20,'depth':15})
        self.assertEqual(filter_suffix({'dehum':{'frequency':60},'deesser':{'depth':15}}),'')
        self.assertNotIn(';',filter_suffix(data))

    def test_mains_notches_are_independent(self):
        tone='0.1*sin(2*PI*50*t)+0.1*sin(2*PI*60*t)+0.15*sin(2*PI*500*t)'
        baseline=render(tone,None)
        for mains,other in ((50,60),(60,50)):
            out=render(tone,{'dehum':{'enabled':True,'frequency':mains}})
            self.assertLess(freq(out,mains)/freq(baseline,mains),0.035)
            self.assertGreater(freq(out,other)/freq(baseline,other),0.95)
            self.assertGreater(freq(out,500)/freq(baseline,500),0.99)

    def test_dynamic_sibilance_gain_is_bounded(self):
        levels=[]
        for power in (0.01,0.33):
            signal=f'0.1*sin(2*PI*500*t)+{power}*sin(2*PI*6500*t)'
            levels.append([render(signal,{'deesser':{'enabled':True,'depth':depth}}) for depth in (3,12)])
        self.assertAlmostEqual(freq(levels[0][1],6500),0.01,places=3)
        self.assertLess(freq(levels[1][1],6500),freq(levels[1][0],6500)*.85)
        self.assertAlmostEqual(freq(levels[1][1],500),.1,places=2)
