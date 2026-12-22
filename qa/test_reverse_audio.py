import unittest
from clip_retime import reverse_audio_packets, reverse_audio_source_info, validate_reverse_audio

class ReverseAudioTests(unittest.TestCase):
    def test_exact_packet_clock_and_priming(self):
        priming={'pts':-1024,'duration':1024,'side_data_list':[
            {'side_data_type':'Skip Samples','skip_samples':1024,'discard_padding':0}]}
        full={'pts':0,'duration':1024}
        tail={'pts':1024,'duration':800}
        self.assertTrue(reverse_audio_packets([priming,full,tail],1824))
        self.assertTrue(reverse_audio_packets([full,tail],1824))
        for bad in ([priming,{**full,'pts':1},tail],
                    [priming,full,{**tail,'pts':1023}],
                    [priming,full,{**tail,'pts':1025}],
                    [priming,full], [priming,tail,full],
                    [{**priming,'side_data_list':[]},full,tail]):
            self.assertFalse(reverse_audio_packets(bad,1824),bad)

    def test_narrow_audio_metadata_and_source_out(self):
        stereo={'codec_name':'aac','profile':'LC','channels':2,'channel_layout':'stereo',
                'sample_rate':'48000','time_base':'1/48000','start_pts':0,'duration_ts':14400}
        self.assertEqual(reverse_audio_source_info(stereo),14400)
        for change in ({'channels':1},{'sample_rate':'44100'},{'start_pts':1024},{'channel_layout':'unknown'}):
            self.assertIsNone(reverse_audio_source_info({**stereo,**change}))
        clip={'reverseVideo':True,'reverseAudio':True}
        asset={'reverseAudioSamples':14400}
        validate_reverse_audio(clip,asset,30,3,6)
        for src,length in ((3,7),(4,6)):
            with self.assertRaises(ValueError):validate_reverse_audio(clip,asset,30,src,length)
        with self.assertRaises(ValueError):validate_reverse_audio(clip,asset,29,0,2)
        with self.assertRaises(ValueError):validate_reverse_audio(clip,{},30,0,1)
