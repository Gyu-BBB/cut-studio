import unittest

from long_proxy_clock import audio


class LongProxyClockTest(unittest.TestCase):
    def test_aac_clock_and_priming(self):
        stream={'start_pts':0,'time_base':'1/48000','duration_ts':2000,'codec_name':'aac',
                'profile':'LC','sample_rate':'48000','channels':2,'channel_layout':'stereo'}
        first={'pts':-1024,'dts':-1024,'duration':1024,'data_hash':'SHA256:history',
               'side_data_list':[{'side_data_type':'Skip Samples','skip_samples':1024,'discard_padding':0}]}
        a={'pts':0,'dts':0,'duration':1024,'data_hash':'SHA256:a'}
        b={'pts':1024,'dts':1024,'duration':976,'data_hash':'SHA256:b'}
        self.assertEqual(audio(stream,[first,a,b])[1:4],(2000,2,'stereo'))
        with self.assertRaises(ValueError):
            audio(stream,[{**first,'side_data_list':[]},a,b])
        with self.assertRaises(ValueError):
            audio(stream,[first,a,{**b,'pts':1025,'dts':1025}])
