import struct
import unittest
from pathlib import Path

import hdr10_crop as crop
import pq_hdr10
from rec709_export import NEUTRAL


class NativeCropTest(unittest.TestCase):
    def test_no_8_bit_matte_or_discarded_channel(self):
        before=struct.pack('<24H',*range(900,924))
        expected=[64 if i%4<2 else 900+i for i in range(16)]
        expected += [512,917,512,919,512,921,512,923]
        after=struct.pack('<24H',*expected)
        self.assertTrue(crop.exact_crop(before,after,1,(2,0,0,0),(4,4)))
        expected[16]=514
        self.assertFalse(crop.exact_crop(before,struct.pack('<24H',*expected),1,(2,0,0,0),(4,4)))

    def test_audio_not_dropped_and_unknown_light_not_source_certification(self):
        project={'width':1280,'height':720,'fps':30,'tracks':[{'id':'v','muted':False}],
                 'clips':[{**NEUTRAL,'trackId':'v','kind':'video','start':0,'sourceIn':.1,'duration':.2,
                           'assetId':'a','cropLeft':.0625}]}
        asset={'id':'a','type':'video','width':1280,'height':720,'hasAudio':True,'nativeHdr10':{'frameCount':12}}
        with self.assertRaises(ValueError):
            crop.choose(project,{},'/api/render',lambda _: (asset,Path('a.mp4')))
        asset['hasAudio']=False
        self.assertEqual(crop.choose(project,{},'/api/render',lambda _: (asset,Path('a.mp4')))[1:4],(3,6,12))
        flags={'max_content':0,'max_average':0}
        with self.assertRaises(ValueError):pq_hdr10._light(flags)
        self.assertEqual(pq_hdr10._light(flags,allow_unknown=True),{'maxContentNits':0,'maxAverageNits':0})
