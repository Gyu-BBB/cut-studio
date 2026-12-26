import unittest
import json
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

    def test_tip_roundtrip_and_bounds(self):
        tip={'curve':'firm','hardness':.2,'texture':'grain','spacing':.7}
        style=dict(self.stroke,points=[[10,20,.25],[20,25,.85]],tip=tip)
        self.assertEqual(brush_strokes.normalize(dict(self.doc,strokes=[style]),self.asset)['strokes'],[style])
        for options in ({'curve':'invalid'},{'spacing':0},{'texture':'external.png'},{'hardness':1.1}):
            with self.assertRaises(ValueError):
                brush_strokes.normalize(dict(self.doc,strokes=[dict(style,tip=dict(tip,**options))]),self.asset)
        for point in ([10,20,False],[10,20,0],[10,20],[10,20,.2,5]):
            with self.assertRaises(ValueError):
                brush_strokes.normalize(dict(self.doc,strokes=[dict(style,points=[point])]),self.asset)

    def test_coalesced_pen_sequence_unchanged_schema(self):
        points=[[10,10,.2],[20,40,.4],[40,40,.9],[60,10,.2]]
        stroke=dict(self.stroke,width=20,points=points,tip={'curve':'linear','hardness':1,'texture':'smooth','spacing':.15})
        doc=dict(self.doc,strokes=[stroke]);saved=json.loads(json.dumps(doc))
        self.assertEqual(brush_strokes.normalize(saved,self.asset),doc)
        self.assertEqual(brush_strokes.normalize(json.loads(json.dumps(brush_strokes.normalize(doc,self.asset))),self.asset),doc)
