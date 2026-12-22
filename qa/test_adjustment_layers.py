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

    def test_group_route_preserves_membership_and_scopes_reordered_tracks(self):
        second={'id':'second','type':'visual','muted':False}
        peer={'id':'peer','type':'visual','muted':False}
        track_map={**self.map,'second':second,'peer':peer}
        d=dict(self.doc,version=2,targetIds=['target','second'])
        del d['targetId']
        a=adjustment_layers.normalize(d,track_map)
        self.assertEqual(a,d)
        self.assertIsNot(a['targetIds'],d['targetIds'])
        self.assertEqual(adjustment_layers.active({'tracks':[self.target,peer,self.owner,second],
                                                   'trackAdjustment':a})['targetIds'],['target'])
        self.assertEqual(adjustment_layers.active({'tracks':[dict(self.target,muted=True),peer,second,self.owner],
                                                   'trackAdjustment':a})['targetIds'],['second'])
        self.assertEqual(a['targetIds'],['target','second'])
        for ids in ([], 'target', ['target','target'], ['owner'], [['target']], ['missing'], ['target']*9):
            with self.subTest(ids=ids),self.assertRaises(ValueError):
                adjustment_layers.normalize(dict(a,targetIds=ids),track_map)

    def test_independent_rgb_recipe_and_activity(self):
        d=dict(version=3,ownerId='owner',targetIds=['target'],enabled=True,rgb=[30,-20,10],bounds=[.2,.3,.5,.2])
        project=dict(tracks=[self.target,self.owner],trackAdjustment=self.doc,trackColorAdjustment=d)
        normalized=adjustment_layers.normalize(d,self.map,color=True)
        self.assertEqual(normalized,d)
        self.assertIsNot(normalized['rgb'],d['rgb'])
        self.assertEqual([n['version'] for n in adjustment_layers.active_all(project)],[1,3])
        no_color=dict(project,trackColorAdjustment=dict(d,rgb=[0,0,0]))
        self.assertEqual(adjustment_layers.active_all(no_color),[self.doc])
        no_brightness=dict(project,trackAdjustment=dict(self.doc,enabled=False))
        self.assertEqual(adjustment_layers.active_all(no_brightness),[d])
        for patch in ({'rgb':[1,2]},{'rgb':[65,0,0]},{'rgb':[1,False,0]},{'amount':.2},{'targetIds':['owner']}):
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                adjustment_layers.normalize(dict(d,**patch),self.map,color=True)
        with self.assertRaises(ValueError):adjustment_layers.normalize(d,self.map)
