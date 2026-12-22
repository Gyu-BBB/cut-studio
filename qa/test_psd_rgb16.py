import struct
import unittest

import psd_rgb16_copy as conv


class Rgb16CopyTest(unittest.TestCase):
    def test_quantize(self):
        points=(0,128,129,256,257,385,386,32767,32768,65535)
        self.assertEqual(list(conv.channel(b'\0\0'+struct.pack('>10H',*points),10,1)),
                         [0,0,1,1,1,1,2,127,128,255])

    def test_controlled_rle(self):
        good=b'\x00\x01\x00\x07\x05\x00\x80\x01\x82\xff\xff'
        self.assertEqual(conv.channel(good,3,1),b'\x00\x02\xff')
        with self.assertRaises(ValueError):
            conv.channel(b'\0\2abcd',2,1)
