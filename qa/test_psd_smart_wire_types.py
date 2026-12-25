"""Pure exact smart-object wire metadata checks, before PNG decode/registration."""
import unittest
from unittest.mock import Mock,patch

import psd_icc
import psd_smart_exact as exact
import psd_smart_raster as legacy
from qa.test_psd_smart_exact import make,W,H


@unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
class SmartWireTypes(unittest.TestCase):
    def test_independent_authored_canonical_descriptor_stays_accepted(self):
        # Existing fixture author writes literal independently typed bytes.
        for variant in (None,'canonicalOpen','unicode_valid'):
            with self.subTest(variant=variant):
                raw,rgba,png=make(invalid=variant)
                result=legacy.read(raw,exact=True)
                self.assertEqual(result[:4],(W,H,'Proof smart',(0,0,W,H)))
                self.assertEqual(result[5],png)
                self.assertEqual(result[7],b''.join(rgba[i::4] for i in range(3)))
                self.assertEqual([bytes(result[4][k]) for k in (0,1,2,-1)],
                                 [rgba[i::4] for i in range(4)])
        written=exact.write(W,H,'Proof smart',png,rgba)
        self.assertEqual(legacy.read(written,exact=True)[5],png)

    def test_numeric_ostype_and_descriptor_text_loss_refused_before_file_access(self):
        variants=('warpValueLong','warpOrderDouble','timeNumeratorDouble','frameCountDouble',
                  'transformLong','descriptorNameNul','textIdNul','instanceNul','openFloat','emptyTailNul')
        for variant in variants:
            with self.subTest(variant=variant):
                raw,_,png=make(invalid=variant)
                # Previous/default legacy copy deliberately keeps its
                # historical semantic equality and NUL normalization.
                self.assertEqual(legacy.read(raw)[5],png)
                # Actual exact importer entrypoint must refuse before
                # writing embedded PNG or invoking decoder/proof.
                target=Mock()
                with patch.object(exact,'verify_png') as decoder:
                    with self.assertRaises(ValueError):exact.verify_document(raw,target)
                target.write_bytes.assert_not_called();decoder.assert_not_called()
                with self.assertRaises(ValueError):legacy.read(raw,exact=True)

    def test_nested_exact_value_type_comparison(self):
        expected={'data':{b'warp':{'points':[0.,1.], 'count':2},b'resolution':(b'#Rsl',72.)}}
        self.assertTrue(legacy.same_value(expected,expected,exact=True))
        for actual in ({'data':{b'warp':{'points':[0,1.], 'count':2},b'resolution':(b'#Rsl',72.)}},
                       {'data':{b'warp':{'points':[0.,1.], 'count':2.},b'resolution':(b'#Rsl',72.)}},
                       {'data':{b'warp':{'points':[0.,1.], 'count':2},b'resolution':(b'#Rsl',72)}}):
            self.assertTrue(legacy.same_value(actual,expected))
            self.assertFalse(legacy.same_value(actual,expected,exact=True))


if __name__=='__main__':unittest.main()
