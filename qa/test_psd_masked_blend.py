"""Independent, authored ordinary PSD fixture for a user mask and raster blend pair."""
from io import BytesIO
from pathlib import Path
import struct
import sys
import unittest

import psd_icc
import psd_masked_blend as native

BACK=(200,160,120,255)
FRONT=(80,200,240,160)
MASK=(0,128,255)
OPACITY=204


def expected(mode,mask):
    strength=(FRONT[3]/255)*(mask/255)*(OPACITY/255)
    fn=(lambda a,b:a*b/255) if mode=='multiply' else (lambda a,b:a+b-a*b/255)
    return tuple(int(.5+a+strength*(fn(a,b)-a)) for a,b in zip(BACK[:3],FRONT[:3]))


def fixture(w=12,h=3,mode='multiply',unrepresentable=False):
    profile=psd_icc.srgb()
    plane=lambda data:bytes(2)+data
    size=lambda data:struct.pack('>I',len(data))+data
    pix=w*h
    def record(name,blend,op,rgba,mask):
        channels=[(k,plane(bytes([rgba[i]])*pix)) for i,k in enumerate((0,1,2,-1))]
        extra=bytes(4)
        if mask:
            channels.append((-2,plane(bytes((MASK[x*3//w] for x in range(w)))*h)))
            extra=size(struct.pack('>iiiiBBH',0,0,h,w,0,0,0))
        title=name.encode('ascii')
        extra+=bytes(4)+bytes([len(title)])+title+bytes((-(len(title)+1))%4)
        return (struct.pack('>iiiiH',0,0,h,w,len(channels))+b''.join(struct.pack('>hI',id,len(x)) for id,x in channels)+
                b'8BIM'+blend+bytes([op,0,0,0])+size(extra),b''.join(x for _,x in channels))
    front,fp=record('Masked subject',{'multiply':b'mul ','screen':b'scrn'}[mode],OPACITY,FRONT,True)
    back,bp=record('Opaque base',b'norm',255,BACK,False)
    layers=struct.pack('>h',2)+front+back+fp+bp
    layers+=bytes(len(layers)%2)
    res=b'8BIM'+struct.pack('>HBBI',1039,0,0,len(profile))+profile+bytes(len(profile)%2)
    raster=bytes(2)+b''.join(bytes(expected(mode,MASK[x*3//w])[k] for x in range(w))*h for k in range(3))
    if unrepresentable:raster=raster[:-1]+b'\0'
    return struct.pack('>4sH6sHIIHH',b'8BPS',1,bytes(6),3,h,w,8,3)+bytes(4)+size(res)+size(size(layers)+bytes(4))+raster


@unittest.skipUnless(psd_icc.srgb(),'Apple sRGB profile required')
class MaskedBlend(unittest.TestCase):
    def test_both_modes_native_structure_and_merged_values(self):
        for mode in ('multiply','screen'):
            w,h,base,upper=native.read(fixture(mode=mode),3,('12','3'))
            self.assertEqual(upper['blendMode'],mode)
            self.assertEqual(upper['opacity'],OPACITY)
            self.assertEqual(list(upper['planes'][-2][:12]),[0]*4+[128]*4+[255]*4)
            out=BytesIO()
            native.encode(out,w,h,['Opaque base','Masked subject'],bytes(BACK)*36,bytes(FRONT)*36,
                          bytes(upper['planes'][-2]),OPACITY,mode,psd_icc.srgb())
            merged=2+w*h*3
            self.assertEqual(out.getvalue()[-merged:],fixture(mode=mode)[-merged:])
            _,_,_,copy=native.read(out.getvalue(),3,('12','3'))
            self.assertEqual(copy['planes'][-1],upper['planes'][-1])

    def test_wrong_composite_or_geometry_rejected(self):
        with self.assertRaises(ValueError):native.read(fixture(unrepresentable=True),3,('12','3'))
        with self.assertRaises(ValueError):native.read(fixture(),2,('12','3'))


if __name__=='__main__':
    if len(sys.argv) in (3,4) and sys.argv[1]=='--fixture':
        Path(sys.argv[2]).write_bytes(fixture(720,720,sys.argv[3] if len(sys.argv)==4 else 'multiply'))
    else:unittest.main()
