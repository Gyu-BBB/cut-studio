"""Independent PSD v1 fixtures for native-only solid background + vector rectangle."""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import struct
import tempfile
import unittest
from unittest.mock import patch
import zlib

import psd_vector_rectangle as native
from psd_io import HEADER

W,H=native.DIMS
P=W*H
L,T,R,B=165,45,965,495
TOP=(17,121,233,255)
BASE=(47,88,132,255)


def section(data):
    return struct.pack('>I',len(data))+data


def rectangle_plane(value):
    return bytes(W)*T+(bytes(L)+bytes([value])*(R-L)+bytes(W-R))*(B-T)+bytes(W)*(H-B)


def merged_plane(front,back):
    return bytes([back])*W*T+(bytes([back])*L+bytes([front])*(R-L)+bytes([back])*(W-R))*(B-T)+bytes([back])*W*(H-B)


def fixture(*,hidden=False,nonuniform=False,base_alpha=255,wrong_merged=False,wrong_order=False,
            extra_base=False,flags=0,base_opacity=255,wrong_mask=False,duplicate_channel=False,base_rgb=BASE[:3]):
    unit=1<<24
    xy=((T,L),(T,R),(B,R),(B,L))
    path=struct.pack('>IIH24sHH22sHH22s',3,flags,6,bytes(24),8,0,bytes(22),0,4,bytes(22))
    for y,x in xy:
        yy=y*unit//H;xx=x*unit//W
        path+=struct.pack('>H6i',2,yy,xx,yy,xx,yy,xx)
    top=list(map(rectangle_plane,TOP))
    if hidden:top[0]=b'\x01'+top[0][1:]
    base=[bytes([x])*P for x in (*base_rgb,base_alpha)]
    if nonuniform:base[0]=base[0][:T*W+L]+b'\x01'+base[0][T*W+L+1:]
    def row(planes,masked,opacity,extra):
        tagged=(b'8BIMvmsk'+section(path)) if masked else b''
        if extra:tagged+=b'8BIMlyid'+section(bytes(4))
        ids=(0,1,2,0) if duplicate_channel and masked else (0,1,2,-1)
        data=bytes(8)+b'\x03row'+tagged
        record=(struct.pack('>iiiiH',0,0,H,W,4)+
                b''.join(struct.pack('>hI',k,P+2) for k in ids)+
                b'8BIMnorm'+bytes((opacity,0,0,0))+section(data))
        return record,b''.join(bytes(2)+p for p in planes)
    rows=[row(top,not wrong_mask,255,False),row(base,wrong_mask,base_opacity,extra_base)]
    if wrong_order:rows.reverse()
    info=struct.pack('>h',2)+b''.join(x[0] for x in rows)+b''.join(x[1] for x in rows)
    info+=bytes(len(info)%2)
    merged=b''.join(merged_plane(a,b) for a,b in zip(TOP[:3],base_rgb))
    if wrong_merged:merged=merged[:-1]+b'\x00'
    return HEADER.pack(b'8BPS',1,bytes(6),3,H,W,8,3)+bytes(8)+section(section(info)+bytes(4))+bytes(2)+merged


def png_rows(path):
    blob=path.read_bytes()
    assert blob[:8]==b'\x89PNG\r\n\x1a\n'
    data=io.BytesIO(blob[8:]);compressed=[]
    while True:
        size=struct.unpack('>I',data.read(4))[0];kind=data.read(4);payload=data.read(size)
        crc=struct.unpack('>I',data.read(4))[0]
        assert crc==zlib.crc32(kind+payload)
        if kind==b'IHDR':assert struct.unpack('>IIBBBBB',payload)==(W,H,8,6,0,0,0)
        elif kind==b'IDAT':compressed.append(payload)
        elif kind==b'IEND':break
        else:raise AssertionError(kind)
    assert not data.read()
    raw=zlib.decompress(b''.join(compressed));stride=1+W*4
    assert len(raw)==stride*H and all(raw[i]==0 for i in range(0,len(raw),stride))
    return b''.join(raw[i+1:i+stride] for i in range(0,len(raw),stride))


class Handler:
    def __init__(self,body,*,capacity=2,confirm=False,digest=None):
        self.body=body;self.headers={'X-PSD-Max-Layers':str(capacity),
            'X-PSD-Project-Width':str(W),'X-PSD-Project-Height':str(H)}
        if confirm:
            self.headers.update({'X-PSD-Confirm-Loss':'1','X-PSD-Vector-Digest':digest or hashlib.sha256(body).hexdigest()})
    def data(self,limit):
        if len(self.body)>limit:raise ValueError('Too large')
        return self.body
    def payload(self,status,body):
        return status,body


def fake_store(source,ident,name,**kwargs):
    # Staged product metadata and copy, no ffprobe/no media execution.
    assert kwargs.get('private_png_import') is True
    root=kwargs['media_dir']
    target=root/(ident+'.png')
    shutil.copyfile(source,target)
    asset=dict(id=ident,type='image',width=W,height=H,hasAudio=False,url='/media/'+ident,name=name)
    (root/(ident+'.json')).write_text(json.dumps(dict(asset,filename=target.name)))
    return asset


class NativePairQA(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.body=fixture()

    def test_pair_exact_metadata_and_pixels_mcp_unchanged(self):
        body=self.body
        self.assertLessEqual(len(body),native.NATIVE_LIMIT)
        self.assertGreater(len(body),native.LIMIT)
        rows=native.read_native(body,native.DIMS)
        self.assertEqual([r['name'] for r in rows],['Solid raster background','Vector rectangle'])
        self.assertNotIn('nativeMask',rows[0])
        self.assertEqual(rows[1]['nativeMask'],dict(maskShape='rectangle',maskX=(L+R)/2/W,maskY=(T+B)/2/H,
            maskWidth=(R-L)/W,maskHeight=(B-T)/H,maskFeather=0,maskInvert=False))
        for k,top,base in zip((0,1,2,-1),TOP,BASE):
            self.assertEqual(rows[0]['planes'][k],bytes([base])*P)
            self.assertEqual(rows[1]['planes'][k],rectangle_plane(top))
        with self.assertRaises(ValueError):native.read(body,native.DIMS)
    def test_native_one_layer_keeps_previous_projection(self):
        from qa.test_psd_vector_rectangle import fixture as one
        data=one()
        mask,planes=native.read(data,native.DIMS)
        self.assertEqual(native.read_native(data,native.DIMS),
                         [{'name':'Vector rectangle','planes':planes,'nativeMask':mask}])
        with tempfile.TemporaryDirectory(prefix='cut-vector-single-qa-') as temp:
            root=Path(temp);media=root/'media';media.mkdir()
            status,report=native.dispatch(Handler(data,capacity=1),fake_store,media)
            self.assertEqual((status,report['report']['layerCount']),(409,1))
            self.assertEqual(report['report']['issues'][0]['code'],'vector_rectangle_ready')
            status,payload=native.dispatch(Handler(data,capacity=1,confirm=True),fake_store,media)
            self.assertEqual(status,201)
            self.assertEqual(payload['layers'][0]['nativeMask'],mask)
            self.assertEqual(len(list(media.iterdir())),2)
    def test_unsupported_opaque_or_mask_content_refused(self):
        for kwargs in ({'hidden':True},{'nonuniform':True},{'base_alpha':254},{'base_opacity':254},
                {'wrong_merged':True},{'wrong_order':True},{'extra_base':True},
                {'flags':1},{'wrong_mask':True},{'duplicate_channel':True}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):
                native.read_native(fixture(**kwargs),native.DIMS)
        for b in (self.body+b'\x00',self.body[:-1]):
            with self.assertRaises(ValueError):native.read_native(b,native.DIMS)
        with self.assertRaises(ValueError):native.read_native(self.body,(H,W))
    def test_check_digest_and_publish_two_exact_pngs(self):
        with tempfile.TemporaryDirectory(prefix='cut-vector-pair-qa-') as temp:
            root=Path(temp);media=root/'media';media.mkdir()
            before=set(media.iterdir())
            result=native.dispatch(Handler(self.body),fake_store,media)
            self.assertEqual(result[0],409);self.assertEqual(result[1]['report']['layerCount'],2)
            self.assertEqual(result[1]['digest'],hashlib.sha256(self.body).hexdigest())
            for h in (Handler(self.body,capacity=1),Handler(self.body,confirm=True,digest='0'*64)):
                self.assertEqual(native.dispatch(h,fake_store,media)[0],422)
                self.assertEqual(set(media.iterdir()),before)
            self.assertEqual(set(media.iterdir()),before)
            result=native.dispatch(Handler(self.body,confirm=True),fake_store,media)
            self.assertEqual(result[0],201)
            rows=result[1]['layers'];self.assertEqual(len(rows),2)
            self.assertNotIn('nativeMask',rows[0]);self.assertEqual(rows[1]['nativeMask']['maskShape'],'rectangle')
            self.assertEqual(len(list(media.iterdir())),4)
            base,upper=(png_rows(media/(r['asset']['id']+'.png')) for r in rows)
            expected=bytes(TOP)*(R-L)
            expected_upper=bytes(W*4)*T+(bytes(L*4)+expected+bytes((W-R)*4))*(B-T)+bytes(W*4)*(H-B)
            self.assertEqual(base,bytes(BASE)*P)
            self.assertEqual(upper,expected_upper)
            self.assertEqual(set(root.iterdir()),{media})
    def test_stage_or_publish_failure_no_partial_assets(self):
        with tempfile.TemporaryDirectory(prefix='cut-vector-pair-fail-') as temp:
            root=Path(temp);media=root/'media';media.mkdir();prior=media/'existing';prior.write_bytes(b'unrelated')
            def store_fail(source,ident,name,**kwargs):
                if name.startswith('Vector rectangle'):raise ValueError('fixture staging failure')
                return fake_store(source,ident,name,**kwargs)
            self.assertEqual(native.dispatch(Handler(self.body,confirm=True),store_fail,media)[0],422)
            self.assertEqual(set(media.iterdir()),{prior})
            link=os.link
            n=0
            def fail_link(a,b,**kwargs):
                nonlocal n
                n+=1
                if n==3:raise OSError('fixture publish failure')
                return link(a,b,**kwargs)
            with patch.object(native.os,'link',side_effect=fail_link):
                self.assertEqual(native.dispatch(Handler(self.body,confirm=True),fake_store,media)[0],422)
            self.assertEqual(set(media.iterdir()),{prior})
            self.assertEqual(prior.read_bytes(),b'unrelated');self.assertEqual(set(root.iterdir()),{media})


if __name__=='__main__':
    unittest.main()
