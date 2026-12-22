import unittest
import output_cadence as cadence


class OutputCadenceTests(unittest.TestCase):
    def test_whole_frame_choice(self):
        self.assertIsNone(cadence.choice(None,'pngSequence',30,18))
        self.assertIsNone(cadence.choice(30,'mp4',30,18))
        self.assertEqual(cadence.choice(24,'mp4',30,15),24)
        self.assertEqual(cadence.choice(60,'prores422',30,7),60)
        self.assertEqual(cadence.choice(25,'hevc',30,30),25)
        self.assertEqual(cadence.choice(50,'prores4444Alpha',30,3),50)

    def test_exact_rejects_invalid(self):
        for v,f,p,n in ((29.97,'mp4',30,30),(True,'mp4',30,30),('24','mp4',30,30),
                         (24,'pngSequence',30,30),(24,'mp4',30,18),(24,'mp4',30,0)):
            with self.subTest(v=v,f=f,p=p,n=n),self.assertRaises(ValueError):
                cadence.choice(v,f,p,n)

    def test_filter_follows_requested_extent(self):
        self.assertEqual(cadence.video_filters(None,30,15),'')
        self.assertEqual(cadence.video_filters(24,30,15),
                         'tpad=stop_mode=clone:stop=1,fps=24:start_time=0:round=up,trim=end_frame=12,')

    def test_exact_rational_export(self):
        for rate,count in (("24000/1001",400),("30000/1001",500),("60000/1001",1000)):
            with self.subTest(rate=rate):
                self.assertEqual(cadence.choice(rate,"mp4",60,1001),rate)
                self.assertEqual(cadence.frame_count(rate,60,1001),count)
                self.assertIn(f"fps={rate}:start_time=0:round=up,trim=end_frame={count},",
                              cadence.video_filters(rate,60,1001))
                with self.assertRaisesRegex(ValueError,cadence.BAD_LENGTH):
                    cadence.choice(rate,"mp4",60,1000)
                with self.assertRaisesRegex(ValueError,cadence.BAD_FORMAT):
                    cadence.choice(rate,"hevc",60,1001)
        for bad in ("29.97","30000/1001 ",{"num":30000,"den":1001},"30000/1000"):
            with self.assertRaisesRegex(ValueError,cadence.BAD_RATE):
                cadence.choice(bad,"mp4",60,1001)
