import unittest

from long_source_clock import inspect_clocks


def row(s,p,d,n):
    return {'stream_index':s,'pts':p,'dts':d,'duration':n}


class LongSourceClockTest(unittest.TestCase):
    video={'index':0,'time_base':'1/10','start_pts':0,'duration_ts':3010,'codec_name':'h264'}
    audio={'index':1,'time_base':'1/48000','start_pts':0,'duration_ts':301*48000,
           'codec_name':'aac','channels':1,'sample_rate':'48000'}

    def fixtures(self):
        video=[row(0,0,-2,1),row(0,4,-1,1),row(0,1,0,1),row(0,2,1,1)]
        video += [row(0,i,i,2 if i==3008 else 1) for i in range(5,3010) if i!=3009]
        audio=[row(1,-1024,-1024,1024)]
        audio += [row(1,n,n,min(1024,301*48000-n)) for n in range(0,301*48000,1024)]
        return video,audio

    def test_reorders_presentation_clock_without_floating_point(self):
        video,audio=self.fixtures()
        result=inspect_clocks(self.video,self.audio,video+audio)
        self.assertTrue(result['variable'])
        self.assertEqual(result['videoDuration'],'301')
        self.assertEqual(result['points'][1]['requested'],'301/2')
        self.assertEqual(result['points'][1]['audioSample'],7_224_000)
        self.assertEqual(result['packetPrerollSamples'],1024)

    def test_refuses_missing_middle_audio_and_truncated_video(self):
        video,audio=self.fixtures()
        with self.assertRaises(ValueError):
            inspect_clocks(self.video,self.audio,video+audio[:700]+audio[701:])
        with self.assertRaises(ValueError):
            inspect_clocks(self.video,self.audio,video[:-1]+audio)
        with self.assertRaises(ValueError):
            inspect_clocks(self.video,self.audio,video+audio+[audio[-1]])
