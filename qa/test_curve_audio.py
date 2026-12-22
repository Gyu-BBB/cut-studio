from math import pi, sin
import struct
import unittest

import clip_retime as cr
import curve_audio as ca


class CurveAudioTests(unittest.TestCase):
    def test_strict_saved_audio_flag(self):
        asset={'reverseSource':{'fps':30,'frames':120},'reverseAudioSamples':192000,
               'width':96,'height':54}
        clip={'speedCurve':'linear-custom-127','curveAudio':True}
        def check(raw, media=asset, source=8, length=37):
            return cr.validate_curve(raw,media,30,3,source,120,'video',300,length)
        self.assertEqual(check(clip),(37,clip))
        for patch in ({'curveAudio':False},{'curveAudio':1},{'curveAudio':'true'},
                      {'curveHold':{'frame':8,'frames':5}},{'audioFX':[{}]},
                      {'audioCrossfade':{'start':1}},{'audioFadeIn':.1}):
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                check({**clip,**patch})
        with self.assertRaises(ValueError):
            check(clip,{**asset,'reverseAudioSamples':40000})
        with self.assertRaises(ValueError):
            check(clip,{**asset,'reverseAudioSamples':None})

    def test_stereo_dc_duration_and_cancel(self):
        raw=struct.pack('<ff',.125,-.25)*4000
        output=ca.pitch_follow(raw,4000,173)
        self.assertEqual(output,raw)
        self.assertIsNone(ca.pitch_follow(raw,4000,173,lambda:False))
        for bad in (b'junk',struct.pack('<ff',float('nan'),0)*4000):
            with self.assertRaises(ValueError):
                ca.pitch_follow(bad,4000,173)

    def test_windowed_sinc_rejects_out_of_band_source(self):
        n=4000
        def source(freq):
            return b''.join(struct.pack('<ff',*(sin(2*pi*freq*i/48000),)*2) for i in range(n))
        output=lambda h:[p[0] for p in struct.iter_unpack('<ff',ca.pitch_follow(source(h),n,175))][60:-60]
        high=output(20000)
        low=output(830)
        rms=lambda a:(sum(x*x for x in a)/len(a))**.5
        self.assertLess(rms(high),.004)
        self.assertGreater(rms(low),.64)
