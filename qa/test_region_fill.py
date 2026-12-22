import unittest
import region_fill

class RegionFillTest(unittest.TestCase):
    def setUp(self):
        self.original={'id':'source','type':'image','width':320,'height':180}
        self.raster=dict(self.original,id='copy')
        self.assets={'source':self.original}
        self.doc={'version':1,'originalId':'source','mode':'lasso','bounds':[.2,.2,.6,.6],
                  'vertices':[[.3,.3],[.7,.3],[.5,.7]],'invert':True,'color':'#0000ff'}
    def test_compatible_document_copied(self):
        saved=region_fill.normalize(self.doc,self.raster,self.assets)
        self.assertEqual(saved,self.doc)
        saved['vertices'][0][0]=0
        self.assertEqual(self.doc['vertices'][0][0],.3)
        rectangle=dict(self.doc,mode='rectangle',invert=False,vertices=[])
        self.assertEqual(region_fill.normalize(rectangle,self.raster,self.assets),rectangle)
    def test_invalid_geometry_and_references(self):
        for patch in ({'originalId':'../source'},{'originalId':'missing'},{'invert':0},{'color':'blue'},
                      {'bounds':[.5,.5,.7,.4]},{'vertices':[[.1,.1],[.2,.2],[.3,.3]]},{'vertices':[[.3,.3]]*21}):
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                region_fill.normalize(dict(self.doc,**patch),self.raster,self.assets)
        with self.assertRaises(ValueError):
            region_fill.normalize(self.doc,dict(self.raster,width=640),self.assets)
