"""Pure integer clock witness; no editor, browser, FFmpeg or media runtime."""
from decimal import Decimal
from pathlib import Path
import unittest
import sequence_still_clock as clock

def fixture(fps):
    c={'id':'title','trackId':'v','kind':'text','start':1/fps,'duration':1/fps,
       'sourceIn':0,'x':.5,'y':.5,'scale':1,'opacity':1,'rotation':0,'volume':1,
       'brightness':0,'contrast':1,'saturation':1,'cropLeft':0,'cropRight':0,
       'cropTop':0,'cropBottom':0,'maskShape':'none','maskX':.5,'maskY':.5,
       'maskWidth':.7,'maskHeight':.7,'fadeIn':0,'fadeOut':0,'audioFadeIn':0,
       'audioFadeOut':0,'endX':None,'endY':None,'text':'한글 title','fontSize':64,
       'fontFamily':'Arial','textAlign':'center','lineSpacing':8,'color':'#ff0000'}
    return c,{'fps':fps,'tracks':[{'id':'v','type':'visual'}]}

def admit(c,p,**flags):
    opts={'sequence':True,'isolated':False,'transitions':False,'adjustments':False,'mattes':False}
    return clock.title_frames(c,p,**{**opts,**flags})

class ExactSequenceTitleClock(unittest.TestCase):
    def test_boundaries(self):
        for fps in (24,25,30,50,60):
            c,p=fixture(fps)
            for first,count in ((0,1),(1,1),(1,fps),(fps-1,2),(1800*fps-1,1)):
                span=admit({**c,'start':first/fps,'duration':count/fps},p)
                self.assertEqual(span,(first,count))
                # Independent expected included frame ordinals, not decimal seconds.
                self.assertEqual([n for n in range(max(0,first-1),first+count+1)
                                  if span[0]<=n<span[0]+span[1]],list(range(first,first+count)))
        self.assertGreater(Decimal('0.041667')*24,1)
        self.assertGreater(Decimal('1.041667')*24,25)

    def test_refusals(self):
        c,p=fixture(24)
        self.assertEqual(set(c),clock.TITLE_BASE)
        for k,v in [('assetId','x'),('effects',[]),('transformKeys',{}),('motionKeys',[]),
                    ('maskKeys',[]),('trackMatte',{}),('unknown',None),('blendMode','multiply'),
                    ('ratePercent',100),('maskPath',[]),('transition',{})]:
            self.assertIsNone(admit({**c,k:v},p),k)
        for k,v in [('sourceIn',1),('opacity',.5),('x',.3),('scale',2),('rotation',1),
                    ('volume',.5),('maskShape','ellipse'),('endY',.5),('fadeOut',1/24),
                    ('duration',0),('start',.5/24),('duration',1.5/24),('start',1800),
                    ('fontSize',True),('fontSize',241),('color','#xyzxyz'),('text',''),
                    ('lineSpacing',121),('start',float('nan'))]:
            self.assertIsNone(admit({**c,k:v},p),k)
        for flag,val in [('sequence',False),('isolated',True),('transitions',True),
                         ('adjustments',True),('mattes',True)]:
            self.assertIsNone(admit(c,p,**{flag:val}))
        for changed in ({**p,'fps':23},{**p,'trackAdjustment':{}},{**p,'schema':2},
                        {**p,'tracks':[{'id':'v','type':'visual','psdRaster':{}}]},
                        {**p,'tracks':[{'id':'v','type':'audio'}]}):
            self.assertIsNone(admit(c,changed))
        # Old image admission remains separate.
        self.assertFalse(clock.eligible(c,None,p,sequence=True,isolated=False,
                                        transitions=False,adjustments=False,mattes=False))

    def test_wiring(self):
        source=(Path(__file__).resolve().parents[1]/'server.py').read_text()
        self.assertIn('plain_bounds=(isolated_assets is None and not transparent and not sequence',source)
        self.assertIn('sequence_title=sequence_still_clock.title_frames(c,project,',source)
        self.assertIn('if sequence_title is not None:\n                    exact_title=True',source)
        self.assertIn('first,count=sequence_title',source)
        self.assertIn('if exact_still or exact_title:',source)
        self.assertIn("chain=[f'{src}trim=end_frame={count}',f'settb=1/{fps}',f'setpts=N+{first}']",source)
        self.assertIn('visibility=f"gte(n,{first})*lt(n,{first+count})"',source)
