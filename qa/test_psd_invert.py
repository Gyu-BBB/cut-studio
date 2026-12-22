"""Own PSD fixture; published PSD with a partial mask is a rejection control."""
import struct
import unittest
from pathlib import Path

import adjustment_layers
from psd_export_layers import label_bytes
from psd_invert_import import read
from psd_invert_export import encode
from psd_icc import srgb
from psd_io import HEADER, encode_rgb_psd


def block(body):
    return struct.pack('>I',len(body))+body


def fixture(w=1280,h=720,*,opacity=255,original_alpha=255,wrong_composite=False,posterize=False):
    def row(name,geometry,planes,opacity,flags,extra=b''):
        return (struct.pack('>iiiiH',*geometry,len(planes))+
                b''.join(struct.pack('>hI',k,len(p)) for k,p in planes)+
                b'8BIMnorm'+bytes((opacity,0,flags,0))+block(bytes(8)+label_bytes(name)+extra))
    rgba=(20,75,120,original_alpha)
    base=[(i,b'\0\0'+bytes([v])*w*h) for i,v in zip((0,1,2,-1),rgba)]
    adjustments=[(i,b'\0\0') for i in (0,1,2,-1)]
    info=(b'\0\2'+row('Editable base',(0,0,h,w),base,255,8)+
          row('리버스 Invert',(0,0,0,0),adjustments,opacity,24,b'8BIMpost'+block(bytes((0,3,0,0))) if posterize else b'8BIMnvrt'+bytes(4))+
          b''.join(p for _,p in [*base,*adjustments]))
    info+=bytes(len(info)%2)
    sample=rgba[:3] if wrong_composite else (0,0,127) if posterize else tuple(255-v for v in rgba[:3])
    merged=encode_rgb_psd(w,h,bytes((*sample,255))*w*h)
    return merged[:HEADER.size+8]+block(block(info)+block(b''))+merged[HEADER.size+12:]


class InvertTests(unittest.TestCase):
    def test_read_known_source(self):
        w,h,_,base,adj,enabled=read(fixture(12,12),('12','12'))
        self.assertEqual((w,h,base['name'],adj),(12,12,'Editable base','리버스 Invert'))
        self.assertTrue(enabled)
        self.assertEqual(base['channels'][1],bytes([75])*144)

    def test_refuse_inexact_case(self):
        for kw in ({'opacity':128},{'original_alpha':128},{'wrong_composite':True}):
            with self.assertRaises(ValueError):
                read(fixture(12,12,**kw),('12','12'))
        with self.assertRaises(ValueError):
            read(fixture(12,12),('13','12'))

    @unittest.skipUnless(srgb(), 'requires local trusted sRGB')
    def test_write_real_enabled_and_disabled_adjustment(self):
        w=h=12
        rgba=bytes([20,75,120,255])*w*h
        for status in (True,False):
            data=encode(w,h,'Base','반전',rgba,status,srgb())
            self.assertIn(b'8BIMnvrt'+bytes(4),data)
            _,_,icc,base,label,got=read(data,('12','12'))
            self.assertEqual((icc,base['name'],label,got),(srgb(),'Base','반전',status))
            self.assertEqual(bytes(base['channels'][2]),rgba[2::4])
            self.assertEqual(data[-w*h:],bytes([135 if status else 120])*w*h)
        with self.assertRaises(ValueError):
            encode(w,h,'Base','Invert',bytes([20,75,120,0])*w*h,True,srgb())
        with self.assertRaises(ValueError):
            encode(w,h,'😺'*45,'Invert',rgba,True,srgb())

    @unittest.skipUnless(srgb(), 'requires local trusted sRGB')
    def test_posterize_read_and_write(self):
        self.assertEqual(read(fixture(12,12,posterize=True),('12','12'),allow_posterize=True)[-1],3)
        rgba=bytes([20,75,120,255])*144
        for count,sample in [(3,(0,0,127)),(7,(0,85,127)),(13,(21,63,127)),(21,(12,76,114))]:
            data=encode(12,12,'Base','Posterize',rgba,True,srgb(),count)
            self.assertIn(b'8BIMpost'+struct.pack('>IHH',4,count,0),data)
            self.assertEqual(read(data,('12','12'),allow_posterize=True)[-1],count)
            self.assertEqual(tuple(data[-3*144+144*i] for i in range(3)),sample)

    def test_backend_edit_recipe(self):
        tracks={k:{'type':'visual','id':k,'muted':False} for k in ('base','invert')}
        r={'version':2,'ownerId':'invert','targetIds':['base'],'bounds':[0,0,1,1],
           'amount':0,'enabled':True,'operation':'invert'}
        self.assertEqual(adjustment_layers.normalize(r,tracks),r)
        self.assertIn('255-r(X,Y)',adjustment_layers.filters(r)[1])
        self.assertEqual(adjustment_layers.active({'tracks':list(tracks.values()),'trackAdjustment':r}),r)
        for patch in ({'amount':1},{'bounds':[0,0,.5,1]},{'targetIds':['base','invert']},{'operation':'guess'}):
            with self.assertRaises(ValueError):
                adjustment_layers.normalize({**r,**patch},tracks)


if __name__=='__main__':
    unittest.main()
