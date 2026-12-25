"""Independent standard top-down multilayer raw/RLE PSD fixtures."""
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
import psd_ordinary_exact as native
import psd_group_export
from qa.test_psb_720_crop import png
from qa.test_psd_overlay_pair import Handler,fake_store
from qa.test_psd_nested_folders import graph,expanded,merged

W,H=12,8


def source_rows(w,h,count=4):
    rows=[]
    for i in range(count):
        box=(0,0,w,h) if i in (0,1) else (1,1,w-2,h-2)
        _,_,sw,sh=box;data=bytearray()
        for y in range(sh):
            for x in range(sw):
                edge=i>=2 and (x in (0,sw-1) or y in (0,sh-1))
                a=0 if edge else (255 if i==0 else 128+i*16)
                rgb=((33*i+17+x%2)%256,(86*i+33+y%3)%256,(201-i*22+x%4)%256) if a else (0,0,0)
                data.extend((*rgb,a))
        rows.append({'name':('L'*80 if i==1 else f'Layer {i}'),'bounds':box,'opacity':255 if i==0 else 183+i,
                     'folderPath':[],'rgba':bytes(data)})
    return rows


def section(data):return struct.pack('>I',len(data))+data


def pack(row):
    # Independent literal and repeat packet author, no native PSD encoder.
    out=bytearray();i=0
    while i<len(row):
        run=1
        while i+run<len(row) and row[i+run]==row[i] and run<128:run+=1
        if run>=3:
            out.extend((257-run,row[i]));i+=run
        else:
            start=i;i+=run
            while i<len(row) and i-start<128:
                run=1
                while i+run<len(row) and row[i+run]==row[i] and run<128:run+=1
                if run>=3 or i-start+run>128:break
                i+=run
            out.append(i-start-1);out.extend(row[start:i])
    return bytes(out)


def compressed(rows,rle,invalid=None):
    if not rle:return bytes(2)+b''.join(rows)
    packets=[pack(row) for row in rows]
    if invalid=='rowOverflow':packets[0]=bytes((129,7)) # 128 output pixels, width is small
    if invalid=='literalTruncated':packets[0]=bytes((2,7))
    sizes=[len(p) for p in packets]
    if invalid=='rowZero':sizes[0]=0
    if invalid=='rowLength':sizes[0]+=1
    data=bytes((0,1))+struct.pack('>'+str(len(sizes))+'H',*sizes)+b''.join(packets)
    if invalid=='trailing':data+=b'\0'
    if invalid=='truncated':data=data[:-1]
    if invalid=='zip':data=bytes((0,2))+data[2:]
    return data


def fixture(w=W,h=H,*,count=4,mode='mixed',changed=False,invalid=None,labels=None,rgb_only_base=False):
    rows=source_rows(w,h,count);preview=merged(rows,w,h)
    if labels is not None:
        for row,name in zip(rows,labels,strict=True):row['name']=name
    if invalid=='concealed':
        r=rows[2];r['rgba']=b'\x01'+r['rgba'][1:]
    if invalid=='occlusion':
        r=rows[1];r['opacity']=255;r['rgba']=b''.join(r['rgba'][i:i+3]+b'\xff' for i in range(0,len(r['rgba']),4))
    if invalid=='badMerged':preview=bytes([preview[0]^1])+preview[1:]
    if changed:rows[0]['name']='New base'
    if invalid=='rgbBaseFractional':rows[0]['opacity']=191
    if invalid=='rgbBaseCropped':
        row=rows[0];row['bounds']=(0,0,w-1,h)
        row['rgba']=b''.join(row['rgba'][4*y*w:4*(y*w+w-1)] for y in range(h))
    records=[]
    for i,row in reversed(list(enumerate(rows))):
        l,t,sw,sh=row['bounds'];planes=[]
        rgb_only=rgb_only_base and i==0 or invalid=='rgbOnlyUpper' and i==2
        keys=(0,1,2) if rgb_only else (0,1,2,-1)
        for j,k in enumerate(keys):
            flat=row['rgba'][j::4];scan=[flat[y*sw:(y+1)*sw] for y in range(sh)]
            use_rle=mode=='rle' or mode=='mixed' and (i+j)%2==0
            variant=invalid if i==2 and j==0 and invalid in ('rowOverflow','literalTruncated','rowZero','rowLength','trailing','truncated','zip') else None
            planes.append((k,compressed(scan,use_rle,variant)))
        label=row['name'].encode('ascii');extra=bytes(8)+bytes([len(label)])+label+bytes((-(len(label)+1))%4)
        flags=2 if invalid=='hidden' and i==2 else 0
        rect=struct.pack('>iiiiH',t,l,t+sh,l+sw,len(keys))
        rec=rect+b''.join(struct.pack('>hI',key,len(p)) for key,p in planes)+b'8BIMnorm'+bytes((row['opacity'],0,flags,0))+section(extra)
        records.append((rec,b''.join(p for _,p in planes)))
    info=struct.pack('>h',-len(records) if invalid=='negativeCount' else len(records))+b''.join(r for r,_ in records)+b''.join(p for _,p in records)
    info+=bytes(len(info)%2)
    profile=psd_icc.srgb();icc=b'8BIM'+struct.pack('>HBBI',1039,0,0,len(profile))+profile+bytes(len(profile)%2)
    flat=[preview[k::4][y*w:(y+1)*w] for k in range(3) for y in range(h)]
    # The merged stream can use independent compression from layer channels.
    composite=compressed(flat,mode!='raw',invalid if invalid in ('mergedLength','mergedTrailing') else None)
    if invalid=='mergedLength':composite=composite[:2]+b'\0\0'+composite[4:]
    if invalid=='mergedTrailing':composite+=b'\0'
    if invalid=='mergedZip':composite=b'\0\2'+composite[2:]
    return (struct.pack('>4sH6sHIIHH',b'8BPS',1,bytes(6),3,h,w,8,3)+bytes(4)+
        section(b'' if invalid=='untagged' else icc)+section(section(info)+bytes(4))+composite)


def request(raw,confirm=False,digest=None,capacity=5):
    h=Handler(raw,w=W,h=H,confirm=confirm);h.headers['X-PSD-Max-Layers']=str(capacity)
    if digest is not None:h.headers['X-PSD-Ordinary-Exact-Digest']=digest
    return h


@unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
class OrdinaryExact(unittest.TestCase):
    def test_raw_rle_mixed_standard_order_and_authored_border(self):
        for count in (3,5):
            expected=source_rows(W,H,count);rgb=merged(expected,W,H)
            for mode in ('raw','rle','mixed'):
                with self.subTest(mode=mode,count=count):
                    w,h,rows=native.read(fixture(count=count,mode=mode),5,(str(W),str(H)))
                    for got,want in zip(rows,expected,strict=True):
                        self.assertEqual((got['name'],got['bounds'],got['opacity']),(want['name'],want['bounds'],want['opacity']))
                        self.assertEqual([got['channels'][k] for k in (0,1,2,-1)],[want['rgba'][j::4] for j in range(4)])
                    self.assertEqual(rows[2]['channels'][-1][0],0)
                    out=io.BytesIO();native.write(out,w,h,rows)
                    self.assertEqual(out.getvalue()[-3*w*h:],b''.join(rgb[k::4] for k in range(3)))
                    _,_,again=native.read(out.getvalue(),5,(str(w),str(h)))
                    self.assertEqual([r['bounds'] for r in again],[r['bounds'] for r in rows])
                    self.assertEqual([r['channels'] for r in again],[r['channels'] for r in rows])
                    # Independently inspect first record bounds from ordinary PSD section:
                    # top-most authored crop, not the opaque base nor alpha-inferred tight rect.
                    from psd_layers import Reader
                    stream=Reader(out.getvalue());stream.take(26);stream.section();stream.section()
                    li=stream.section().section();self.assertEqual(li.n('h'),count)
                    l,t,sw,sh=rows[-1]['bounds'];self.assertEqual(li.unpack('iiiiH'),(t,l,t+sh,l+sw,4))
    def test_independent_packbits_literal_repeat_and_legal_noop(self):
        from psd_layers import Reader
        encoded=bytes((128,254,9,0,4))  # no-op, three 9s, one literal 4
        self.assertEqual(list(native.rasters(Reader(b'\0\1'+struct.pack('>H',len(encoded))+encoded),4,1)),[bytes((9,9,9,4))])
        with self.assertRaises(ValueError):
            list(native.rasters(Reader(b'\0\1'+struct.pack('>H',40)+b'\x80'*40),4,1))
    def test_malformed_and_hidden_data_never_admitted(self):
        for invalid in ('rowOverflow','literalTruncated','rowZero','rowLength','trailing','truncated','zip',
                        'mergedLength','mergedTrailing','mergedZip','badMerged','concealed','occlusion','hidden','negativeCount','untagged'):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                native.read(fixture(invalid=invalid),5,(str(W),str(H)))
        with self.assertRaises(ValueError):native.read(fixture(),3,(str(W),str(H)))
        with self.assertRaises(ValueError):native.read(fixture(),5,(str(H),str(W)))
    def test_digest_atomic_registration_exact_source_and_edited_opacity(self):
        raw=fixture();digest=hashlib.sha256(raw).hexdigest()
        with tempfile.TemporaryDirectory() as root:
            media=Path(root)/'media';media.mkdir();prior=media/'prior';prior.write_bytes(b'prior')
            status,report=native.dispatch_import(request(raw),fake_store,media)
            self.assertEqual((status,report['digest']),(409,digest))
            for bad in (request(raw,True),request(fixture(changed=True),True,digest),request(raw,True,digest,3)):
                self.assertEqual(native.dispatch_import(bad,fake_store,media)[0],422)
                self.assertEqual(set(media.iterdir()),{prior})
            link=os.link;calls=0
            def fail(src,dst):
                nonlocal calls;calls+=1
                if calls==5:raise OSError('simulated')
                return link(src,dst)
            with patch('psd_nested_folders.os.link',side_effect=fail):
                self.assertEqual(native.dispatch_import(request(raw,True,digest),fake_store,media)[0],422)
            self.assertEqual(set(media.iterdir()),{prior})
            status,result=native.dispatch_import(request(raw,True,digest),fake_store,media);self.assertEqual(status,201)
            for r,want in zip(result['layers'],source_rows(W,H),strict=True):
                self.assertEqual(r['psdRaster'],{'bounds':want['bounds'],'ordinaryExact':True})
                self.assertTrue(r['asset']['name'].endswith('.png'))
                self.assertEqual(png(media/(r['asset']['id']+'.png')),((W,H),expanded(want,W,H),psd_icc.srgb()))
            self.assertEqual(result['layers'][1]['name'],'L'*80)
            self.assertEqual(result['layers'][1]['asset']['name'],'L'*76+'.png')
            self.assertEqual(len(set(media.iterdir())),9);self.assertEqual(prior.read_bytes(),b'prior')
            p=graph(result['layers'],W,H);p['clips'][2]['opacity']=155/255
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
            edited=source_rows(W,H);edited[2]['opacity']=155;expected=merged(edited,W,H)
            self.assertEqual(out.wfile.getvalue()[-3*W*H:],b''.join(expected[k::4] for k in range(3)))
            _,_,rows=native.read(out.wfile.getvalue(),4,(str(W),str(H)))
            self.assertEqual(rows[2]['opacity'],155)
            for r,want in zip(rows,edited,strict=True):
                self.assertEqual(r['bounds'],want['bounds'])
                self.assertEqual([r['channels'][k] for k in (0,1,2,-1)],[want['rgba'][j::4] for j in range(4)])
            with self.assertRaises(ValueError):psd_group_export.plan(p,1)
            bad=copy.deepcopy(p);bad['clips'][2]['assetId']=bad['clips'][1]['assetId']
            with self.assertRaises(ValueError):native.plan(bad,1)
            # An authored enlarged crop cannot be inferred from visible alpha:
            # export validates the complete saved source, including its exterior.
            p['tracks'][2]['psdRaster']['bounds'][0]+=1;p['tracks'][2]['psdRaster']['bounds'][2]-=1
            target=media/(p['clips'][2]['assetId']+'.png');target.unlink()
            import psd_layers
            corrupted=bytearray(expanded(edited[2],W,H));corrupted[:4]=b'\x01\x02\x03\xff'
            psd_layers.image(target,W,H,dict(bounds=(0,0,W,H),opacity=255),{k:bytes(corrupted[i::4]) for i,k in enumerate((0,1,2,-1))},psd_icc.srgb())
            blocked=Out()
            with self.assertRaises(ValueError):native.dispatch_export(blocked,lambda p:p,lambda aid:(a[aid],media/(aid+'.png')))
            self.assertIsNone(blocked.status);self.assertEqual(blocked.wfile.getvalue(),b'')
    def test_exact_document_labels_import_rename_saved_and_reexport(self):
        from server import slug,validate
        labels=['Subject: 01','.Background','...','A/B\\C']
        edited=['Subject: 02','.Background changed','...','A/B\\D']
        raw=fixture(labels=labels)
        with tempfile.TemporaryDirectory() as root:
            media=Path(root)/'media';media.mkdir()
            def store(path,ident,name,**kwargs):return fake_store(path,ident,slug(name),**kwargs)
            status,result=native.dispatch_import(request(raw,True,hashlib.sha256(raw).hexdigest()),store,media)
            self.assertEqual(status,201)
            layers=result['layers'];self.assertEqual([r['name'] for r in layers],labels)
            for row in layers:
                asset=row['asset'];self.assertTrue(asset['name'].endswith('.png'))
                self.assertLessEqual(len(asset['name']),80)
                saved=json.loads((media/(asset['id']+'.json')).read_text())
                self.assertEqual(saved['name'],asset['name'])
            self.assertEqual(layers[2]['asset']['name'],'Layer.png')
            # Native project metadata save/reopen at supported dimensions,
            # using independently authored compact fixture's exact labels.
            p=graph(layers,1280,720)
            assets={a['id']:({**a,'width':1280,'height':720},None) for a in p['assets']}
            checked=validate(p,isolated_assets=assets)
            self.assertEqual([t['name'] for t in checked['tracks']],labels)
            for t,name in zip(checked['tracks'],edited,strict=True):t['name']=name
            reopened=validate(json.loads(json.dumps(checked)),isolated_assets=assets)
            self.assertEqual([t['name'] for t in reopened['tracks']],edited)
            self.assertEqual([r[0] for r in native.plan(reopened,1)[2]],edited)
            for bad in ('',' leading','bad\nlabel','bad\u00a0label','x'*81):
                wrong=copy.deepcopy(p);wrong['tracks'][0]['name']=bad
                with self.assertRaises(ValueError):validate(wrong,isolated_assets=assets)
            ordinary=copy.deepcopy(p);ordinary['tracks']=[dict(id='ordinary',name='Subject: 01',type='visual')]
            ordinary['clips']=[];ordinary['assets']=[]
            self.assertEqual(validate(ordinary,isolated_assets={})['tracks'][0]['name'],'Subject_ 01')
            # Re-encode the compact fixture's exact planes with the validated
            # renamed labels, and independently compare original pixels.
            _,_,rows=native.read(raw,5,(str(W),str(H)))
            for row,t in zip(rows,reopened['tracks'],strict=True):row['name']=t['name']
            out=io.BytesIO();native.write(out,W,H,rows)
            _,_,again=native.read(out.getvalue(),5,(str(W),str(H)))
            self.assertEqual([r['name'] for r in again],edited)
            self.assertEqual([r['channels'] for r in again],[r['channels'] for r in rows])
            rgb=merged(source_rows(W,H),W,H)
            self.assertEqual(out.getvalue()[-3*W*H:],b''.join(rgb[k::4] for k in range(3)))

    def test_saved_metadata_separate_and_neutral_plan(self):
        from server import validate
        result=[]
        for i,r in enumerate(source_rows(W,H)):
            a=dict(id='asset'+str(i),type='image',width=1280,height=720,duration=5,hasAudio=False)
            box=(0,0,1280,720) if i<2 else (1,1,320,180)
            result.append(dict(name=r['name'],opacity=r['opacity']/255,asset=a,psdRaster={'bounds':list(box),'ordinaryExact':True}))
        p=graph(result,1280,720);assets={a['id']:(a,None) for a in p['assets']}
        checked=validate(p,isolated_assets=assets)
        self.assertEqual([t['psdRaster'] for t in checked['tracks']],[t['psdRaster'] for t in p['tracks']])
        self.assertEqual([t['psdRaster'] for t in validate(checked,isolated_assets=assets)['tracks']],
                         [t['psdRaster'] for t in checked['tracks']])
        self.assertEqual(len(native.plan(checked,1)[2]),4)
        for descriptor in ({'bounds':[0,0,4,4],'folder':None},{'bounds':[0,0,4,4],'folderPath':[]},{'bounds':[0,0,4,4],'ordinaryExact':1}):
            bad=copy.deepcopy(p);bad['tracks'][2]['psdRaster']=descriptor
            with self.assertRaises(ValueError):validate(bad,isolated_assets=assets)
        for field,val in (('opacity',.5),('scale',.9),('x',.4),('blendMode','multiply')):
            bad=copy.deepcopy(checked);bad['clips'][2][field]=val
            with self.assertRaises(ValueError):native.plan(bad,1)


if __name__=='__main__':unittest.main()
