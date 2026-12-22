from copy import deepcopy
import unittest

import native_aac_clock as clock


class NativeAacTest(unittest.TestCase):
    def test_shape(self):
        d={'format':{'format_name':'mov,mp4,m4a,3gp,3g2,mj2','duration':'3','start_time':'0'},
           'streams':[{'codec_type':'audio','codec_name':'aac','profile':'LC','sample_rate':'48000',
                       'time_base':'1/48000','start_pts':0,'channels':2,'codec_tag_string':'mp4a',
                       'duration_ts':144000}]}
        for ext in clock.EXTENSIONS:
            self.assertTrue(clock.eligible(d,ext))
        self.assertFalse(clock.eligible(d,'.mkv'))
        for k,v in [('sample_rate','44100'),('start_pts',32),('channels',6),('profile','HE-AAC'),
                    ('duration_ts',1600000)]:
            q=deepcopy(d); q['streams'][0][k]=v
            self.assertFalse(clock.eligible(q,'.mov'),k)
        d['streams'].append(d['streams'][0].copy())
        self.assertFalse(clock.eligible(d,'.mov'))

    def test_actual_sample_clock(self):
        f=[{'best_effort_timestamp':n*1024,'nb_samples':1024} for n in range(3)]
        self.assertTrue(clock.contiguous(f,3000))
        self.assertFalse(clock.contiguous(f,2048))
        self.assertFalse(clock.contiguous(f,3073))
        self.assertFalse(clock.contiguous(f[1:],3000))
        f[1]['best_effort_timestamp']+=1
        self.assertFalse(clock.contiguous(f,3000))
