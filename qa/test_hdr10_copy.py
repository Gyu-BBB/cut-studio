import copy
import unittest
from pathlib import Path

import hdr10_copy as hdr
import hdr_color
import rec709_export


class Hdr10CopyTest(unittest.TestCase):
    def setUp(self):
        self.project={'width':1280,'height':720,'fps':30,
            'clips':[{'id':'clip','trackId':'v','kind':'video','assetId':'a','start':0,'sourceIn':0,
                      'duration':.2,**rec709_export.NEUTRAL}],
            'tracks':[{'id':'v','muted':False}]}
        self.asset={'type':'video','width':1280,'height':720,'duration':.2,'nativeHdr10':{'frameCount':6},
                    'colorConversion':{'mode':hdr_color.MODE,'input':dict(zip(hdr_color.COLOR_KEYS,hdr_color.PQ))},
                    'sourceColor':dict(zip(hdr_color.COLOR_KEYS,hdr_color.SDR))}

    def read(self,_):
        return self.asset,Path('sdr.mp4')

    def test_only_single_untouched_shape(self):
        self.assertEqual(hdr.choose(self.project,{},'/api/render',self.read),('a',30,6,(1280,720)))
        for override in [{},{'outputFps':25},{'loudnessTarget':-16},{'stemsMasterReference':True}]:
            with self.assertRaises(ValueError):
                hdr.choose(self.project,override,'/api/render-range' if not override else '/api/render',self.read)
        for g,k,v in [('clips','start',1/30),('clips','duration',.1),('clips','opacity',.5),('tracks','muted',True)]:
            d=copy.deepcopy(self.project);d[g][0][k]=v
            with self.assertRaises(ValueError):
                hdr.choose(d,{},'/api/render',self.read)
        self.asset.pop('nativeHdr10')
        with self.assertRaises(ValueError):
            hdr.choose(self.project,{},'/api/render',self.read)
