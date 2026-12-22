from fractions import Fraction
import unittest

import fractional_audio as m


def pcm(n):
    return n.to_bytes(3,'little',signed=True)*2


class FractionalMixer(unittest.TestCase):
    def test_rational_rounding_and_gains(self):
        self.assertEqual(m.GAINS[0],m.Q)
        self.assertEqual(m.GAINS[-6],8408526)
        self.assertEqual(m.GAINS[3],23698447)
        for gain, q in m.GAINS.items():
            for sample in (-8388608,-5,-1,0,1,5,8388607):
                with self.subTest(gain=gain,sample=sample):
                    wanted=(Fraction(abs(sample)*q,m.Q)+Fraction(1,2)).numerator//(Fraction(abs(sample)*q,m.Q)+Fraction(1,2)).denominator
                    self.assertEqual(m._quantize(sample,q),wanted if sample>=0 else -wanted)
        self.assertEqual(m._quantize(1,m.Q//2),1)
        self.assertEqual(m._quantize(-1,m.Q//2),-1)

    def test_final_peak_is_checked_after_both_tracks(self):
        ctrl={lane:{'gainDb':12,'muted':False} for lane in m.TRACKS}
        self.assertEqual(m.weighted(1,pcm(4000000),[(0,pcm(-4000000))],ctrl),pcm(0))
        with self.assertRaisesRegex(ValueError,'클리핑'):
            m.weighted(1,pcm(4000000),[],ctrl)
        ctrl['embedded']['muted']=True
        self.assertEqual(m.weighted(1,pcm(4000000),[],ctrl),pcm(0))
