import unittest
import brush_strokes

class BrushDocumentTest(unittest.TestCase):
    def setUp(self):
        self.asset={'type':'image','width':1280,'height':720}
        self.stroke={'erase':False,'width':2.25,'color':'#00fF12','points':[[0,11.2],[1280,720]]}
        self.doc={'version':1,'width':1280,'height':720,'strokes':[self.stroke]}
    def test_copy_and_empty_update(self):
        d=brush_strokes.normalize(self.doc,self.asset)
        self.assertEqual(d,self.doc)
        d['strokes'][0]['points'][0][0]=1
        self.assertEqual(self.stroke['points'][0][0],0)
        self.assertEqual(brush_strokes.normalize(dict(self.doc,strokes=[]),self.asset)['strokes'],[])
    def test_reject_other_assets_and_invalid_values(self):
        for patch in ({'points':[[1281,0]]},{'points':[[False,0]]},{'points':[[0,float('nan')]]},
            {'points':[[0,0]]*2001},{'width':float('inf')},{'color':'red'},{'erase':0},{'code':'opaque'}):
            with self.subTest(patch=str(patch)[:80]),self.assertRaises(ValueError):
                brush_strokes.normalize(dict(self.doc,strokes=[dict(self.stroke,**patch)]),self.asset)
        with self.assertRaises(ValueError):
            brush_strokes.normalize(self.doc,dict(self.asset,width=2560))
    def test_total_points_bounded(self):
        stroke=dict(self.stroke,points=[[1,1]]*2000)
        with self.assertRaises(ValueError):
            brush_strokes.normalize(dict(self.doc,strokes=[stroke]*6),self.asset)
