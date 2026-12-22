import unittest
from pathlib import Path
import layer_style_output as styles

class LayerStyleOutputTest(unittest.TestCase):
    def setUp(self):
        self.doc=dict(id='x',trackId='v',assetId='asset',kind='image',start=0,duration=1,
                      opacity=1,x=.5,y=.5,scale=1,layerOutline=dict(enabled=True,color='#00ff00',opacity=100,width=1))
        self.project=dict(width=320,height=180,fps=30,tracks=[dict(id='v',muted=False)],clips=[self.doc])
        self.asset=lambda _: (dict(width=320,height=180),Path('example.png'))

    def test_preflight_allows_integral_geometry_but_rejects_unproven_combinations(self):
        plan=styles.plans(self.project,(0,30),self.asset,[],'mp4',None)
        self.assertEqual((plan['x'].x,plan['x'].y,plan['x'].width,plan['x'].height),(0,0,320,180))
        for patch in (dict(x=.5001),dict(rotation=1),dict(opacity=.9),dict(effects=[dict(enabled=True)]),
                      dict(endX=.6),dict(maskShape='ellipse')):
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                styles.plans(dict(self.project,clips=[dict(self.doc,**patch)]),(0,30),self.asset,[],'mp4',None)
        for mode in ('multiply','screen','overlay'):
            self.assertIn('x',styles.plans(dict(self.project,clips=[dict(self.doc,blendMode=mode)]),None,self.asset,[],'mp4',None))
        self.assertEqual(styles.plans(self.project,(30,60),self.asset,[],'hevc',None),{})

    def test_outline_never_overwrites_source_and_retains_partial_alpha(self):
        raw=bytearray((90,120,160,128))
        raster=styles._apply(raw,raw[3::4],1,1,2,2,5,5,None,self.doc['layerOutline'])
        pixel=lambda x,y: tuple(raster[(y*5+x)*4:(y*5+x+1)*4])
        self.assertEqual(pixel(2,2),(90,120,160,128))
        self.assertEqual(pixel(1,1),(0,255,0,128))
        self.assertEqual(pixel(0,0),(0,0,0,0))
