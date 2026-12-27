"""Prepared bounded PCM fixture tests, no FFmpeg or media playback."""
import struct,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import stereo_wave as s

def pcm_wire(rows,channels=2,rate=48000):
    raw=b''.join(struct.pack('<'+'h'*channels,*row) for row in rows)
    return struct.pack('<4sI4s4sIHHIIHH4sI',b'RIFF',36+len(raw),b'WAVE',b'fmt ',16,1,channels,rate,rate*channels*2,channels*2,16,b'data',len(raw))+raw

class Stereo(unittest.TestCase):
    def test_exact_channels_trim_and_source_unchanged(self):
        # Diagnostic signed test impulses, not music or user recordings.
        rows=[(0,0)]*960
        rows[50]=(-32768,100);rows[51]=(32767,-100)
        rows[550]=(12,-25000);rows[551]=(-12,30000)
        raw=pcm_wire(rows)
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'fixed.wav';p.write_bytes(raw)
            asset={'type':'audio','hasAudio':True,'nativeWavSamples':len(rows)}
            result=s.waveform(asset,p,{'start':['0.001'],'duration':['0.012']})
            self.assertEqual((result['state'],result['startSample'],result['sampleCount'],result['stepSamples'],result['channels']),('complete',48,576,2,['left','right']))
            expected=[]
            selected=rows[48:624]
            for i in range(0,len(selected),2):
                group=selected[i:i+2];expected.append([[min(row[c] for row in group),max(row[c] for row in group)] for c in (0,1)])
            self.assertEqual(result['peaks'],expected)
            self.assertEqual(result['peaks'][1],[[-32768,32767],[-100,100]])
            self.assertEqual(result['peaks'][251],[[-12,12],[-25000,30000]])
            self.assertEqual(p.read_bytes(),raw)
            tail=s.waveform(asset,p,{'start':['0.019'],'duration':['0.010']})
            self.assertEqual(tail['sampleCount'],48);self.assertEqual(len(tail['peaks']),48)
            invalid=({'start':['NaN'],'duration':['0.01']},{'start':['0.1'],'duration':['0.01']},
                     {'start':['0'],'duration':['10.001']},{'start':['0.0001'],'duration':['0.01']},
                     {'start':['0','0'],'duration':['0.01']},{'start':['0'],'duration':['0.01'],'extra':['1']})
            for query in invalid:
                with self.assertRaises(ValueError):s.waveform(asset,p,query)
            with patch.object(s.audio_wave,'_SLOTS') as slots:
                slots.acquire.return_value=False
                self.assertEqual(s.waveform(asset,p,{'start':['0'],'duration':['0.01']}),{'state':'busy'})
                slots.release.assert_not_called()
            for bad in (pcm_wire([(0,)]*960,1),pcm_wire(rows,2,44100),raw+b'extra'):
                p.write_bytes(bad)
                self.assertEqual(s.waveform(asset,p,{'start':['0'],'duration':['0.01']}),{'state':'unsupported'})
            p.write_bytes(raw)
            alias=p.with_name('alias.wav');alias.symlink_to(p)
            with self.assertRaises(ValueError):s.waveform(asset,alias,{'start':['0'],'duration':['0.01']})
            hard=p.with_name('hard.wav');hard.hardlink_to(p)
            with self.assertRaises(ValueError):s.waveform(asset,p,{'start':['0'],'duration':['0.01']})
            self.assertEqual(p.read_bytes(),raw)
    def test_legacy_route_and_labels_preserved(self):
        root=Path(__file__).resolve().parents[1]
        server=(root/'server.py').read_text();js=(root/'static/audio-wave.js').read_text()
        self.assertIn("if route.startswith('/api/waveform/'):",server)
        self.assertIn('audio_wave.waveform(asset,path,FFMPEG',server)
        self.assertIn("if route.startswith('/api/waveform-stereo/'):",server)
        self.assertIn("data.channels[0]==='left'&&data.channels[1]==='right'",js)
        self.assertIn("modeLabel(node,'stereo')",js)
        self.assertIn("합산 원본 파형: 스테레오 표시 불가",js)
if __name__=='__main__':unittest.main()
