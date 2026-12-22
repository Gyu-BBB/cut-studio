"""Real MP4 regression: ordinary 1x video is visible on its first frame."""
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import server


class FrameBoundaryTests(unittest.TestCase):
    def test_ordinary_video_first_last_and_audio(self):
        if not Path(server.FFMPEG).is_file():
            self.skipTest('FFmpeg unavailable')
        def ff(*args):
            return subprocess.check_output([server.FFMPEG, '-v', 'error', '-nostdin', '-xerror', *map(str,args)], timeout=45)

        with tempfile.TemporaryDirectory(prefix='cut-frame-boundaries-') as temp:
            dst=Path(temp)
            for fps in (24,25,30,50,60):
                with self.subTest(fps=fps), patch.multiple(server,MEDIA=dst,EXPORTS=dst):
                    assets=[]
                    for name,color,tone in [('a','red',420),('b','blue',810)]:
                        file=dst/f'{name}-{fps}.mp4'
                        ff('-f','lavfi','-i',f'color=c={color}:s=320x180:r={fps}',
                           '-f','lavfi','-i',f'sine=f={tone}:sample_rate=48000',
                           '-af','volume=4','-t','1','-c:v','libx264','-threads','1','-preset','ultrafast','-c:a','aac',file)
                        assets.append(server.store_media(file,f'id-{name}-{fps}',file.name))
                    def clip(id_,a,start,length,source=0):
                        return dict(id=id_,kind='video',trackId='v',assetId=a['id'],start=start/fps,sourceIn=source/fps,duration=length/fps)
                    project=server.validate(dict(version=1,name='video-boundaries',width=1280,height=720,fps=fps,
                        tracks=[dict(id='v',type='visual')],assets=assets,
                        clips=[clip('red',assets[0],2,2),clip('blue',assets[1],4,3,2),clip('tail',assets[0],8,3)]))
                    token=f'vboundary-{fps}'
                    with patch.dict(server.TASKS,{token:{'state':'queued'}}):
                        server.render(project,token)
                        state=server.TASKS[token]
                        self.assertEqual(state['state'],'complete',state)
                    output=dst/state['filename']
                    actual=ff('-i',output,'-an','-vf','scale=1:1','-pix_fmt','rgb24','-f','rawvideo','-')
                    pixels=[tuple(actual[pos:pos+3]) for pos in range(0,len(actual),3)]
                    names=['r' if r>180 and r>b*2 else 'b' if b>180 and b>r*2 else '_' if max(r,g,b)<20 else '?' for r,g,b in pixels]
                    self.assertEqual(''.join(names),'__rrbbb_rrr',pixels)
                    pcm=ff('-i',output,'-vn','-ac','1','-f','s16le','-')
                    samples=struct.unpack(f'<{len(pcm)//2}h',pcm)
                    n=48000//fps
                    for where,limit,loud in [(0,90,False),(2,250,True),(3,250,True),(4,250,True),(5,250,True),(6,250,True),(7,200,False),(8,250,True),(10,250,True)]:
                        inner=samples[where*n+n//3:where*n+2*n//3]
                        rms=(sum(x*x for x in inner)/len(inner))**.5
                        self.assertGreater(rms,limit,(fps,where)) if loud else self.assertLess(rms,limit,(fps,where))


if __name__=='__main__':
    unittest.main()
