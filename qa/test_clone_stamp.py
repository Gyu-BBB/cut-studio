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
