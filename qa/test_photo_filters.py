import os
import subprocess
import unittest

from photo_filters import filters


class PhotoFilterTest(unittest.TestCase):
    def test_ffmpeg_grayscale_and_emboss(self):
        ff=os.environ.get('FFMPEG','/opt/homebrew/bin/ffmpeg')
        width=height=8
        # Red gradient in +X direction produces +20 diagonal red change.
        data=bytes(n for y in range(height) for x in range(width) for n in (x*10+15,30,70,255 if x!=0 else 0))
        def run(kind):
            cmd=[ff,'-v','error','-f','rawvideo','-pixel_format','rgba','-video_size','8x8','-i','-',
                 '-filter_threads','1','-vf',','.join(filters(kind)),'-frames:v','1','-f','rawvideo','-pix_fmt','rgba','-']
            result=subprocess.run(cmd,input=data,capture_output=True,check=True,timeout=8).stdout
            assert len(result)==len(data)
            q=(3*width+4)*4
            return list(result[q:q+4]),result[3]
        self.assertEqual(run('photoGray'),([38,38,38,255],0))
        self.assertEqual(run('photoEmboss'),([132,132,132,255],0))
