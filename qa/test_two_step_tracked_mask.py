import unittest

import clip_retime as cr

class TrackedStep(unittest.TestCase):
    def setUp(self):
        self.asset={'id':'source','width':160,'height':90,'reverseSource':{'fps':30,'frames':72}}
        self.span={'assetId':'source','fps':30,'startFrame':6,'frames':60}
        self.raw={'assetId':'source','kind':'video','ratePercent':200,'maskShape':'rectangle','maskSourceSpan':self.span,
                  'maskKeys':[{'t':0,'x':.2,'y':.5,'ease':'linear'},{'t':1,'x':.8,'y':.5,'ease':'linear'}]}

    def test_exact_valid_halves(self):
        self.assertEqual(cr.validate_step_mask(self.raw,self.asset,30,6,72,20),self.span)
        self.assertEqual(cr.validate_step_mask({**self.raw,'ratePercent':50},self.asset,30,46,72,40),self.span)
        self.assertEqual(cr.validate_explicit(self.raw,30,3,6,72,'video',900,20,allow_step_mask=True),(20,{'ratePercent':200}))
        with self.assertRaises(ValueError):
            cr.validate_explicit(self.raw,30,3,6,72,'video',900,20)

    def test_reject_unsupported_or_forged_source_relationships(self):
        for patch in ({'maskSourceSpan':None},{'maskSourceSpan':{**self.span,'fps':25}},{'maskSourceSpan':{**self.span,'frames':63}},
            {'maskSourceSpan':{**self.span,'assetId':'wrong'}},{'assetId':'wrong'},{'ratePercent':150},
            {'maskShape':'polygon'},{'maskInvert':True},{'maskFeather':1},{'maskFrameEdits':[{}]},
            {'freezeAt':0},{'reverseVideo':True},{'speedCurve':cr.LINEAR_CURVE},{'frameInterpolation':'motion'}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                cr.validate_step_mask({**self.raw,**patch},self.asset,30,6,72,20)
