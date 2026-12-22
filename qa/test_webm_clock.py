import unittest
from pathlib import Path
from unittest.mock import patch

import webm_clock as clock


class WebmTiming(unittest.TestCase):
    def fixture(self):
        return {'format':{'format_name':'matroska,webm','duration':'8.008','start_time':'-0.007000'},
                'streams':[{'codec_type':'video','codec_name':'vp9','profile':'Profile 0','pix_fmt':'yuv420p',
                            'color_range':'tv','color_space':'bt709','time_base':'1/1000','start_pts':0,
                            'r_frame_rate':'120/1','width':160,'height':90},
                           {'codec_type':'audio','codec_name':'opus','channels':1,'sample_rate':'48000',
                            'time_base':'1/1000','start_pts':-7}]}

    def test_strict_eligible_sources(self):
        doc=self.fixture()
        self.assertTrue(clock.eligible(doc,'.webm'))
        self.assertFalse(clock.eligible(doc,'.mkv'))
        for key,value in [('start_pts',7),('pix_fmt','yuv420p10le'),('color_transfer','smpte2084'),('r_frame_rate','480/1')]:
            wrong=self.fixture();wrong['streams'][0][key]=value
            self.assertFalse(clock.eligible(wrong,'.webm'))
        doc['streams'][1]['sample_rate']='44100'
        self.assertFalse(clock.eligible(doc,'.webm'))

    def test_stem_sample_grid_and_audio_only_metadata(self):
        doc=self.fixture()
        doc['streams']=doc['streams'][1:]
        self.assertTrue(clock.eligible_audio(doc,'.webm'))
        self.assertFalse(clock.eligible(doc,'.webm'))
        self.assertFalse(clock.eligible_audio(doc,'.ogg'))
        for rate,step in [(24,2000),(25,1920),(30,1600),(50,960),(60,800)]:
            self.assertEqual(clock.audio_trim(31,9,rate),f'atrim=start_sample={31*step}:end_sample={40*step},asetpts=N/SR/TB,')
        doc['format']['start_time']='0.058'
        self.assertFalse(clock.eligible_audio(doc,'.webm'))

    def test_decode_audio_clock_checked_before_sample_trims(self):
        frames=[{'best_effort_timestamp':0,'nb_samples':648},{'best_effort_timestamp':14,'nb_samples':960},
                {'best_effort_timestamp':34,'nb_samples':960}]
        for valid,offset in [(True,0),(False,25)]:
            trial=[f.copy() for f in frames];trial[2]['best_effort_timestamp']+=offset
            with patch('webm_clock._scan',return_value={'frames':trial}):
                self.assertEqual(clock.audio_starts_at_zero(Path('clip.webm'),'ffprobe',[]),valid)

    def test_packet_clock_mismatch_refused(self):
        def probe(times):
            return {'streams':[{'time_base':'1/1000','start_pts':0}], 'packets':[{'pts':t} for t in times]}
        for expected,output in [(True,[0,8,40]),(False,[0,9,40]),(False,[0,8]),(False,[0,8,8,40])]:
            with patch('webm_clock._scan',side_effect=[probe([0,8,40]),probe(output)]):
                self.assertEqual(clock.verify_video_preview(Path('clip.webm'),Path('clip.mp4'),'ffprobe',lambda _:[]),expected)
