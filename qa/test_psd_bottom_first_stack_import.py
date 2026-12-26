"""Pure independent canonical wire + staged mocked registration, no runtime SDK."""
import hashlib,json,os,struct,tempfile,unittest,zlib
from pathlib import Path
from unittest.mock import patch
from qa.test_psd_bottom_first_stack_opacity import W,H,rows,oracle
import psd_bottom_first_stack_import as product
import psd_bottom_first_stack_opacity as writer
import psd_bottom_first_stack as full
import psd_icc

def field(b):return struct.pack('>I',len(b))+b

def authored(layers):
    records=[];planes=[]
    for name,raw,op in layers:
        legacy=name.encode('mac_roman','replace');pascal=bytes((len(legacy),))+legacy+bytes((-1-len(legacy))%4)
        uni=name.encode('utf-16-be');extra=bytes(8)+pascal+b'8BIMluni'+field(struct.pack('>I',len(uni)//2)+uni)
        records.append(struct.pack('>iiiiH',0,0,H,W,4)+b''.join(struct.pack('>hI',k,W*H+2) for k in (0,1,2,-1))+b'8BIMnorm'+bytes((op,0,0,0))+field(extra))
        planes.extend(bytes(2)+raw[k::4] for k in range(4))
    layer=struct.pack('>h',len(layers))+b''.join(records+planes);layer+=bytes(len(layer)%2)
    profile=psd_icc.srgb();assert profile
    resources=b'8BIM'+struct.pack('>HBBI',1039,0,0,len(profile))+profile+bytes(len(profile)%2)
    merged=oracle(layers)
    return struct.pack('>4sH6sHIIHH',b'8BPS',1,bytes(6),3,H,W,8,3)+bytes(4)+field(resources)+field(field(layer)+bytes(4))+bytes(2)+b''.join(merged[k::4] for k in range(3))

def decode_png(raw):
    assert raw[:8]==b'\x89PNG\r\n\x1a\n';pos=8;compressed=[]
    while pos<len(raw):
        size,tag=struct.unpack_from('>I4s',raw,pos);body=raw[pos+8:pos+8+size]
        assert zlib.crc32(tag+body)==struct.unpack_from('>I',raw,pos+8+size)[0];pos+=12+size
        if tag==b'IHDR':assert struct.unpack('>IIBBBBB',body)==(W,H,8,6,0,0,0)
        if tag==b'IDAT':compressed.append(body)
    unpacked=zlib.decompress(b''.join(compressed));assert len(unpacked)==H*(1+4*W)
    assert all(unpacked[y*(1+4*W)]==0 for y in range(H))
    return b''.join(unpacked[y*(1+4*W)+1:(y+1)*(1+4*W)] for y in range(H))

class Handler:
    def __init__(self,body,cap='8',**headers):self.body=body;self.headers={product.HEADER:product.PROFILE,'X-PSD-Max-Layers':cap,**headers}
    def data(self,cap):assert len(self.body)<=cap;return self.body
    def payload(self,status,data):return status,data

class Import(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.media=Path(self.temp.name).resolve()/'media';self.media.mkdir(mode=0o700)
        self.calls=[]
    def store(self,path,ident,name,*,media_dir,source_ext,private_png_import,preview_timeout):
        self.assertTrue(private_png_import and source_ext=='.png' and preview_timeout==8)
        self.assertNotEqual(media_dir,self.media)
        asset={'id':ident,'type':'image','name':name,'duration':5,'width':W,'height':H,'hasAudio':False,'url':'/media/'+ident,'filename':ident+'.png'}
        (media_dir/(ident+'.png')).write_bytes(path.read_bytes());(media_dir/(ident+'.json')).write_text(json.dumps(asset))
        self.calls.append(ident);return asset
    def confirm(self,body,digest=None,**kwargs):
        return product.dispatch_import(Handler(body,**kwargs,**{'X-PSD-Confirm-Loss':'1',product.DIGEST:digest or hashlib.sha256(body).hexdigest()}),self.store,self.media)
    def test_independent_wire_import_all_profiles_and_exact_reexport(self):
        for ops in ((255,255),(255,0),(255,1,254),(255,0,127,255,83),(255,1,254,73,0,255,129,83)):
            with self.subTest(ops=ops):
                expected=rows(ops);raw=authored(expected);before=set(self.media.iterdir());calls=len(self.calls)
                status,p=product.dispatch_import(Handler(raw),self.store,self.media);self.assertEqual(status,409);self.assertEqual(len(self.calls),calls);self.assertEqual(set(self.media.iterdir()),before)
                self.assertEqual(p['report']['opacityBytes'],list(ops));self.assertEqual(p['report']['names'],[n for n,_,_ in expected])
                status,out=self.confirm(raw,p['digest']);self.assertEqual(status,201);self.assertEqual(out['report'],p['report'])
                actual=[]
                for i,r in enumerate(out['layers']):
                    a=r['asset'];png=(self.media/(a['id']+'.png')).read_bytes();self.assertEqual(r['sourceSha256'],hashlib.sha256(png).hexdigest())
                    self.assertEqual(r['originalLayerIndex'],i);self.assertTrue(r['visible']);self.assertEqual((self.media/(a['id']+'.png')).stat().st_nlink,1)
                    actual.append((r['name'],decode_png(png),r['opacityByte']))
                self.assertEqual(actual,expected);self.assertEqual(writer.write(W,H,actual),raw)
                if all(o==255 for o in ops):self.assertEqual(full.write(W,H,[(n,p) for n,p,_ in actual]),raw)
                self.assertEqual(len(set(self.media.iterdir())-before),2*len(ops))
    def test_stale_digest_capacity_and_unsupported_before_registration(self):
        raw=authored(rows((255,128,0)))
        for invalid in (raw[:-1],raw+b'x',raw.replace(b'8BIMnorm',b'8BIMmul ',1),raw.replace(b'8BIMluni',b'8BIMlyid',1),authored(rows((255,128)))[:-2]+b'xx'):
            self.assertEqual(product.dispatch_import(Handler(invalid),self.store,self.media)[0],422)
        self.assertEqual(self.confirm(raw,'0'*64)[0],422)
        self.assertEqual(self.confirm(raw,cap='2')[0],422)
        self.assertEqual(product.dispatch_import(Handler(raw,**{product.DIGEST:'0'*64}),self.store,self.media)[0],422)
        self.assertFalse(self.calls);self.assertFalse(list(self.media.iterdir()))
    def test_preexisting_target_never_overwritten(self):
        d=self.media.parent/'batch';d.mkdir()
        name='a'*32+'.png';(d/name).write_bytes(b'new');(self.media/name).write_bytes(b'old')
        progress=[False]
        with self.assertRaises(ValueError):product.publish(d,self.media,{name},progress)
        self.assertFalse(progress[0]);self.assertEqual((self.media/name).read_bytes(),b'old')
    def test_partial_publication_reports_uncertain_no_blind_unlink(self):
        raw=authored(rows((255,128)));original=os.link;live=0
        def link(src,dst,*a,**kw):
            nonlocal live
            if 'dst_dir_fd' in kw:
                live+=1
                if live==2:raise OSError('fixed link refusal')
            return original(src,dst,*a,**kw)
        sentinel=self.media/'sentinel';sentinel.write_bytes(b'unchanged')
        with patch.object(product.os,'link',side_effect=link):
            status,result=self.confirm(raw)
        self.assertEqual(status,500);self.assertTrue(result['publicationUncertain']);self.assertEqual(sentinel.read_bytes(),b'unchanged')
        self.assertEqual(len(list(self.media.glob('*.png'))),1);self.assertFalse(list(self.media.glob('*.json')))

if __name__=='__main__':unittest.main()
