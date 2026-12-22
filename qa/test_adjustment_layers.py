import unittest
import adjustment_layers

class AdjustmentLayerTest(unittest.TestCase):
    def setUp(self):
        self.target={'id':'target','type':'visual','muted':False}
        self.owner={'id':'owner','type':'visual','muted':False}
        self.map={v['id']:v for v in (self.owner,self.target)}
        self.doc={'version':1,'ownerId':'owner','targetId':'target','enabled':True,'amount':.4,'bounds':[.25,.25,.5,.5]}
    def test_active_when_owner_above(self):
        a=adjustment_layers.normalize(self.doc,self.map)
        self.assertEqual(a,self.doc);self.assertIsNot(a['bounds'],self.doc['bounds'])
        self.assertEqual(adjustment_layers.active({'tracks':[self.target,self.owner],'trackAdjustment':a}),a)
        for tracks,d in (([self.target,self.owner],dict(a,enabled=False)),([self.owner,self.target],a),
                         ([self.target,dict(self.owner,muted=True)],a),([dict(self.target,muted=True),self.owner],a)):
            self.assertIsNone(adjustment_layers.active({'tracks':tracks,'trackAdjustment':d}))
    def test_bounds_and_known_targets(self):
        for patch in ({'targetId':'owner'},{'targetId':'missing'},{'amount':.7},{'amount':False},{'bounds':[.6,.1,.6,.4]},
                      {'enabled':1},{'filter':'geq=...'}):
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                adjustment_layers.normalize(dict(self.doc,**patch),self.map)
        self.assertTrue(adjustment_layers.supported({'width':1920,'height':1080}))
        self.assertFalse(adjustment_layers.supported({'width':3840,'height':2160}))
