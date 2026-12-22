import struct
import unittest
import tempfile
from pathlib import Path
import zlib

import psd_rgb16_layer_proof as proof
from qa.psd_rgb16_chart import make,TOP,HIDDEN,P
from psd_rgb16_composite import composed_rows
from psd_rgb16_edit_export import write

import psd_rgb16_copy as conv


class Rgb16CopyTest(unittest.TestCase):
    def test_quantize(self):
        points=(0,128,129,256,257,385,386,32767,32768,65535)
        self.assertEqual(list(conv.channel(b'\0\0'+struct.pack('>10H',*points),10,1)),
                         [0,0,1,1,1,1,2,127,128,255])

    def test_original_srgb_crop_has_unmodified_16bit_samples(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'chart.psd'
            png=Path(tmp)/'original.png'
            make(p)
            w,h,icc,record=conv.read(p.read_bytes(),3,(1280,720),original_layer=1)
            self.assertEqual(icc,P)
            self.assertEqual(record['bounds'],(80,40,64,64))
            proof.write(png,w,h,icc,record)
            body=png.read_bytes()
            at=8
            frames=[]
            expected=struct.pack('>4H',*TOP)*64
            while at<len(body):
                size,name=struct.unpack_from('>I4s',body,at)
                if name==b'IDAT':frames.append(body[at+8:at+8+size])
                at+=12+size
            self.assertEqual(zlib.decompress(b''.join(frames)),(b'\0'+expected)*64)
            _,_,_,hidden=conv.read(p.read_bytes(),3,(1280,720),original_layer=2)
            self.assertFalse(hidden['visible'])
            self.assertEqual([bytes(proof.row_reader(hidden['channels'][k],64,64)(0)[:2]) for k in (0,1,2,-1)],
                             [struct.pack('>H',v) for v in HIDDEN])

    def test_multiply_precision_constraints(self):
        from fractions import Fraction
        U=65535
        def layer(colors,opacity,mode='normal'):
            return {'bounds':(0,0,2,1),'channels':{k:bytes(2)+struct.pack('>HH',v,v) for k,v in zip((0,1,2,-1),colors)},
                    'visible':True,'opacity':opacity,'name':'Layer','blendMode':mode}
        base=layer((55123,30013,95,U),255)
        upper=layer((12345,31000,0,33333),153,'multiply')
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'float-not-expanded.psd';write(out,2,1,P,[base,upper])
            data=out.read_bytes()
            _,_,_,rows=conv.read(data,3,(2,1))
            self.assertEqual(rows[1]['blendMode'],'multiply')
            rgb=struct.unpack('>6H',data[-12:])
            mix=Fraction(33333,U)*Fraction(153,255)
            target=[round(v*(1-mix)+Fraction(v*s,U)*mix) for v,s in zip((55123,30013,95),(12345,31000,0))]
            self.assertEqual(rgb,tuple(k for k in target for _ in range(2)))
            self.assertTrue(any(x%257 for x in target))
            # A different merged pixel is not accepted as the same adjustment.
            with self.assertRaises(ValueError):
                conv.read(data[:-1]+bytes([data[-1]^1]),3,(2,1))
        for profile,stack in ((b'other',[base,upper]),(P,[{**base,'opacity':128},upper]),(P,[base,upper,upper])):
            with self.assertRaises(ValueError):
                list(composed_rows(2,1,profile,stack))

    def test_controlled_rle(self):
        good=b'\x00\x01\x00\x07\x05\x00\x80\x01\x82\xff\xff'
        self.assertEqual(conv.channel(good,3,1),b'\x00\x02\xff')
        with self.assertRaises(ValueError):
            conv.channel(b'\0\2abcd',2,1)
