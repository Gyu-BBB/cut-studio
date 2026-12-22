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


if __name__=='__main__':
    unittest.main()
