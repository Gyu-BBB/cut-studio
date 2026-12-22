import unittest
from sampled_blur import active, plan, TAPS, MAX_LONG_EDGE
from server import normalize_effects
from visual_presets import export_preset, apply_preset
from pathlib import Path
import tempfile

class BlurPlanTest(unittest.TestCase):
    def test_normalization_bypass_and_budget_dimensions(self):
        a,b=normalize_effects([
            {'type':'directionalBlur','angle':'90:unsafe','length':1000},
            {'type':'radialBlur','centerX':-20,'centerY':200,'strength':float('nan')},
        ])
        self.assertEqual(a,{'type':'directionalBlur','enabled':True,'angle':0,'length':72})
        self.assertEqual(b,{'type':'radialBlur','enabled':True,'centerX':0,'centerY':100,'strength':20})
        self.assertFalse(active(dict(a,length=0)))
        self.assertFalse(active(dict(b,enabled=False)))
        self.assertEqual(plan(dict(a,length=0),1280,720).filters,[])
        fourk=plan(a,3840,2160)
        self.assertEqual(fourk.samples_per_frame,TAPS*MAX_LONG_EDGE*576)
        self.assertIn('scale=1024:576:flags=bilinear',fourk.filters)
        self.assertIn('scale=3840:2160:flags=bilinear',fourk.filters)
        self.assertNotIn('unsafe',','.join(fourk.filters))
        self.assertEqual(fourk.filters[-1],'format=rgba')

    def test_legacy_and_new_effects_in_same_preset(self):
        original=normalize_effects([
            {'type':'gaussianBlur','x':3.5,'y':5},
            {'type':'chromaKey','keyColor':'#00ff00','softness':11},
            {'type':'radialBlur','strength':47,'centerX':70,'centerY':30},
            {'type':'directionalBlur','angle':90,'length':65},
            {'type':'spinBlur','spinDegrees':120,'centerX':80,'centerY':-1},
        ])
        self.assertEqual(original[-1],{'type':'spinBlur','enabled':True,'spinDegrees':90,'centerX':80,'centerY':0})
        self.assertEqual(plan(dict(original[-1],spinDegrees=0),320,180).filters,[])
        self.assertEqual(plan(original[-1],3840,2160).samples_per_frame,TAPS*MAX_LONG_EDGE*576)
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp)
            exported=export_preset({'clip':{'kind':'video','effects':original}},d,normalize_effects)
            self.assertEqual(apply_preset(exported,d,normalize_effects)['effects'],original)

if __name__=='__main__':unittest.main()
