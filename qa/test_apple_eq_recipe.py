"""Data-side checks for stored Apple EQ recipe metadata, no native worker required."""
from pathlib import Path
import unittest

import apple_eq_local

SOURCE={'id':'abcdefgh','aafPcmSource':{'samples':24000}}
COPY={'id':'derived','type':'audio'}
PATH=Path('derived.wav')  # deliberately not opened
RECIPE={'sourceId':'abcdefgh','gainDb':6,'centerHz':1000,'bandwidthOctaves':.5,'frames':24000}


class RestoreRecipe(unittest.TestCase):
    def test_legacy_shape_and_sample_verified_shape(self):
        self.assertIsNone(apple_eq_local.replay_settings(COPY|{'appleEq':RECIPE},PATH,SOURCE))
        digest='f'*64
        self.assertEqual(apple_eq_local.replay_settings(
            COPY|{'appleEq':RECIPE|{'inputPcmSha256':digest}},PATH,SOURCE),digest)

    def test_refuse_wrong_asset_duration_or_noncanonical_controls(self):
        for edit in [{'sourceId':'replacement'},{'frames':24001},{'gainDb':True},{'gainDb':0},
                     {'centerHz':950},{'bandwidthOctaves':1},{'inputPcmSha256':'invalid'},
                     {'inputPcmSha256':None},{'arbitrary':True}]:
            with self.subTest(edit=edit),self.assertRaisesRegex(ValueError,'등록 원본'):
                apple_eq_local.replay_settings(COPY|{'appleEq':RECIPE|edit},PATH,SOURCE)


if __name__=='__main__':
    unittest.main()
