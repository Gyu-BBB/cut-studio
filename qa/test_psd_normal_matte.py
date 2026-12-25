"""Independent tiny normal/opacity/mask oracle and native handler unit tests."""
import hashlib
import io
import json
import tempfile
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

import psd_icc
import psd_normal_matte as native
from qa.test_psd_overlay_pair import fake_store,Handler,section
from qa.test_psb_720_crop import png
from srgb_still import NEUTRAL

W,H=4,2
OP=191
BASE=bytes((20,127,255,255, 211,0,88,255, 93,201,45,255, 0,255,180,255))*2
UPPER=bytes((210,90,0,255, 2,238,102,255, 202,11,244,255, 255,0,10,255))*2
MASK=bytes((40,91,153,230,80,160,199,90))


def oracle(base,upper,mask,op):
    return bytes(round(b*(1-m*op/(255*255))+u*m*op/(255*255))
                 for b,u,m in zip(base,upper,mask,strict=True))


def fixture(*,mask=MASK,op=OP,base=BASE,upper=UPPER,bad_merge=False,mode=b'norm',flags=0,count=2,
             untagged=False,default=0,crop=False,names=('row','row')):
    pixels=W*H
    def record(raw,blend,opacity,hidden,m=None,*,name):
        keys=[0,1,2,-1];planes=[raw[k::4] for k in range(4)]
        extra=bytes(4)
        if m is not None:
            keys.append(-2);planes.append(m)
            extra=section(struct.pack('>iiiiBBH',0,0,H,W,default,0,0))
        label=name.encode('ascii');extra+=bytes(4)+bytes((len(label),))+label+bytes((-(len(label)+1))%4)
        bounds=(0,0,H,W-1 if crop and m is not None else W)
        rec=struct.pack('>iiiiH',*bounds,len(keys))+b''.join(struct.pack('>hI',k,pixels+2) for k in keys)
        return rec+b'8BIM'+blend+bytes((opacity,0,hidden,0))+section(extra),b''.join(bytes(2)+p for p in planes)
    t,tp=record(upper,mode,op,flags,mask,name=names[1]);b,bp=record(base,b'norm',255,0,name=names[0])
    layers=struct.pack('>h',count)+t+b+tp+bp;layers+=bytes(len(layers)%2)
    merged=b''.join(oracle(base[k::4],upper[k::4],mask,op) for k in range(3))
    if bad_merge:merged=bytes((merged[0]^1,))+merged[1:]
    profile=psd_icc.srgb()
    resource=b'8BIM'+struct.pack('>HBBI',1039,0,0,len(profile))+profile+bytes(len(profile)%2)
    return (struct.pack('>4sH6sHIIHH',b'8BPS',1,bytes(6),3,H,W,8,3)+bytes(4)+
        section(b'' if untagged else resource)+section(section(layers)+bytes(4))+bytes(2)+merged)


def handler(data,confirm=False,digest=None,capacity=3):
    h=Handler(data,confirm=confirm)
    h.headers['X-PSD-Max-Layers']=str(capacity)
    if digest is not None:h.headers['X-PSD-Normal-Matte-Digest']=digest
    return h


@unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
class NormalMatte(unittest.TestCase):
    def test_exact_read_and_independent_composite_roundtrip(self):
        raw=fixture();w,h,base,upper=native.read(raw,3,(str(W),str(H)))
        for row,rgba in ((base,BASE),(upper,UPPER)):
            self.assertEqual(row['bounds'],(0,0,W,H))
            self.assertEqual([row['planes'][k] for k in (0,1,2,-1)],[rgba[k::4] for k in range(4)])
        self.assertEqual(upper['planes'][-2],MASK);self.assertEqual(upper['opacity'],OP)
        out=io.BytesIO()
        native.encode(out,w,h,['Base','Upper'],BASE,UPPER,MASK,OP,psd_icc.srgb())
        self.assertEqual(out.getvalue()[-3*W*H:],raw[-3*W*H:])
        _,_,base2,upper2=native.read(out.getvalue(),3,(str(W),str(H)))
        self.assertEqual(base2['planes'],base['planes']);self.assertEqual(upper2['planes'],upper['planes'])
        self.assertEqual((base2['name'],upper2['name'],upper2['opacity']),('Base','Upper',OP))
    def test_strict_refusals(self):
        bad=[{'mask':bytes((0,))+MASK[1:]},{'mask':bytes((255,))+MASK[1:]},{'op':0},{'op':255},
            {'base':BASE[:3]+b'\xfe'+BASE[4:]},{'upper':UPPER[:3]+b'\x00'+UPPER[4:]},{'bad_merge':True},
            {'mode':b'mul '},{'flags':2},{'count':-2},{'untagged':True},{'default':255},{'crop':True}]
        for variant in bad:
            with self.subTest(variant=variant),self.assertRaises(ValueError):
                native.read(fixture(**variant),3,(str(W),str(H)))
        for capacity,geometry in ((2,('4','2')),(3,('2','4'))):
            with self.assertRaises(ValueError):native.read(fixture(),capacity,geometry)
        for m,op in ((bytes(len(MASK)),OP),(MASK,255),(b'\xff'*len(MASK),OP)):
            with self.assertRaises(ValueError):native.encode(io.BytesIO(),W,H,['Base','Upper'],BASE,UPPER,m,op,psd_icc.srgb())
    def test_digest_three_pngs_and_atomic_publication(self):
        raw=fixture()
        with tempfile.TemporaryDirectory() as t:
            media=Path(t)/'media';media.mkdir();prior=media/'prior';prior.write_bytes(b'prior')
            status,p=native.dispatch_import(handler(raw),fake_store,media)
            digest=hashlib.sha256(raw).hexdigest()
            self.assertEqual((status,p['digest']),(409,digest))
            for changed in (handler(raw,True),handler(fixture(op=190),True,digest),handler(raw,True,digest,2)):
                self.assertEqual(native.dispatch_import(changed,fake_store,media)[0],422)
                self.assertEqual(set(media.iterdir()),{prior})
            link=native.os.link;n=0
            def fail(src,dst):
                nonlocal n;n+=1
                if n==5:raise OSError('simulated')
                return link(src,dst)
            with patch.object(native.os,'link',side_effect=fail):
                self.assertEqual(native.dispatch_import(handler(raw,True,digest),fake_store,media)[0],422)
            self.assertEqual(set(media.iterdir()),{prior})
            status,result=native.dispatch_import(handler(raw,True,digest),fake_store,media)
            self.assertEqual(status,201);b,u=result['layers']
            matte=bytes(x for m in MASK for x in (0,0,0,m))
            self.assertEqual((b['opacity'],u['opacity']),(1,OP/255))
            for a,src in ((b['asset'],BASE),(u['asset'],UPPER),(u['matteAsset'],matte)):
                path=media/(a['id']+'.png')
                self.assertEqual(png(path),((W,H),src,psd_icc.srgb()))
                self.assertEqual(native.decode(a,path,W,H),src)
            self.assertEqual(len(set(media.iterdir())),7);self.assertEqual(prior.read_bytes(),b'prior')
    def test_long_layer_label_and_actual_png_matte_name(self):
        from server import slug
        names=('B'*80,'U'*80)
        raw=fixture(names=names)
        with tempfile.TemporaryDirectory() as t:
            media=Path(t)/'media';media.mkdir()
            def store(path,ident,name,**kwargs):
                return fake_store(path,ident,slug(name),**kwargs)
            status,result=native.dispatch_import(handler(raw,True,hashlib.sha256(raw).hexdigest()),store,media)
            self.assertEqual(status,201)
            base,upper=result['layers']
            self.assertEqual((base['name'],upper['name']),names)
            for asset in (base['asset'],upper['asset'],upper['matteAsset']):
                self.assertTrue(asset['name'].endswith('.png'))
                self.assertLessEqual(len(asset['name']),80)
                stored=json.loads((media/(asset['id']+'.json')).read_text())
                self.assertEqual(stored['name'],asset['name'])
            self.assertTrue(upper['matteAsset']['name'].endswith(' matte.png'))
            # Preserve the full PSD track label, rather than truncating it
            # to match the asset name or dropping the matte suffix.
            out=io.BytesIO();native.encode(out,W,H,list(names),BASE,UPPER,MASK,OP,psd_icc.srgb())
            _,_,b,u=native.read(out.getvalue(),3,(str(W),str(H)))
            self.assertEqual((b['name'],u['name']),names)
            def bad_store(path,ident,name,**kwargs):
                return fake_store(path,ident,'missing-extension',**kwargs)
            before=set(media.iterdir())
            self.assertEqual(native.dispatch_import(handler(raw,True,hashlib.sha256(raw).hexdigest()),bad_store,media)[0],422)
            self.assertEqual(set(media.iterdir()),before)

    def test_export_plan_preserves_fractional_opacity_and_refuses_shape_changes(self):
        def make():
            tracks=[dict(id=i,name=i,type='visual',muted=i=='matte') for i in ('base','upper','matte')]
            clips=[dict(NEUTRAL,id=t['id'],kind='image',trackId=t['id'],assetId=t['id'],x=.5,y=.5,start=0,duration=4) for t in tracks]
            clips[1].update(opacity=OP/255,trackMatte={'mode':'alpha','track':'matte'})
            return dict(width=W,height=H,fps=30,tracks=tracks,clips=clips,assets=[dict(id=t['id'],name=t['id']+'.png',width=W,height=H) for t in tracks])
        project=make();self.assertEqual(native.plan(project,1),(W,H,['base','upper'],['base','upper','matte'],OP))
        for field,val in (('opacity',.5),('blendMode','multiply'),('rotation',5),('x',.4),('trackMatte',{'mode':'luma','track':'matte'})):
            project=make();project['clips'][1][field]=val
            with self.assertRaises(ValueError):native.plan(project,1)
        for changes,frame in (({'duration':1},1),({'start':1,'duration':3},40)):
            project=make();project['clips'][2].update(changes)
            with self.assertRaises(ValueError):native.plan(project,frame)
        project=make();project['assets'][2]['name']='matte-without-png'
        with self.assertRaises(ValueError):native.plan(project,1)
        project=make();project['clips'][2]['duration']=5
        self.assertEqual(native.plan(project,1),(W,H,['base','upper'],['base','upper','matte'],OP))

    def test_native_export_handler_and_mutated_matte_rejection(self):
        class Out:
            wfile=io.BytesIO()
            def __init__(self,p):self.p=p;self.wfile=io.BytesIO();self.status=None
            def data(self,n):return json.dumps({'project':self.p,'frame':1}).encode()
            def send_response(self,status):self.status=status
            def safety(self):pass
            def send_header(self,*args):pass
            def end_headers(self):pass
        with tempfile.TemporaryDirectory() as t:
            media=Path(t)/'media';media.mkdir()
            raw=fixture();status,result=native.dispatch_import(handler(raw,True,hashlib.sha256(raw).hexdigest()),fake_store,media)
            self.assertEqual(status,201);base,upper=result['layers']
            items=[base['asset'],upper['asset'],upper['matteAsset']]
            tracks=[dict(id=i,name=i,type='visual',muted=i=='matte') for i in ('base','upper','matte')]
            clips=[dict(NEUTRAL,id=t['id'],kind='image',trackId=t['id'],assetId=a['id'],x=.5,y=.5,start=0,duration=4) for t,a in zip(tracks,items)]
            clips[1].update(opacity=OP/255,trackMatte={'mode':'alpha','track':'matte'})
            project=dict(width=W,height=H,fps=30,tracks=tracks,clips=clips,assets=items)
            lookup={a['id']:a for a in items}
            read=lambda aid:(lookup[aid],media/(aid+'.png'))
            out=Out(project);native.dispatch_export(out,lambda p:p,read)
            self.assertEqual(out.status,200)
            self.assertEqual(out.wfile.getvalue()[-3*W*H:],raw[-3*W*H:])
            # The validated metadata must also agree with the actual asset
            # read at export, even if the name changed since validation.
            def changed_name(aid):
                asset,path=read(aid)
                return ({**asset,'name':'no-longer-png'},path) if aid==items[2]['id'] else (asset,path)
            out=Out(project)
            with self.assertRaises(ValueError):native.dispatch_export(out,lambda p:p,changed_name)
            self.assertIsNone(out.status);self.assertEqual(out.wfile.getvalue(),b'')
            path=read(items[2]['id'])[1];path.unlink()
            import psd_layers
            psd_layers.image(path,W,H,dict(bounds=(0,0,W,H),opacity=255),
                {0:b'\x01'+bytes(W*H-1),1:bytes(W*H),2:bytes(W*H),-1:MASK},psd_icc.srgb())
            out=Out(project)
            with self.assertRaises(ValueError):native.dispatch_export(out,lambda p:p,read)
            self.assertIsNone(out.status);self.assertEqual(out.wfile.getvalue(),b'')


if __name__=='__main__':unittest.main()
