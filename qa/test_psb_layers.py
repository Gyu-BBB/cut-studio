import hashlib
import os
import struct
import unittest
from unittest.mock import patch
from pathlib import Path

from psd_io import HEADER
from psd_export_layers import label_bytes
from psb_layers import read, budget, MemoryBudget, PackedPlane, MAX_DECODED_BYTES


def fixture(w=320,h=320, *, overlay=True, correct=True, blend=b'norm', third=False, packed=False):
    struct_size=lambda p,n: struct.pack('>I' if n==4 else '>Q',len(p))+p
    rect=lambda l,t,r,b: (t,l,b,r)
    doc=[]
    def record(bounds, rgba, name, opacity, blend):
        t,l,b,r=bounds
        pixels=(b-t)*(r-l)
        if packed:
            width,height=r-l,b-t
            def plane(v):
                row=b''.join(bytes((257-min(128,width-x),v)) if min(128,width-x)>1 else bytes((0,v))
                             for x in range(0,width,128))
                return b'\0\1'+struct.pack('>I',len(row))*height+row*height
            channels=[plane(v) for v in rgba]
        else:
            channels=[b'\0\0'+bytes((v,))*pixels for v in rgba]
        extra=bytes(8)+label_bytes(name)
        layer=struct.pack('>iiiiH',*bounds,4)+b''.join(
            struct.pack('>hQ',id,len(data)) for id,data in zip((0,1,2,-1),channels))
        return layer+b'8BIM'+blend+bytes((opacity,0,0,0))+struct_size(extra,4),b''.join(channels)
    doc.append(record(rect(0,0,w,h),(255,0,0,255),'Bottom RGB',255,b'norm'))
    if overlay:
        doc.append(record(rect(80,80,240,240),(0,255,0,128),'위 레이어',191,blend))
    if third:
        doc.append(record(rect(120,120,280,280),(0,0,255,128),'Blue upper',255,b'norm'))
    layers=struct.pack('>h',len(doc))+b''.join(rec for rec,_ in doc)+b''.join(data for _,data in doc)
    layers+=bytes(-len(layers)%4)
    layer_mask=struct_size(layers,8)+bytes(4)
    out=bytearray(bytes((255,0,0))*w*h)
    if overlay and correct:
        for y in range(80,240):
            out[(y*w+80)*3:(y*w+240)*3]=bytes((159,96,0))*160
    if third and correct:
        for y in range(120,280):
            for x in range(120,280):
                out[(y*w+x)*3:(y*w+x+1)*3]=bytes((79,48,128) if x<240 and y<240 else (127,0,128))
    merged=bytes(2)+b''.join(out[k::3] for k in range(3))
    return HEADER.pack(b'8BPS',2,bytes(6),3,h,w,8,3)+bytes(8)+struct_size(layer_mask,8)+merged


class PsbLayers(unittest.TestCase):
    def test_raw_separate_layers(self):
        w,h,profile,rows=read(fixture(),2)
        self.assertEqual((w,h,profile),(320,320,None))
        self.assertEqual([x['name'] for x in rows],['Bottom RGB','위 레이어'])
        self.assertEqual(rows[1]['bounds'],(80,80,160,160))
        self.assertEqual(rows[1]['opacity'],191)
        self.assertEqual(bytes(rows[1]['channels'][-1]),bytes([128])*160*160)
        self.assertEqual(len(read(fixture(overlay=False),1)[3]),1)

    def test_three_layers_same_decoded_memory_ceiling(self):
        rows=read(fixture(third=True),3)[3]
        self.assertEqual([r['name'] for r in rows],['Bottom RGB','위 레이어','Blue upper'])
        self.assertEqual(rows[-1]['bounds'],(120,120,160,160))
        self.assertTrue(budget(2000,1000,2))
        self.assertFalse(budget(2000,1000,3))
        self.assertTrue(budget(MAX_DECODED_BYTES//15,1,3))
        self.assertFalse(budget(MAX_DECODED_BYTES//15+1,1,3))
        self.assertFalse(budget(720,720,4))
        with self.assertRaises(ValueError):
            read(fixture(third=True),2)

    def test_incompatible_stack_and_composite_refused(self):
        for config in ({'correct':False},{'blend':b'mul '}):
            with self.assertRaises(ValueError):
                read(fixture(**config),2)
        with self.assertRaises(ValueError):
            read(fixture(),1)

    @unittest.skipUnless(os.getenv('CUT_STUDIO_PSB_LAYER_FIXTURE'),'pinned external fixture not supplied')
    def test_pinned_external_rle(self):
        b=Path(os.environ['CUT_STUDIO_PSB_LAYER_FIXTURE']).read_bytes()
        self.assertEqual(hashlib.sha256(b).hexdigest(),'863c51eb4d4e72214a3cbdf06a0594c485e4262d899318b1ba914d4c848382ab')
        w,h,profile,records=read(b,2)
        self.assertEqual((w,h,profile),(101,55,None))
        self.assertEqual([r['name'] for r in records],['Фон','Слой'])
        self.assertEqual(records[1]['bounds'],(8,4,85,46))
        plane=records[1]['channels'][-1]
        self.assertIsInstance(plane,PackedPlane)
        self.assertIs(plane.image.obj,b)
        self.assertEqual(len(plane.bounds),47)
        self.assertEqual(plane[3*85:4*85],plane.row(3))
        self.assertGreater(len(set(plane)),1)
        with self.assertRaises(ValueError):
            _=plane[84:87]

    def test_1080_sparse_requires_matching_canvas_and_preserves_original_bounds(self):
        body=fixture(1920,1080,third=True,packed=True)
        with self.assertRaises(MemoryBudget):
            read(body,3,(720,720))
        rows=read(body,3,(1920,1080))[3]
        self.assertEqual([r['nativeRect'] for r in rows],[(0,0,1920,1080),(80,80,160,160),(120,120,160,160)])
        self.assertEqual(sum(w*h*4 for _,_,w,h in (r['nativeRect'] for r in rows))+1920*1080*3,14_720_000)
        with patch('psb_layers.MAX_DECODED_BYTES',14_719_999), patch('psb_layers.decode') as decode:
            with self.assertRaises(MemoryBudget):
                read(body,3,(1920,1080))
            decode.assert_not_called()


    def test_editable_budget_rejects_before_any_layer_channel_decode(self):
        body=fixture(750,750,third=True)
        with patch('psb_layers.MAX_DECODED_BYTES',8_000_000), patch('psb_layers.decode') as decode:
            with self.assertRaises(MemoryBudget) as refused:
                read(body,3)
            self.assertEqual(refused.exception.estimate,750*750*15)
            decode.assert_not_called()


if __name__=='__main__':
    unittest.main()
