"""Independent PSB flat top-down wire, exact native geometry/opacity and refusals."""
import hashlib
import io
import json
import struct
import os
import stat
import tempfile
from types import SimpleNamespace
import unittest
from pathlib import Path
from unittest.mock import Mock,patch

import psb_ordinary_exact as native
import psd_ordinary_exact as old_psd
import psd_nested_folders as old_nested
import psb_layers as old_psb
from qa.nested_psb_compression_wire import stream
from qa.test_psd_ordinary_exact import source_rows,fixture as psd_fixture
from qa.test_psd_nested_folders import merged,expanded
from qa.test_psd_overlay_pair import Handler

W,H=12,8
MODES={'raw':((0,0,0,0),0),'rle':((1,1,1,1),1),'zip':((2,2,2,2),2),'prediction':((3,3,3,3),3),'mixed':((0,1,2,3),3)}
PROFILE=b'synthetic-profile-for-data-only-qa'

def section(data):return struct.pack('>I',len(data))+data

def source(count):
    rows=source_rows(W,H,count);rows[1]['name']='제목 / A';return rows

def fixture(count=4,mode='mixed',bad=None,rgb_base=False):
    rows=source(count);preview=merged(rows,W,H);codes,merge_code=MODES[mode]
    if bad=='hiddenRGB':rows[2]['rgba']=b'\x01'+rows[2]['rgba'][1:]
    if bad=='mergedMismatch':preview=bytes((preview[0]^1,))+preview[1:]
    if bad=='wrongBaseOpacity':rows[0]['opacity']=191
    records=[]
    for i,row in reversed(list(enumerate(rows))):
        l,t,sw,sh=row['bounds'];keys=(0,1,2) if i==0 and rgb_base or i==2 and bad=='rgbUpper' else (0,1,2,-1)
        planes=[]
        for j,k in enumerate(keys):
            problem=None;code=codes[j]
            if i==2 and j==0 and bad in ('RleNarrow','RleTable','RleWide','RleShort','ZipConcat','ZipShort','ZipLong','ZipTrailing','ZipTruncated','RawTrailing','Unknown'):
                problem=bad;code=1 if bad.startswith('Rle') else 2 if bad.startswith('Zip') else 0
            planes.append((k,stream(row['rgba'][j::4],sw,sh,code,problem)))
        legacy=row['name'].encode('mac_roman','replace');name=row['name'].encode('utf-16-be')
        if i==2 and bad=='fallback':legacy=b'Wrong'
        extra=bytes(8)+bytes([len(legacy)])+legacy+bytes((-(len(legacy)+1))%4)+b'8BIMluni'+section(struct.pack('>I',len(name)//2)+name)
        if i==2 and bad=='folder':extra+=b'8BIMlsct'+section(struct.pack('>I',1)+b'8BIMpass')
        if i==2 and bad=='unknownTag':extra+=b'8BIMTest'+section(b'abcd')
        flags=2 if i==2 and bad=='hidden' else 0
        rec=struct.pack('>iiiiH',t,l,t+sh,l+sw,len(keys))+b''.join(struct.pack('>hQ',k,len(p)+(2**32 if i==2 and k==0 and bad=='wideLength' else 0)) for k,p in planes)+b'8BIMnorm'+bytes((row['opacity'],0,flags,0))+section(extra)
        records.append((rec,b''.join(p for _,p in planes)))
    if bad=='wrongOrder':records.reverse()
    info=struct.pack('>h',-len(records) if bad=='negativeCount' else len(records))+b''.join(r for r,_ in records)+b''.join(p for _,p in records)
    pad=(-len(info))%4;info+=bytes(pad)
    if bad=='padding':info+=b'\0\0\0\1'
    icc=b'8BIM'+struct.pack('>HBBI',1039,0,0,len(PROFILE))+PROFILE+bytes(len(PROFILE)%2)
    flat=b''.join(preview[k::4] for k in range(3))
    composite=stream(flat,W,H*3,3 if bad=='mergedCarry' else merge_code,'PredictCarry' if bad=='mergedCarry' else None)
    if bad=='trailing':composite+=b'\0'
    return (struct.pack('>4sH6sHIIHH',b'8BPS',2,bytes(6),3,H,W,8,3)+bytes(4)+
        section(b'' if bad=='untagged' else icc)+struct.pack('>QQ',len(info)+12,len(info))+info+bytes(4)+composite)


def wire_oracle(data,rows):
    assert struct.unpack_from('>4sH6sHIIHH',data)==(b'8BPS',2,bytes(6),3,H,W,8,3)
    pos=26
    for _ in range(2):size=struct.unpack_from('>I',data,pos)[0];pos+=4+size
    lm,size,count=struct.unpack_from('>QQh',data,pos);origin=pos;pos+=18
    assert count==len(rows) and size%4==0 and lm==size+12
    payload=[]
    for row in reversed(rows):
        x,y,w,h=row['bounds'];assert struct.unpack_from('>iiiiH',data,pos)==(y,x,y+h,x+w,4);pos+=18
        for j,k in enumerate((0,1,2,-1)):
            assert struct.unpack_from('>hQ',data,pos)==(k,w*h+2);pos+=10;payload.append(bytes(2)+row['rgba'][j::4])
        assert data[pos:pos+12]==b'8BIMnorm'+bytes((row['opacity'],0,0,0));pos+=12
        n=struct.unpack_from('>I',data,pos)[0];pos+=4+n
    expected=b''.join(payload);assert data[pos:pos+len(expected)]==expected;pos+=len(expected)
    pad=origin+16+size-pos;assert 0<=pad<=3 and data[pos:pos+pad+6]==bytes(pad+6);pos+=pad+6
    rendered=merged(rows,W,H);assert data[pos:]==b''.join(rendered[k::4] for k in range(3))


def request(raw,confirm=None,digest=None,capacity=5):
    h=Handler(raw,w=W,h=H,confirm=False);h.headers['X-PSD-Max-Layers']=str(capacity)
    if confirm is not None:h.headers['X-PSD-Confirm-Loss']=confirm
    if digest is not None:h.headers['X-PSB-Ordinary-Exact-Digest']=digest
    return h

class FlatPsb(unittest.TestCase):
    def setUp(self):
        p=patch('psd_icc.srgb',return_value=PROFILE);p.start();self.addCleanup(p.stop)
    def test_all_compression_codes_exact_and_canonical_raw(self):
        for n in (3,5):
            for mode in MODES:
                for rgb_base in (False,True):
                    with self.subTest(n=n,mode=mode,rgb_base=rgb_base):
                        raw=fixture(n,mode,rgb_base=rgb_base);w,h,rows=native.read(raw,5,(str(W),str(H)));want=source(n)
                        for row,r in zip(rows,want,strict=True):
                            self.assertEqual((row['name'],row['bounds'],row['opacity']),(r['name'],r['bounds'],r['opacity']))
                            self.assertEqual([row['channels'][k] for k in (0,1,2,-1)],[r['rgba'][j::4] for j in range(4)])
                        out=io.BytesIO();native.write(out,w,h,rows);wire_oracle(out.getvalue(),want)
                        _,_,again=native.read(out.getvalue(),5,(str(W),str(H)));self.assertEqual([r['channels'] for r in again],[r['channels'] for r in rows])
    def test_malformed_every_phase_refuses_before_registration(self):
        cases=('RleNarrow','RleTable','RleWide','RleShort','ZipConcat','ZipShort','ZipLong','ZipTrailing','ZipTruncated','RawTrailing','Unknown','hiddenRGB','mergedMismatch','hidden','folder','unknownTag','fallback','wideLength','negativeCount','wrongOrder','padding','mergedCarry','trailing','untagged','rgbUpper','wrongBaseOpacity')
        store=Mock();media=Path('/not-opened-synthetic')
        with patch.object(native,'registration',Mock()) as register:
            for bad in cases:
                raw=fixture(bad=bad,rgb_base=bad=='wrongBaseOpacity')
                for phase in (None,'1'):
                    with self.subTest(bad=bad,phase=phase):
                        h=request(raw,phase,hashlib.sha256(raw).hexdigest());self.assertEqual(native.dispatch_import(h,store,media)[0],422)
            register.assert_not_called();store.assert_not_called()
    def test_preview_exact_digest_and_native_registration_scope(self):
        raw=fixture();digest=hashlib.sha256(raw).hexdigest();store=Mock();media=Path('/not-opened-synthetic')
        with patch.object(native,'registration',Mock(return_value=['synthetic'])) as register:
            status,result=native.dispatch_import(request(raw),store,media);self.assertEqual((status,result['digest'],result['report']['format']),(409,digest,'PSB'))
            for h in (request(raw,'1'),request(raw,'1','0'*64),request(raw,'0'),request(raw,'1',digest,3)):
                self.assertEqual(native.dispatch_import(h,store,media)[0],422)
            for header in ('X-PSD-Include-Hidden','X-PSD-Standard-Layer-Order'):
                h=request(raw,'1',digest);h.headers[header]='1';self.assertEqual(native.dispatch_import(h,store,media)[0],422)
            register.assert_not_called();self.assertEqual(native.dispatch_import(request(raw,'1',digest),store,media),(201,{'layers':['synthetic'],'mode':'psb-ordinary-exact'}))
            args,kwargs=register.call_args;self.assertEqual(args[:2],(W,H));self.assertEqual(kwargs,{'ordinary_exact':True});self.assertEqual([r['channels'][-1] for r in args[2]],[r['rgba'][3::4] for r in source(4)])
    def test_native_json_geometry_and_canonical_export_plan(self):
        from server import validate
        w,h=1280,720;rects=[[0,0,w,h],[11,9,200,100],[2,3,30,40]]
        tracks=[];clips=[];assets={}
        for i,b in enumerate(rects):
            aid='asset'+str(i);tid='track'+str(i);tracks.append({'id':tid,'name':'Title '+str(i),'type':'visual','psdRaster':{'bounds':b,'ordinaryExact':True}})
            assets[aid]=({'id':aid,'name':aid+'.png','type':'image','width':w,'height':h,'duration':5,'hasAudio':False,'url':'/media/'+aid},Path('/not-opened')/(aid+'.png'))
            clips.append({'id':'clip'+str(i),'trackId':tid,'kind':'image','assetId':aid,'start':0,'duration':3,'opacity':1 if i==0 else 155/255})
        p=validate({'version':1,'id':'synthetic','name':'PSB','width':w,'height':h,'fps':30,'tracks':tracks,'clips':clips,'assets':[{'id':aid} for aid in assets]},isolated_assets=assets)
        reopened=validate(json.loads(json.dumps(p)),isolated_assets=assets);self.assertEqual(p,reopened)
        self.assertEqual(old_psd.plan(reopened,1)[2],[(t['name'],c['assetId'],255 if i==0 else 155,tuple(rects[i]),True) for i,(t,c) in enumerate(zip(p['tracks'],p['clips'],strict=True))])
        # Compact synthetic PNG registry only, exact nonblocking byte capture
        # and decoder; native planner dimensions mocked for tiny wire tests.
        want=source(4);want[2]['opacity']=155
        with tempfile.TemporaryDirectory() as folder:
            media=Path(folder).resolve();ids,records,raw=self.registry(media,want)
            stack=[(r['name'],aid,r['opacity'],r['bounds'],True) for aid,r in zip(ids,want,strict=True)]
            class Out:
                def __init__(self):self.wfile=io.BytesIO();self.headers={};self.status=None
                def data(self,n):return json.dumps({'project':raw,'frame':1}).encode()
                def send_response(self,status):self.status=status
                def safety(self):pass
                def send_header(self,k,v):self.headers[k]=v
                def end_headers(self):pass
            out=Out();validator=Mock(side_effect=lambda p,**kw:p)
            with patch.object(old_psd,'plan',return_value=(W,H,stack)):
                native.dispatch_export(out,validator,records.__getitem__,media)
                self.assertEqual(out.status,200);self.assertIn('.psb',out.headers['Content-Disposition']);wire_oracle(out.wfile.getvalue(),want)
                self.assertEqual(set(validator.call_args.kwargs['isolated_assets']),set(ids))
                # A replaced source after generation must refuse before the
                # handler publishes even a header or a prefix of the PSB.
                old_write=native.write
                def changed(*a):
                    old_write(*a);p=media/(ids[0]+'.png');p.write_bytes(p.read_bytes()+b'changed')
                failed=Out()
                with patch.object(native,'write',side_effect=changed),self.assertRaises(ValueError):
                    native.dispatch_export(failed,validator,records.__getitem__,media)
                self.assertIsNone(failed.status);self.assertEqual(failed.wfile.getvalue(),b'')
    @staticmethod
    def registry(media,want):
        from psd_layers import image
        ids=[f'{i+1:032x}' for i in range(len(want))];records={}
        for aid,row in zip(ids,want,strict=True):
            rgba=expanded(row,W,H);image(media/(aid+'.png'),W,H,{'bounds':(0,0,W,H),'opacity':255},{k:rgba[j::4] for j,k in enumerate((0,1,2,-1))},PROFILE)
            records[aid]={'id':aid,'filename':aid+'.png','url':'/media/'+aid,'name':aid+'.png','type':'image','hasAudio':False,'width':W,'height':H,'duration':5}
            (media/(aid+'.json')).write_text(json.dumps(records[aid]))
        return ids,records,{'assets':[{'id':aid} for aid in ids],'clips':[{'kind':'image','assetId':aid} for aid in ids]}
    def test_nonblocking_fifo_swap_refuses_before_any_read(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder).resolve()/'synthetic.png';p.write_bytes(b'synthetic')
            st=p.lstat();fields={k:getattr(st,k) for k in ('st_dev','st_ino','st_uid','st_gid','st_mode','st_nlink','st_size','st_mtime_ns','st_ctime_ns')}
            for replacement in (dict(fields,st_mode=stat.S_IFIFO|0o600),dict(fields,st_ino=st.st_ino+1)):
                f=Mock();f.__enter__=Mock(return_value=f);f.__exit__=Mock(return_value=False);f.fileno.return_value=123
                with patch.object(native.os,'open',return_value=123) as opened,patch.object(native.os,'fdopen',return_value=f),patch.object(native.os,'fstat',return_value=SimpleNamespace(**replacement)):
                    with self.assertRaisesRegex(ValueError,native.ERROR):native.owned_bytes(p,100)
                    self.assertTrue(opened.call_args.args[1]&os.O_NONBLOCK);self.assertTrue(opened.call_args.args[1]&os.O_NOFOLLOW);f.read.assert_not_called()
    def test_source_metadata_change_and_scope_refused(self):
        want=source(3)
        with tempfile.TemporaryDirectory() as folder:
            media=Path(folder).resolve();ids,records,raw=self.registry(media,want)
            stack=[(r['name'],aid,r['opacity'],r['bounds'],True) for aid,r in zip(ids,want,strict=True)]
            validator=Mock(side_effect=lambda p,**kwargs:p)
            with patch.object(old_psd,'plan',return_value=(W,H,stack)):
                _,_,_,unchanged=native.source_snapshot(raw,records.__getitem__,media,validator,1)
                path=media/(ids[0]+'.json');path.write_bytes(path.read_bytes()+b' ')
                with self.assertRaises(ValueError):unchanged()
            reader=Mock();raw['assets'].append({'id':'f'*32})
            with self.assertRaises(ValueError):native.source_snapshot(raw,reader,media,validator,1)
            reader.assert_not_called()
    def test_container_separation_and_memory(self):
        raw=fixture()
        with self.assertRaises(ValueError):old_psd.read(raw,5,(str(W),str(H)))
        with self.assertRaises(ValueError):old_nested.read(raw,5,(str(W),str(H)),version=2)
        with self.assertRaises(ValueError):native.read(psd_fixture(),5,(str(W),str(H)))
        with self.assertRaises(ValueError):native.read(raw,5,(str(H),str(W)))
        with self.assertRaises(ValueError):native.dimensions(1000,1000,5)
        with self.assertRaises(ValueError):native.dimensions(8193,1,3)
        self.assertEqual(native.dimensions(1280,720,5),None)

if __name__=='__main__':unittest.main()
