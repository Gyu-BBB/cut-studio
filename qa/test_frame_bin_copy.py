"""Fixed data/transaction contracts; no native renderer or browser execution."""
import hashlib
import struct
import tempfile
import unittest
from pathlib import Path
import zlib

import frame_bin_copy as capture
import srgb_still


def profile():
    # Minimal synthetic header used only to test the bounded PNG grammar.
    # Never treated as a real operating-system color profile.
    p=bytearray(152)
    struct.pack_into('>I',p,0,len(p))
    p[8]=4
    p[12:20]=b'mntrRGB '
    p[36:40]=b'acsp'
    struct.pack_into('>I4sII',p,128,1,b'test',144,8)
    return bytes(p)


class FrameBinCopyContracts(unittest.TestCase):
    def test_png(self):
        icc=profile()
        pixels=bytes((30,40,50,255,0,0,0,0,240,20,90,127,0,0,0,0))
        data=srgb_still._encode(pixels,2,2,4,icc)
        self.assertEqual(capture.png_profile(data,2,2,icc),hashlib.sha256(data).hexdigest())
        extra=data[:-12]+srgb_still._chunk(b'tEXt',b'author\x00secret')+data[-12:]
        for item,w,h,expected in ((extra,2,2,icc),(data,1,2,icc),(data,2,2,bytes(152)),
                                  (data+b'garbage',2,2,icc),(data[:-1],2,2,icc)):
            with self.subTest(item=len(item),w=w),self.assertRaises(ValueError):
                capture.png_profile(item,w,h,expected)

    def test_links(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            src1,src2= root/'one',root/'two'
            out1,out2=root/'output_one',root/'output_two'
            src1.write_bytes(b'A')
            src2.write_bytes(b'B')
            out2.write_bytes(b'prior')
            with self.assertRaises(FileExistsError):
                capture.publish(((src1,out1),(src2,out2)))
            self.assertFalse(out1.exists())
            self.assertEqual(out2.read_bytes(),b'prior')
            self.assertEqual(src1.read_bytes(),b'A')
            out2.unlink()
            capture.publish(((src1,out1),(src2,out2)))
            self.assertEqual(out1.read_bytes(),b'A')
            self.assertEqual(out2.read_bytes(),b'B')

    def test_read(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            source=root/'source'
            source.write_bytes(b'123')
            self.assertEqual(capture.read_exact(source,3),b'123')
            alias=root/'alias'
            alias.symlink_to(source)
            with self.assertRaises(OSError):
                capture.read_exact(alias,3)
            with self.assertRaises(ValueError):
                capture.read_exact(source,2)

    def test_request_refused_before_io(self):
        bad=[None,{}, {'project':{},'frame':True}, {'project':{'id':'../bad','version':1},'frame':0},
             {'project':{'id':'valid','version':2},'frame':0},
             {'project':{'id':'valid','version':1,'stillWorkingColor':'srgb-linear-16'},'frame':0}]
        for req in bad:
            with self.subTest(req=req),self.assertRaises(ValueError):
                capture.capture(req,None,None,None,None,None,None,None,None)

    def test_snapshot_transaction(self):
        from unittest.mock import patch
        import json
        import threading
        icc=profile()
        pixels=bytes((15,25,35,255,0,0,0,0,120,20,90,127,0,0,0,0))
        png=srgb_still._encode(pixels,2,2,4,icc)
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            media,projects=root/'media',root/'projects'
            media.mkdir();projects.mkdir()
            source=media/'asset0.png'
            source.write_bytes(png)
            record={'id':'asset0','name':'original.png','type':'image','hasAudio':False,
                    'width':2,'height':2,'url':'/media/asset0'}
            graph={'version':1,'id':'saved','name':'Original','width':2,'height':2,
                   'assets':[record],'tracks':[{'id':'t'}],'clips':[],'markers':[0],'exportRange':{}}
            saved=projects/'saved.cutstudio.json'
            def write(path,data):
                path.write_text(json.dumps(data),encoding='utf-8')
            write(saved,graph)
            before=saved.read_bytes()
            def read_asset(ident):
                self.assertEqual(ident,'asset0')
                return dict(record,filename=source.name),source
            def validate(data,**kwargs):
                return data
            def store(src,ident,label,*,media_dir,**kwargs):
                self.assertTrue(kwargs['private_png_import'])
                asset={'id':ident,'name':label,'type':'image','hasAudio':False,
                       'width':2,'height':2,'url':'/media/'+ident}
                (media_dir/(ident+'.png')).write_bytes(src.read_bytes())
                write(media_dir/(ident+'.json'),dict(asset,filename=ident+'.png'))
                return asset
            def compose(data,index,reader,*args,**kw):
                self.assertEqual(data,graph)
                self.assertTrue(kw['transparent'])
                _,private=reader('asset0')
                self.assertNotEqual(private,source)
                self.assertEqual(private.read_bytes(),png)
                return png
            def invoke():
                return capture.capture({'project':graph,'frame':0},projects,media,
                    validate,read_asset,store,write,threading.Lock(),None)
            with patch.object(capture.color_proof,'profile_bytes',return_value=icc), \
                 patch.object(capture.srgb_still,'plan',return_value=(2,2,[('asset0',0,0)])), \
                 patch.object(capture.srgb_still,'compose',side_effect=compose):
                result=invoke()
            self.assertTrue(result['copyOnly'])
            self.assertEqual(saved.read_bytes(),before)
            self.assertEqual(source.read_bytes(),png)
            new=result['project']
            self.assertNotEqual(new['id'],graph['id'])
            self.assertEqual({k:v for k,v in new.items() if k not in ('id','name','assets')},
                             {k:v for k,v in graph.items() if k not in ('id','name','assets')})
            self.assertEqual(new['assets'][:-1],graph['assets'])
            self.assertEqual(json.loads((projects/(new['id']+'.cutstudio.json')).read_text()),new)
            self.assertEqual((media/(result['asset']['id']+'.png')).read_bytes(),png)
            inventory={p.name for p in media.iterdir()},{p.name for p in projects.iterdir()}
            def stale(*args,**kwargs):
                saved.write_bytes(before+b' ')
                return png
            with patch.object(capture.color_proof,'profile_bytes',return_value=icc), \
                 patch.object(capture.srgb_still,'plan',return_value=(2,2,[('asset0',0,0)])), \
                 patch.object(capture.srgb_still,'compose',side_effect=stale), \
                 self.assertRaises(ValueError):
                invoke()
            self.assertEqual(({p.name for p in media.iterdir()},{p.name for p in projects.iterdir()}),inventory)
            self.assertEqual(source.read_bytes(),png)
            self.assertEqual(saved.read_bytes(),before+b' ')
