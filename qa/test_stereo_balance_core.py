"""Pure native balance contract checks; no FFmpeg execution."""
import unittest
from stereo_balance import plan,filter_suffix

def suffix(value,**override):
    return filter_suffix(value,**({'channels':2,'layout':'stereo','sample_rate':48000}|override))

class StereoBalanceCore(unittest.TestCase):
    def test_full_integer_domain_and_mirror(self):
        for percent in range(-100,101):
            b=plan(percent);mirror=plan(-percent)
            self.assertEqual(b.percent,percent)
            self.assertEqual((b.left_percent,b.right_percent),(mirror.right_percent,mirror.left_percent))
            self.assertEqual(max(b.left_percent,b.right_percent),100)
            self.assertEqual(min(b.left_percent,b.right_percent),100-abs(percent))
            self.assertEqual((b.left,b.right),(b.left_percent/100,b.right_percent/100))

    def test_neutral_and_exact_native_filter(self):
        self.assertEqual(suffix(0),'')
        for percent,expected in [(-100,',pan=stereo|c0=1.00*c0|c1=0.00*c1'),
                                 (-25,',pan=stereo|c0=1.00*c0|c1=0.75*c1'),
                                 (1,',pan=stereo|c0=0.99*c0|c1=1.00*c1'),
                                 (100,',pan=stereo|c0=0.00*c0|c1=1.00*c1')]:
            self.assertEqual(suffix(percent),expected)

    def test_strict_validation_even_neutral(self):
        for bad in (None,True,False,1.0,'1',float('nan'),float('inf'),-101,101,{},[]):
            with self.assertRaisesRegex(ValueError,'^INVALID_STEREO_BALANCE$'):plan(bad)
        for bad in ({'channels':1},{'channels':True},{'channels':2.0},{'layout':'mono'},
                    {'layout':'5.1'},{'sample_rate':44100},{'sample_rate':'48000'}):
            with self.assertRaisesRegex(ValueError,'^INVALID_STEREO_BALANCE$'):suffix(0,**bad)

    def test_independent_signed_channel_amplitudes(self):
        # Exactly binary-representable independent synthetic samples;
        # test the specified attenuations, not an FFmpeg playback claim.
        in_l,in_r=0.5,-0.25
        for position,expected in ((-100,(0.5,0)),(-50,(0.5,-0.125)),
                                   (0,(0.5,-0.25)),(50,(0.25,-0.25)),(100,(0,-0.25))):
            b=plan(position)
            self.assertEqual((in_l*b.left,in_r*b.right),expected)

if __name__=='__main__':unittest.main()
