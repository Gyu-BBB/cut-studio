import unittest
import multicam_group

class MulticamGroupTests(unittest.TestCase):
    def setUp(self):
        self.assets={k:dict(type='video',duration=1.5) for k in ('a','b')}
        self.d=dict(version=1,groupId='group',fps=30,angles=[dict(assetId='a',offsetFrame=3),dict(assetId='b',offsetFrame=9)])

    def test_preserve_order_and_offsets_for_both_current_sources(self):
        for current in ('a','b'):
            out=multicam_group.normalize(self.d,current,self.assets,30)
            self.assertEqual(out,self.d)
            self.assertIsNot(out['angles'][0],self.d['angles'][0])

    def test_reject_duplicate_unknown_wrong_range_or_fps(self):
        for b in (dict(assetId='a',offsetFrame=9),dict(assetId='x',offsetFrame=9),dict(assetId='b',offsetFrame=45),
                  dict(assetId='b',offsetFrame=-1),dict(assetId='b',offsetFrame=True),dict(assetId=[],offsetFrame=9)):
            with self.subTest(b=b),self.assertRaises(ValueError):
                multicam_group.normalize(dict(self.d,angles=[self.d['angles'][0],b]),'a',self.assets,30)
        with self.assertRaises(ValueError):multicam_group.normalize(self.d,'a',self.assets,24)
        with self.assertRaises(ValueError):multicam_group.normalize(self.d,'missing',self.assets,30)
