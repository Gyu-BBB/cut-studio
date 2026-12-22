"""Native mixer mapping for the AMWA AS-01 mono track gain subset."""
import unittest

import aaf_gain


class TrackGain(unittest.TestCase):
    def test_renderer_six_decimal_amplitude_and_unambiguous_tenth_db(self):
        self.assertEqual(len(aaf_gain.TRACK_GAINS),481)
        for tenths in range(-360,121):
            scalar_text=f"{10**((tenths/10)/20):.6f}"
            ppm=aaf_gain.track_ppm(tenths)
            self.assertEqual(f"{ppm/1_000_000:.6f}",scalar_text)
            self.assertEqual(aaf_gain.TRACK_GAINS[ppm],tenths)
        self.assertEqual((min(aaf_gain.TRACK_GAINS),max(aaf_gain.TRACK_GAINS)),(15849,3981072))
        self.assertNotIn(500000,aaf_gain.TRACK_GAINS)

    def test_exact_product_requires_native_and_declared_gain_agreement(self):
        track=aaf_gain.track_ppm(-20)
        self.assertTrue(aaf_gain.exact_stack(track,500000))
        self.assertTrue(aaf_gain.exact_stack(track,1250000))
        self.assertTrue(aaf_gain.exact_stack(track,0))
        self.assertFalse(aaf_gain.exact_stack(track,750001))  # sub-ppm product
        self.assertFalse(aaf_gain.exact_stack(aaf_gain.track_ppm(120),2000000))  # exact rational, different native rounding


if __name__=='__main__':
    unittest.main()
