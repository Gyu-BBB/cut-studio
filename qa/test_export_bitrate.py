import unittest
import export_bitrate as rates


class ExportBitrateTests(unittest.TestCase):
    def test_validation_does_not_coerce(self):
        for fmt,v,a in [('mp4',True,None),('mp4','500',None),('mp4',80001,None),('mp4',None,97),('hevc',500,None),('prores422',None,96),('pngSequence',None,96)]:
            with self.subTest(fmt=fmt,v=v,a=a), self.assertRaises(ValueError):
                rates.configuration(fmt,v,a)
        self.assertEqual(rates.configuration('mp4',500,320),(500,320))
        self.assertEqual(rates.configuration('hevc',None,96),(None,96))

    def test_original_codec_settings_copied(self):
        args=('-c:v','libx264','-crf','18','-c:a','aac','-b:a','192k','-movflags','+faststart')
        self.assertIs(rates.codec_args(args,None),args)
        self.assertEqual(rates.codec_args(args,(500,96)),('-c:v','libx264','-b:v','500k','-c:a','aac','-b:a','96k','-movflags','+faststart'))
        self.assertEqual(args[2:4],('-crf','18'))
