import io
import unittest

import psd_blend_import
import psd_export_layers as writer
import psd_icc


@unittest.skipUnless(psd_icc.srgb(), 'native sRGB profile required')
class NativeBlendImport(unittest.TestCase):
    def pair(self, mode, composite):
        f = io.BytesIO()
        lower = memoryview(bytes((64,128,192,255))*2)
        upper = memoryview(bytes((192,128,64,128))+bytes(4))
        writer.encode(f,2,1,memoryview(composite+bytes((64,128,192,255))),
                      [('Lower',lower),('Upper',upper)],mode,profile=psd_icc.srgb())
        return f.getvalue()

    def test_modes_and_planes(self):
        for mode,pixel in [('multiply',(56,96,120,255)),('screen',(136,160,200,255))]:
            w,h,records = psd_blend_import.read(self.pair(mode,bytes(pixel)),2,('2','1'))
            self.assertEqual((w,h),(2,1))
            self.assertEqual([r['blendMode'] for r,_ in records],['normal',mode])
            self.assertEqual([bytes(records[1][1][x]) for x in (0,1,2,-1)],
                             [bytes((n,)) for n in (192,128,64,128)])

    def test_ordinary_normal_pair_and_geometry_mismatch_refused(self):
        with self.assertRaises(ValueError):
            psd_blend_import.read(self.pair(None,bytes((64,128,192,255))),2,('2','1'))
        with self.assertRaisesRegex(ValueError,'dimensions'):
            psd_blend_import.read(self.pair('multiply',bytes((56,96,120,255))),2,('1','1'))


if __name__=='__main__':
    unittest.main()
