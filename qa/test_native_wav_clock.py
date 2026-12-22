from copy import deepcopy
import unittest

import native_wav_clock as clock


class NativeWavTest(unittest.TestCase):
    def test_zero_origin_pcm(self):
        d={'format':{'format_name':'wav'},
           'streams':[{'codec_type':'audio','codec_name':'pcm_s24le','sample_rate':'48000',
                       'time_base':'1/48000','channels':2,'duration_ts':144000}]}
        self.assertEqual(clock.sample_count(d,'.wav'),144000)
        self.assertIsNone(clock.sample_count(d,'.mp4'))
        for k,v in [('sample_rate','44100'),('start_pts',32),('channels',6),('codec_name','adpcm_ima_wav'),('duration_ts',0)]:
            q=deepcopy(d);q['streams'][0][k]=v
            self.assertIsNone(clock.sample_count(q,'.wav'),k)

    def test_clip_endpoint_grid(self):
        for fps,step in [(24,2000),(25,1920),(30,1600),(50,960),(60,800)]:
            start=11*step
            self.assertEqual(clock.clip_samples(11,5,fps,100000),(start,5*step))
            self.assertEqual(clock.clip_samples(11,5,fps,start+17),(start,17))
