"""Data-side checks for stored Apple EQ recipe metadata, no native worker required."""
from pathlib import Path
import struct
import tempfile
import wave
import unittest

import apple_eq_local

SOURCE={'id':'abcdefgh','type':'audio','aafPcmSource':{'samples':24000}}
COPY={'id':'derived','type':'audio'}
PATH=Path('derived.wav')  # deliberately not opened
RECIPE={'sourceId':'abcdefgh','gainDb':6,'centerHz':1000,'bandwidthOctaves':.5,'frames':24000}


class RestoreRecipe(unittest.TestCase):
    def test_legacy_shape_and_sample_verified_shape(self):
        self.assertIsNone(apple_eq_local.replay_settings(COPY|{'appleEq':RECIPE},PATH,SOURCE))
        digest='f'*64
        self.assertEqual(apple_eq_local.replay_settings(
            COPY|{'appleEq':RECIPE|{'inputPcmSha256':digest}},PATH,SOURCE),digest)

    def test_recipe_v2_accepts_only_fixed_centers_with_source_digest(self):
        v2=RECIPE|{'recipeVersion':2,'inputPcmSha256':'a'*64}
        for hz in (250,1000,4000):
            with self.subTest(hz=hz):
                self.assertEqual(apple_eq_local.replay_settings(
                    COPY|{'appleEq':v2|{'centerHz':hz}},PATH,SOURCE),'a'*64)
        for info in [RECIPE|{'centerHz':250},RECIPE|{'recipeVersion':2},v2|{'recipeVersion':3},
                     v2|{'centerHz':250.0},v2|{'centerHz':4001}]:
            with self.subTest(info=info),self.assertRaises(ValueError):
                apple_eq_local.replay_settings(COPY|{'appleEq':info},PATH,SOURCE)

    def test_refuse_wrong_asset_duration_or_noncanonical_controls(self):
        for edit in [{'sourceId':'replacement'},{'frames':24001},{'gainDb':True},{'gainDb':0},
                     {'centerHz':950},{'bandwidthOctaves':1},{'inputPcmSha256':'invalid'},
                     {'inputPcmSha256':None},{'arbitrary':True}]:
            with self.subTest(edit=edit),self.assertRaisesRegex(ValueError,'등록 원본'):
                apple_eq_local.replay_settings(COPY|{'appleEq':RECIPE|edit},PATH,SOURCE)

    def test_packed_pcm24_sample_extrema_and_sub_pcm16_level_are_exact(self):
        values=[-(1<<23),-(1<<23)+1,-1,1,0,(1<<23)-1,-256,255]
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'pcm24.wav'
            with wave.open(str(path),'wb') as output:
                output.setparams((2,3,48000,4,'NONE','not compressed'))
                output.writeframes(b''.join(x.to_bytes(3,'little',signed=True) for x in values))
            asset={'id':'original','type':'audio','appleEqPcmSource':{'frames':4,'bits':24}}
            n, pcm=apple_eq_local._read_pcm(asset,path)
            self.assertEqual(n,4)
            self.assertEqual(struct.unpack('<8f',pcm),tuple(x/(1<<23) for x in values))
            for rewrite in ({'appleEq':RECIPE},{'appleEqPcmSource':{'frames':4,'bits':16}},
                            {'appleEqPcmSource':{'frames':3,'bits':24}}):
                with self.assertRaisesRegex(ValueError,'WAV 원본'):
                    apple_eq_local._read_pcm(asset|rewrite,path)

    def test_registration_does_not_expand_to_mono_float_or_clock_mismatch(self):
        track={'codec_type':'audio','codec_name':'pcm_s24le','bits_per_sample':24,'time_base':'1/48000',
               'start_pts':0,'sample_rate':'48000','channels':2,'channel_layout':'stereo','duration_ts':480000}
        proof=lambda t:apple_eq_local.registration_proof({'streams':[t]},'audio','.wav')
        self.assertEqual(proof(track),{'frames':480000,'bits':24})
        for params in ({'channels':1},{'codec_name':'pcm_f32le'},{'sample_rate':'44100'},{'start_pts':1},
                       {'channel_layout':'stereo downmix'},{'duration_ts':480001},{'bits_per_sample':16}):
            with self.subTest(params=params):self.assertIsNone(proof(track|params))


if __name__=='__main__':
    unittest.main()
