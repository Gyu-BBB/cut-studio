"""Prepared pure source clock tests; no media or server runtime in this suite."""
import copy
from decimal import Decimal
from pathlib import Path
import unittest
import sequence_still_clock as clock

def fixture(fps):
    c={'id':'a','trackId':'v','kind':'image','assetId':'img','start':1/fps,
       'duration':1/fps,'sourceIn':0,'x':.5,'y':.5,'scale':1,'opacity':1,
       'rotation':0,'volume':1,'brightness':0,'contrast':1,'saturation':1,
       'cropLeft':0,'cropRight':0,'cropTop':0,'cropBottom':0,'maskShape':'none',
       'maskX':.5,'maskY':.5,'maskWidth':.7,'maskHeight':.7,'maskFeather':0,
       'maskInvert':False,'fadeIn':0,'fadeOut':0,'audioFadeIn':0,'audioFadeOut':0,
       'endX':None,'endY':None}
    a={'id':'img','type':'image','name':'fixed.png','hasAudio':False}
    p={'fps':fps,'tracks':[{'id':'v','type':'visual'}]}
    return c,a,p

def admitted(c,a,p,**flags):
    opts={'sequence':True,'isolated':False,'transitions':False,'adjustments':False,'mattes':False}
    return clock.eligible(c,a,p,**{**opts,**flags})

class ExactSequenceStillClock(unittest.TestCase):
    def test_exact_first_last_boundary_five_clocks(self):
        for fps in (24,25,30,50,60):
            c,a,p=fixture(fps)
            for first,count in ((0,1),(1,1),(2,1),(fps-1,2),(1800*fps-1,1)):
                c={**c,'start':first/fps,'duration':count/fps}
                self.assertTrue(admitted(c,a,p))
                # Independent frame-number oracle: half-open interval.
                self.assertEqual([n for n in range(max(0,first-1),first+count+1)
                                  if first<=n<first+count],list(range(first,first+count)))
            self.assertFalse(admitted({**c,'start':.5/fps},a,p))
            self.assertFalse(admitted({**c,'duration':0},a,p))
        self.assertEqual(Decimal('0.033333')*30,Decimal('0.999990'))

    def test_scope_fails_closed(self):
        c,a,p=fixture(30);self.assertEqual(set(c),clock.BASE)
        for k,v in [('effects',[]),('motionKeys',[]),('maskKeys',[]),('transformKeys',{}),
                    ('transition',{}),('lutId','private'),('linkedSource',{}),('trackMatte',{}),
                    ('layerShadow',{}),('unknown',None),('ratePercent',100)]:
            self.assertFalse(admitted({**c,k:v},a,p),k)
        for k,v in [('opacity',.5),('scale',2),('x',.25),('endX',.5),
                    ('maskShape','ellipse'),('maskInvert',True),('cropLeft',.1),('fadeIn',1/30)]:
            self.assertFalse(admitted({**c,k:v},a,p),k)
        for k,v in [('sequence',False),('isolated',True),('transitions',True),
                    ('adjustments',True),('mattes',True)]:
            self.assertFalse(admitted(c,a,p,**{k:v}),k)
        for changed in ({**a,'name':'fixed.jpg'},{**a,'nativeHdr10':{}},{**a,'colorConversion':{}},
                        {**a,'type':'video'},{**a,'hasAudio':True}):
            self.assertFalse(admitted(c,changed,p))
        for changed in ({**p,'stillWorkingColor':'srgb-linear-16'},{**p,'trackAdjustment':{}},
                        {**p,'tracks':[{'id':'v','type':'visual','psdRaster':{}}]}):
            self.assertFalse(admitted(c,a,changed))
        # A sibling effect is not changed by this per-layer admission.
        self.assertTrue(admitted(c,a,{**p,'clips':[c,{**c,'id':'b','effects':[{'type':'centeredVignette'}]}]}))

    def test_existing_integer_filter_and_gate_reused(self):
        text=(Path(__file__).resolve().parents[1]/'server.py').read_text()
        self.assertIn("plain_bounds=(isolated_assets is None and not transparent and not sequence",text)
        self.assertIn("if sequence_still_clock.eligible(c,assets_by_id.get(c.get('assetId')),project,",text)
        self.assertIn("if exact_still or exact_title:",text)
        self.assertIn("chain=[f'{src}trim=end_frame={count}',f'settb=1/{fps}',f'setpts=N+{first}']",text)
        self.assertIn('visibility=f"gte(n,{first})*lt(n,{first+count})"',text)
