import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import struct, tempfile, time, unittest, wave
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from audio_wave import waveform

FFMPEG='/opt/homebrew/bin/ffmpeg'

def fixture(p):
    rate=48000
    data=bytearray()
    for i in range(rate*2):
        amp=((26000 if i%80<40 else -26000) if 18000<=i<19200 else
             (15000 if i%96<48 else -15000) if 66000<=i<67200 else 0)
        data.extend(struct.pack('<hh',amp,-amp))
    with wave.open(str(p),'wb') as stream:
        stream.setparams((2,2,rate,len(data)//4,'NONE',''))
        stream.writeframes(data)

class WaveformTests(unittest.TestCase):
    def test_silent_and_antiphase_impulses_and_trim(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'wave.wav'
            fixture(p)
            source={'hasAudio':True,'type':'audio','duration':2}
            tail=waveform(source,p,FFMPEG,['-protocol_whitelist','file','-f','wav'],{'start':['1.0'],'duration':['1.0']})
            full=waveform(source,p,FFMPEG,['-protocol_whitelist','file','-f','wav'],{'start':['0.0'],'duration':['2.0']})
            self.assertEqual(full['state'],'complete')
            loud=[i*full['step'] for i,(lo,hi) in enumerate(full['peaks']) if min(abs(lo),abs(hi))>600]
            self.assertTrue(loud and all(.367<x<.407 for x in loud), loud)
            tail_loud=[i*tail['step'] for i,(lo,hi) in enumerate(tail['peaks']) if min(abs(lo),abs(hi))>340]
            self.assertTrue(tail_loud and all(.368<x<.412 for x in tail_loud), tail_loud)
            self.assertLessEqual(len(tail['peaks']),320)
            self.assertEqual(waveform({'hasAudio':False},p,FFMPEG,[],{})['peaks'],[])
            with self.assertRaises(ValueError):waveform(source,p,FFMPEG,[],{'start':['NaN']})
            with self.assertRaises(ValueError):waveform(source,p,FFMPEG,[],{'start':['3']})
            args=dict(asset=source,path=p,ffmpeg=FFMPEG,input_args=['-protocol_whitelist','file','-f','wav'],query={'start':['0.1'],'duration':['1.5']})
            with ThreadPoolExecutor(max_workers=6) as pool:
                jobs=list(pool.map(lambda _:waveform(**args),range(6)))
            self.assertTrue(all(job is jobs[0] for job in jobs))
            self.assertIs(waveform(**args), jobs[0])

if __name__=='__main__':unittest.main()
