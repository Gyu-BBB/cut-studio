"""Runs the chunk command of audio_scrub.py on tiny generated files and finds the impulses."""
import array, shutil, subprocess, sys, tempfile, wave
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import audio_scrub

FFMPEG=shutil.which('ffmpeg')
RATE=audio_scrub.RATE
TIMES=(.1,.7,1.5,2.3,3.9,4.05,5.2,6.4,7.95,8.6)


def impulses(path,part):
    pcm=array.array('h',audio_scrub.chunk(FFMPEG,[],path,part))
    assert len(pcm)*2==audio_scrub.SIZE
    found=[];last=-RATE
    for n,value in enumerate(pcm[::2]):
        if abs(value)>6000:
            if n-last>RATE//20:found.append(part*audio_scrub.PART+n/RATE)
            last=n
    return found


with tempfile.TemporaryDirectory() as folder:
    plain,aac,late=[Path(folder)/name for name in ('a.wav','a.m4a','late.mkv')]
    pcm=array.array('h',bytes(9*RATE*2))
    for t in TIMES:
        for n in range(20):pcm[round(t*RATE)+n]=30000
    with wave.open(str(plain),'wb') as out:
        out.setnchannels(1);out.setsampwidth(2);out.setframerate(RATE);out.writeframes(pcm.tobytes())
    # The second file starts its sound half a second after its picture.
    subprocess.run([FFMPEG,'-v','error','-i',str(plain),'-f','lavfi','-i','color=s=16x16:r=5:d=9',
                    '-map','0:a','-c:a','aac','-b:a','192k',str(aac),
                    '-map','1:v','-map','0:a','-af','atrim=start=0.5','-c:v','mpeg4','-c:a','pcm_s16le',str(late)],check=True)
    for path,first,parts in ((plain,0,(0,1,2)),(aac,0,(0,1)),(late,.5,(0,))):
        for part in parts:
            start=part*audio_scrub.PART
            wanted=[t for t in TIMES if max(first,start)<=t<start+audio_scrub.PART+audio_scrub.TAIL]
            found=impulses(path,part)
            assert len(found)==len(wanted) and all(abs(a-b)<.002 for a,b in zip(found,wanted)),(path.name,part,found,wanted)
    assert audio_scrub.chunk(FFMPEG,[],plain,0) is audio_scrub.chunk(FFMPEG,[],plain,0)
    try:audio_scrub.chunk(FFMPEG,[],Path(__file__),0)
    except ValueError:pass
    else:raise AssertionError('a file without sound must be refused')
print('PASS audio scrub chunks: impulses stay within 2 ms in WAV, AAC and a late stream')
