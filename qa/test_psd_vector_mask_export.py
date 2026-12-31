"""Fixed synthetic source-only acceptance tests for XCH-10 bounded writer."""
import copy
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import threading
import unittest
from unittest.mock import patch
from contextlib import contextmanager
import zlib

import psd_vector_mask_export as prod

W,H=1280,720
PIXELS=W*H
U=1<<24
BOUNDS=(U//4,U//4,U*3//4,U*3//4)
PIXEL_BOUNDS=(320,180,960,540)


def graph():
    return {'version':1,'id':'p','name':'Local title','width':W,'height':H,'fps':30,
            'tracks':[{'id':'v1','name':'Vector','type':'visual','muted':False}],
            'assets':[{'id':'a'}],
            'clips':[{'id':'c','trackId':'v1','assetId':'a','kind':'image','start':0,'duration':1,'sourceIn':0,
                      'maskShape':'rectangle','maskX':.5,'maskY':.5,'maskWidth':.5,'maskHeight':.5,
                      'maskInvert':False,'maskFeather':0}]}


def raster():
    black=bytes(W*4)
    # Distinct colors across rows and two spatial regions; no hidden data.
    inside=b''.join(bytes((11+y%31,73,201,255))*320+bytes((19,231,y%89,255))*320 for y in range(180,540))
    return black*180+b''.join(bytes(320*4)+inside[y*640*4:(y+1)*640*4]+bytes(320*4) for y in range(360))+black*180


def chunk(tag,data):
    return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data))


def unfiltered_png(rgba):
    stream=b''.join(b'\0'+rgba[y*W*4:(y+1)*W*4] for y in range(H))
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',W,H,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(stream))+chunk(b'IEND',b'')


def json_bytes(obj):return json.dumps(obj,ensure_ascii=False).encode()


@contextmanager
def registered():
    # The future guarded runner must permit writes only in its owned scratch.
    # This test creates only synthetic data, never real project/media files.
    with tempfile.TemporaryDirectory(prefix='vector-mask-registry-') as td:
        root=Path(td).resolve();projects=root/'projects';media=root/'media'
        projects.mkdir(mode=0o700);media.mkdir(mode=0o700)
        p=graph()
        public={'id':'a','name':'Synthetic rectangle.png','type':'image','duration':5.0,'width':W,'height':H,
                'hasAudio':False,'url':'/media/a','sourceColor':{'pix_fmt':'rgba'}}
        p['assets']=[public]
        saved=projects/'p.cutstudio.json';meta=media/'a.json';source=media/'a.png'
        saved.write_bytes(json_bytes(p));meta.write_bytes(json_bytes(public|{'filename':'a.png'}))
        source.write_bytes(unfiltered_png(raster()))
        yield p,projects,media,saved,meta,source


def replace_same(path):
    data=path.read_bytes();other=path.with_suffix('.new')
    other.write_bytes(data);other.replace(path)


class VectorMaskExport(unittest.TestCase):
    def test_independent_wire_and_exact_existing_import(self):
        rgba=raster();data=prod.write(rgba,BOUNDS)
        off=0
        def read(fmt):
            nonlocal off
            f=struct.Struct('>'+fmt);result=f.unpack_from(data,off);off+=f.size;return result
        self.assertEqual(read('4sH6sHIIHH'),(b'8BPS',1,bytes(6),3,H,W,8,3))
        self.assertEqual(read('II'),(0,0));layers_length=read('I')[0];layers_end=off+layers_length
        info_length=read('I')[0];info_end=off+info_length
        self.assertEqual(read('hiiiiH'),(1,0,0,H,W,4))
        self.assertEqual([read('hI') for _ in range(4)],[(k,PIXELS+2) for k in (0,1,2,-1)])
        self.assertEqual(read('4s4sBBBB'),(b'8BIM',b'norm',255,0,0,0))
        extra_length=read('I')[0];extra_end=off+extra_length
        self.assertEqual(read('II'),(0,0))
        name_length=read('B')[0];self.assertEqual(data[off:off+name_length],b'Vector rectangle')
        off+=name_length;pad=(-(name_length+1))%4
        self.assertEqual(data[off:off+pad],bytes(pad));off+=pad
        self.assertEqual(read('4s4sI'),(b'8BIM',b'vmsk',190))
        self.assertEqual(read('II'),(3,0));self.assertEqual(read('H24s'),(6,bytes(24)))
        self.assertEqual(read('HH22s'),(8,0,bytes(22)));self.assertEqual(read('HH22s'),(0,4,bytes(22)))
        for x,y in ((U//4,U//4),(3*U//4,U//4),(3*U//4,3*U//4),(U//4,3*U//4)):
            self.assertEqual(read('H6i'),(2,y,x,y,x,y,x))
        self.assertEqual(off,extra_end)
        for k in range(4):
            self.assertEqual(read('H'),(0,));self.assertEqual(data[off:off+PIXELS],rgba[k::4]);off+=PIXELS
        self.assertIn(info_end-off,(0,1));self.assertEqual(data[off:info_end],bytes(info_end-off));off=info_end
        self.assertEqual(read('I'),(0,));self.assertEqual(off,layers_end)
        self.assertEqual(read('H'),(0,));self.assertEqual(data[off:],b''.join(rgba[k::4] for k in range(3)))
        from psd_vector_rectangle import read_native
        rows=read_native(data,(W,H));self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['nativeMask'],{'maskShape':'rectangle','maskX':.5,'maskY':.5,'maskWidth':.5,'maskHeight':.5,'maskFeather':0,'maskInvert':False})
        for k,channel in enumerate((0,1,2,-1)):self.assertEqual(rows[0]['planes'][channel],rgba[k::4])
        self.assertEqual(prod.write(rgba,BOUNDS),data)

    def test_graph_and_hidden_samples_refused(self):
        self.assertEqual(prod.plan(graph(),0),('a',BOUNDS,0,30,0,30))
        for key,value in (('maskInvert',True),('maskFeather',1),('maskX',.501),('maskWidth',.2),('opacity',.9),
                          ('maskCompound',{}),('effectThatWouldBeDropped',True),('scale',1.01),('sourceIn',1)):
            g=graph();g['clips'][0][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):prod.plan(g,0)
        for project in ({'version':3},{'trackAdjustment':{}},{'projectNotes':[]},{'markers':[{}]}):
            with self.subTest(project=project),self.assertRaises(ValueError):prod.plan(graph()|project,0)
        for index in (True,-1,30,1.0):
            with self.subTest(index=index),self.assertRaises(ValueError):prod.plan(graph(),index)
        rgba=raster()
        for pos in (0,3,(180*W+320)*4+3):
            changed=bytearray(rgba);changed[pos]^=1
            with self.subTest(pos=pos),self.assertRaises(ValueError):prod.write(bytes(changed),BOUNDS)

    def test_png_exact_and_refusal(self):
        rgba=raster();source=unfiltered_png(rgba)
        self.assertEqual(prod.decode_png(source),rgba)
        malformed=(source+b'extra',source[:-2],source[:33]+chunk(b'iCCP',b'not allowed')+source[33:],
                   source[:33]+chunk(b'IDAT',zlib.compress(b'\0'*(W*4+1)*H+b'\0'))+chunk(b'IEND',b''))
        for data in malformed:
            with self.subTest(length=len(data)),self.assertRaises(ValueError):prod.decode_png(data)

    def test_preview_confirm_actual_synthetic_descriptor_capture(self):
        """Actual bounded project, metadata and source reads, mock validator only."""
        with registered() as (p,projects,media,saved,meta,source):
            raw={'project':p,'frame':0};before=copy.deepcopy(raw)
            files={f:f.read_bytes() for f in (saved,meta,source)};lock=threading.Lock();calls=[]
            def validate(q,*,isolated_assets):
                self.assertEqual(q,p)
                self.assertEqual(isolated_assets,{'a':(p['assets'][0],source)})
                calls.append(True);return copy.deepcopy(q)
            proof=prod.prepare(json_bytes(raw),projects,media,validate,lock)
            self.assertEqual(set(proof),{'digest','width','height','bounds','byteLength','sourceVerified','projectWritten','photoshopHostVerified'})
            self.assertEqual(proof['bounds'],list(PIXEL_BOUNDS));self.assertFalse(proof['projectWritten']);self.assertFalse(proof['photoshopHostVerified'])
            self.assertEqual(calls,[True])
            confirm=raw|{'digest':proof['digest'],'acknowledged':True}
            out=prod.prepare(json_bytes(confirm),projects,media,validate,lock,confirmed=True)
            self.assertEqual(len(out),proof['byteLength']);self.assertEqual(out,prod.write(raster(),BOUNDS))
            from psd_vector_rectangle import read_native
            self.assertEqual(read_native(out,(W,H))[0]['planes'][-1],raster()[3::4])
            self.assertEqual(raw,before);self.assertEqual({f:f.read_bytes() for f in files},files)
            self.assertEqual(set(projects.iterdir()),{saved});self.assertEqual(set(media.iterdir()),{meta,source})
            self.assertFalse(lock.locked())

    def test_saved_registry_binding_and_refusal_before_validation(self):
        with registered() as (p,projects,media,saved,meta,source):
            raw={'project':p,'frame':0};lock=threading.Lock();calls=[]
            validate=lambda q,**kwargs:(calls.append(True),copy.deepcopy(q))[1]
            def refuse(req=raw,*,confirm=False):
                with self.assertRaises((ValueError,OSError)):
                    prod.prepare(json_bytes(req),projects,media,validate,lock,confirmed=confirm)
                self.assertFalse(lock.locked())
            # Source writer never reached for these read/identity refusals.
            with patch.object(prod,'write',side_effect=AssertionError('unexpected writer')):
                with patch.object(prod,'captured',wraps=prod.captured) as captured:
                    refuse(raw|{'project':p|{'name':'Stale draft'}})
                    self.assertEqual([call.args[1] for call in captured.call_args_list],['p.cutstudio.json'])
                refuse(raw|{'project':p|{'projectNotes':[]}})
                original=saved.read_bytes()
                saved.unlink();refuse();saved.write_bytes(original)
                saved.write_bytes(b' '+original+b'x');refuse();saved.write_bytes(original)
                saved.write_bytes(json_bytes(p|{'name':'Different saved revision'}));refuse();saved.write_bytes(original)
                saved.write_bytes(b'{"id":"p","id":"p"}');refuse();saved.write_bytes(original)
                # Exact saved public metadata is mandatory, not merely an ID match.
                original=meta.read_bytes();wrong=json.loads(original);wrong['name']='Other PNG'
                meta.write_bytes(json_bytes(wrong));refuse();meta.write_bytes(original)
                meta.write_bytes(b'{"id":"a","id":"a"}');refuse();meta.write_bytes(original)
                self.assertFalse(calls)
                for path,limit in ((saved,prod.MAX_PROJECT),(meta,prod.MAX_META),(source,prod.MAX_PNG)):
                    data=path.read_bytes();path.write_bytes(bytes(limit+1));refuse();path.write_bytes(data)
                    # Symlink target is another owned synthetic path.
                    other=path.with_suffix('.other');path.rename(other);path.symlink_to(other)
                    refuse();path.unlink();other.rename(path)
                    mode=path.stat().st_mode&0o777;path.chmod(mode|0o022);refuse();path.chmod(mode)
                    os.link(path,other);refuse();other.unlink()
                media_link=media.parent/'media-link';media_link.symlink_to(media,target_is_directory=True)
                with self.assertRaises((ValueError,OSError)):
                    prod.prepare(json_bytes(raw),projects,media_link,validate,lock)
                media_link.unlink()
            def wrong(q,*,isolated_assets):
                q=copy.deepcopy(q);q['name']='Changed by validator';return q
            with self.assertRaises(ValueError):prod.prepare(json_bytes(raw),projects,media,wrong,lock)
            with lock:
                with self.assertRaises(ValueError):prod.prepare(json_bytes(raw),projects,media,validate,lock)
            self.assertFalse(lock.locked())

    def test_digest_and_mid_capture_recheck(self):
        with registered() as (p,projects,media,saved,meta,source):
            raw={'project':p,'frame':0};lock=threading.Lock()
            validate=lambda q,**kwargs:copy.deepcopy(q)
            # Capture uses real descriptor and exact PNG checks. Stub only
            # the already-covered writer to keep multiple invalidations small.
            with patch.object(prod,'write',return_value=b'fixed synthetic writer receipt'):
                for path in (saved,meta,source):
                    proof=prod.prepare(json_bytes(raw),projects,media,validate,lock)
                    confirm=raw|{'digest':proof['digest'],'acknowledged':True}
                    for changes in ({'digest':'0'*64},{'acknowledged':False},{'frame':1},{'project':p|{'name':'Changed'}}):
                        with self.subTest(changes=changes),self.assertRaises(ValueError):
                            prod.prepare(json_bytes(confirm|changes),projects,media,validate,lock,confirmed=True)
                    # Same bytes with new inode is nevertheless stale.
                    replace_same(path)
                    with self.assertRaises(ValueError):
                        prod.prepare(json_bytes(confirm),projects,media,validate,lock,confirmed=True)
            for path in (saved,meta,source):
                def changed(*_):
                    replace_same(path);return b'fixed synthetic writer receipt'
                with patch.object(prod,'write',side_effect=changed),self.assertRaises(ValueError):
                    prod.prepare(json_bytes(raw),projects,media,validate,lock)
                self.assertFalse(lock.locked())


if __name__=='__main__':unittest.main()
