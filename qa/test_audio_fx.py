import math
from array import array
from pathlib import Path
import subprocess
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from audio_fx import filter_suffix,normalize

FF='/opt/homebrew/bin/ffmpeg'
def render(expr, fx):
    proc=subprocess.run([FF,'-v','error','-nostdin','-f','lavfi','-i','aevalsrc='+expr+':s=48000:d=1.3',
                         '-af','anull'+filter_suffix(fx),'-c:a','pcm_f32le','-f','f32le','-'],
                        capture_output=True,check=True)
    samples=array('f'); samples.frombytes(proc.stdout)
    return samples[24000:57600]
def rms(a):return math.sqrt(sum(x*x for x in a)/len(a))
def freq(a,f):
    cp=sum(x*math.cos(2*math.pi*f*i/48000) for i,x in enumerate(a))
    sp=sum(x*math.sin(2*math.pi*f*i/48000) for i,x in enumerate(a))
    return math.hypot(cp,sp)*2/len(a)
class AudioEffectsTests(unittest.TestCase):
    def test_noise_reduction_bounds_and_bypass(self):
        self.assertEqual(filter_suffix({'noiseReduction':{'enabled':'true','depth':12}}),'')
        got=normalize({'noiseReduction':{'enabled':True,'threshold':'-5; anull','depth':100}})['noiseReduction']
        self.assertEqual(got,{'enabled':True,'threshold':-36,'depth':24})
        self.assertIn('detection=rms:link=maximum',filter_suffix({'noiseReduction':got}))
        for amplitude,change in ((.003,-12),(.1,0)):
            signal=f'{amplitude}*sin(2*PI*500*t)'
            baseline=render(signal,None)
            processed=render(signal,{'noiseReduction':{'enabled':True}})
            self.assertAlmostEqual(20*math.log10(rms(processed)/rms(baseline)),change,delta=.25)

    def test_effective_engine_and_validation(self):
        self.assertEqual(filter_suffix(None),'')
        self.assertEqual(filter_suffix({'eq':{'enabled':False,'bands':[{'gain':12}]}}),'')
        self.assertEqual(normalize({'eq':{'enabled':'true','bands':[{'frequency':"120;aeval=0",'q':10000,'gain':float('nan')}]}})['eq'],
                         {'enabled':False,'bands':[{'frequency':120,'q':10,'gain':0},{'frequency':1000,'q':1,'gain':0},{'frequency':5600,'q':1,'gain':0}]})
        song='0.08*sin(2*PI*160*t)+0.08*sin(2*PI*1800*t)'
        direct=render(song,None)
        eq=render(song,{'eq':{'enabled':True,'bands':[{'frequency':160,'q':2,'gain':9}]}})
        gain=20*math.log10(freq(eq,160)/freq(direct,160)); side=20*math.log10(freq(eq,1800)/freq(direct,1800))
        self.assertTrue(8.7<gain<9.3,gain);self.assertLess(abs(side),.3,side)
        signal='0.72*sin(2*PI*280*t)'
        cmp=render(signal,{'compressor':{'enabled':True,'threshold':-19,'ratio':5,'attack':4,'release':100}})
        compression=20*math.log10(rms(cmp)/rms(render(signal,None)))
        self.assertLess(compression,-6,compression)
        lim=render(signal,{'limiter':{'enabled':True,'ceiling':-8}})
        self.assertAlmostEqual(max(abs(x) for x in lim),10**(-8/20),places=4)
        print(f'FFmpeg low-band gain {gain:+.2f} dB, sideband {side:+.2f} dB, compression {compression:+.2f} dB, hard peak {max(abs(x) for x in lim):.5f}')
if __name__=='__main__':unittest.main()
