"""Independent golden Lr32 structure, float words and ICC verification."""
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest

from psd_float_edit import edit, inspect, write
from psd_float_proof import LINEAR_ICC, read as source_layers
from psd_icc import srgb
from qa.test_psd_float_proof import independent_tiff

BASE=(-.25,.5,2.0)
OVERLAY=((-1.5,1.5,5.25,.5),(-7.25,9,4.5,0),(1.5,-.25,8.0,1),(2.25,-.5,.25,.75))
MIXED=((-0.875,1.0,3.625),BASE,(1.5,-.25,8.0),(1.625,-.25,.6875))


def fixture(profile=None):
    profile=profile or srgb()
    sec=lambda b:struct.pack('>I',len(b))+b
    info=b'\0\2'
    samples=b''
    for name, values in [('Overlay',OVERLAY),('Base',[(*BASE,1)]*4)]:
        planes=[bytes(2)+struct.pack('>4f',*channel) for channel in zip(*values)]
        desc=bytes(8)+bytes([len(name)])+name.encode()
        desc+=bytes((-len(desc))%4)
        info+=struct.pack('>iiiiH',0,0,2,2,4)+b''.join(struct.pack('>hI',k,len(p)) for k,p in zip((0,1,2,-1),planes))
        info+=b'8BIMnorm'+bytes((255,0,0,0))+sec(desc)
        samples+=b''.join(planes)
    info+=samples;info+=bytes((-len(info))%4)
    icc=b'8BIM'+struct.pack('>HBBI',1039,0,0,len(profile))+profile+bytes(len(profile)%2)
    hdr=struct.pack('>4sH6sHIIHH',b'8BPS',1,bytes(6),3,2,2,32,3)
    return hdr+bytes(4)+sec(icc)+sec(bytes(8)+b'8BIMLr32'+sec(info))+bytes(2)+b''.join(
        struct.pack('>4f',*channel) for channel in zip(*MIXED))


def independent_psd(file):
    body=file.read_bytes()
    h,w=struct.unpack_from('>II',body,14)
    assert struct.unpack_from('>HH',body,22)==(32,3)
    o=26
    def block(offset):
        length=struct.unpack_from('>I',body,offset)[0]
        return offset+4,offset+4+length
    _,o=block(o)
    icc,o=block(o)
    assert body[icc:icc+8]==b'8BIM\x04\x0f\x00\x00'
    size=struct.unpack_from('>I',body,icc+8)[0]
    profile=hashlib.sha256(body[icc+12:icc+12+size]).hexdigest()
    layer,composite=block(o)
    assert body[layer:layer+16]==bytes(8)+b'8BIMLr32'
    rows,_=block(layer+16)
    assert struct.unpack_from('>H',body,rows)[0]==2
    p=rows+2
    counts=[]
    names=[]
    visibility=[]
    for _ in range(2):
        _,_,_,_,n=struct.unpack_from('>iiiiH',body,p)
        p+=18
        counts.append(dict(struct.unpack_from('>hI',body,p+i*6) for i in range(n)))
        p+=6*n
        assert body[p:p+8]==b'8BIMnorm'
        visibility.append(not body[p+10]&2)
        extra,p=block(p+12)
        length=body[extra+8]
        pascal_end=extra+8+((length+1+3)//4)*4
        if body[pascal_end:pascal_end+8]==b'8BIMluni':
            _,unicode_end=block(pascal_end+8)
            names.append(body[pascal_end+16:unicode_end].decode('utf-16-be'))
        else:
            names.append(body[extra+9:extra+9+length].decode('mac_roman'))
    source=[]
    for plane in counts:
        cursor={}
        for k,n in plane.items():
            assert body[p:p+2]==bytes(2)
            cursor[k]=body[p+2:p+n].hex()
            p+=n
        source.append(cursor)
    assert body[composite:composite+2]==bytes(2)
    rgb=struct.unpack_from(f'>{w*h*3}f',body,composite+2)
    rgba=[struct.pack('>f',v).hex() for i in range(w*h)
          for v in (rgb[i],rgb[w*h+i],rgb[2*w*h+i],1)]
    return {'names':names,'visible':visibility,'icc':profile,'source':source,'exact':rgba}


class FloatEdits(unittest.TestCase):
    def test_ieee_values_and_rename_visibility(self):
        with tempfile.TemporaryDirectory() as d:
            orig=Path(d)/'authored.psd';orig.write_bytes(fixture())
            expected=independent_psd(orig)
            w,h,profile,rows=inspect(orig.read_bytes())
            current=edit(rows,[{'name':'새 레이어','visible':False},{'name':'Original base','visible':True}])
            result=Path(d)/'edited.psd';write(result,w,h,profile,current)
            structural=independent_psd(result)
            self.assertEqual(structural['names'],['새 레이어','Original base'])
            self.assertEqual(structural['visible'],[False,True])
            self.assertEqual(structural['source'],expected['source'])
            self.assertEqual(structural['exact'],[struct.pack('>f',v).hex() for v in (*BASE,1)]*4)
            self.assertEqual(inspect(result.read_bytes())[3][0]['name'],'새 레이어')
            self.assertNotEqual(structural['exact'],expected['exact'])

    def test_reject_inexact_composite_and_hide_base(self):
        raw=fixture()
        with self.assertRaises(ValueError):
            inspect(raw[:-1]+bytes([raw[-1]^1]))
        *_,rows=inspect(raw)
        with self.assertRaises(ValueError):
            edit(rows,[{'name':'Overlay','visible':True},{'name':'Base','visible':False}])


if __name__=='__main__':
    if len(sys.argv)>=3 and sys.argv[1]=='--fixture':
        profile=None
        if len(sys.argv)==4:
            profile=source_layers(Path(sys.argv[3]).read_bytes())[2]
            assert hashlib.sha256(profile).hexdigest()==LINEAR_ICC
        Path(sys.argv[2]).write_bytes(fixture(profile))
    elif len(sys.argv)==3 and sys.argv[1]=='--psd':
        print(json.dumps(independent_psd(Path(sys.argv[2]))))
    elif len(sys.argv)==3 and sys.argv[1]=='--tiff':
        print(json.dumps(independent_tiff(Path(sys.argv[2]))))
    else:
        unittest.main()
