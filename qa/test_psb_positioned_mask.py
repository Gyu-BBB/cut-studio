"""Prepared independent PSB v2 wire and owned-capture regressions."""
import copy
import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import zlib

import psd_icc
import psb_positioned_mask as p
from qa.test_psd_positioned_mask import sample,merged,rect,graph,NAME,OP,W,H
from qa.test_psd_overlay_pair import Handler
from psd_normal_matte import decode_bytes

def sect(x):return struct.pack('>I',len(x))+x

def stream(data,w,code):
    rows=[data[i:i+w] for i in range(0,len(data),w)]
    prefix=struct.pack('>H',code)
    if code==0:return prefix+data
    if code==1:
        packets=[bytes([len(r)-1])+r for r in rows]
        return prefix+b''.join(struct.pack('>I',len(r)) for r in packets)+b''.join(packets)
    if code==3:data=b''.join(r[:1]+bytes((b-a)%256 for a,b in zip(r[:-1],r[1:],strict=True)) for r in rows)
    return prefix+zlib.compress(data)

def fixture(default=255,code=0,invalid=None):
    l,t,sw,sh=rect();base,mask,coverage=sample(default=default)
    rgb=merged(base,coverage)
    if invalid=='merged':rgb=bytes([rgb[0]^1])+rgb[1:]
    if invalid in ('concealed','alpha'):
        i=coverage.index(0)*4+(3 if invalid=='alpha' else 0);base=base[:i]+b'\xff'+base[i+1:]
    planes=[stream(base[k::4],W,code) for k in range(4)]+[stream(mask,sw,code)]
    if invalid=='stream':planes[-1]+=b'\0'
    if invalid=='table':
        assert code==1
        planes[-1]=planes[-1][:2]+struct.pack('>I',0)+planes[-1][6:]
    lengths=[len(v) for v in planes]
    if invalid=='length64':lengths[-1]+=1<<32
    name=NAME.encode('ascii');uni=NAME.encode('utf-16-be')
    extra=sect(struct.pack('>iiiiBBH',t,l,t+sh,l+sw,127 if invalid=='default' else default,2 if invalid=='flag' else 0,0))
    extra+=bytes(4)+bytes([len(name)])+name+bytes((-len(name)-1)%4)+b'8BIMluni'+sect(struct.pack('>I',len(uni)//2)+uni)
    info=struct.pack('>hiiiiH',1,0,0,H,W,5)+b''.join(struct.pack('>hQ',k,n) for k,n in zip((0,1,2,-1,-1 if invalid=='duplicate' else -2),lengths,strict=True))
    info+=b'8BIMnorm'+bytes((OP,0,2 if invalid=='hidden' else 0,0))+sect(extra)+b''.join(planes)
    info+=bytes((-len(info))%4)
    profile=psd_icc.srgb();icc=b'8BIM'+struct.pack('>HBBI',1039,0,0,len(profile))+profile+bytes(len(profile)%2)
    raw=struct.pack('>4sH6sHIIHH',b'8BPS',1 if invalid=='version' else 2,bytes(6),3,H,W,8,3)+bytes(4)+sect(icc)
    return raw+struct.pack('>QQ',len(info)+12,len(info))+info+bytes(4)+stream(rgb,W,code),base,mask,coverage

class PositionedPSB(unittest.TestCase):
    def test_four_compressions_two_defaults_independent_raw_bytes(self):
        for default in (0,255):
            for code in range(4):
                with self.subTest(default=default,code=code):
                    raw,base,mask,coverage=fixture(default,code)
                    w,h,row=p.read(raw,2,(str(W),str(H)))
                    self.assertEqual((w,h,row['bounds'],row['default'],row['name'],row['opacity'],row['mask']),(W,H,rect(),default,NAME,OP,mask))
                    self.assertEqual(b''.join(row['planes'][k] for k in (0,1,2,-1)),b''.join(base[k::4] for k in range(4)))
                    canonical=p.write(w,h,NAME,base,rect(),default,mask,OP)
                    self.assertEqual(canonical,fixture(default,0)[0])
                    result,files=p.prepared(w,h,row)
                    self.assertEqual(decode_bytes(files[result['asset']['id']+'.png'],w,h),base)
                    self.assertEqual(decode_bytes(files[result['matteAsset']['id']+'.png'],w,h),b''.join(bytes((0,0,0,a)) for a in coverage))
                    self.assertEqual(result['psdMatteOrigin'],{'bounds':list(rect()),'positionedMaskDefault':default})
    def test_closed_wire_refusals(self):
        for invalid in ('merged','concealed','alpha','stream','table','length64','flag','default','duplicate','hidden','version'):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                p.read(fixture(0,1 if invalid=='table' else 0,invalid)[0],2,(str(W),str(H)))
        raw=fixture()[0]
        for cap,geo in ((1,(str(W),str(H))),(2,('01',str(H))),(17,(str(W),str(H)))):
            with self.assertRaises(ValueError):p.read(raw,cap,geo)
    def test_preview_approval_and_uncertain_publication(self):
        raw=fixture()[0];digest=hashlib.sha256(raw).hexdigest();h=Handler(raw,w=W,h=H)
        with patch.object(p.safe,'publish') as publish:
            status,reply=p.dispatch_import(h,None)
            self.assertEqual((status,reply['digest'],reply['report']['format']),(409,digest,'PSB'));publish.assert_not_called()
            h.headers.update({'X-PSD-Confirm-Loss':'1',p.DIGEST:'0'*64})
            self.assertEqual(p.dispatch_import(h,None)[0],422);publish.assert_not_called()
            h.headers[p.DIGEST]=digest
            status,result=p.dispatch_import(h,None)
            self.assertEqual((status,result['mode'],len(result['layers'])),(201,'psb-positioned-mask',1))
            publish.assert_called_once()
            def uncertain(media,files,progress):
                progress[0]=True;raise OSError()
            publish.side_effect=uncertain
            self.assertEqual(p.dispatch_import(h,None),(500,{'error':'Mask asset publication uncertain; inspect media before retrying.','publicationUncertain':True}))
    def test_held_source_export_and_substitution(self):
        raw,base,mask,_=fixture(0);_,_,row=p.read(raw,2,(str(W),str(H)))
        result,files=p.prepared(W,H,row);project=graph(result)
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder).resolve()
            for name,body in files.items():(root/name).write_bytes(body)
            before={f.name:f.read_bytes() for f in root.iterdir()}
            def validate(d,*,isolated_assets):
                self.assertEqual(set(isolated_assets),{a['id'] for a in d['assets']})
                self.assertEqual([isolated_assets[a['id']][0] for a in d['assets']],d['assets'])
                return copy.deepcopy(d)
            self.assertEqual(p.captured_export(project,0,validate,root),raw)
            for key,value in (('lutId','some-lut'),('lutName','unknown'),('frei0rStillInvert',True),('effects',[{'type':'unknown'}])):
                bad=copy.deepcopy(project);bad['clips'][0][key]=value
                with self.assertRaises(ValueError),patch.object(p,'captured',side_effect=AssertionError('resource capture must not begin')):
                    p.captured_export(bad,0,lambda *a,**kw: self.fail('validate must not be invoked'),root)
            self.assertEqual({f.name:f.read_bytes() for f in root.iterdir()},before)
            aid=project['assets'][0]['id']
            def substitute(d,*,isolated_assets):
                (root/(aid+'.json')).write_bytes(before[aid+'.json']+b' ')
                return copy.deepcopy(d)
            with self.assertRaises(ValueError):p.captured_export(project,0,substitute,root)
            (root/(aid+'.json')).unlink();(root/(aid+'.json')).symlink_to(root/(project['assets'][1]['id']+'.json'))
            with self.assertRaises(ValueError):p.captured_export(project,0,validate,root)
