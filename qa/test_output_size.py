import unittest
import output_size


class OutputSizeTests(unittest.TestCase):
    def test_choice_is_bounded(self):
        self.assertIsNone(output_size.choice(None,'pngSequence',(1280,720)))
        self.assertIsNone(output_size.choice('1280x720','mp4',(1280,720)))
        self.assertEqual(output_size.choice('2160x3840','hevc',(1280,720)),(2160,3840))
        for value,fmt in [('720x720','pngSequence'),('721x721','mp4'),([720,720],'mp4'),(True,'mp4')]:
            with self.subTest(value=value,fmt=fmt),self.assertRaises(ValueError):
                output_size.choice(value,fmt,(1280,720))

    def test_fit_pads_center_and_alpha(self):
        self.assertEqual(output_size.video_filters((720,1280),(1280,720),False),
            'scale=720:404:flags=bicubic,pad=720:1280:0:438:color=black,setsar=1,')
        self.assertEqual(output_size.video_filters((1280,720),(720,1280),True),
            'format=rgba,scale=404:720:flags=bicubic,pad=1280:720:438:0:color=black@0.0,setsar=1,')
        self.assertEqual(output_size.video_filters(None,(1280,720),True),'')
