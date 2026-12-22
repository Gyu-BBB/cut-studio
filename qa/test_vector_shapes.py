import unittest
import vector_shapes

class VectorShapesTest(unittest.TestCase):
    def setUp(self):
        self.asset={'type':'image','width':2560,'height':1440}
        self.doc={'version':1,'width':2560,'height':1440,'kind':'pen','closed':True,
                  'fill':'#ff0000','stroke':'#0000ff','strokeWidth':.02,'bounds':[.25,.25,.5,.5],
                  'nodes':[[.1,.1,.1,.1,.1,.1,False],[.9,.9,.3,.1,.7,.9,True]]}
    def test_roundtrip_copy(self):
        d=vector_shapes.normalize(self.doc,self.asset)
        self.assertEqual(d,self.doc)
        d['nodes'][0][0]=.2
        self.assertEqual(self.doc['nodes'][0][0],.1)
        for shape in ('rectangle','ellipse'):
            self.assertEqual(vector_shapes.normalize(dict(self.doc,kind=shape,nodes=[]),self.asset)['kind'],shape)
    def test_reject_unrecognized_paths_and_bounds(self):
        for patch in ({'kind':'file:/'},{'fill':'url()'},{'nodes':self.doc['nodes']*8},{'width':3841},
                      {'bounds':[.8,.25,.5,.5]},{'closed':False,'stroke':None},{'code':'opaque'}):
            with self.subTest(patch=str(patch)[:40]),self.assertRaises(ValueError):
                vector_shapes.normalize(dict(self.doc,**patch),self.asset)
