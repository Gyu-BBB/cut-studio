"""Bounded data contracts. Native renderer and browser are not exercised."""
import hashlib
import json
import stat
import struct
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import frame_bin_copy as capture
import srgb_still


def profile():
    # Minimal synthetic header only for tests of the container grammar.
    p=bytearray(152)
    struct.pack_into('>I',p,0,len(p))
    p[8]=4;p[12:20]=b'mntrRGB ';p[36:40]=b'acsp'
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

    def test_composite_pixels(self):
        icc=profile()
        a=srgb_still._encode(bytes((255,0,0,255,255,0,0,255,0,0,0,0,0,0,0,0)),2,2,4,icc)
        b=srgb_still._encode(bytes((0,255,0,127,0,0,0,0,0,0,255,255,0,0,0,0)),2,2,4,icc)
        with patch.object(capture.srgb_still,'plan',return_value=(2,2,[('a',0,0),('b',1,0)])):
            result=capture.compose_captured({},0,{'a':a,'b':b},icc)
        self.assertEqual(capture.png_raster(result,2,2,icc),
            bytes((255,0,0,255,128,127,0,255,0,0,0,0,0,0,255,255)))

    @staticmethod
    def link_fixture(uncertain=False):
        from types import SimpleNamespace
        # No actual hard links in this guarded pure suite. Simulate inode
        # identity, pre-existing path collision and unlink failure; native
        # publication behavior must be verified independently later.
        state={'sa':(1,11,b'A'),'sb':(1,12,b'B'),'sc':(1,13,b'C'),'c':(1,99,b'prior')}
        class Name:
            def __init__(self,name):self.name=name
            def lstat(self):
                if self.name not in state:raise FileNotFoundError()
                dev,ino,_=state[self.name]
                return SimpleNamespace(st_dev=dev,st_ino=ino)
            def unlink(self):
                if uncertain and self.name=='b':raise PermissionError('injected')
                if self.name not in state:raise FileNotFoundError()
                del state[self.name]
        def link(src,dst,*,follow_symlinks):
            if follow_symlinks:raise AssertionError('symlink following forbidden')
            if dst.name in state:raise FileExistsError()
            state[dst.name]=state[src.name]
        return state,Name,link

    def test_links(self):
        state,name,link=self.link_fixture()
        pairs=tuple((name('s'+v),name(v)) for v in ('a','b','c'))
        with patch.object(capture.os,'link',side_effect=link):
            with self.assertRaises(FileExistsError):capture.publish(pairs)
            self.assertNotIn('a',state);self.assertNotIn('b',state)
            self.assertEqual(state['c'][2],b'prior')
            self.assertEqual(state['sa'][2],b'A')
            del state['c']
            capture.publish(pairs)
        self.assertEqual(state['a'],state['sa'])
        self.assertEqual(state['b'],state['sb'])
        self.assertEqual(state['c'],state['sc'])

    def test_rollback_uncertain(self):
        state,name,link=self.link_fixture(uncertain=True)
        pairs=tuple((name('s'+v),name(v)) for v in ('a','b','c'))
        with patch.object(capture.os,'link',side_effect=link),self.assertRaises(capture.PublicationUncertain):
            capture.publish(pairs)
        self.assertNotIn('a',state)
        self.assertEqual(state['b'],state['sb'])
        self.assertEqual(state['c'][2],b'prior')

    def test_read(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);source=root/'source';source.write_bytes(b'123')
            self.assertEqual(capture.read_exact(source,3),b'123')
            # Pure protected fixture cannot create a hostile symlink.
            # Inject the rejected no-follow open and assert the exact flag.
            alias=root/'alias'
            with patch.object(capture.os,'open',side_effect=OSError('no-follow refused')) as refused:
                with self.assertRaises(OSError):capture.read_exact(alias,3)
                self.assertTrue(refused.call_args.args[1]&capture.os.O_NOFOLLOW)
            with self.assertRaises(ValueError):capture.read_exact(source,2)
            # Simulate permissive mode metadata without relaxing fixture permissions.
            from types import SimpleNamespace
            with patch.object(capture.os,'fstat',return_value=SimpleNamespace(st_mode=stat.S_IFREG|0o666,
                        st_nlink=1,st_uid=capture.os.geteuid(),st_size=3)):
                with self.assertRaises(ValueError):capture.read_exact(source,3)

    def test_request_and_scope(self):
        for bad in (None,{}, {'project':{},'frame':True},
                    {'project':{'id':'../bad','version':1},'frame':0}):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                capture.preview(bad,None,None,None,None)
        with self.assertRaises(ValueError):capture.decode(b'{"frame":1,"frame":2}')
        self.assertEqual(capture.canonical({'a':1.0}),capture.canonical({'a':1}))
        self.assertNotEqual(capture.canonical({'a':True}),capture.canonical({'a':1}))
        with self.assertRaises(ValueError):
            capture.scope({'version':1,'id':'valid','width':1280,'height':720,'fps':30,
                           'trackAdjustment':{},'tracks':[],'clips':[],'assets':[]})

    def test_offer_consumed(self):
        with patch.dict(capture.PENDING,clear=True),patch.dict(capture.COMPLETE,clear=True):
            op=capture.offer('digest',now=1,create=lambda:'1'*32)
            capture.consume(op,'digest',now=2)
            with self.assertRaises(ValueError):capture.consume(op,'digest',now=3)
            op=capture.offer('digest',now=4,create=lambda:'2'*32)
            with self.assertRaises(ValueError):capture.consume(op,'wrong',now=5)
            with self.assertRaises(ValueError):capture.consume(op,'digest',now=6)
            op=capture.offer('digest',now=7,create=lambda:'3'*32)
            with self.assertRaises(ValueError):capture.consume(op,'digest',now=200)

    def test_snapshot_transaction_recovery_stale(self):
        icc=profile()
        # Low-entropy synthetic source, fixed maximum matching prior pure
        # guard's 8 KiB fixture cap (no broader file allowance).
        line=b'\0'+bytes((15,25,35,255))*1280
        png=(capture.color_proof.PNG+srgb_still._chunk(b'IHDR',struct.pack('>IIBBBBB',1280,720,8,6,0,0,0))
             +srgb_still._chunk(b'iCCP',capture.psd_icc.png_profile_payload(icc))
             +srgb_still._chunk(b'IDAT',__import__('zlib').compress(line*720,9))+srgb_still._chunk(b'IEND',b''))
        self.assertLessEqual(len(png),8192)
        with tempfile.TemporaryDirectory() as name,patch.dict(capture.PENDING,clear=True),patch.dict(capture.COMPLETE,clear=True):
            root=Path(name).resolve();media,projects=root/'media',root/'projects'
            media.mkdir();projects.mkdir()
            source=media/'asset0.png';source.write_bytes(png)
            asset={'id':'asset0','name':'original.png','type':'image','hasAudio':False,'duration':5.0,
                   'width':1280,'height':720,'url':'/media/asset0'}
            graph={'version':1,'id':'saved','name':'Original','width':1280,'height':720,'fps':30,
                   'assets':[asset],'tracks':[{'id':'t','type':'visual'}],
                   'clips':[{'id':'c','kind':'image','assetId':'asset0'}],'markers':[0],'exportRange':{}}
            saved=projects/'saved.cutstudio.json'
            def write(path,data):path.write_text(json.dumps(data),encoding='utf-8')
            write(saved,graph);write(media/'asset0.json',dict(asset,filename=source.name))
            before=saved.read_bytes();lock=threading.Lock()
            def validate(data,**kwargs):return data
            def compose(data,index,captured,icc_):
                self.assertEqual(data,graph);self.assertEqual(icc_,icc)
                self.assertEqual(captured,{'asset0':png})
                return png
            def mock_publish(files):
                # Simulate successful publication bytes, not OS hardlinks.
                for src,dst in files:
                    with dst.open('xb') as f:f.write(src.read_bytes())
            selector={'project':graph,'frame':0}
            def offer():
                p=capture.preview(selector,projects,media,validate,lock)
                return dict(selector,operationId=p['operationId'],digest=p['digest'],approve=True)
            def invoke(request):
                return capture.capture(request,projects,media,validate,write,lock)
            with patch.object(capture.color_proof,'profile_bytes',return_value=icc), \
                 patch.object(capture.srgb_still,'plan',return_value=(1280,720,[('asset0',0,0)])), \
                 patch.object(capture,'compose_captured',side_effect=compose), \
                 patch.object(capture,'publish',side_effect=mock_publish):
                req=offer();result=invoke(req)
                self.assertTrue(result['copyOnly']);self.assertEqual(saved.read_bytes(),before)
                self.assertEqual(source.read_bytes(),png)
                new=result['project'];self.assertEqual(new['id'],req['operationId'])
                self.assertEqual({k:v for k,v in new.items() if k not in ('id','name','assets')},
                                 {k:v for k,v in graph.items() if k not in ('id','name','assets')})
                self.assertEqual(new['assets'][:-1],graph['assets'])
                self.assertEqual(json.loads((projects/(new['id']+'.cutstudio.json')).read_text()),new)
                self.assertEqual((media/(result['asset']['id']+'.png')).read_bytes(),png)
                self.assertEqual(capture.recover({'operationId':req['operationId'],'approve':True},projects,media),result)
                inventory={p.name for p in media.iterdir()},{p.name for p in projects.iterdir()}
                with self.assertRaises(ValueError):invoke(req)
                self.assertEqual(({p.name for p in media.iterdir()},{p.name for p in projects.iterdir()}),inventory)
                pending=offer()
                saved.write_bytes(before+b' ')
                with self.assertRaises(ValueError):invoke(pending)
                with self.assertRaises(ValueError):invoke(pending)
                self.assertEqual(({p.name for p in media.iterdir()},{p.name for p in projects.iterdir()}),inventory)
                saved.write_bytes(before)
                pending=offer()
                def stale(*args,**kwargs):
                    saved.write_bytes(before+b' ')
                    return png
                with patch.object(capture,'compose_captured',side_effect=stale),self.assertRaises(ValueError):
                    invoke(pending)
                self.assertEqual(({p.name for p in media.iterdir()},{p.name for p in projects.iterdir()}),inventory)
                self.assertEqual(saved.read_bytes(),before+b' ')
                self.assertEqual(source.read_bytes(),png)
                # Successful ledger is not a guarantee after an external edit.
                target=projects/(new['id']+'.cutstudio.json')
                target.write_bytes(target.read_bytes()+b' ')
                with self.assertRaises(ValueError):
                    capture.recover({'operationId':req['operationId'],'approve':True},projects,media)
