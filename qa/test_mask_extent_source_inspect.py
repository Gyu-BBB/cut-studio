"""Independent synthetic protected registration source metadata and rejection."""
from hashlib import sha256
from pathlib import Path
import subprocess,tempfile,unittest
from native_tone import encode
from mask_extent_render import inspect_source,FFMPEG
class MaskExtentSourceInspect(unittest.TestCase):
    def test_png_metadata_and_pinned_bytes(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'proof.png';body=encode(32,24,None,b'\x20\x40\x80\xff'*(32*24));path.write_bytes(body)
            result=inspect_source(path,source_sha256=sha256(body).hexdigest())
            self.assertEqual(result,dict(type='image',width=32,height=24,hasAudio=False,duration=2.0))
            self.assertEqual(path.read_bytes(),body)
            with self.assertRaises(ValueError):inspect_source(path,source_sha256='0'*64)
            path.write_bytes(encode(33,24,None,b'\xff'*33*24*4))
            with self.assertRaises(ValueError):inspect_source(path)
            path.write_bytes(b'not-png')
            with self.assertRaises(ValueError):inspect_source(path)
    def test_silent_exact_clock_and_negatives(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            for name,rate,audio in [('valid',30,False),('wrong-rate',25,False),('audio',30,True)]:
                path=root/(name+'.mp4')
                args=[FFMPEG,'-v','error','-f','lavfi','-i',f'color=red:size=32x24:rate={rate}:duration=0.2']
                if audio:args+=['-f','lavfi','-i','sine=frequency=440:duration=0.2','-c:a','aac']
                args+=['-c:v','libx264','-pix_fmt','yuv420p','-threads','1',str(path)]
                subprocess.run(args,check=True,timeout=8)
                body=path.read_bytes()
                if name=='valid':
                    result=inspect_source(path,source_sha256=sha256(body).hexdigest())
                    self.assertEqual(result,dict(type='video',width=32,height=24,hasAudio=False,duration=.2,reverseSource=dict(fps=30,frames=6)))
                else:
                    with self.assertRaises(ValueError):inspect_source(path)
                self.assertEqual(path.read_bytes(),body)
if __name__=='__main__':unittest.main()
