"""Independent compact PSD nested-folder fixtures; no external renderer."""
import copy
import hashlib
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import psd_icc
import psd_nested_folders as native
import psd_folder_spec
import psd_group_export
import psd_group_import
from qa.test_psd_overlay_pair import fake_store,Handler
from qa.test_psb_720_crop import png
from srgb_still import NEUTRAL

W,H=6,4
OUTER=dict(id='outer',name='Outer',closed=False)
INNER=dict(id='inner',name='Inner',closed=True)
SECOND=dict(id='second',name='Sibling',closed=False)


def section(data):return struct.pack('>I',len(data))+data


def pattern(w,h,sibling=False):
    # Distinct opaque base, partially transparent overlays incl. zero alpha
    # with RGB=0, and cropped bounds. All layers contribute without hiding
    # a lower layer completely. Independent sample and compositor oracle.
    desc=[('Base',(0,0,w,h),255,[],(45,123,210),255),
          ('Outer lower',(0,0,w,h),191,[OUTER],(222,35,90),200),
          ('Inner leaf',(1,1,w-2,h-2),223,[OUTER,INNER],(6,238,67),128),
          ('Outer upper',(0,0,w,h),128,[OUTER],(191,88,9),255)]
    if sibling:desc.append(('Sibling leaf',(0,0,w,h),128,[SECOND],(31,211,177),150))
    result=[]
    for idx,(name,bounds,op,path,color,a) in enumerate(desc):
        _,_,sw,sh=bounds;raw=bytearray()
        for y in range(sh):
            for x in range(sw):
                alpha=0 if idx==2 and (x+y)%3==0 else a
                rgb=tuple((v+x*3+y*7)%256 for v in color) if alpha else (0,0,0)
                raw.extend((*rgb,alpha))
        result.append(dict(name=name,bounds=bounds,opacity=op,folderPath=copy.deepcopy(path),rgba=bytes(raw)))
    return result


def merged(rows,w,h):
    # Independent per-pixel compositing, rounded at each layer operation.
    data=bytearray()
    for y in range(h):
        for x in range(w):
            p=rows[0]['rgba'][4*(y*w+x):4*(y*w+x+1)]
            rgb=list(p[:3])
            for r in rows[1:]:
                l,t,sw,sh=r['bounds']
                if l<=x<l+sw and t<=y<t+sh:
                    at=4*((y-t)*sw+x-l);p=r['rgba'][at:at+4]
                    a=p[3]/255*r['opacity']/255
                    rgb=[round(b*(1-a)+f*a) for b,f in zip(rgb,p)]
            data.extend((*rgb,255))
    return bytes(data)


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
        n=name.encode('ascii');pascal=bytes([len(n)])+n+bytes((-(len(n)+1))%4)
        extra=bytes(8)+pascal+trailer
        header=struct.pack('>iiiiH',t,l,t+sh,l+sw,4)+b''.join(struct.pack('>hI',k,len(p)) for k,p in zip((0,1,2,-1),data))
        return header+b'8BIMnorm'+bytes((op,0,flags,0))+section(extra),b''.join(data)
    records=[record(rows[0]),record(None,'Boundary',3),record(rows[1]),
             record(None,'Boundary',3),record(rows[2]),record(None,folder_names[1],2),
             record(rows[3]),record(None,folder_names[0],1)]
    if sibling:records.extend((record(None,'Boundary',3),record(rows[4]),record(None,'Sibling',1)))
    if invalid=='empty':records.insert(3,record(None,'Empty',1))
    if invalid=='unclosed':records.pop()
    if invalid=='thirdDepth':records.insert(4,record(None,'Depth3',3));records.insert(6,record(None,'Deep',2))
    body=struct.pack('>h',-len(records) if invalid=='negativeCount' else len(records))+b''.join(x for x,_ in records)+b''.join(d for _,d in records)
    body+=bytes(len(body)%2)
    profile=psd_icc.srgb()
    icc=b'8BIM'+struct.pack('>HBBI',1039,0,0,len(profile))+profile+bytes(len(profile)%2)
    return struct.pack('>4sH6sHIIHH',b'8BPS',1,bytes(6),3,h,w,8,3)+bytes(4)+section(b'' if invalid=='untagged' else icc)+section(section(body)+bytes(4))+bytes(2)+b''.join(rgb[k::4] for k in range(3))


def paths(rows):
    return [[(f['name'],f['closed']) for f in row['folderPath']] for row in rows]


def expanded(row,w,h):
    l,t,sw,sh=row['bounds'];data=bytearray(w*h*4)
    for y in range(sh):data[4*((t+y)*w+l):4*((t+y)*w+l+sw)]=row['rgba'][4*y*sw:4*(y+1)*sw]
    return bytes(data)


def request(raw,confirm=False,digest=None,capacity=5):
    h=Handler(raw,w=W,h=H,confirm=confirm)
    h.headers['X-PSD-Max-Layers']=str(capacity)
    if digest is not None:h.headers['X-PSD-Nested-Folder-Digest']=digest
    return h


def graph(result,w=W,h=H):
    tracks=[];clips=[];assets=[]
    for i,row in enumerate(result):
        t=str(i+1);aid=row['asset']['id'];assets.append(row['asset'])
        track=dict(id=t,name=row['name'],type='visual',muted=False,psdRaster=copy.deepcopy(row['psdRaster']))
        track['psdRaster']['bounds']=list(track['psdRaster']['bounds'])
        tracks.append(track)
        clips.append(dict(NEUTRAL,id='clip'+t,kind='image',assetId=aid,trackId=t,x=.5,y=.5,start=0,duration=4,sourceIn=0,opacity=row['opacity']))
    return dict(version=1,id='nested',name='Nested PSD',width=w,height=h,fps=30,tracks=tracks,clips=clips,assets=assets)


@unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
class NestedPsd(unittest.TestCase):
    def test_exact_independent_read_and_write(self):
        for siblings in (False,True):
            expected=pattern(W,H,siblings);raw=fixture(sibling=siblings)
            w,h,rows=native.read(raw,5,(str(W),str(H)))
            self.assertEqual(paths(rows),paths(expected))
            for got,want in zip(rows,expected,strict=True):
                self.assertEqual((got['name'],got['bounds'],got['opacity']),(want['name'],want['bounds'],want['opacity']))
                self.assertEqual([got['channels'][k] for k in (0,1,2,-1)],[want['rgba'][i::4] for i in range(4)])
            self.assertEqual(rows[1]['folderPath'][0]['id'],rows[2]['folderPath'][0]['id'])
            self.assertNotEqual(rows[2]['folderPath'][0]['id'],rows[2]['folderPath'][1]['id'])
            out=io.BytesIO();native.write(out,w,h,rows)
            self.assertEqual(out.getvalue()[-3*w*h:],raw[-3*w*h:])
            _,_,copy_=native.read(out.getvalue(),5,(str(w),str(h)))
            self.assertEqual(paths(copy_),paths(expected))
            self.assertEqual([r['channels'] for r in copy_],[r['channels'] for r in rows])
    def test_whole_sibling_block_export_preserves_source_planes_and_changes_composite(self):
        raw=fixture(sibling=True)
        expected=pattern(W,H,True)
        w,h,rows=native.read(raw,5,(str(W),str(H)))
        project=graph([dict(name=r['name'],psdRaster={'bounds':list(r['bounds']),'folderPath':r['folderPath']},
                            asset={'id':f'a{i}'},opacity=r['opacity']/255) for i,r in enumerate(rows)])
        # Exact expected move of the entire outer block over sibling. Also
        # move the inner folder over its direct upper raster under same parent.
        for order in ([0,4,1,2,3],[0,1,3,2,4]):
            arranged=[rows[i] for i in order];want=[expected[i] for i in order]
            p=copy.deepcopy(project);p['tracks']=[p['tracks'][i] for i in order]
            _,_,stack=native.plan(p,1)
            self.assertEqual([r[1] for r in stack],[f'a{i}' for i in order])
            self.assertEqual([r[4] for r in stack],[r['folderPath'] for r in arranged])
            self.assertEqual(p['clips'],project['clips']);self.assertEqual(p['assets'],project['assets'])
            out=io.BytesIO();native.write(out,w,h,arranged)
            data=out.getvalue();composite=merged(want,w,h)
            self.assertNotEqual(data[-3*w*h:],raw[-3*w*h:])
            self.assertEqual(data[-3*w*h:],b''.join(composite[k::4] for k in range(3)))
            _,_,readback=native.read(data,5,(str(w),str(h)))
            self.assertEqual(paths(readback),paths(want))
            for layer,ref in zip(readback,want,strict=True):
                self.assertEqual((layer['name'],layer['bounds'],layer['opacity']),
                                 (ref['name'],ref['bounds'],ref['opacity']))
                self.assertEqual([layer['channels'][k] for k in (0,1,2,-1)],
                                 [ref['rgba'][i::4] for i in range(4)])
    def test_structural_and_hidden_detail_refusal(self):
        for case in ('wrongMerged','hiddenRgb','fullyOpaque','hiddenBase','hidden','empty','unclosed','thirdDepth','negativeCount','untagged'):
            with self.subTest(case=case),self.assertRaises(ValueError):native.read(fixture(invalid=case),5,(str(W),str(H)))
        with self.assertRaises(ValueError):native.read(fixture(),3,(str(W),str(H)))
        with self.assertRaises(ValueError):native.read(fixture(),5,(str(H),str(W)))
        # Ordinary legacy one-level path rejects nested records rather than flattening.
        with self.assertRaises(ValueError):psd_group_import.read(fixture(),5,(str(W),str(H)))
    def test_digest_and_atomic_registration_exact_expanded_sources(self):
        raw=fixture(sibling=True);digest=hashlib.sha256(raw).hexdigest()
        with tempfile.TemporaryDirectory() as root:
            media=Path(root)/'media';media.mkdir();prior=media/'prior';prior.write_bytes(b'prior')
            status,r=native.dispatch_import(request(raw),fake_store,media)
            self.assertEqual((status,r['digest']),(409,digest))
            for bad in (request(raw,True),request(fixture(),True,digest),request(raw,True,digest,3)):
                self.assertEqual(native.dispatch_import(bad,fake_store,media)[0],422)
                self.assertEqual(set(media.iterdir()),{prior})
            link=native.os.link;n=0
            def fail(src,dst):
                nonlocal n;n+=1
                if n==5:raise OSError('simulated collision')
                return link(src,dst)
            with patch.object(native.os,'link',side_effect=fail):
                self.assertEqual(native.dispatch_import(request(raw,True,digest),fake_store,media)[0],422)
            self.assertEqual(set(media.iterdir()),{prior})
            status,r=native.dispatch_import(request(raw,True,digest),fake_store,media);self.assertEqual(status,201)
            for row,want in zip(r['layers'],pattern(W,H,True),strict=True):
                self.assertEqual(png(media/(row['asset']['id']+'.png')),((W,H),expanded(want,W,H),psd_icc.srgb()))
            self.assertEqual(len(set(media.iterdir())),11);self.assertEqual(prior.read_bytes(),b'prior')
            p=graph(r['layers'])
            self.assertEqual(len(native.plan(p,1)[2]),5)
            with self.assertRaises(ValueError):psd_group_export.plan(p,1)
            # Edit an inner folder name, preserve all exact source pixels.
            for track in p['tracks']:
                for f in track['psdRaster']['folderPath']:
                    if f['name']=='Inner':f['name']='Renamed inner'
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
            self.assertEqual(out.wfile.getvalue()[-3*W*H:],raw[-3*W*H:])
            _,_,rows=native.read(out.wfile.getvalue(),5,(str(W),str(H)))
            self.assertEqual(rows[2]['folderPath'][1]['name'],'Renamed inner')
            # Export refuses a replacement source with RGB outside original
            # crop or an aliased asset; it must not silently shrink/flatten.
            bad=copy.deepcopy(p);bad['clips'][2]['assetId']=bad['clips'][1]['assetId']
            with self.assertRaises(ValueError):native.plan(bad,1)
            target=media/(p['clips'][2]['assetId']+'.png');target.unlink()
            import psd_layers
            altered=bytearray(expanded(pattern(W,H,True)[2],W,H));altered[:4]=b'\x01\x02\x03\xff'
            psd_layers.image(target,W,H,dict(bounds=(0,0,W,H),opacity=255),
                {k:bytes(altered[i::4]) for i,k in enumerate((0,1,2,-1))},psd_icc.srgb())
            refused=Out()
            with self.assertRaises(ValueError):native.dispatch_export(refused,lambda p:p,lambda aid:(a[aid],media/(aid+'.png')))
            self.assertIsNone(refused.status);self.assertEqual(refused.wfile.getvalue(),b'')

    def test_exact_punctuation_leaf_and_folder_labels_across_native_normalization(self):
        from server import validate
        labels=['Subject: 01','.Background','...','A/B\\C']
        names=('Outer: A/B','.Inner')
        raw=fixture(labels=labels,folder_names=names)
        w,h,rows=native.read(raw,5,(str(W),str(H)))
        self.assertEqual([r['name'] for r in rows],labels)
        self.assertEqual([f['name'] for f in rows[2]['folderPath']],list(names))
        # Actual native saved metadata validator with supported 720p
        # geometry and tiny fixture's independent original bounds.
        layers=[]
        for i,r in enumerate(rows):
            a=dict(id='asset'+str(i),type='image',width=1280,height=720,duration=5,hasAudio=False)
            layers.append(dict(name=r['name'],opacity=r['opacity']/255,asset=a,
                psdRaster={'bounds':list(r['bounds']),'folderPath':r['folderPath']}))
        p=graph(layers,1280,720);assets={a['id']:(a,None) for a in p['assets']}
        checked=validate(p,isolated_assets=assets)
        reopen=validate(json.loads(json.dumps(checked)),isolated_assets=assets)
        self.assertEqual([t['name'] for t in reopen['tracks']],labels)
        self.assertEqual([f['name'] for f in reopen['tracks'][2]['psdRaster']['folderPath']],list(names))
        # Non-nested general track names continue through the ordinary slug.
        ordinary=copy.deepcopy(p);ordinary['tracks']=[dict(id='ordinary',name='Subject: 01',type='visual')]
        ordinary['clips']=[];ordinary['assets']=[]
        self.assertEqual(validate(ordinary,isolated_assets={})['tracks'][0]['name'],'Subject_ 01')
        for invalid in ('', ' untrimmed','bad\nlabel','a'*81,'non\u00a0breaking'):
            bad=copy.deepcopy(p);bad['tracks'][0]['name']=invalid
            with self.assertRaises(ValueError):validate(bad,isolated_assets=assets)
        # Re-encode exact compact native channels with validated saved labels,
        # then compare independent source data and label hierarchy.
        for row,t in zip(rows,reopen['tracks'],strict=True):row['name']=t['name']
        out=io.BytesIO();native.write(out,w,h,rows)
        _,_,restored=native.read(out.getvalue(),5,(str(w),str(h)))
        self.assertEqual([r['name'] for r in restored],labels)
        self.assertEqual(paths(restored),paths(rows))
        self.assertEqual(out.getvalue()[-3*w*h:],raw[-3*w*h:])

    def test_path_identity_alias_and_project_validation(self):
        from server import validate
        raw=fixture();_,_,rows=native.read(raw,5,(str(W),str(H)))
        # Metadata-only actual ordinary project validator, no file access.
        result=[]
        for i,r in enumerate(rows):
            a=dict(id='asset'+str(i),type='image',width=1280,height=720,duration=5,hasAudio=False)
            result.append(dict(name=r['name'],opacity=r['opacity']/255,asset=a,psdRaster={'bounds':list(r['bounds']),'folderPath':r['folderPath']}))
        p=graph(result,1280,720);assets={a['id']:(a,None) for a in p['assets']}
        checked=validate(p,isolated_assets=assets)
        self.assertEqual([t['psdRaster'] for t in checked['tracks']],[t['psdRaster'] for t in p['tracks']])
        self.assertEqual([t['psdRaster'] for t in validate(checked,isolated_assets=assets)['tracks']],
                         [t['psdRaster'] for t in checked['tracks']])
        for variant in ('alias','renamedOneMember','reopened','mixed'):
            bad=copy.deepcopy(p)
            if variant=='alias':bad['tracks'][2]['psdRaster']['folderPath'][1]['id']=bad['tracks'][2]['psdRaster']['folderPath'][0]['id']
            elif variant=='renamedOneMember':bad['tracks'][2]['psdRaster']['folderPath'][0]['name']='Conflicting'
            elif variant=='reopened':bad['tracks'][2]['psdRaster']['folderPath']=[]
            else:bad['tracks'][2]['psdRaster']=dict(bounds=[0,0,6,4],folder=None)
            with self.subTest(variant=variant),self.assertRaises(ValueError):validate(bad,isolated_assets=assets)
        self.assertEqual(psd_folder_spec.normalize({'bounds':[0,0,4,4],'folder':None},W,H),{'bounds':[0,0,4,4],'folder':None})


if __name__=='__main__':unittest.main()
