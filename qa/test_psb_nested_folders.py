"""Independent compact top-down PSB v2 nested folder fixture and native tests."""
import copy
import hashlib
import io
import struct
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

import psd_icc
import psd_nested_folders as native
import psb_layers
from qa.test_psd_nested_folders import W,H,pattern,merged,paths,expanded,graph,section,fixture as psd_fixture
from qa.test_psd_overlay_pair import Handler,fake_store
from qa.test_psb_720_crop import png

def fixture(w=W,h=H,*,sibling=False,invalid=None,labels=None,folder_names=('Outer','Inner')):
    rows=pattern(w,h,sibling);rgb=merged(rows,w,h)
    if labels is not None:
        for row,name in zip(rows,labels,strict=True):row['name']=name
    if invalid=='wrongMerged':rgb=bytes((rgb[0]^1,))+rgb[1:]
    if invalid=='hiddenRgb':
        row=rows[2];row['rgba']=b'\x01'+row['rgba'][1:]
    if invalid=='fullyOpaque':rows[3]['opacity']=255
    if invalid=='hiddenBase':
        row=rows[0];row['rgba']=row['rgba'][:3]+b'\x00'+row['rgba'][4:]
    def record(row,tag=None,kind=None):
        if tag is not None:
            name=tag;rect=(0,0,0,0);raw=b'';op=255;flags=24
            trailer=b'8BIMlsct'+section(struct.pack('>I',kind)+(b'' if kind==3 else b'8BIMpass'))
        else:
            name=row['name'];rect=row['bounds'];raw=row['rgba'];op=row['opacity'];flags=8;trailer=b''
            if invalid=='hidden' and name=='Inner leaf':flags=2
        l,t,sw,sh=rect;data=[bytes(2)+raw[k::4] for k in range(4)]
        if invalid=='compressedPlane' and tag is None and name=='Inner leaf':
            from qa.positioned_psd_wire import stream
            data[0]=stream(raw[0::4],sw,sh,2)
        n=name.encode('mac_roman','replace');pascal=bytes([len(n)])+n+bytes((-(len(n)+1))%4)
        uni=name.encode('utf-16-be');pascal+=b'8BIMluni'+section(struct.pack('>I',len(uni)//2)+uni)
        if invalid=='fallback' and name=='Inner leaf':pascal=bytes([len(n)])+b'X'+pascal[2:]
        extra=bytes(8)+pascal+trailer
        header=struct.pack('>iiiiH',t,l,t+sh,l+sw,4)+b''.join(struct.pack('>hQ',k,len(p)) for k,p in zip((0,1,2,-1),data))
        return header+b'8BIMnorm'+bytes((op,0,flags,0))+section(extra),b''.join(data)
    records=[record(rows[0]),record(None,'Boundary',3),record(rows[1]),
             record(None,'Boundary',3),record(rows[2]),record(None,folder_names[1],2),
             record(rows[3]),record(None,folder_names[0],1)]
    if sibling:records.extend((record(None,'Boundary',3),record(rows[4]),record(None,'Sibling',1)))
    if invalid=='empty':records.insert(3,record(None,'Empty',1))
    if invalid=='unclosed':records.pop()
    if invalid=='thirdDepth':records.insert(4,record(None,'Depth3',3));records.insert(6,record(None,'Deep',2))
    if invalid!='wrongOrder':records.reverse()
    body=struct.pack('>h',-len(records) if invalid=='negativeCount' else len(records))+b''.join(x for x,_ in records)+b''.join(d for _,d in records)
    body+=bytes((-len(body))%4)
    if invalid=='pad':body=body[:-1]+b'\x01'
    profile=psd_icc.srgb()
    icc=b'8BIM'+struct.pack('>HBBI',1039,0,0,len(profile))+profile+bytes(len(profile)%2)
    return struct.pack('>4sH6sHIIHH',b'8BPS',2,bytes(6),3,h,w,8,3)+bytes(4)+section(b'' if invalid=='untagged' else icc)+struct.pack('>QQ',len(body)+12,len(body))+body+bytes(4)+bytes(2)+b''.join(rgb[k::4] for k in range(3))


@unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
class NestedPsb(unittest.TestCase):
    def test_independent_top_down_document_exact_source_and_writer(self):
        for sibling in (False,True):
            body=fixture(sibling=sibling);wanted=pattern(W,H,sibling)
            w,h,rows=native.read(body,5,(str(W),str(H)),version=2)
            self.assertEqual(paths(rows),paths(wanted))
            for r,e in zip(rows,wanted,strict=True):
                self.assertEqual((r['name'],r['bounds'],r['opacity']),(e['name'],e['bounds'],e['opacity']))
                self.assertEqual([r['channels'][k] for k in (0,1,2,-1)],[e['rgba'][i::4] for i in range(4)])
            out=io.BytesIO();native.write(out,w,h,rows,version=2);raw=out.getvalue()
            self.assertEqual(raw[-3*w*h:],body[-3*w*h:])
            # Independently verify all large framing fields and top-down first record.
            resource_length=struct.unpack_from('>I',raw,30)[0];at=34+resource_length
            lm,info,n=struct.unpack_from('>QQh',raw,at)
            self.assertEqual(lm,info+12);self.assertEqual(info%4,0)
            self.assertEqual(n,11 if sibling else 8)
            self.assertEqual(struct.unpack_from('>iiiiH',raw,at+18),(0,0,0,0,4))
            self.assertEqual(struct.unpack_from('>hQ',raw,at+36),(0,2))
            restored=native.read(raw,5,(str(w),str(h)),version=2)[2]
            self.assertEqual(paths(restored),paths(rows))
            self.assertEqual([r['channels'] for r in restored],[r['channels'] for r in rows])
    def test_refuse_bad_structure_and_wrong_version(self):
        body=fixture()
        for case in ('wrongMerged','hiddenRgb','fullyOpaque','hiddenBase','hidden','empty','unclosed','thirdDepth','negativeCount','untagged','wrongOrder','pad','fallback'):
            with self.subTest(case=case),self.assertRaises(ValueError):native.read(fixture(invalid=case),5,(str(W),str(H)),version=2)
        resource_length=struct.unpack_from('>I',body,30)[0];at=34+resource_length
        for offset in (at,at+8,at+38):
            bad=bytearray(body);bad[offset]=1
            with self.assertRaises(ValueError):native.read(bytes(bad),5,(str(W),str(H)),version=2)
        with self.assertRaises(ValueError):native.read(body,5,(str(W),str(H)))
        with self.assertRaises(ValueError):native.read(psd_fixture(),5,(str(W),str(H)),version=2)
        with self.assertRaises(ValueError):psb_layers.read(body,5,(W,H))
        with self.assertRaises(ValueError):native.read(body,3,(str(W),str(H)),version=2)
        with patch.object(native,'MAX_DECODED_BYTES',W*H*19-1),self.assertRaises(ValueError):
            native.read(body,5,(str(W),str(H)),version=2)
    def test_digest_registration_and_native_export_plan(self):
        # Printable non-ASCII, punctuation and dot labels are native values.
        labeled=fixture(labels=['Subject: 01','.Background','한글 레이어','...'],folder_names=('Outer / A','안쪽'))
        names=native.read(labeled,5,(str(W),str(H)),version=2)[2]
        self.assertEqual([r['name'] for r in names],['Subject: 01','.Background','한글 레이어','...'])
        self.assertEqual([f['name'] for f in names[2]['folderPath']],['Outer / A','안쪽'])
        body=fixture();sha=hashlib.sha256(body).hexdigest()
        def request(raw,confirm=False,key=None,digest=None):
            h=Handler(raw,w=W,h=H,confirm=confirm);h.headers['X-PSD-Max-Layers']='5'
            if key:h.headers[key]=digest
            return h
        with tempfile.TemporaryDirectory() as temp:
            media=Path(temp)/'media';media.mkdir();prior=media/'prior';prior.write_bytes(b'prior')
            status,r=native.dispatch_import(request(body),fake_store,media,version=2)
            self.assertEqual((status,r['digest'],r['report']['format']),(409,sha,'PSB'))
            for req in (request(body,True),request(body,True,'X-PSD-Nested-Folder-Digest',sha),
                        request(fixture(sibling=True),True,'X-PSB-Nested-Folder-Digest',sha)):
                self.assertEqual(native.dispatch_import(req,fake_store,media,version=2)[0],422)
                self.assertEqual(set(media.iterdir()),{prior})
            status,r=native.dispatch_import(request(body,True,'X-PSB-Nested-Folder-Digest',sha),fake_store,media,version=2)
            self.assertEqual(status,201)
            for row,want in zip(r['layers'],pattern(W,H),strict=True):
                self.assertEqual(png(media/(row['asset']['id']+'.png')),((W,H),expanded(want,W,H),psd_icc.srgb()))
            self.assertEqual(len(native.plan(graph(r['layers']),1)[2]),4);self.assertEqual(prior.read_bytes(),b'prior')


if __name__=='__main__':unittest.main()
