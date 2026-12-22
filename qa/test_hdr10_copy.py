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


class Hdr10TrimTest(unittest.TestCase):
    def test_only_keyframe_slices_of_presentation_order_video(self):
        from fractions import Fraction
        from hdr10_trim import trimmed_info, starts
        frames=tuple((str(i),Fraction(i,30),Fraction(i,30),Fraction(1,30),'K__' if i%2==0 else '___')
                     for i in range(8))
        original={'audio':None,'frames':8,'duration':Fraction(8,30),'packets':frames}
        self.assertEqual(starts(original),[0,2,4,6])
        result=trimmed_info(original,2,5)
        self.assertEqual(result['duration'],Fraction(5,30))
        self.assertEqual(result['packets'][0][1:3],(Fraction(0),Fraction(0)))
        self.assertEqual([row[0] for row in result['packets']],list('23456'))
        with self.assertRaises(ValueError):
            trimmed_info(original,3,2)
        with self.assertRaises(ValueError):
            trimmed_info({**original,'audio':('48000',2)},2,5)
        with self.assertRaises(ValueError):
            trimmed_info({**original,'packets':tuple(reversed(frames))},2,5)


class Hdr10CutsTest(unittest.TestCase):
    def test_join_exact_packet_clock_and_reject_mismatch(self):
        from fractions import Fraction
        from hdr10_cuts import combined_info
        def make(label,n,peak):
            return {'codecHash':'same','scale':15360,'mux':15360,'mastering':{'peakNits':peak},
               'audio':None,'audioCodecHash':None,'frames':n,'duration':Fraction(n,30),
               'packets':tuple((label, Fraction(i,30),Fraction(i,30),Fraction(1,30),'K__' if not i else '___')
                               for i in range(n))}
        combined=combined_info([make('a',4,1000),make('b',5,1000)])
        self.assertEqual(combined['duration'],Fraction(9,30))
        self.assertEqual(combined['packets'][4],('b',Fraction(4,30),Fraction(4,30),Fraction(1,30),'K__'))
        with self.assertRaises(ValueError):
            combined_info([make('a',4,1000),make('b',5,4000)])
