import unittest
import linked_source

class LinkedSourceTests(unittest.TestCase):
    def test_native_recipe_with_same_dimensions(self):
        media={k:dict(type='image',width=320,height=180) for k in ('original','alternate')}
        d={'version':1,'originalId':'original'}
        self.assertEqual(linked_source.normalize(d,'alternate',media),d)
        self.assertEqual(linked_source.normalize(d,'original',media),d)
        for patch in ({'version':True},{'version':2},{'originalId':[]},{'originalId':'https://example.invalid/a.png'},{'data':'forbidden'}):
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                linked_source.normalize(dict(d,**patch),'alternate',media)
        for a in (dict(type='video',width=320,height=180),dict(type='image',width=321,height=180)):
            with self.subTest(a=a),self.assertRaises(ValueError):
                linked_source.normalize(d,'alternate',dict(media,alternate=a))
