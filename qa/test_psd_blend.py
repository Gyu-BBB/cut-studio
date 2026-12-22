import io
import json
import struct
import unittest

import psd_export_layers as psd
import psd_icc


class PsdBlendValidation(unittest.TestCase):
    def test_matching_and_disallowed_composites(self):
        lower = bytes((64,128,192,255))
        upper = bytes((192,128,64,128))
        for mode, composite, key in (
            ('multiply',bytes((56,96,120,255)),b'mul '),
            ('screen',bytes((136,160,200,255)),b'scrn'),
        ):
            layers = [('lower',memoryview(lower)),('upper',memoryview(upper))]
            merged = memoryview(composite)
            psd.check_blend(mode,1,1,merged,layers)
            profile = psd_icc.srgb()
            if profile:
                out = io.BytesIO()
                psd.encode(out,1,1,merged,layers,mode,profile=profile)
                self.assertIn(b'8BIM'+key,out.getvalue())
            with self.assertRaisesRegex(ValueError,'fully opaque'):
                psd.check_blend(mode,1,1,merged,[('lower',memoryview(lower[:3]+b'\xfe')), layers[1]])
            with self.assertRaisesRegex(ValueError,'matching sRGB preview'):
                psd.check_blend(mode,1,1,memoryview(lower),layers)
            with self.assertRaisesRegex(ValueError,'matching sRGB preview'):
                psd.encode(io.BytesIO(),1,1,merged,layers,mode)

    def test_manifest_without_blend_has_same_shape(self):
        source = bytes((64,128,192,255))*3
        for key in ('overlay', None, {}):
            manifest=json.dumps({'width':1,'height':1,'names':['Lower','Upper'],'upperBlend':key}).encode()
            with self.assertRaisesRegex(ValueError,'Editable PSD blending'):
                psd.snapshot(struct.pack('>I',len(manifest))+manifest+source)
        manifest=b'{"width":1,"height":1,"names":["Lower","Upper"]}'
        self.assertEqual(len(psd.snapshot(struct.pack('>I',len(manifest))+manifest+source)),4)


if __name__=='__main__':
    unittest.main()
