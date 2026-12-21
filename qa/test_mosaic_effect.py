"""Check alpha replacement and untouched ROI surroundings on FFmpeg raw pixels."""
from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import mosaic_effect

class MosaicTests(unittest.TestCase):
    def test_rgba_regions(self):
        w,h=128,80
        raw=bytes(v for y in range(h) for x in range(w) for v in (x*2,y*3,(x+y)%256,(x+y*7)%255))
        front={'mosaicSize':20,'mosaicLeft':13,'mosaicTop':25,'mosaicWidth':58,'mosaicHeight':50}
        for fx in (front,front|{'mosaicLeft':0,'mosaicTop':0,'mosaicWidth':100,'mosaicHeight':100},
                   front|{'mosaicLeft':95,'mosaicTop':95,'mosaicWidth':100,'mosaicHeight':100}):
            with self.subTest(fx=fx):
                x,y,r,b,cols,rows=mosaic_effect.geometry(fx,w,h)
                parts,out=mosaic_effect.filters('0:v','qa',fx,w,h)
                got=subprocess.check_output(['ffmpeg','-v','error','-f','rawvideo','-pix_fmt','rgba','-s',f'{w}x{h}',
                    '-i','-','-filter_complex',';'.join(parts),'-map',f'[{out}]','-frames:v','1',
                    '-pix_fmt','rgba','-f','rawvideo','-'],input=raw)
                self.assertEqual(len(got),len(raw))
                self.assertTrue(all(got[(j*w+i)*4:(j*w+i)*4+4]==raw[(j*w+i)*4:(j*w+i)*4+4]
                    for j in range(h) for i in range(w) if not (y<=j<b and x<=i<r)))
                colors={got[(j*w+i)*4:(j*w+i)*4+4] for j in range(y,b) for i in range(x,r)}
                self.assertEqual(len(colors),cols*rows)
                self.assertTrue(any(c[3] not in (0,255) for c in colors))
                if r-x>=10 and b-y>=10:
                    self.assertNotEqual(got[(y*w+x)*4:(y*w+x)*4+4],raw[(y*w+x)*4:(y*w+x)*4+4])

if __name__=='__main__': unittest.main()
