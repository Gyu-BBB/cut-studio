import hashlib
import os
import struct
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from psd_io import HEADER
from psd_export_layers import label_bytes
from psb_layers import confirmed, read, budget, MemoryBudget, PackedPlane, MAX_DECODED_BYTES


def fixture(w=320,h=320, *, overlay=True, correct=True, blend=b'norm', third=False, packed=False, extra_count=0, over_budget_box=False):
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
    # Separate colored 160px rectangles, independent alpha and exact byte opacity.
    added=[]
    for i in range(extra_count):
        x,y=320+(i%3)*200,320+(i//3)*200
        rgba=(40+i*20,80+i*10,210-i*20,96+i*19)
        opacity=200-i*11
        doc.append(record(rect(x,y,x+160,y+160),rgba,f'픽셀 {i+4}',opacity,b'norm'))
        added.append((x,y,160,160,rgba,opacity))
    if over_budget_box:
        x,y,ow,oh=1152,160,1280,960
        color,op=(30,220,95,255),255
        doc.append(record(rect(x,y,x+ow,y+oh),color,'Budget rectangle',op,b'norm'))
        added.append((x,y,ow,oh,color,op))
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
    for left,top,ow,oh,rgba,op in added:
        if correct:
            alpha=rgba[3]*op/(255*255)
            rgb=bytes(round(low*(1-alpha)+high*alpha) for low,high in zip((255,0,0),rgba[:3]))
            for y in range(top,top+oh):
                out[(y*w+left)*3:(y*w+left+ow)*3]=rgb*ow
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


    def test_eight_sparse_layers_and_conservative_limits(self):
        body=fixture(1920,1080,third=True,packed=True,extra_count=5)
        rows=read(body,8,(1920,1080))[3]
        self.assertEqual(len(rows),8)
        self.assertEqual([r['name'] for r in rows[3:]],['픽셀 '+str(i) for i in range(4,9)])
        self.assertEqual(rows[-1]['nativeRect'],(520,520,160,160))
        self.assertEqual(1920*1080*3+4*sum(w*h for _,_,w,h in (r['nativeRect'] for r in rows)),15_232_000)
        self.assertEqual(rows[-1]['channels'][-1].row(0),bytes([172])*160)
        self.assertIs(rows[-1]['channels'][-1].image.obj,body)
        with patch('psb_layers.decode') as no_decode:
            with self.assertRaises(MemoryBudget):
                read(body,8,(1280,720))
            with self.assertRaises(ValueError):
                read(body,7,(1920,1080))
            with self.assertRaises(ValueError):
                read(fixture(1920,1080,third=True,packed=True,extra_count=6),9,(1920,1080))
            with patch('psb_layers.MAX_DECODED_BYTES',15_231_999),self.assertRaises(MemoryBudget):
                read(body,8,(1920,1080))
            no_decode.assert_not_called()

    def test_qhd_budget_scope_and_early_rejection(self):
        from psb_layers import QHD, QHD_DECODED_BYTES, raster_limit, upload_limit
        w,h=QHD
        self.assertEqual(raster_limit(w,h),30_000_000)
        self.assertEqual(upload_limit(w,h),32*1024**2)
        self.assertEqual(raster_limit(1920,1080),22_000_000)
        self.assertEqual(upload_limit(1920,1080),24*1024**2)
        self.assertFalse(budget(w,h,1))
        ok=fixture(w,h,third=True,packed=True,extra_count=5)
        rows=read(ok,8,QHD)[3]
        self.assertEqual(len(rows),8);self.assertEqual(rows[0]['nativeRect'],(0,0,w,h))
        big=fixture(w,h,third=True,packed=True,extra_count=4,over_budget_box=True)
        with patch('psb_layers.decode') as no_decode:
            with self.assertRaises(MemoryBudget) as err:
                read(big,8,QHD)
            self.assertGreater(err.exception.estimate,QHD_DECODED_BYTES)
            self.assertEqual(err.exception.limit,QHD_DECODED_BYTES)
            with self.assertRaises(MemoryBudget):
                read(ok,8,(1920,1080))
            no_decode.assert_not_called()

    def test_failed_publication_removes_only_its_staged_assets(self):
        class Handler:
            headers={'X-PSD-Project-Width':'320','X-PSD-Project-Height':'320',
                     'X-PSD-Max-Layers':'3','X-PSD-Confirm-Loss':'1'}
        with tempfile.TemporaryDirectory() as tmp:
            destination=Path(tmp)/'media';destination.mkdir()
            user=destination/'unchanged.txt';user.write_bytes(b'untouched')
            def store(p,ident,name,*,media_dir):
                (media_dir/(ident+'.png')).write_bytes(p.read_bytes())
                (media_dir/(ident+'.json')).write_text('{}')
                return {'id':ident,'name':name}
            link=os.link
            seen=[]
            def failure(src,dst):
                seen.append(dst)
                if len(seen)==3:
                    raise OSError('simulated stage handoff failure')
                return link(src,dst)
            with patch('psb_layers.os.link',side_effect=failure),self.assertRaises(ValueError):
                confirmed(Handler(),store,fixture(third=True),destination)
            self.assertEqual(len(seen),3)
            self.assertEqual(list(destination.iterdir()),[user])
            self.assertEqual(user.read_bytes(),b'untouched')

    def test_editable_budget_rejects_before_any_layer_channel_decode(self):
        body=fixture(750,750,third=True)
        with patch('psb_layers.MAX_DECODED_BYTES',8_000_000), patch('psb_layers.decode') as decode:
            with self.assertRaises(MemoryBudget) as refused:
                read(body,3)
            self.assertEqual(refused.exception.estimate,750*750*15)
            decode.assert_not_called()


if __name__=='__main__':
    unittest.main()
