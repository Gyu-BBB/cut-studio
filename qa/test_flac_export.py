"""Prepared fixed FLAC profile and independent STREAMINFO fixture tests."""
import unittest
from unittest.mock import patch
import hardware_diagnostics as hw
import flac_export as f

def header(rate=48000,channels=2,bits=24,total=9600):
    packed=(rate<<44)|((channels-1)<<41)|((bits-1)<<36)|total
    return b'fLaC\x00\x00\x00\x22'+b'\x10\x00\x10\x00'+b'\x00'*6+packed.to_bytes(8,'big')+b'\x01'*16

class FLAC(unittest.TestCase):
    def test_clock_exact(self):
        for fps in (24,25,30,50,60):
            self.assertEqual(f.expected_samples(fps,fps),48000)
            self.assertEqual(f.expected_samples(1,fps),48000//fps)
            self.assertEqual(f.expected_samples(fps*1800,fps),86400000)
        for ticks,fps in ((0,24),(True,24),(1,29),(24,24.0),(24*1800+1,24)):
            with self.assertRaises(ValueError):f.expected_samples(ticks,fps)
    def test_header_exact_and_refusal(self):
        good=header();self.assertEqual(len(good),42);f.verify_streaminfo(good,9600)
        for bad in (good[:-1],b'xxxx'+good[4:],good[:4]+b'\x01'+good[5:],
                    good[:7]+b'\x21'+good[8:],header(rate=44100),header(channels=1),
                    header(bits=16),header(bits=32),header(total=9599),header(total=0)):
            with self.assertRaises(ValueError):f.verify_streaminfo(bad,9600)
    def test_fixed_profile_no_video_or_dynamic_options(self):
        self.assertEqual(f.CODEC,('-vn','-c:a','flac','-sample_fmt','s32','-bits_per_raw_sample','24','-ar','48000','-ac','2','-compression_level','5','-f','flac'))
        import server
        self.assertEqual(server.EXPORT_PROFILES[f.PRESET],('.flac',None,f.CODEC))
        self.assertEqual(server.EXPORT_PROFILES[server.WAV_EXPORT],('.wav',None,('-vn','-c:a','pcm_s24le','-ar','48000','-ac','2','-f','wav')))
        self.assertEqual(server.HANDLED_MIME['.flac'],'audio/flac')
    def test_audio_encoder_table_and_diagnostics_independent(self):
        table='Encoders:\n V..... = Video\n A..... = Audio\n V....D libx264  H.264\n A..... flac  FLAC\n'
        self.assertEqual(hw.parse_build(table),{'libx264'})
        self.assertEqual(hw.parse_audio_build(table),{'flac'})
        for bad in ('Encoders:\n V..... flac  fake\n','Encoders:\n A.... flac  malformed\n',
                    'Encoders:\n A????? flac  malformed\n','Encoders:\n A..... flac\n',
                    'A..... flac  outside\nEncoders:\n','Encoders:\n A..... flac_fake  other\n'):
            self.assertNotIn('flac',hw.parse_audio_build(bad) or ())
        for bad in ('A..... flac  missing header\n','Encoders:\nEncoders:\n A..... flac  duplicate header\n'):
            self.assertIsNone(hw.parse_audio_build(bad))
        profiles={f.PRESET:('.flac',None,f.CODEC),'mp4':('.mp4',None,('-c:v','libx264'))}
        with patch.object(hw,'build_encoders',return_value={'libx264'}),patch.object(hw,'build_audio_encoders',return_value={'flac'}):
            report=hw.report('unused',profiles,[])['profiles']
            self.assertEqual(report[f.PRESET]['build'],'listed');self.assertEqual(report['mp4']['build'],'listed')
        with patch.object(hw,'build_encoders',return_value={'libx264','flac'}),patch.object(hw,'build_audio_encoders',return_value=set()):
            report=hw.report('unused',profiles,[])['profiles']
            self.assertEqual(report[f.PRESET]['build'],'not-listed');self.assertEqual(report['mp4']['build'],'listed')
if __name__=='__main__':unittest.main()
