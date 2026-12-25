"""Compact independent PSD bytes and pure native-route visibility contract."""
import copy
import hashlib
import io
import json
import struct
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock,patch

import psd_icc
import psd_ordinary_exact as native
from qa.test_psd_ordinary_exact import source_rows,section,compressed,request
from qa.test_psd_nested_folders import merged,expanded,graph

W,H=12,8
HIDDEN=2


def fixture(hidden=(HIDDEN,),*,wrong_merged=False,concealed=False,flags=2,mode='mixed'):
    rows=source_rows(W,H)
    visible=[r for i,r in enumerate(rows) if i not in hidden]
    # Even malformed hidden-base case retains full independent raster stream;
    # it must fail visibility admission before the stored merge matters.
    composite=merged(rows if wrong_merged or 0 in hidden else visible,W,H)
    if concealed:
        rows[HIDDEN]['rgba']=b'\x01'+rows[HIDDEN]['rgba'][1:]
    records=[]
    for i,row in reversed(list(enumerate(rows))):
        x,y,w,h=row['bounds'];op=row['opacity']
        planes=[]
        for j,key in enumerate((0,1,2,-1)):
            plane=row['rgba'][j::4]
            planes.append((key,compressed([plane[k*w:(k+1)*w] for k in range(h)],
                mode=='rle' or mode=='mixed' and (i+j)%2==0)))
        name=row['name'].encode('ascii');extra=bytes(8)+bytes([len(name)])+name+bytes((-(len(name)+1))%4)
        rec=struct.pack('>iiiiH',y,x,y+h,x+w,4)+b''.join(struct.pack('>hI',key,len(p)) for key,p in planes)
        rec+=b'8BIMnorm'+bytes((op,0,flags if i in hidden else 0,0))+section(extra)
        records.append((rec,b''.join(p for _,p in planes)))
    info=struct.pack('>h',len(records))+b''.join(r for r,_ in records)+b''.join(p for _,p in records)
    info+=bytes(len(info)%2)
    profile=psd_icc.srgb()
    icc=b'8BIM'+struct.pack('>HBBI',1039,0,0,len(profile))+profile+bytes(len(profile)%2)
    flat=[composite[k::4][y*W:(y+1)*W] for k in range(3) for y in range(H)]
    return struct.pack('>4sH6sHIIHH',b'8BPS',1,bytes(6),3,H,W,8,3)+bytes(4)+section(icc)+section(section(info)+bytes(4))+compressed(flat,mode!='raw')


def independently_check_raw(raw,hidden=(HIDDEN,)):
    # Parse exported layer flags, dimensions, RAW planes, and merged RGB
    # without native parser. Compare source pixels even for the muted row.
    pos=26
    for _ in range(2):
        size=struct.unpack_from('>I',raw,pos)[0];pos+=4+size
    lm,info,count=struct.unpack_from('>IIh',raw,pos);pos+=10
    rows=source_rows(W,H);assert count==len(rows)
    payload=[]
    for i,row in reversed(list(enumerate(rows))):
        x,y,w,h=row['bounds']
        assert struct.unpack_from('>iiiiH',raw,pos)==(y,x,y+h,x+w,4);pos+=18
        for j,key in enumerate((0,1,2,-1)):
            assert struct.unpack_from('>hI',raw,pos)==(key,w*h+2);pos+=6
            payload.append(bytes(2)+row['rgba'][j::4])
        assert raw[pos:pos+12]==b'8BIMnorm'+bytes((row['opacity'],0,2 if i in hidden else 0,0));pos+=12
        size=struct.unpack_from('>I',raw,pos)[0];pos+=4+size
    source=b''.join(payload);assert raw[pos:pos+len(source)]==source
    pos+=len(source)
    # info length is padded to even, global mask size0 and RAW merged.
    pad=(len(raw)-pos-4-2-3*W*H);assert pad in (0,1)
    assert raw[pos:pos+pad+6]==bytes(pad+6)
    expected=merged([r for i,r in enumerate(rows) if i not in hidden],W,H)
    assert raw[pos+pad+6:]==b''.join(expected[k::4] for k in range(3))


class Out:
    def __init__(self,req):self.req=req;self.status=None;self.headers={};self.wfile=io.BytesIO()
    def data(self,n):return json.dumps(self.req).encode()
    def send_response(self,status):self.status=status
    def safety(self):pass
    def send_header(self,k,v):self.headers[k]=v
    def end_headers(self):pass


@unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
class Visibility(unittest.TestCase):
    def test_independent_hidden_wire_preserves_exact_pixels_and_visible_merge(self):
        for mode in ('raw','rle','mixed'):
            raw=fixture(mode=mode)
            with self.assertRaises(ValueError):native.read(raw,5,(str(W),str(H)))
            _,_,rows=native.read(raw,5,(str(W),str(H)),include_hidden=True)
            self.assertEqual([r['visible'] for r in rows],[True,True,False,True])
            for got,want in zip(rows,source_rows(W,H),strict=True):
                self.assertEqual(got['bounds'],want['bounds'])
                self.assertEqual(got['opacity'],want['opacity'])
                self.assertEqual([got['channels'][k] for k in (0,1,2,-1)],[want['rgba'][j::4] for j in range(4)])
            with self.assertRaises(ValueError):native.write(io.BytesIO(),W,H,rows)
            out=io.BytesIO();native.write(out,W,H,rows,include_hidden=True);independently_check_raw(out.getvalue())
            _,_,again=native.read(out.getvalue(),5,(str(W),str(H)),include_hidden=True)
            self.assertEqual([r['channels'] for r in rows],[r['channels'] for r in again])
            self.assertEqual([r['visible'] for r in again],[True,True,False,True])
            rows[HIDDEN]['visible']=True
            out=io.BytesIO();native.write(out,W,H,rows);independently_check_raw(out.getvalue(),())

    def test_hidden_bad_profile_refused_and_no_registration(self):
        cases=[fixture(hidden=()),fixture(hidden=(0,)),fixture(hidden=(1,2)),fixture(wrong_merged=True),
            fixture(concealed=True),fixture(flags=3),fixture(flags=18)]
        for raw in cases:
            with self.subTest(raw=hashlib.sha256(raw).hexdigest()[:8]):
                mocked=Mock()
                for confirmed in (False,True):
                    h=request(raw,confirmed,hashlib.sha256(raw).hexdigest());h.headers['X-PSD-Include-Hidden']='1'
                    with patch.object(native,'registration',mocked):self.assertEqual(native.dispatch_import(h,None,None)[0],422)
                mocked.assert_not_called()

    def test_import_requires_explicit_mode_and_digest_confirmation(self):
        raw=fixture();pin=hashlib.sha256(raw).hexdigest();registration=Mock(return_value=[])
        with patch.object(native,'registration',registration):
            for hdr,confirm,digest,status in ((None,False,None,422),(None,True,pin,422),('true',False,None,422),
                 ('1',False,None,409),('1',True,None,422),('1',True,'0'*64,422)):
                h=request(raw,confirm,digest)
                if hdr is not None:h.headers['X-PSD-Include-Hidden']=hdr
                code,report=native.dispatch_import(h,None,None);self.assertEqual(code,status)
                if code==409:
                    self.assertEqual((report['digest'],report['report']['issues']),(pin,[{'code':'ordinary_hidden_exact_ready','level':'notice'}]))
            registration.assert_not_called()
            h=request(raw,True,pin);h.headers['X-PSD-Include-Hidden']='1'
            self.assertEqual(native.dispatch_import(h,None,None)[0],201)
            self.assertEqual([r['visible'] for r in registration.call_args.args[2]],[True,True,False,True])

    def test_small_owned_registration_retains_hidden_raster_unbaked(self):
        from qa.test_psd_overlay_pair import fake_store
        from qa.test_psb_720_crop import png
        raw=fixture();pin=hashlib.sha256(raw).hexdigest()
        with tempfile.TemporaryDirectory() as root:
            media=Path(root)/'media';media.mkdir()
            h=request(raw,True,pin);h.headers['X-PSD-Include-Hidden']='1'
            status,result=native.dispatch_import(h,fake_store,media)
            self.assertEqual(status,201)
            self.assertEqual([r['visible'] for r in result['layers']],[True,True,False,True])
            self.assertEqual(len(list(media.iterdir())),8)
            for r,want in zip(result['layers'],source_rows(W,H),strict=True):
                self.assertEqual(png(media/(r['asset']['id']+'.png')),((W,H),expanded(want,W,H),psd_icc.srgb()))

    def test_native_validation_preserves_visibility_and_export_requires_consent(self):
        from server import validate
        def project(w,h):
            result=[]
            for i,r in enumerate(source_rows(w,h)):
                a=dict(id='asset'+str(i),type='image',width=w,height=h,duration=5,hasAudio=False)
                result.append(dict(name=r['name'],opacity=r['opacity']/255,asset=a,psdRaster={'bounds':list(r['bounds']),'ordinaryExact':True}))
            p=graph(result,w,h);p['tracks'][HIDDEN]['muted']=True
            return p
        # Use compact native shape for pure mocked-media dispatch; actual
        # server.validate tests below use a supported 720p project.
        p=project(W,H);req={'project':p,'frame':1}
        asset=Mock()
        for extra in ({},{'includeHidden':False},{'includeHidden':1},{'includeHidden':'true'}):
            out=Out(req|extra)
            with self.assertRaises(ValueError):native.dispatch_export(out,lambda p:p,asset)
            self.assertIsNone(out.status);asset.assert_not_called()
        bad=copy.deepcopy(p);bad['tracks'][0]['muted']=True
        out=Out({'project':bad,'frame':1,'includeHidden':True})
        with self.assertRaises(ValueError):native.dispatch_export(out,lambda p:p,asset)
        asset.assert_not_called()
        # Unmuting every layer restores default exact export, without any
        # hidden-content option. Hidden export requires actual boolean true.
        source={a['id']:expanded(r,W,H) for a,r in zip(p['assets'],source_rows(W,H),strict=True)}
        for include in (True,False):
            p['tracks'][HIDDEN]['muted']=include
            out=Out(req|({'includeHidden':True} if include else {}))
            with patch.object(native,'decode',side_effect=lambda aid,path,w,h:source[aid]),patch.object(native.tempfile,'TemporaryFile',return_value=io.BytesIO()):
                native.dispatch_export(out,lambda p:p,lambda aid:(aid,None))
            independently_check_raw(out.wfile.getvalue(),(HIDDEN,) if include else ())
            self.assertEqual(out.status,200)
            self.assertEqual('includes-hidden' in out.headers['Content-Disposition'],include)
        # Native project save/reopen validator's data-only boundary.
        result=[]
        for i,r in enumerate(source_rows(W,H)):
            a=dict(id='asset'+str(i),type='image',width=1280,height=720,duration=5,hasAudio=False)
            box=(0,0,1280,720) if i<2 else (1,1,320,180)
            result.append(dict(name=r['name'],opacity=r['opacity']/255,asset=a,psdRaster={'bounds':list(box),'ordinaryExact':True}))
        p=graph(result,1280,720);p['tracks'][HIDDEN]['muted']=True
        refs={a['id']:(a,None) for a in p['assets']}
        saved=validate(p,isolated_assets=refs)
        reopened=validate(json.loads(json.dumps(saved)),isolated_assets=refs)
        self.assertEqual([t['muted'] for t in reopened['tracks']],[False,False,True,False])
        self.assertEqual([r[-1] for r in native.plan(reopened,1,include_hidden=True)[2]],[True,True,False,True])
        with self.assertRaises(ValueError):native.plan(reopened,1)
