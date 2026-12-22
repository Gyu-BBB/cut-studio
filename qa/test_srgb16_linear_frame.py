from array import array
import struct
import unittest

import srgb16_linear_frame as proof


def layer(words,wide=False,x=0,y=0):
    return array('H',words),wide,x,y


class LinearFrameTest(unittest.TestCase):
    def test_linear_not_channel_average(self):
        out=proof.blend(1,1,[layer([0,0,0,65535]),layer([65535,65535,65535,32768])])
        self.assertEqual(struct.unpack('>4H',out),(48192,48192,48192,65535))

    def test_preserves_identity_and_clears_undefined_hidden_intersection(self):
        one=layer([12345,2332,65535,0,4001,4004,60123,128])
        self.assertEqual(struct.unpack('>8H',proof.blend(2,1,[one])),tuple(one[0]))
        two=layer([500,600,700,0,77,88,99,0])
        self.assertEqual(struct.unpack('>8H',proof.blend(2,1,[one,two])),
                         (0,0,0,0,4001,4004,60123,128))
