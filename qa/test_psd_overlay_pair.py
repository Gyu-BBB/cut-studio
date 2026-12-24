"""Independent opaque Overlay two-raster PSD data-only roundtrip."""
import hashlib
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import psd_blend_import as native
import psd_export_layers as writer
import psd_icc
from psd_io import HEADER
from qa.test_psb_720_crop import png

W,H=4,2
BASE_RGB=((0,127,128),(255,63,191),(27,159,233),(127,128,0))
TOP_RGB=((255,201,27),(5,190,15),(254,0,60),(0,255,255))


def pixels(w,h,variant=False):
    # Four-row repeated independent pattern, avoiding per-frame Python
    # integer lists for the later bounded native HTTP 720p witness.
    base=[];upper=[];merged=[]
    for y in range(4):
        pattern_base=bytearray();pattern_upper=bytearray();pattern_merged=bytearray()
        for x in range(4):
            b=BASE_RGB[(x+y)%4];f=TOP_RGB[(x+2*y+int(variant))%4]
            pattern_base.extend((*b,255));pattern_upper.extend((*f,255))
            # Independent numeric oracle; 255 odd means no exact half ties.
            pattern_merged.extend((*[round(2*low*high/255 if low<128 else
                255-2*(255-low)*(255-high)/255) for low,high in zip(b,f)],255))
        for pattern,rows in ((pattern_base,base),(pattern_upper,upper),(pattern_merged,merged)):
            rows.append(bytes(pattern)*(w//4)+bytes(pattern[:(w%4)*4]))
    return tuple(b''.join(rows)*(h//4)+b''.join(rows[:h%4]) for rows in (base,upper,merged))


def section(data):return struct.pack('>I',len(data))+data


def fixture(w=W,h=H,*,variant=False,alpha=False,opacity=False,hidden=False,wrong_merge=False,
            crop=False,negative_count=False,masked=False,mode=b'over'):
    base,upper,merged=pixels(w,h,variant)
    if alpha:upper=upper[:3]+b'\xfe'+upper[4:]
    if wrong_merge:merged=bytes([merged[0]^1])+merged[1:]
    def row(bounds,raw,blend,op=255,flags=0,mask=False):
        top,left,bottom,right=bounds;area=(right-left)*(bottom-top)
        planes=[raw[k::4] for k in range(4)]
        ids=[0,1,2,-1]
        extra=bytes(8)+b'\x03row'
        if mask:
            extra=section(struct.pack('>iiiiBBH',0,0,h,w,0,0,0))+bytes(4)+b'\x03row'
            ids.append(-2);planes.append(bytes([255])*area)
        rec=struct.pack('>iiiiH',*bounds,len(ids))
        rec+=b''.join(struct.pack('>hI',k,len(p)+2) for k,p in zip(ids,planes))
        rec+=b'8BIM'+blend+bytes((op,0,flags,0))+section(extra)
        return rec,b''.join(bytes(2)+p for p in planes)
    upper_bounds=(0,0,h,w-1) if crop else (0,0,h,w)
    if crop:upper=b''.join(upper[y*w*4:(y*w+w-1)*4] for y in range(h))
    rows=[row(upper_bounds,upper,mode,254 if opacity else 255,2 if hidden else 0,masked),
          row((0,0,h,w),base,b'norm')]
    layer=struct.pack('>h',-2 if negative_count else 2)+b''.join(r for r,_ in rows)+b''.join(p for _,p in rows)
    layer+=bytes(len(layer)%2)
    profile=psd_icc.resource_bytes(psd_icc.srgb())
    return HEADER.pack(b'8BPS',1,bytes(6),3,h,w,8,3)+bytes(4)+section(profile)+section(section(layer)+bytes(4))+bytes(2)+b''.join(merged[k::4] for k in range(3))


class Handler:
    def __init__(self,body,*,w=W,h=H,confirm=False,digest=None):
        self.body=body;self.headers={'X-PSD-Max-Layers':'2','X-PSD-Project-Width':str(w),'X-PSD-Project-Height':str(h)}
        if confirm:self.headers['X-PSD-Confirm-Loss']='1'
        if digest is not None:self.headers['X-PSD-Blend-Digest']=digest
    def data(self,limit):
        if len(self.body)>limit:raise ValueError()
        return self.body
    def payload(self,status,data):return status,data


def fake_store(path,ident,name,*,media_dir,**kwargs):
    assert kwargs.get('private_png_import') is True
    (w,h),_,_=png(path)
    target=media_dir/(ident+'.png');target.write_bytes(path.read_bytes())
    asset=dict(id=ident,name=name,type='image',width=w,height=h,hasAudio=False,url='/media/'+ident)
    (media_dir/(ident+'.json')).write_text(json.dumps(dict(asset,filename=target.name)))
    return asset


@unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
class OverlayPair(unittest.TestCase):
    def test_independent_exact_planes_and_writer_roundtrip(self):
        base,upper,merged=pixels(W,H)
        raw=fixture();w,h,records=native.read(raw,2,(str(W),str(H)))
        self.assertEqual((w,h),(W,H))
        self.assertEqual([r['blendMode'] for r,_ in records],['normal','overlay'])
        for (row,channels),src in zip(records,(base,upper)):
            self.assertEqual(row['opacity'],255);self.assertEqual(row['bounds'],(0,0,W,H))
            self.assertEqual([bytes(channels[k]) for k in (0,1,2,-1)],[src[k::4] for k in range(4)])
        packet=json.dumps(dict(width=W,height=H,names=['Base','Overlay'],upperBlend='overlay')).encode()
        snapshot=writer.snapshot(struct.pack('>I',len(packet))+packet+merged+base+upper)
        out=io.BytesIO();writer.encode(out,*snapshot,profile=psd_icc.srgb())
        self.assertEqual(out.getvalue()[-3*W*H:],raw[-3*W*H:])
        self.assertIn(b'8BIMover',out.getvalue())
        restored=native.read(out.getvalue(),2,(str(W),str(H)))[2]
        self.assertEqual([[bytes(p[k]) for k in (0,1,2,-1)] for _,p in restored],
                         [[src[k::4] for k in range(4)] for src in (base,upper)])

    def test_new_scope_no_alpha_crop_visibility_opacity_masks_or_merged_tolerance(self):
        base,upper,merged=pixels(W,H)
        for field in ('alpha','opacity','hidden','wrong_merge','crop','negative_count','masked'):
            with self.subTest(field=field),self.assertRaises(ValueError):
                native.read(fixture(**{field:True}),2,(str(W),str(H)))
        for bad in (base[:3]+b'\xfe'+base[4:],):
            with self.assertRaises(ValueError):
                writer.check_blend('overlay',W,H,merged,[('Base',bad),('Upper',upper)])
        with self.assertRaises(ValueError):
            writer.check_blend('overlay',W,H,merged,[('Base',base),('Upper',upper[:3]+b'\xfe'+upper[4:])])
        with self.assertRaises(ValueError):
            writer.check_blend('overlay',W,H,bytes([merged[0]^1])+merged[1:],[('Base',base),('Upper',upper)])

    def test_consent_digest_exact_registered_png_and_atomic_rollback(self):
        raw=fixture();base,upper,_=pixels(W,H)
        with tempfile.TemporaryDirectory() as d:
            media=Path(d)/'media';media.mkdir();prior=media/'prior';prior.write_bytes(b'unchanged')
            before=set(media.iterdir())
            status,report=native.dispatch(Handler(raw),fake_store,media)
            self.assertEqual(status,409);self.assertEqual(report['digest'],hashlib.sha256(raw).hexdigest())
            self.assertEqual(report['report']['issues'],[dict(code='blend_pair_overlay_ready',level='notice',tag='overlay')])
            from qa.test_psd_blend_import import NativeBlendImport
            legacy=NativeBlendImport().pair('multiply',bytes((56,96,120,255)))
            for changed in (Handler(raw,confirm=True),Handler(fixture(variant=True),confirm=True,digest=report['digest']),
                            Handler(legacy,w=2,h=1,confirm=True,digest=report['digest'])):
                self.assertEqual(native.dispatch(changed,fake_store,media)[0],422)
                self.assertEqual(set(media.iterdir()),before)
            real_link=native.os.link;n=0
            def fail(src,dst):
                nonlocal n;n+=1
                if n==3:raise OSError('simulated collision')
                return real_link(src,dst)
            with patch.object(native.os,'link',side_effect=fail):
                self.assertEqual(native.dispatch(Handler(raw,confirm=True,digest=report['digest']),fake_store,media)[0],422)
            self.assertEqual(set(media.iterdir()),before)
            status,result=native.dispatch(Handler(raw,confirm=True,digest=report['digest']),fake_store,media)
            self.assertEqual(status,201)
            for row,src in zip(result['layers'],(base,upper)):
                self.assertEqual(png(media/(row['asset']['id']+'.png')),((W,H),src,psd_icc.srgb()))
            self.assertEqual(prior.read_bytes(),b'unchanged')
            self.assertEqual(len(set(media.iterdir())-before),4)


if __name__=='__main__':unittest.main()
