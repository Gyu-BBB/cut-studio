"""Independent standard top-down PSD v1 folder order contract, data-only."""
import copy
import hashlib
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import Mock,patch
import psd_icc
import psd_nested_folders as native
from qa.test_psd_nested_folders import W,H,pattern,merged,paths,expanded,graph,section,fixture as legacy,request
from qa.test_psd_overlay_pair import fake_store
from qa.test_psb_720_crop import png

NAMES=('Base / A','.Lower','안쪽 레이어','...','Sibling caption')
FOLDER_NAMES=('Outer / A','안쪽','Other / B')


def expected(sibling):
    rows=pattern(W,H,sibling)
    for row,name in zip(rows,NAMES):row['name']=name
    folder={'Outer':FOLDER_NAMES[0],'Inner':FOLDER_NAMES[1],'Sibling':FOLDER_NAMES[2]}
    for row in rows:
        for node in row['folderPath']:node['name']=folder[node['name']]
    return rows


def top_sequence(rows):
    # Explicit independent top-to-bottom structure, not a traversal of native
    # folder IDs or a reversal of the application's writer.
    outer,inner=rows[1]['folderPath'][0]['name'],rows[2]['folderPath'][1]['name']
    entries=[(outer,1,None),(rows[3]['name'],0,3),(inner,2,None),
             (rows[2]['name'],0,2),('</Layer group>',3,None),(rows[1]['name'],0,1),
             ('</Layer group>',3,None),(rows[0]['name'],0,0)]
    if len(rows)==5:entries=[(rows[4]['folderPath'][0]['name'],1,None),
        (rows[4]['name'],0,4),('</Layer group>',3,None)]+entries
    return entries


def fixture(*,sibling=True,bad=None,group_header=b'pass',compression=((0,0,0,0),0),hidden=()):
    from qa.nested_psd_compression_wire import leaf_streams,merged_stream
    rows=expected(sibling);rgb=merged([row for i,row in enumerate(rows) if i not in hidden],W,H);entries=top_sequence(rows)
    if bad=='wrongOrder':entries.reverse()
    if bad=='unclosed':entries.pop(-2)
    if bad=='mixedOrder':entries[1],entries[-1]=entries[-1],entries[1]
    if bad=='empty':entries[0:0]=[('Empty',1,None),('</Layer group>',3,None)]
    if bad=='thirdDepth':entries[entries.index((rows[2]['name'],0,2)):entries.index((rows[2]['name'],0,2))+1]=[
        ('Too deep',1,None),(rows[2]['name'],0,2),('</Layer group>',3,None)]
    if bad=='wrongMerged':rgb=bytes([rgb[0]^1])+rgb[1:]
    if bad=='concealed':rows[2]['rgba']=b'\x01'+rows[2]['rgba'][1:]
    if bad=='fullyOpaque':rows[3]['opacity']=255
    if bad=='wrongBaseAlpha':rows[0]['rgba']=rows[0]['rgba'][:3]+b'\0'+rows[0]['rgba'][4:]
    wire=[]
    for name,kind,index in entries:
        divider=b''
        if kind:
            bounds=(0,0,0,0);opacity=255;flags=24;data=b''
            blend=group_header if kind!=3 else b'norm'
            if bad=='badGroup' and kind==2:blend=b'mul '
            payload=struct.pack('>I',kind)+(b'8BIMpass' if kind!=3 else b'')
            divider=b'8BIMlsct'+section(payload)
            if bad=='groupOpacity' and kind==2:opacity=254
        else:
            row=rows[index];bounds=row['bounds'];opacity=row['opacity'];flags=2 if bad=='hidden' and index==2 or index in hidden else 8
            data=row['rgba'];blend=b'norm'
        x,y,w,h=bounds;pascal=name.encode('mac_roman','replace');uni=name.encode('utf-16-be')
        extra=bytes(8)+bytes([len(pascal)])+pascal+bytes((-(len(pascal)+1))%4)
        extra+=b'8BIMluni'+section(struct.pack('>I',len(uni)//2)+uni)+divider
        if kind:
            planes=[bytes(2)]*4
            if bad=='groupCompressed' and kind==2:planes[0]=b'\x00\x01'
        else:
            planes=leaf_streams(data,w,h,compression[0],invalid=bad if index==2 else None)
        rec=struct.pack('>iiiiH',y,x,y+h,x+w,4)+b''.join(struct.pack('>hI',k,len(p)) for k,p in zip((0,1,2,-1),planes))
        rec+=b'8BIM'+blend+bytes((opacity,0,flags,0))+section(extra)
        wire.append((rec,b''.join(planes)))
    info=struct.pack('>h',-len(wire) if bad=='negativeCount' else len(wire))+b''.join(r for r,_ in wire)+b''.join(p for _,p in wire)
    info+=bytes(len(info)%2)
    profile=psd_icc.srgb();icc=b'8BIM'+struct.pack('>HBBI',1039,0,0,len(profile))+profile+bytes(len(profile)%2)
    return struct.pack('>4sH6sHIIHH',b'8BPS',1,bytes(6),3,H,W,8,3)+bytes(4)+section(b'' if bad=='untagged' else icc)+section(section(info)+bytes(4))+merged_stream(b''.join(rgb[k::4] for k in range(3)),W,H,compression[1],invalid=bad)


def inspect_top_down(raw,rows,*,hidden=()):
    # Independent parser verifies 32-bit section framing, group blend keys,
    # actual on-wire names/kind/order and raw channel bytes (not just reread
    # through the same new direction switch).
    pos=0
    def take(n):
        nonlocal pos
        assert type(n)is int and 0<=n<=len(raw)-pos
        data=raw[pos:pos+n];pos+=n;return data
    def unpack(fmt):return struct.unpack('>'+fmt,take(struct.calcsize('>'+fmt)))
    def sized():return take(unpack('I')[0])
    assert unpack('4sH6sHIIHH')==(b'8BPS',1,bytes(6),3,H,W,8,3)
    assert unpack('I')==(0,);assert sized()==psd_icc.resource_bytes(psd_icc.srgb())
    length=unpack('I')[0];end=pos+length
    length=unpack('I')[0];info_end=pos+length
    entries=top_sequence(rows);assert unpack('h')==(len(entries),)
    pixels=[]
    for name,kind,index in entries:
        if kind:
            rect=(0,0,0,0,4);opacity=255;flags=24;src=b''
        else:
            row=rows[index];x,y,w,h=row['bounds'];rect=(y,x,y+h,x+w,4);opacity=row['opacity'];flags=10 if index in hidden else 8;src=row['rgba']
        assert unpack('iiiiH')==rect
        assert [unpack('hI') for _ in range(4)]==[(k,len(src)//4+2) for k in (0,1,2,-1)]
        assert unpack('4s4sBBBB')==(b'8BIM',b'pass' if kind in (1,2) else b'norm',opacity,0,flags,0)
        extra=sized();assert extra[:8]==bytes(8)
        n=extra[8];actual=extra[9:9+n].decode('mac_roman');off=9+n+(-(n+1))%4
        divider=False
        while off<len(extra):
            sig,key,size=struct.unpack_from('>4s4sI',extra,off);off+=12
            data=extra[off:off+size];off+=size+size%2
            assert sig==b'8BIM'
            if key==b'luni':
                units=struct.unpack_from('>I',data)[0];assert len(data)==4+2*units
                actual=data[4:].decode('utf-16-be')
            else:
                assert key==b'lsct' and not divider and kind
                assert data==struct.pack('>I',kind)+(b'8BIMpass' if kind!=3 else b'')
                divider=True
        assert off==len(extra) and actual==name and divider==bool(kind)
        pixels.extend(bytes(2)+src[k::4] for k in range(4))
    assert take(sum(map(len,pixels)))==b''.join(pixels)
    assert 0<=info_end-pos<=1 and not any(take(info_end-pos))
    assert unpack('I')==(0,) and pos==end and unpack('H')==(0,)
    rgb=merged([row for i,row in enumerate(rows) if i not in hidden],W,H)
    assert take(3*W*H)==b''.join(rgb[k::4] for k in range(3)) and pos==len(raw)


class Out:
    def __init__(self,req):self.req=req;self.status=None;self.headers={};self.wfile=io.BytesIO()
    def data(self,limit):return json.dumps(self.req).encode()
    def send_response(self,status):self.status=status
    def safety(self):pass
    def send_header(self,k,v):self.headers[k]=v
    def end_headers(self):pass


@unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
class StandardNested(unittest.TestCase):
    def test_explicit_top_down_wire_and_exact_standard_output(self):
        for sibling in (False,True):
            for blend in (b'pass',b'norm'):
                raw=fixture(sibling=sibling,group_header=blend);want=expected(sibling)
                with self.assertRaises(ValueError):native.read(raw,5,(str(W),str(H)))
                _,_,rows=native.read(raw,5,(str(W),str(H)),standard_order=True)
                self.assertEqual(paths(rows),paths(want))
                for a,b in zip(rows,want,strict=True):
                    self.assertEqual((a['name'],a['bounds'],a['opacity']),(b['name'],b['bounds'],b['opacity']))
                    self.assertEqual([a['channels'][k] for k in (0,1,2,-1)],[b['rgba'][j::4] for j in range(4)])
                out=io.BytesIO();native.write(out,W,H,rows,standard_order=True)
                inspect_top_down(out.getvalue(),want)
                _,_,again=native.read(out.getvalue(),5,(str(W),str(H)),standard_order=True)
                self.assertEqual(paths(again),paths(rows))
                self.assertEqual([a['channels'] for a in again],[r['channels'] for r in rows])
                old=io.BytesIO();native.write(old,W,H,rows)
                self.assertEqual(paths(native.read(old.getvalue(),5,(str(W),str(H)))[2]),paths(want))
                with self.assertRaises(ValueError):native.read(old.getvalue(),5,(str(W),str(H)),standard_order=True)

    def test_explicit_compressed_crop_wire_and_canonical_raw(self):
        from qa.nested_psd_compression_wire import RAW,PROFILES
        for sibling in (False,True):
            for compression in (*PROFILES,((3,2,1,0),0)):
                with self.subTest(sibling=sibling,compression=compression):
                    raw=fixture(sibling=sibling,compression=compression);want=expected(sibling)
                    with self.assertRaises(ValueError):native.read(raw,5,(str(W),str(H)))
                    _,_,rows=native.read(raw,5,(str(W),str(H)),standard_order=True)
                    self.assertEqual(paths(rows),paths(want))
                    for a,b in zip(rows,want,strict=True):
                        self.assertEqual((a['name'],a['bounds'],a['opacity']),(b['name'],b['bounds'],b['opacity']))
                        self.assertEqual([a['channels'][k] for k in (0,1,2,-1)],[b['rgba'][j::4] for j in range(4)])
                    out=io.BytesIO();native.write(out,W,H,rows,standard_order=True)
                    inspect_top_down(out.getvalue(),want)
                    _,_,again=native.read(out.getvalue(),5,(str(W),str(H)),standard_order=True)
                    self.assertEqual(paths(again),paths(rows))
                    self.assertEqual([a['channels'] for a in again],[r['channels'] for r in rows])
                    # Same bottom-to-top hierarchy with valid compressed
                    # data is deliberately not supported by the legacy route.
                    reverse=fixture(sibling=sibling,bad='wrongOrder',compression=compression)
                    with self.assertRaises(ValueError):native.read(reverse,5,(str(W),str(H)))
        from qa.test_psb_nested_folders import fixture as psb
        baseline=native.read(psb(),5,(str(W),str(H)),version=2)[2]
        compressed=native.read(psb(invalid='compressedPlane'),5,(str(W),str(H)),version=2)[2]
        self.assertEqual([r['channels'] for r in compressed],[r['channels'] for r in baseline])
        self.assertEqual(paths(compressed),paths(baseline))
    def test_compressed_refusals_both_preview_and_confirm_without_registration(self):
        from qa.nested_psd_compression_wire import PROFILES,COMPRESSED_CASES
        cases=(*COMPRESSED_CASES,'wrongMerged','concealed','fullyOpaque','wrongBaseAlpha','hidden',
               'badGroup','groupOpacity','wrongOrder','unclosed','mixedOrder','empty','thirdDepth','negativeCount','untagged')
        with patch.object(native,'registration',Mock()) as reg:
            for case in cases:
                raw=fixture(bad=case,compression=PROFILES[-1])
                with self.subTest(case=case):
                    with self.assertRaises(ValueError):native.read(raw,5,(str(W),str(H)),standard_order=True)
                    for approval in (False,True):
                        req=request(raw,approval,hashlib.sha256(raw).hexdigest() if approval else None)
                        req.headers['X-PSD-Standard-Layer-Order']='1'
                        self.assertEqual(native.dispatch_import(req,None,None)[0],422)
            reg.assert_not_called()
    def test_refuse_wrong_structure_profile_and_order(self):
        for bad in ('wrongOrder','unclosed','mixedOrder','empty','thirdDepth','wrongMerged','concealed',
                    'hidden','fullyOpaque','wrongBaseAlpha','badGroup','groupOpacity','negativeCount','untagged'):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                native.read(fixture(bad=bad),5,(str(W),str(H)),standard_order=True)
        with self.assertRaises(ValueError):native.read(legacy(),5,(str(W),str(H)),standard_order=True)
        raw=fixture()
        for val in ('true',1,None):
            with self.assertRaises(ValueError):native.read(raw,5,(str(W),str(H)),standard_order=val)
        with self.assertRaises(ValueError):native.read(raw,3,(str(W),str(H)),standard_order=True)
        with self.assertRaises(ValueError):native.read(raw,5,(str(W),str(H)),version=2,standard_order=True)

    def test_preview_and_digest_require_explicit_order(self):
        raw=fixture();pin=hashlib.sha256(raw).hexdigest();register=Mock(return_value=[])
        with patch.object(native,'registration',register):
            for hdr,confirm,digest,status in ((None,False,None,422),(None,True,pin,422),('true',False,None,422),
                    ('1',False,None,409),('1',True,None,422),('1',True,'0'*64,422)):
                req=request(raw,confirm,digest)
                if hdr is not None:req.headers['X-PSD-Standard-Layer-Order']=hdr
                code,body=native.dispatch_import(req,None,None);self.assertEqual(code,status)
                if code==409:
                    self.assertEqual((body['digest'],body['report']['issues']),(pin,[{'code':'nested_standard_order_ready','level':'notice'}]))
            register.assert_not_called()
            req=request(raw,True,pin);req.headers['X-PSD-Standard-Layer-Order']='1'
            self.assertEqual(native.dispatch_import(req,None,None,version=2)[0],422)
            register.assert_not_called()
            self.assertEqual(native.dispatch_import(req,None,None)[0],201)
            self.assertEqual(paths(register.call_args.args[2]),paths(expected(True)))

    def test_owned_tiny_registration_export_and_validated_renamed_hierarchy(self):
        raw=fixture();pin=hashlib.sha256(raw).hexdigest()
        with tempfile.TemporaryDirectory() as root:
            media=Path(root)/'media';media.mkdir();prior=media/'prior';prior.write_bytes(b'prior')
            req=request(raw,True,pin);req.headers['X-PSD-Standard-Layer-Order']='1'
            status,result=native.dispatch_import(req,fake_store,media);self.assertEqual(status,201)
            layers=result['layers'];want=expected(True)
            for r,b in zip(layers,want,strict=True):
                self.assertEqual(png(media/(r['asset']['id']+'.png')),((W,H),expanded(b,W,H),psd_icc.srgb()))
            p=graph(layers)
            # Rename preserved folder metadata uniformly, then export it with
            # the exact same registered raster source pixels.
            for track,row in zip(p['tracks'],want,strict=True):
                for node in track['psdRaster']['folderPath']:
                    if node['name']==FOLDER_NAMES[1]:node['name']='Edited / 안쪽'
                for node in row['folderPath']:
                    if node['name']==FOLDER_NAMES[1]:node['name']='Edited / 안쪽'
            a={a['id']:a for a in p['assets']}
            for value in (False,1,'true'):
                out=Out({'project':p,'frame':1,'standardLayerOrder':value});m=Mock()
                with self.assertRaises(ValueError):native.dispatch_export(out,lambda p:p,m)
                m.assert_not_called();self.assertIsNone(out.status)
            out=Out({'project':p,'frame':1,'standardLayerOrder':True});m=Mock()
            with self.assertRaises(ValueError):native.dispatch_export(out,lambda p:p,m,version=2)
            m.assert_not_called();self.assertIsNone(out.status)
            native.dispatch_export(out,lambda p:p,lambda aid:(a[aid],media/(aid+'.png')))
            self.assertEqual(out.status,200);self.assertIn('top-down.psd',out.headers['Content-Disposition'])
            inspect_top_down(out.wfile.getvalue(),want)
            self.assertEqual(prior.read_bytes(),b'prior')
            # Actual native validator data-only boundary, 720p geometry with
            # retained group IDs and order, without media reads.
            from server import validate
            p=graph(layers,1280,720)
            for i,(t,a) in enumerate(zip(p['tracks'],p['assets'],strict=True)):
                t['psdRaster']['bounds']=[0,0,1280,720] if i!=2 else [10,10,320,180]
            assets={a['id']:({**a,'width':1280,'height':720},None) for a in p['assets']}
            checked=validate(p,isolated_assets=assets);reopened=validate(json.loads(json.dumps(checked)),isolated_assets=assets)
            self.assertEqual([t['psdRaster'] for t in reopened['tracks']],[t['psdRaster'] for t in checked['tracks']])
            self.assertEqual([r[4] for r in native.plan(reopened,1)[2]],[t['psdRaster']['folderPath'] for t in reopened['tracks']])
