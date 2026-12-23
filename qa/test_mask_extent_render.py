import hashlib
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest
from zipfile import ZipFile

from native_tone import encode,decode
from mask_extent_render import render,render_frame,preview_frame,FFMPEG

W,H=32,24
SIZES=((8,18),(16,12),(24,6))
def fixture(kind='image',shape='rectangle'):
    doc=dict(schema='cut-studio.mask-extent.v1',version=1,id='extent-test',assetId='asset',width=W,height=H,fps=30,
        sourceInFrame=0 if kind=='image' else 2,durationFrames=3,shape=shape,
        keys=[dict(t=0,x=.5,y=.5,width=.25,height=.75),dict(t=2,x=.5,y=.5,width=.75,height=.25)])
    asset=dict(id='asset',type=kind,width=W,height=H,hasAudio=False,duration=5 if kind=='image' else 8/30)
    if kind=='video':asset['reverseSource']=dict(fps=30,frames=8)
    return doc,asset

def oracle(source,frame,shape):
    # Independent integer doubled-pixel-center coverage, not renderer.sample().
    w,h=SIZES[frame];result=bytearray(len(source))
    for y in range(H):
        for x in range(W):
            dx=2*x+1-W;dy=2*y+1-H
            inside=abs(dx)<=w and abs(dy)<=h if shape=='rectangle' else dx*dx*h*h+dy*dy*w*w<=w*w*h*h
            if inside:
                i=(y*W+x)*4;result[i:i+4]=source[i:i+4]
    return bytes(result)

class MaskExtentRender(unittest.TestCase):
    def test_static_rectangle_and_ellipse_exact_rgba_archive(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);source=root/'source.png'
            rgba=bytes(v for y in range(H) for x in range(W) for v in (x*7,y*10,(x+y)*4,(x*13+y*17)%256))
            original=encode(W,H,b'\x00',rgba);source.write_bytes(original)
            digest=hashlib.sha256(original).hexdigest()
            for shape in ('rectangle','ellipse'):
                doc,asset=fixture(shape=shape);output=root/(shape+'.zip')
                receipt=render(doc,asset,source,output,source_sha256=digest)
                self.assertEqual(receipt,dict(width=W,height=H,frameCount=3,fps=30,sourceInFrame=0,format='pngSequence',sizeBytes=output.stat().st_size))
                self.assertEqual(stat.S_IMODE(output.stat().st_mode),0o600)
                with ZipFile(output) as archive:
                    self.assertEqual(archive.namelist(),[f'frame_{i:08d}.png' for i in range(3)])
                    for i,name in enumerate(archive.namelist()):
                        png=archive.read(name);self.assertEqual(decode(png)[3],oracle(rgba,i,shape))
                        self.assertEqual(render_frame(doc,asset,source,i),png)
                        self.assertEqual(decode(preview_frame(doc,asset,source,i))[3],rgba)
                before=output.read_bytes()
                with self.assertRaises(ValueError):render(doc,asset,source,output)
                self.assertEqual(output.read_bytes(),before)
            self.assertEqual(source.read_bytes(),original)
            with self.assertRaises(ValueError):render_frame(doc,asset,source,0,source_sha256='0'*64)
            with self.assertRaises(ValueError):render_frame(doc,asset,source,True)
            link=root/'link.png';link.symlink_to(source)
            with self.assertRaises(ValueError):render_frame(doc,asset,link,0)
            self.assertFalse((root/'bad.zip').exists())
    def test_video_selected_source_clock_rectangle_and_ellipse(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);source=root/'video.mp4'
            rgb=bytes(v for f in range(8) for y in range(H) for x in range(W) for v in (f*30,x*7,y*10))
            subprocess.run([FFMPEG,'-v','error','-nostdin','-f','rawvideo','-pixel_format','rgb24','-video_size',f'{W}x{H}',
                '-framerate','30','-i','pipe:0','-threads','1','-c:v','libx264','-preset','ultrafast','-pix_fmt','yuv420p',
                '-frames:v','8','-movflags','+faststart',str(source)],input=rgb,check=True,timeout=8)
            original=source.read_bytes()
            decoded=subprocess.check_output([FFMPEG,'-v','error','-threads','1','-i',str(source),'-threads','1','-pix_fmt','rgba','-f','rawvideo','pipe:1'],timeout=8)
            stride=W*H*4;self.assertEqual(len(decoded),8*stride)
            for shape in ('rectangle','ellipse'):
                doc,asset=fixture('video',shape);output=root/(shape+'.zip')
                render(doc,asset,source,output)
                with ZipFile(output) as archive:
                    for i,name in enumerate(archive.namelist()):
                        source_rgba=decoded[(i+2)*stride:(i+3)*stride]
                        self.assertEqual(decode(archive.read(name))[3],oracle(source_rgba,i,shape))
                        self.assertEqual(decode(render_frame(doc,asset,source,i))[3],oracle(source_rgba,i,shape))
                        self.assertEqual(decode(preview_frame(doc,asset,source,i))[3],source_rgba)
            asset['reverseSource']['frames']=7;asset['duration']=7/30
            with self.assertRaises(ValueError):render_frame(doc,asset,source,0)
            self.assertEqual(source.read_bytes(),original)
