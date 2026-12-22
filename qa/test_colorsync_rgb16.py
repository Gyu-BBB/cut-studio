import struct
import unittest

import colorsync_rgb16 as native
import psd_icc


@unittest.skipUnless(native.p3() and psd_icc.srgb(), 'Trusted macOS profiles required')
class ColorSyncRGB16Test(unittest.TestCase):
    def test_distinct_values_inside_one_u8_step(self):
        inputs=(32768,32772)
        # Both inputs would have become nominal 128 in an early RGB8 pass.
        self.assertEqual(len({round(v/257) for v in inputs}),1)
        src=bytearray(b''.join(struct.pack('>3H',v,v,v) for v in inputs))
        result=list(struct.iter_unpack('>3H',native.to_srgb(src,2,1)))
        self.assertTrue(all(2<=b-a<=6 for a,b in zip(*result)),result)
        self.assertTrue(all(abs(a-v)<=5 for rgb,v in zip(result,inputs) for a in rgb),result)

    def test_reject_incomplete_buffer(self):
        with self.assertRaises(ValueError):
            native.to_srgb(bytearray(5),1,1)
