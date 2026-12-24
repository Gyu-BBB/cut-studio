"""Pure encode policy, scope, bitrate and diagnostics contracts. No FFmpeg run."""
import copy
import unittest
from unittest.mock import patch

import encode_policy as policy
import export_bitrate
import hardware_diagnostics as diagnostics

SOFTWARE=('-c:v','libx264','-threads','4','-preset','veryfast','-crf','18',
          '-c:a','aac','-b:a','192k','-movflags','+faststart')
KNOWN={'libx264','h264_videotoolbox'}


def project():
    return {'width':1280,'height':720,'fps':30,'clips':[
        {'kind':'image','assetId':'picture'}, {'kind':'video','assetId':'movie'},
        {'kind':'audio','assetId':'audio'}],
        'assets':[{'id':'picture','type':'image'},{'id':'movie','type':'video',
        'sourceColor':{'pix_fmt':'yuv420p','color_transfer':'bt709'}},
        {'id':'audio','type':'audio'}]}


class H264Hardware(unittest.TestCase):
    def test_explicit_and_legacy_route(self):
        for old in ('auto','preferHardware','off'):
            self.assertEqual(policy.choose('mp4',old,SOFTWARE,KNOWN).args,SOFTWARE)
            self.assertEqual(policy.choose('mp4',old,SOFTWARE,{'h264_videotoolbox'}).unavailable,'formatEncoderMissing')
        actual=policy.choose('mp4',policy.H264_POLICY,SOFTWARE,{'h264_videotoolbox'})
        self.assertEqual(actual.args,policy.H264_HARDWARE)
        self.assertEqual(actual.public(),{'policy':'h264Hardware','encoder':'h264_videotoolbox',
            'path':'videotoolbox-nosw','reason':'h264VideoToolbox','allowed':True,'errorCode':None})
        self.assertEqual(actual.args[actual.args.index('-allow_sw')+1],'0')
        self.assertNotIn('-crf',actual.args);self.assertNotIn('-preset',actual.args)
        self.assertEqual(policy.choose('mp4',policy.H264_POLICY,SOFTWARE,None).unavailable,'h264HardwareUnverified')
        self.assertEqual(policy.choose('mp4',policy.H264_POLICY,SOFTWARE,{'libx264'}).unavailable,'h264HardwareUnavailable')
        for other in ('hevc','prores422','pngSequence','wavPcm24','hdr10SourceCopy'):
            self.assertEqual(policy.choose(other,policy.H264_POLICY,SOFTWARE,KNOWN).unavailable,'h264HardwareOnlyMp4')

    def test_bitrate_preserves_hardware_and_aac_mux(self):
        a=policy.H264_HARDWARE
        self.assertIs(export_bitrate.codec_args(a,None),a)
        b=export_bitrate.codec_args(a,export_bitrate.configuration('mp4',5000,128))
        self.assertEqual(b[b.index('-b:v')+1],'5000k')
        self.assertEqual(b[b.index('-b:a')+1],'128k')
        self.assertEqual(b[b.index('-allow_sw')+1],'0')
        self.assertEqual(b[b.index('-tag:v')+1],'avc1')
        self.assertEqual(a[a.index('-b:v')+1],'8000k')
        self.assertEqual(export_bitrate.codec_args(SOFTWARE,(5000,128))[
            export_bitrate.codec_args(SOFTWARE,(5000,128)).index('-b:v')+1],'5000k')

    def test_scope_refusals_and_legacy_untouched(self):
        def verify(d,**kw):return policy.require_h264_scope(d,policy.H264_POLICY,'mp4',**kw)
        verify(project());verify(project()|{'width':1920,'height':1080})
        for alter in ({'width':3840,'height':2160},{'width':720,'height':1280},{'fps':60},{'stillWorkingColor':'srgb-linear-16'}):
            with self.subTest(alter=alter),self.assertRaisesRegex(ValueError,'일반 SDR'):
                verify(project()|alter)
            policy.require_h264_scope(project()|alter,'auto','mp4')
        for kw in ({'output_fps':24},{'output_dimensions':(1920,1080)},{'loudness_target':-16},{'isolated':True}):
            with self.subTest(kw=kw),self.assertRaisesRegex(ValueError,'일반 SDR'):verify(project(),**kw)
        for alteration in ({'frameInterpolation':'motion'},{'kind':'text'},{'ratePercent':50},{'freezeAt':0},
                           {'speedCurve':[1,2]},{'reverseVideo':True},{'frei0rVideoInvert':True}):
            p=project();p['clips'][1].update(alteration)
            with self.subTest(alteration=alteration),self.assertRaisesRegex(ValueError,'일반 SDR'):verify(p)
        for alteration in ({'nativeHdr10':{'digest':'x'}},{'colorConversion':{'mode':'x'}},
                           {'sourceColor':{'pix_fmt':'yuv420p10le'}},{'sourceColor':{}},
                           {'sourceColor':{'pix_fmt':'yuv420p','color_transfer':'smpte2084'}}):
            p=project();p['assets'][1].update(alteration)
            with self.subTest(alteration=alteration),self.assertRaisesRegex(ValueError,'일반 SDR'):verify(p)

    def test_diagnostics_paths_do_not_cross(self):
        profiles={'mp4':('.mp4','yuv420p',SOFTWARE)}
        hardware={'renderFormat':'mp4','state':'complete','encoderCodec':'h264_videotoolbox',
                  'encoderPath':'videotoolbox-nosw'}
        software={'renderFormat':'mp4','state':'failed','encoderCodec':'libx264','encoderPath':'software'}
        with patch.object(diagnostics,'build_encoders',return_value=KNOWN):
            result=diagnostics.report('unused',profiles,[software,hardware],hardware_h264=policy.H264_HARDWARE)['profiles']
        self.assertEqual(result['mp4']['lastState'],'failed')
        self.assertFalse(result['mp4']['completed'])
        self.assertEqual(result['mp4Hardware']['lastState'],'complete')
        self.assertTrue(result['mp4Hardware']['completed'])

if __name__=='__main__':unittest.main()
