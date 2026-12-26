"""Independent compact identity smart-object framing, embedded PNG and native source tests."""
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import zlib

import psd_icc
import psd_smart_exact as native
import psd_smart_raster as legacy
from qa.test_psd_overlay_pair import fake_store,Handler
from srgb_still import NEUTRAL

W,H=8,6
ID='11111111-1111-1111-1111-111111111111'
INSTANCE='22222222-2222-2222-2222-222222222222'


def source(w=W,h=H,changed=False,alpha=False,*,binary_alpha=False,invalid=None):
    def pixel(x,y):
        color=((30+3*x+int(changed))%256,(123+7*y)%256,(210+x+y)%256)
        if binary_alpha:
            visible=(x+2*y+int(changed))%4!=0
            if invalid=="binaryAllZero":visible=False
            if invalid=="binaryAllOpaque":visible=True
            if not visible:
                return (*color,0) if invalid=="binaryHiddenRgb" else (0,0,0,0)
            return (*color,128 if invalid=="binaryPartial" else 255)
        return (*color,254 if alpha else 255)
    rgb=bytes(v for y in range(h) for x in range(w) for v in pixel(x,y))
    def chunk(k,v):return struct.pack('>I',len(v))+k+v+struct.pack('>I',zlib.crc32(k+v))
    raw=b''.join(b'\0'+rgb[4*y*w:4*(y+1)*w] for y in range(h))
    png=(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,6,0,0,0))+
        chunk(b'iCCP',b'sRGB IEC61966-2.1\0\0'+zlib.compress(psd_icc.srgb(),3))+
        chunk(b'IDAT',zlib.compress(raw))+chunk(b'IEND',b''))
    return rgb,png


def section(p):return struct.pack('>I',len(p))+p


def make(w=W,h=H,*,changed=False,invalid=None,binary_alpha=False):
    # Independent typed descriptor byte author. It never calls our writer or
    # the production descriptor serializer to construct the expected input.
    rgba,png=source(w,h,changed,invalid=='alpha',binary_alpha=binary_alpha,invalid=invalid)
    if invalid=='binaryPngMismatch':_,png=source(w,h,not changed,binary_alpha=True)
    psc=lambda x:bytes([len(x)])+x.encode('ascii')
    un=lambda x:struct.pack('>I',len(x))+x.encode('utf-16-be')
    k=lambda x:struct.pack('>I',0 if len(x)==4 else len(x))+x
    long=lambda n:b'long'+struct.pack('>i',n)
    dbl=lambda n:b'doub'+struct.pack('>d',float(n))
    txt=lambda t:b'TEXT'+un(t)
    unit=lambda name,v:b'UntF'+name+struct.pack('>d',float(v))
    enum=lambda a,b:b'enum'+k(a)+k(b)
    vec=lambda seq:b'VlLs'+struct.pack('>I',len(seq))+b''.join(dbl(x) for x in seq)
    def desc(cls,fields):return (un('\0') if invalid=='descriptorNameNul' else bytes(4))+k(cls)+struct.pack('>I',len(fields))+b''.join(k(a)+b for a,b in fields)
    def obj(cls,fields):return b'Objc'+desc(cls,fields)
    points=(0,0,w,0,w,h,0,h)
    bounds=[(b'Top ',unit(b'#Pxl',0)),(b'Left',unit(b'#Pxl',0)),(b'Btom',unit(b'#Pxl',h)),(b'Rght',unit(b'#Pxl',w))]
    warp=[(b'warpStyle',enum(b'warpStyle',b'warpNone')),(b'warpValue',long(0) if invalid=='warpValueLong' else dbl(0)),(b'warpPerspective',dbl(0)),
        (b'warpPerspectiveOther',dbl(0)),(b'warpRotate',enum(b'Ornt',b'Hrzn')),(b'bounds',obj(b'Rctn',bounds)),
        (b'uOrder',dbl(4) if invalid=='warpOrderDouble' else long(4)),(b'vOrder',long(4))]
    place_points=(0,0,w+1,0,w+1,h,0,h) if invalid=='transform' else points
    placed=b'plcL'+struct.pack('>I',3)+psc(ID)+struct.pack('>IIII8dII',1,1,16,2,*place_points,0,16)+desc(b'warp',warp)
    time=obj(b'null',[(b'numerator',dbl(0) if invalid=='timeNumeratorDouble' else long(0)),(b'denominator',long(600))])
    fields=[(b'Idnt',txt(ID+'\0' if invalid=='textIdNul' else ID)),(b'placed',txt(INSTANCE+'\0' if invalid=='instanceNul' else INSTANCE)),(b'PgNm',long(1)),(b'totalPages',long(1)),(b'Crop',long(1)),
        (b'frameStep',time),(b'duration',time),(b'frameCount',dbl(1) if invalid=='frameCountDouble' else long(1)),(b'Annt',long(16)),(b'Type',long(2)),
        (b'Trnf',b'VlLs'+struct.pack('>I',len(points))+long(points[0])+b''.join(dbl(x) for x in points[1:]) if invalid=='transformLong' else vec(points)),(b'nonAffineTransform',vec(points)),(b'warp',obj(b'warp',warp)),
        (b'Sz  ',obj(b'Pnt ',[(b'Wdth',dbl(w)),(b'Hght',dbl(h))])),(b'Rslt',unit(b'#Rsl',72)),(b'comp',long(-1)),
        (b'compInfo',obj(b'null',[(b'compID',long(-1)),(b'originalCompID',long(-1))]))]
    sold=b'soLD'+struct.pack('>II',4,16)+desc(b'null',fields)
    variant={'external':b'liFE','alias':b'liFA'}.get(invalid,b'liFD')
    item=variant+struct.pack('>I',7)+psc(INSTANCE if invalid=='id' else ID)+un('Source.png')
    opened=invalid in ('openFloat','canonicalOpen')
    item+=struct.pack('>4s4sQB',b'png ',bytes(4),len(png),int(opened))
    if opened:
        item+=struct.pack('>I',16)+desc(b'null',[(b'compInfo',obj(b'null',[
            (b'compID',dbl(-1) if invalid=='openFloat' else long(-1)),(b'originalCompID',long(-1))]))])
    item+=png+(un('\0') if invalid=='emptyTailNul' else bytes(4))+struct.pack('>dB',0.,0)
    def tag(name,data):return b'8BIM'+name+section(data)+bytes(len(data)%2)
    label=b'Proof smart';extra=bytes(8)+bytes([len(label)])+label+bytes((-(len(label)+1))%4)+tag(b'PlLd',placed)+tag(b'SoLd',sold)
    if invalid in ('unicode_tail','unicode_nul','unicode_alias','unicode_valid'):
        uni='Different' if invalid=='unicode_alias' else 'Proof smart'+'\0' if invalid=='unicode_nul' else 'Proof smart'
        payload=un(uni)+(b'EXTRA' if invalid=='unicode_tail' else b'')
        extra+=tag(b'luni',payload)
    planes=[rgba[i::4] for i in range(4)]
    if invalid=='cache':planes[0]=bytes([planes[0][0]^1])+planes[0][1:]
    count=-1 if binary_alpha and invalid!='binaryPositiveCount' else 1
    info=struct.pack('>hiiiiH',count,0,0,h,w,4)+b''.join(struct.pack('>hI',c,w*h+2) for c in (0,1,2,-1))
    info+=b'8BIMnorm'+bytes((255,0,8,0))+section(extra)+b''.join(bytes(2)+p for p in planes)
    info+=bytes(len(info)%2)
    links=tag(b'lnk2',struct.pack('>Q',len(item))+item)
    if invalid=='extra':links+=tag(b'lnkE',b'')
    channels=4 if binary_alpha else 3
    rgb=b''.join(rgba[i::4] for i in range(channels))
    if invalid=='binaryShortMerge':rgb=rgb[:-w*h]
    if invalid=='binaryMergedAlpha':rgb=rgb[:-1]+bytes([rgb[-1]^255])
    if invalid=='merged':rgb=bytes([rgb[0]^1])+rgb[1:]
    p=psd_icc.srgb();icc=b'8BIM'+struct.pack('>HBBI',1039,0,0,len(p))+p+bytes(len(p)%2)
    raw=struct.pack('>4sH6sHIIHH',b'8BPS',1,bytes(6),3 if invalid=='binaryHeaderThree' else channels,h,w,8,3)+bytes(4)+section(icc)+section(section(info)+bytes(4)+links)+bytes(2)+rgb
    return raw,rgba,png


def request(body,confirm=False,digest=None):
    h=Handler(body,confirm=confirm)
    h.headers['X-PSD-Max-Layers']='1'
    if digest is not None:h.headers['X-PSD-Smart-Exact-Digest']=digest
    return h


def graph(original,current,w=W,h=H):
    assets=[dict(id=aid,type='image',width=w,height=h,duration=5,hasAudio=False) for aid in dict.fromkeys((original,current))]
    return dict(version=1,id='smart',name='Smart',width=1280,height=720,fps=30,
        assets=assets,tracks=[dict(id='v',type='visual',muted=False,name='Proof smart')],
        clips=[dict(NEUTRAL,id='clip',kind='image',assetId=current,trackId='v',x=.5,y=.5,start=0,duration=4,
            sourceIn=0,linkedSource={'version':1,'originalId':original})])


@unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
class SmartExact(unittest.TestCase):
    def test_independent_source_roundtrip_and_canonical_descriptor(self):
        raw,rgba,png=make()
        with tempfile.TemporaryDirectory() as root:
            src=Path(root)/'source.png'
            self.assertEqual(native.verify_document(raw,src),(W,H,'Proof smart'))
            self.assertEqual(src.read_bytes(),png)
            written=native.write(W,H,'Proof smart',png,rgba)
            w,h,name,rect,channels,embedded,profile,merged=legacy.read(written,exact=True)
            self.assertEqual((w,h,name,rect,embedded,profile),(W,H,'Proof smart',(0,0,W,H),png,psd_icc.srgb()))
            self.assertEqual([bytes(channels[k]) for k in (0,1,2,-1)],[rgba[i::4] for i in range(4)])
            self.assertEqual(merged,b''.join(rgba[i::4] for i in range(3)))
            src.unlink();self.assertEqual(native.verify_document(written,src),(W,H,'Proof smart'))
            self.assertEqual(src.read_bytes(),png)
            # Existing identity parser also reads canonical output (no new
            # descriptor variant disguised as a proprietary object).
            self.assertEqual(legacy.read(written)[5],png)
    def test_refuse_external_alias_transform_cache_merge_id_and_hidden_source(self):
        for variant in ('external','alias','transform','cache','merged','id','alpha','extra'):
            with self.subTest(variant=variant),tempfile.TemporaryDirectory() as root:
                raw,_,_=make(invalid=variant)
                with self.assertRaises(ValueError):native.verify_document(raw,Path(root)/'source.png')
    def test_exact_unicode_payload_and_pascal_agreement_only(self):
        for variant in ('unicode_tail','unicode_nul','unicode_alias'):
            with self.subTest(variant=variant),tempfile.TemporaryDirectory() as root:
                raw,_,png=make(invalid=variant);src=Path(root)/'source.png'
                # The old metadata-only dialect accepted these names.
                self.assertEqual(legacy.read(raw)[5],png)
                with self.assertRaises(ValueError):native.verify_document(raw,src)
                self.assertFalse(src.exists())
        with tempfile.TemporaryDirectory() as root:
            raw,rgba,png=make(invalid='unicode_valid');src=Path(root)/'source.png'
            self.assertEqual(native.verify_document(raw,src),(W,H,'Proof smart'))
            canonical=native.write(W,H,'한글 Smart',png,rgba)
            self.assertEqual(native.verify_document(canonical,src),(W,H,'한글 Smart'))

    def test_raw_selected_label_refuses_before_validation_or_asset_reads(self):
        from unittest.mock import Mock
        class Out:
            def __init__(self,p):self.p=p;self.status=None;self.wfile=io.BytesIO()
            def data(self,n):return json.dumps({'project':self.p,'clipId':'clip'}).encode()
            def send_response(self,status):self.status=status
        for name in ('Subject: 01','.Background','...',' trailing','x'*66,'bad\nlabel'):
            p=graph('original','current');p['tracks'][0]['name']=name
            validate,read=Mock(),Mock();out=Out(p)
            with self.assertRaises(ValueError):native.dispatch_export(out,validate,read)
            validate.assert_not_called();read.assert_not_called()
            self.assertIsNone(out.status);self.assertEqual(out.wfile.getvalue(),b'')
        # Even a safe raw label cannot be replaced by a different label
        # through a validator or a different same-ID track mapping.
        p=graph('original','current');altered=json.loads(json.dumps(p))
        altered['tracks'][0]['name']='Different';read=Mock();out=Out(p)
        with self.assertRaises(ValueError):native.dispatch_export(out,lambda _:altered,read)
        read.assert_not_called();self.assertIsNone(out.status)
        self.assertEqual(native.selected_label(p,'clip'),('v','Proof smart'))

    def test_digest_atomic_exact_png_and_current_replacement_restore(self):
        raw,rgba,png=make();changed,rgba2,png2=make(changed=True)
        with tempfile.TemporaryDirectory() as root:
            media=Path(root)/'media';media.mkdir();prior=media/'prior';prior.write_bytes(b'prior')
            status,report=native.dispatch_import(request(raw),fake_store,media)
            digest=hashlib.sha256(raw).hexdigest()
            self.assertEqual((status,report['digest']),(409,digest))
            for bad in (request(raw,True),request(changed,True,digest)):
                self.assertEqual(native.dispatch_import(bad,fake_store,media)[0],422)
                self.assertEqual(set(media.iterdir()),{prior})
            link=os.link;n=0
            def fail(src,dst):
                nonlocal n;n+=1
                if n==2:raise OSError('simulated')
                return link(src,dst)
            with patch('psd_smart_exact.os.link',side_effect=fail):
                self.assertEqual(native.dispatch_import(request(raw,True,digest),fake_store,media)[0],422)
            self.assertEqual(set(media.iterdir()),{prior})
            a=[]
            for data,expected in ((raw,png),(changed,png2)):
                status,r=native.dispatch_import(request(data,True,hashlib.sha256(data).hexdigest()),fake_store,media)
                self.assertEqual(status,201);asset=r['layers'][0]['asset'];a.append(asset)
                self.assertEqual((media/(asset['id']+'.png')).read_bytes(),expected)
            original,current=[v['id'] for v in a]
            lookup={v['id']:v for v in a};read=lambda aid:(lookup[aid],media/(aid+'.png'))
            p=graph(original,current)
            class Out:
                def __init__(self):self.wfile=io.BytesIO();self.status=None
                def data(self,n):return json.dumps({'project':p,'clipId':'clip'}).encode()
                def send_response(self,status):self.status=status
                def safety(self):pass
                def send_header(self,*args):pass
                def end_headers(self):pass
            for aid,expected,expected_rgba in ((current,png2,rgba2),(original,png,rgba)):
                p['clips'][0]['assetId']=aid;out=Out()
                native.dispatch_export(out,lambda p:p,read);self.assertEqual(out.status,200)
                exported=out.wfile.getvalue();src=Path(root)/'verified.png'
                self.assertEqual(native.verify_document(exported,src),(W,H,'Proof smart'))
                self.assertEqual(src.read_bytes(),expected)
                self.assertEqual(exported[-3*W*H:],b''.join(expected_rgba[i::4] for i in range(3)))
            self.assertEqual(prior.read_bytes(),b'prior')
            self.assertEqual((media/(original+'.png')).read_bytes(),png)
            self.assertEqual((media/(current+'.png')).read_bytes(),png2)
    def test_native_saved_linked_source_and_neutral_scope(self):
        from server import validate
        p=graph('original','current');assets={a['id']:(a,None) for a in p['assets']}
        checked=validate(p,isolated_assets=assets)
        self.assertEqual(native.plan(checked,'clip'),(W,H,'Proof smart','current','original'))
        self.assertEqual(validate(checked,isolated_assets=assets)['clips'][0]['linkedSource'],{'version':1,'originalId':'original'})
        for field,value in (('opacity',.5),('rotation',5),('blendMode','multiply'),('x',.1),('effects',[{'type':'posterize'}]),('linkedSource',None)):
            bad=json.loads(json.dumps(checked));bad['clips'][0][field]=value
            with self.assertRaises(ValueError):native.plan(bad,'clip')


if __name__=='__main__':unittest.main()
