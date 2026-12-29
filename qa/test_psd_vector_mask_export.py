"""Fixed synthetic source-only acceptance tests for XCH-10 bounded writer."""
import copy
import hashlib
import json
import struct
import unittest
from unittest.mock import patch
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

    def test_preview_confirm_exact_identity_and_refusal(self):
        p=graph();before=copy.deepcopy(p);rgba=raster();sha=hashlib.sha256(unfiltered_png(rgba)).hexdigest()
        calls=[]
        def registry(aid):calls.append(aid);return {},'/unused'
        validate=lambda q:copy.deepcopy(q)
        raw={'project':p,'frame':0}
        with patch.object(prod,'capture',return_value=(rgba,sha)):
            proof=prod.prepare(json_bytes(raw),validate,registry)
            self.assertEqual(set(proof),{'digest','width','height','bounds','byteLength','sourceVerified','projectWritten','photoshopHostVerified'})
            self.assertEqual(proof['bounds'],list(PIXEL_BOUNDS));self.assertFalse(proof['projectWritten']);self.assertFalse(proof['photoshopHostVerified'])
            self.assertEqual(calls,['a'])
            confirm=raw|{'digest':proof['digest'],'acknowledged':True}
            out=prod.prepare(json_bytes(confirm),validate,registry,confirmed=True)
            self.assertEqual(len(out),proof['byteLength'])
            self.assertEqual(out,prod.write(rgba,BOUNDS))
            for changes in ({'digest':'0'*64},{'acknowledged':False},{'frame':1},{'project':p|{'name':'Changed'}}):
                with self.subTest(changes=changes),self.assertRaises(ValueError):
                    prod.prepare(json_bytes(confirm|changes),validate,registry,confirmed=True)
            before_calls=len(calls)
            invalid=copy.deepcopy(raw);invalid['project']['clips'][0]['lutId']='another'
            with self.assertRaises(ValueError):prod.prepare(json_bytes(invalid),validate,registry)
            self.assertEqual(len(calls),before_calls)
            # Native normalization must not silently change the planned mask.
            def wrong(q):
                q=copy.deepcopy(q);q['clips'][0]['maskX']=.75;return q
            with self.assertRaises(ValueError):prod.prepare(json_bytes(raw),wrong,registry)
            self.assertEqual(len(calls),before_calls)
        with patch.object(prod,'capture',return_value=(rgba,'a'*64)):
            with self.assertRaises(ValueError):prod.prepare(json_bytes(confirm),validate,registry,confirmed=True)
        self.assertEqual(p,before)


if __name__=='__main__':unittest.main()
