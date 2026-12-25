"""Independent positioned bitmap mask rectangle/default and opacity fixtures."""
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import psd_icc
import psd_positioned_mask as native
import psd_matte_export as legacy
from qa.test_psb_720_crop import png
from qa.test_psd_overlay_pair import Handler,fake_store
from srgb_still import NEUTRAL
from qa.positioned_psd_wire import RAW, PROFILES, COMPRESSED_CASES, channels

W,H=12,8
OP=191
NAME='Mask target'


def rect(w=W,h=H):
    return 2,1,w-4,h-2


def sample(w=W,h=H,default=255,changed=False):
    l,t,sw,sh=rect(w,h);base=[];mask=[];coverage=[]
    for y in range(h):
        for x in range(w):
            inside=l<=x<l+sw and t<=y<t+sh
            m=(0,71 if not changed else 101,157,239)[(x+y)%4] if inside else default
            if inside:mask.append(m)
            coverage.append(m)
            base.extend((20+(x%8)*3,123+y%9,211-x%11,192) if m else (0,0,0,0))
    return bytes(base),bytes(mask),bytes(coverage)


def merged(base,coverage,op=OP):
    # Independent floating-point reference, round alpha then opaque RGB over black.
    alpha=[round(a*m*op/65025) for a,m in zip(base[3::4],coverage,strict=True)]
    return b''.join(bytes(round(v*a/255) for v,a in zip(base[k::4],alpha,strict=True)) for k in range(3))


def section(p):return struct.pack('>I',len(p))+p


def fixture(w=W,h=H,*,default=255,op=OP,changed=False,invalid=None,compression=RAW):
    l,t,sw,sh=rect(w,h);p=w*h;base,mask,coverage=sample(w,h,default,changed)
    rgb=merged(base,coverage,op)
    if invalid=='wrongMerged':rgb=bytes((rgb[0]^1,))+rgb[1:]
    if invalid=='hiddenRgb':
        i=coverage.index(0);base=base[:4*i]+b'\x01'+base[4*i+1:]
    if invalid=='concealedAlpha':
        i=coverage.index(0);base=base[:4*i+3]+b'\xff'+base[4*i+4:]
    planes,merged_wire=channels(base,mask,rgb,w,h,sw,sh,compression,invalid)
    if invalid=='maskTrunc':planes[-1]=planes[-1][:-1]
    mask_info=struct.pack('>iiiiBBH',t,l,t+sh,l+sw,128 if invalid=='default' else default,2 if invalid=='flag' else 0,0)
    name=NAME.encode();extra=section(mask_info)+bytes(4)+bytes([len(name)])+name+bytes((-(len(name)+1))%4)
    if invalid=='contradictory':
        text='Different'.encode('utf-16-be')
        extra+=b'8BIMluni'+section(struct.pack('>I',len(text)//2)+text)
    info=(struct.pack('>hiiiiH',-1 if invalid=='negative' else 1,0,0,h,w,5)+
        b''.join(struct.pack('>hI',k,len(data)) for k,data in zip((0,1,2,-1,-2),planes))+
        b'8BIMnorm'+bytes((op,0,2 if invalid=='hidden' else 0,0))+section(extra)+b''.join(planes))
    info+=bytes(len(info)%2)
    profile=psd_icc.srgb();icc=b'8BIM'+struct.pack('>HBBI',1039,0,0,len(profile))+profile+bytes(len(profile)%2)
    raw=(struct.pack('>4sH6sHIIHH',b'8BPS',1,bytes(6),3,h,w,8,3)+bytes(4)+section(icc)+
         section(section(info)+bytes(4))+merged_wire)
    return raw,base,mask,coverage


def request(data,confirm=False,digest=None):
    h=Handler(data,w=W,h=H,confirm=confirm)
    h.headers['X-PSD-Max-Layers']='2'
    if digest is not None:h.headers['X-PSD-Positioned-Mask-Digest']=digest
    return h


def graph(result,w=W,h=H):
    base,matte=result['asset'],result['matteAsset']
    tracks=[dict(id='base',name=result['name'],type='visual',muted=False),
            dict(id='matte',name='Matte',type='visual',muted=True,psdRaster=copy.deepcopy(result['psdMatteOrigin']))]
    tracks[1]['psdRaster']['bounds']=list(tracks[1]['psdRaster']['bounds'])
    clips=[dict(NEUTRAL,id=t['id'],kind='image',trackId=t['id'],assetId=a['id'],x=.5,y=.5,start=0,duration=4,sourceIn=0)
           for t,a in zip(tracks,(base,matte))]
    clips[0].update(opacity=result['opacity'],trackMatte={'track':'matte','mode':'alpha'})
    return dict(version=1,id='positioned',name='Positioned mask',width=w,height=h,fps=30,tracks=tracks,clips=clips,assets=[base,matte])


@unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
class PositionedMask(unittest.TestCase):
    def test_both_outside_defaults_original_source_and_authored_mask_rect(self):
        for default in (0,255):
            raw,base,mask,coverage=fixture(default=default)
            w,h,row=native.read(raw,2,(str(W),str(H)))
            self.assertEqual((row['name'],row['bounds'],row['default'],row['opacity'],row['mask']),(NAME,rect(),default,OP,mask))
            self.assertEqual([row['planes'][k] for k in (0,1,2,-1)],[base[i::4] for i in range(4)])
            self.assertEqual(native.expand(w,h,rect(),default,mask),coverage)
            out=io.BytesIO();native.write(out,w,h,NAME,base,rect(),default,mask,OP)
            self.assertEqual(out.getvalue()[-3*w*h:],raw[-3*w*h:])
            _,_,r=native.read(out.getvalue(),2,(str(W),str(H)));self.assertEqual(r,row)
            # Strict known fullcanvas legacy import still expands a positioned
            # mask; the new exact path now separately retains this rectangle.
            from psd_layers import rasterize
            with tempfile.TemporaryDirectory() as tmp:
                [old]=rasterize(raw,Path(tmp),2,allow_mask=True)
                self.assertEqual(old['mask'],(*rect(),default))
    def test_exact_compressed_mixed_channel_dimensions_and_raw_canonical_export(self):
        for compression in (*PROFILES,((3,2,1,0,0),0)):
            for default in (0,255):
                with self.subTest(compression=compression,default=default):
                    raw,base,mask,coverage=fixture(default=default,compression=compression)
                    w,h,row=native.read(raw,2,(str(W),str(H)))
                    self.assertEqual((w,h,row['bounds'],row['default'],row['opacity'],row['mask'],row['name']),
                                     (W,H,rect(),default,OP,mask,NAME))
                    self.assertEqual([row['planes'][k] for k in (0,1,2,-1)],[base[i::4] for i in range(4)])
                    self.assertEqual(native.expand(w,h,rect(),default,mask),coverage)
                    out=io.BytesIO();native.write(out,w,h,NAME,base,rect(),default,mask,OP)
                    canonical=out.getvalue()
                    self.assertEqual(canonical[-3*w*h:],merged(base,coverage))
                    self.assertEqual(native.read(canonical,2,(str(W),str(H)))[2],row)
    def test_compressed_corruption_and_existing_strict_refusals_both_phases(self):
        failures=(*COMPRESSED_CASES,'wrongMerged','hiddenRgb','concealedAlpha','maskTrunc',
                  'default','flag','contradictory','negative','hidden')
        def no_store(*args,**kwargs):self.fail('Malformed input reached registration')
        for case in failures:
            raw,*_=fixture(invalid=case,compression=PROFILES[-1])
            with self.subTest(case=case):
                with self.assertRaises(ValueError):native.read(raw,2,(str(W),str(H)))
                for h in (request(raw),request(raw,True,hashlib.sha256(raw).hexdigest())):
                    self.assertEqual(native.dispatch_import(h,no_store,None)[0],422)
    def test_malformed_hidden_details_and_mask_flags_rejected(self):
        for variant in ('wrongMerged','hiddenRgb','concealedAlpha','maskTrunc','default','flag','contradictory','negative','hidden'):
            with self.subTest(variant=variant),self.assertRaises(ValueError):
                native.read(fixture(invalid=variant)[0],2,(str(W),str(H)))
        raw,*_=fixture()
        with self.assertRaises(ValueError):native.read(raw,1,(str(W),str(H)))
        with self.assertRaises(ValueError):native.read(raw,2,(str(H),str(W)))
    def test_atomic_source_and_matte_registration_crop_and_replacement_export(self):
        raw,base,mask,coverage=fixture(default=255)
        edited,_,mask2,cover2=fixture(default=255,changed=True)
        digest=hashlib.sha256(raw).hexdigest()
        with tempfile.TemporaryDirectory() as root:
            media=Path(root)/'media';media.mkdir();prior=media/'prior';prior.write_bytes(b'prior')
            status,report=native.dispatch_import(request(raw),fake_store,media)
            self.assertEqual((status,report['digest']),(409,digest))
            for bad in (request(raw,True),request(edited,True,digest)):
                self.assertEqual(native.dispatch_import(bad,fake_store,media)[0],422)
                self.assertEqual(set(media.iterdir()),{prior})
            link=os.link;n=0
            def fail(src,dst):
                nonlocal n;n+=1
                if n==3:raise OSError('simulated')
                return link(src,dst)
            with patch('psd_positioned_mask.os.link',side_effect=fail):
                self.assertEqual(native.dispatch_import(request(raw,True,digest),fake_store,media)[0],422)
            self.assertEqual(set(media.iterdir()),{prior})
            results=[]
            for data,matte in ((raw,coverage),(edited,cover2)):
                status,r=native.dispatch_import(request(data,True,hashlib.sha256(data).hexdigest()),fake_store,media)
                self.assertEqual(status,201);result=r['layers'][0];results.append(result)
                self.assertEqual(result['psdMatteOrigin'],{'bounds':rect(),'positionedMaskDefault':255})
                for asset,expected in ((result['asset'],base),(result['matteAsset'],bytes(v for a in matte for v in (0,0,0,a)))):
                    path=media/(asset['id']+'.png')
                    self.assertEqual(png(path),((W,H),expected,psd_icc.srgb()))
            p=graph(results[0]);p['assets'].append(results[1]['matteAsset'])
            p['clips'][1]['assetId']=results[1]['matteAsset']['id'];p['clips'][0]['opacity']=155/255
            class Out:
                def __init__(self):self.wfile=io.BytesIO();self.status=None
                def data(self,n):return json.dumps({'project':p,'frame':1}).encode()
                def send_response(self,status):self.status=status
                def safety(self):pass
                def send_header(self,*args):pass
                def end_headers(self):pass
            a={a['id']:a for a in p['assets']};out=Out()
            native.dispatch_export(out,lambda p:p,lambda aid:(a[aid],media/(aid+'.png')))
            self.assertEqual(out.status,200)
            self.assertEqual(out.wfile.getvalue()[-3*W*H:],merged(base,cover2,155))
            _,_,r=native.read(out.wfile.getvalue(),2,(str(W),str(H)))
            self.assertEqual((r['bounds'],r['default'],r['mask'],r['opacity']),(rect(),255,mask2,155))
            with self.assertRaises(ValueError):legacy.plan(p,1)
            # Replacement mask with changed values outside the original
            # extent cannot silently grow or flatten that rectangle.
            bad_matte=Path(media/(p['clips'][1]['assetId']+'.png'));bad_matte.unlink()
            import psd_layers
            changed_alpha=b'\x80'+cover2[1:];zeros=bytes(W*H)
            psd_layers.image(bad_matte,W,H,dict(bounds=(0,0,W,H),opacity=255),
                {0:zeros,1:zeros,2:zeros,-1:changed_alpha},psd_icc.srgb())
            blocked=Out()
            with self.assertRaises(ValueError):native.dispatch_export(blocked,lambda p:p,lambda aid:(a[aid],media/(aid+'.png')))
            self.assertIsNone(blocked.status);self.assertEqual(blocked.wfile.getvalue(),b'')
            self.assertEqual(prior.read_bytes(),b'prior')
    def test_exact_base_labels_and_separate_registered_png_names(self):
        from server import slug,validate
        raw,*_=fixture()
        w,h,row=native.read(raw,2,(str(W),str(H)))
        def store(path,ident,name,**kw):
            return fake_store(path,ident,slug(name),**kw)
        with tempfile.TemporaryDirectory() as root:
            media=Path(root)/'media';media.mkdir()
            for name,stem in (('Subject: 01','Subject_ 01'),('.Background','Background'),('...','Layer')):
                with self.subTest(name=name):
                    result=native.register(w,h,dict(row,name=name),store,media)
                    self.assertEqual(result['name'],name)
                    self.assertEqual(result['asset']['name'],stem+'.png')
                    self.assertEqual(result['matteAsset']['name'],stem+' matte.png')
                    # Actual native validator at supported canvas size.
                    result['asset'].update(width=1280,height=720)
                    result['matteAsset'].update(width=1280,height=720)
                    p=graph(result,1280,720);assets={a['id']:(a,None) for a in p['assets']}
                    p['tracks'].append(dict(id='plain',name='Subject: 01',type='visual'))
                    checked=validate(p,isolated_assets=assets)
                    self.assertEqual(checked['tracks'][0]['name'],name)
                    self.assertEqual(checked['tracks'][-1]['name'],'Subject_ 01')
                    reopened=validate(json.loads(json.dumps(checked)),isolated_assets=assets)
                    self.assertEqual(native.plan(reopened,1)[2],name)
                    edited=copy.deepcopy(reopened);edited['tracks'][0]['name']='Mask / target.'
                    self.assertEqual(native.plan(validate(edited,isolated_assets=assets),1)[2],'Mask / target.')
                    for invalid in (' Mask target ','Invalid\nname'):
                        bad=copy.deepcopy(p);bad['tracks'][0]['name']=invalid
                        with self.assertRaises(ValueError):validate(bad,isolated_assets=assets)
                    for bad_mode in ('luma','alias','duplicate'):
                        bad=copy.deepcopy(edited)
                        if bad_mode=='luma':bad['clips'][0]['trackMatte']['mode']='luma'
                        elif bad_mode=='alias':bad['clips'][1]['assetId']=bad['clips'][0]['assetId']
                        else:bad['clips'].append(dict(bad['clips'][0],id='second',start=4))
                        with self.assertRaises(ValueError):validate(bad,isolated_assets=assets)

    def test_actual_project_metadata_validation_and_neutral_plan(self):
        from server import validate
        result=dict(name=NAME,opacity=OP/255,asset=dict(id='base',name='Base.png',type='image',width=1280,height=720,duration=5,hasAudio=False),
            matteAsset=dict(id='mask',name='Mask.png',type='image',width=1280,height=720,duration=5,hasAudio=False),
            psdMatteOrigin={'bounds':[120,160,300,200],'positionedMaskDefault':0})
        p=graph(result,1280,720);assets={a['id']:(a,None) for a in p['assets']}
        checked=validate(p,isolated_assets=assets)
        self.assertEqual(checked['tracks'][1]['psdRaster'],result['psdMatteOrigin'])
        self.assertEqual(validate(checked,isolated_assets=assets)['tracks'][1]['psdRaster'],result['psdMatteOrigin'])
        self.assertEqual(native.plan(checked,1),(1280,720,NAME,'base','mask',(120,160,300,200),0,OP))
        for variant in ('alias','luma','opacity','span','rgbmeta'):
            bad=copy.deepcopy(checked)
            if variant=='alias':bad['clips'][1]['assetId']='base'
            elif variant=='luma':bad['clips'][0]['trackMatte']['mode']='luma'
            elif variant=='opacity':bad['clips'][0]['opacity']=.5
            elif variant=='span':bad['clips'][1]['duration']=1
            else:bad['tracks'][0]['psdRaster']=dict(bounds=[0,0,1280,720],ordinaryExact=True)
            with self.subTest(variant=variant),self.assertRaises(ValueError):native.plan(bad,1)
        for invalid in (True,128):
            bad=copy.deepcopy(p);bad['tracks'][1]['psdRaster']['positionedMaskDefault']=invalid
            with self.assertRaises(ValueError):validate(bad,isolated_assets=assets)


if __name__=='__main__':unittest.main()
