"""Pure checks of the extra output profiles: settings, engine gaps, arguments and result checks."""
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import output_profiles as o

FULL=frozenset(name for codec in o.CODECS.values() for name in codec.encoders)|frozenset(row[0] for row in o.AUDIO.values())|{'gif','libwebp_anim','mjpeg','png','tiff','exr'}
PROJECT={'fps':30,'width':1280,'height':720}


def value(args,name):return args[args.index(name)+1]


class Settings(unittest.TestCase):
    def test_defaults_are_complete_and_stable(self):
        self.assertEqual(len(o.PROFILES),len(o.ROWS))
        for row in o.ROWS:
            found=o.normalize({'profile':row.id});self.assertEqual(o.normalize(found),found);self.assertIsNone(o.missing(row,FULL))

    def test_refusals(self):
        for bad in ({'profile':'epr'},{'profile':'h264-mov','crf':52},{'profile':'h264-mov','crf':True},{'profile':'h264-mov','outputFps':29.97},
                    {'profile':'prores-hq','crf':20},{'profile':'vp9-webm','audioCodec':'aac'},{'profile':'audio-opus','sampleRate':44100},{'profile':'hevc10-mov','mode':'twopass'},[],None):
            with self.assertRaises(ValueError):o.normalize(bad)

    def test_only_effective_settings_are_kept(self):
        self.assertNotIn('videoKbps',o.normalize({'profile':'h264-mov','videoKbps':9000}))
        two=o.normalize({'profile':'h264-mov','mode':'twopass','videoKbps':9000,'crf':20});self.assertNotIn('crf',two);self.assertEqual(two['videoKbps'],9000)
        self.assertNotIn('audioKbps',o.normalize({'profile':'h264-mov','audioCodec':'pcm24','audioKbps':96}))

    def test_missing_encoder_is_named(self):
        self.assertIn('libsvtav1 또는 libaom-av1',o.missing(o.PROFILES['av1-mp4'],FULL-{'libsvtav1','libaom-av1'}))
        self.assertIsNone(o.missing(o.PROFILES['av1-mp4'],FULL-{'libsvtav1'}))
        self.assertIn('libmp3lame',o.missing(o.PROFILES['audio-mp3'],FULL-{'libmp3lame'}));self.assertEqual(o.missing(o.PROFILES['gif'],None),o.ENGINE_UNKNOWN)


class Arguments(unittest.TestCase):
    def args(self,id_,stage=0,**settings):
        return list(o.carrier_args(o.PROFILES[id_],o.normalize({'profile':id_,**settings}),PROJECT,FULL,stage=stage,stats='pass'))

    def test_video(self):
        found=self.args('h264-mov',crf=21,gop=48,preset='slow')
        self.assertEqual([value(found,k) for k in ('-c:v','-crf','-g','-preset','-pix_fmt','-tag:v','-f')],['libx264','21','48','slow','yuv420p','avc1','mov'])
        self.assertIn('+faststart',value(found,'-movflags'));self.assertNotIn('+faststart',value(self.args('h264-mov',faststart=False),'-movflags'))
        self.assertNotIn('-movflags',self.args('h264-mkv'));self.assertEqual(value(self.args('vp9-webm'),'-b:v'),'0')
        self.assertEqual(value(self.args('vp9-alpha'),'-pix_fmt'),'yuva420p');self.assertEqual(value(self.args('h264-mov',outputFps=60),'-g'),'300')
        self.assertEqual(value(self.args('av1-mp4'),'-c:v'),'libsvtav1')

    def test_bit_depth_stays_on_the_sound(self):
        found=self.args('ffv1-mkv');self.assertIn('-bits_per_raw_sample:a',found);self.assertNotIn('-bits_per_raw_sample',found)

    def test_two_passes(self):
        first=self.args('vp9-webm',1,mode='twopass');second=self.args('vp9-webm',2,mode='twopass')
        self.assertEqual((value(first,'-pass'),value(first,'-c:a'),value(second,'-pass'),value(second,'-c:a')),('1','pcm_s16le','2','libopus'))

    def test_metadata_only_when_asked(self):
        project={**PROJECT,'projectMetadata':{'author':'김','includeInExport':True}};row=o.PROFILES['h264-mkv'];settings=o.normalize({'profile':row.id})
        self.assertIn('author=김',o.carrier_args(row,settings,project,FULL))
        project['projectMetadata']['includeInExport']=False;self.assertNotIn('author=김',o.carrier_args(row,settings,project,FULL))

    def test_channels(self):
        row=o.PROFILES['audio-wav']
        for layout,expected in (('left','pan=mono|c0=c0'),('right','pan=mono|c0=c1')):
            self.assertIn(expected,o.audio_derive(row,o.normalize({'profile':row.id,'channels':layout}),PROJECT,'a','b'))
        self.assertEqual(value(o.audio_derive(row,o.normalize({'profile':row.id,'channels':'mono'}),PROJECT,'a','b'),'-ac'),'1')


class Results(unittest.TestCase):
    def report(self,**video):
        stream={'codec_type':'video','codec_name':'h264','width':1280,'height':720,'pix_fmt':'yuv420p','nb_read_packets':'30',**video}
        sound={'codec_type':'audio','codec_name':'aac','sample_rate':'48000','channels':2}
        return o.summary(json.dumps({'format':{'format_name':'mov','duration':'1.000'},'streams':[stream,sound]}))

    def test_match_and_mismatch(self):
        want=o.expectation(o.normalize({'profile':'h264-mov'}),PROJECT,30)
        self.assertEqual(o.differences(self.report(),want),[])
        self.assertIn('프레임 수',o.differences(self.report(nb_read_packets='29'),want)[0]);self.assertIn('해상도',o.differences(self.report(width=640),want)[0])
        self.assertIn('영상 코덱',o.differences(self.report(codec_name='hevc'),want)[0])
        self.assertEqual(o.differences(self.report(pix_fmt=None),want),['만든 영상을 다시 읽지 못했어요.'])
        alpha=o.expectation(o.normalize({'profile':'vp9-alpha'}),PROJECT,30)
        self.assertTrue(any('투명도' in x for x in o.differences(self.report(codec_name='vp9'),alpha)))

    def test_output_rate_changes_the_expected_frames(self):
        self.assertEqual(o.expectation(o.normalize({'profile':'h264-mov','outputFps':60}),PROJECT,30)['video']['frames'],60)
        with self.assertRaises(ValueError):o.expectation(o.normalize({'profile':'h264-mov','outputFps':24}),PROJECT,31)

    def test_webp_frames(self):
        chunk=lambda tag,data:tag+struct.pack('<I',len(data))+data+b'\0'*(len(data)&1)
        body=b'WEBP'+chunk(b'VP8X',bytes([18,0,0,0,63,1,0,179,0,0]))+chunk(b'ANMF',b'abc')+chunk(b'ANMF',b'abcd')
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'a.webp';path.write_bytes(b'RIFF'+struct.pack('<I',len(body))+body)
            self.assertEqual(o.webp_summary(path)['video'],{'codec_name':'webp','width':320,'height':180,'packets':2,'alpha':True})
            path.write_bytes(b'RIFF')
            with self.assertRaises(ValueError):o.webp_summary(path)


if __name__=='__main__':
    result=unittest.main(exit=False,verbosity=0).result
    if result.wasSuccessful():print('PASS output profiles: settings, engine gaps, arguments and result checks')
    sys.exit(not result.wasSuccessful())
