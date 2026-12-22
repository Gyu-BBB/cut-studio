import unittest
import clone_stamp

class CloneStampTest(unittest.TestCase):
    def setUp(self):
        self.assets={k:dict(type='image',width=320,height=180) for k in ('o','r')}
        self.doc=dict(version=1,originalId='o',rasterId='r',source=[80,90],target=[240,90],radius=16,enabled=True)

    def test_canonical_asset_and_copy(self):
        out=clone_stamp.normalize(self.doc,'r',self.assets)
        self.assertEqual(out,self.doc)
        self.assertIsNot(out['source'],self.doc['source'])
        self.assertEqual(clone_stamp.normalize(dict(self.doc,enabled=False),'o',self.assets)['rasterId'],'r')
        with self.assertRaises(ValueError):clone_stamp.normalize(self.doc,'o',self.assets)

    def test_reject_malformed_or_wrong_media(self):
        for patch in (dict(source=[True,90]),dict(target=[319,90]),dict(target=[80,90]),
                      dict(radius=129),dict(radius=0),dict(originalId='r'),dict(rasterId=[]),
                      dict(unexpected='path'),dict(enabled=1)):
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                clone_stamp.normalize(dict(self.doc,**patch),'r',self.assets)
        self.assets['r']['height']=179
        with self.assertRaises(ValueError):clone_stamp.normalize(self.doc,'r',self.assets)

    def test_validate_exact_healing_recipe_and_minimum_radius(self):
        healing=dict(self.doc,version=2,mode='healing')
        self.assertEqual(clone_stamp.normalize(healing,'r',self.assets),healing)
        for patch in (dict(mode='clone'),dict(version=1),dict(mode=[]),dict(radius=3)):
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                clone_stamp.normalize(dict(healing,**patch),'r',self.assets)

    def test_stack_order_independent_visibility_and_strict_bounds(self):
        first=dict(mode='clone',enabled=True,source=[80,90],target=[240,90],radius=16)
        second=dict(mode='healing',enabled=False,source=[138,64],target=[260,125],radius=12)
        stack=dict(version=3,originalId='o',rasterId='r',enabled=True,operations=[first,second])
        out=clone_stamp.normalize(stack,'r',self.assets)
        self.assertEqual(out,stack)
        self.assertIsNot(out['operations'][1]['target'],second['target'])
        self.assertEqual(clone_stamp.normalize(dict(stack,enabled=False),'o',self.assets)['operations'],[first,second])
        for ops in ([],[first]*7,[first,dict(second,mode='blur')],[dict(first,enabled=1)],
                    [dict(second,radius=3)],[dict(first,source=[319,50])],[dict(first,hidden=None)]):
            with self.subTest(ops=ops),self.assertRaises(ValueError):
                clone_stamp.normalize(dict(stack,operations=ops),'r',self.assets)

    def test_named_child_visibility_selects_raster_or_original(self):
        child=dict(id='layer-a',name='Dust repair 01',visible=False)
        op=dict(mode='clone',enabled=True,source=[80,90],target=[240,90],radius=16)
        v4=dict(version=4,originalId='o',rasterId='r',layer=child,operations=[op])
        normalized=clone_stamp.normalize(v4,'o',self.assets)
        self.assertEqual(normalized,v4)
        self.assertIsNot(normalized['layer'],child)
        with self.assertRaises(ValueError):clone_stamp.normalize(v4,'r',self.assets)
        self.assertEqual(clone_stamp.normalize(dict(v4,layer=dict(child,visible=True)),'r',self.assets)['layer']['id'],'layer-a')
        for patch in (dict(visible=0),dict(name='\n'),dict(name=' leading'),dict(id='../outside'),dict(name='x'*81)):
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                clone_stamp.normalize(dict(v4,layer=dict(child,**patch)),'o',self.assets)
