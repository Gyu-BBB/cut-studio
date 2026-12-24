"""Native 720p PSB exact tight source, placement and composition roundtrip."""
import copy
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
import zlib

import psb_export
import psb_layers
import psd_icc
from psd_io import HEADER
from qa.test_psb_layers import fixture as existing_fixture

W,H=1280,720
P=W*H
RECTS=[(0,0,W,H),(80,80,160,160)]
RGBA=[(255,0,0,255),(0,255,0,128)]
OPS=[255,191]


def fixture(*,difference=0):
    # Independent PSD-v2 authored raster and merged source from existing
    # fixture, tagged with the already trusted local display sRGB profile.
    raw=existing_fixture(W,H)
    assert raw[HEADER.size:HEADER.size+8]==bytes(8)
    res=psd_icc.resource_bytes(psd_icc.srgb())
    raw=raw[:HEADER.size+4]+struct.pack('>I',len(res))+res+raw[HEADER.size+8:]
    if difference:
        # Red channel outside the crop is 255; adjust only that one merged
        # component, not the source layers, to test legacy ±1 handling.
        at=len(raw)-3*P;raw=raw[:at]+bytes([255-difference])+raw[at+1:]
    return raw


class Handler:
    def __init__(self,confirm=False):
        self.headers={'X-PSD-Project-Width':str(W),'X-PSD-Project-Height':str(H),'X-PSD-Max-Layers':'3'}
        if confirm:self.headers['X-PSD-Confirm-Loss']='1'
    def payload(self,status,body):return status,body


def png(path):
    raw=path.read_bytes();assert raw[:8]==b'\x89PNG\r\n\x1a\n'
    f=io.BytesIO(raw[8:]);streams=[];icc=None;dims=None
    while True:
        n=struct.unpack('>I',f.read(4))[0];key=f.read(4);body=f.read(n)
        assert struct.unpack('>I',f.read(4))[0]==zlib.crc32(key+body)
        if key==b'IHDR':
            w,h,d,c,cm,fil,inter=struct.unpack('>IIBBBBB',body)
            assert (d,c,cm,fil,inter)==(8,6,0,0,0);dims=w,h
        elif key==b'iCCP':
            tag,value=body.split(b'\0',1);assert value[0]==0
            icc=zlib.decompress(value[1:])
        elif key==b'IDAT':streams.append(body)
        elif key==b'IEND':break
        else:raise AssertionError(key)
    assert not f.read()
    scan=zlib.decompress(b''.join(streams));stride=dims[0]*4+1
    assert len(scan)==stride*dims[1] and all(scan[i]==0 for i in range(0,len(scan),stride))
    rgba=b''.join(scan[i+1:i+stride] for i in range(0,len(scan),stride))
    return dims,rgba,icc


def fake_store(path,ident,name,*,media_dir):
    (w,h),_,_=png(path)
    (media_dir/(ident+'.png')).write_bytes(path.read_bytes())
    asset=dict(id=ident,name=name,width=w,height=h,type='image',hasAudio=False,url='/media/'+ident)
    (media_dir/(ident+'.json')).write_text(json.dumps(asset))
    return asset


def project(rows):
    # Same projection as the ordinary UI, then actual server validation.
    tracks=[];clips=[];assets={}
    for i,row in enumerate(rows):
        aid=row['asset']['id'];a=row['asset'];l,t,sw,sh=row['nativeRect']
        track=f't{i}';tracks.append(dict(id=track,name=row['name'],muted=False,type='visual'))
        assets[aid]=(a,Path('/NEVER-OPEN-PSB-NATIVE-SOURCE')/(aid+'.png'))
        clips.append(dict(id=f'c{i}',assetId=aid,trackId=track,kind='image',start=0,duration=4,sourceIn=0,
            x=(l+sw/2)/W,y=(t+sh/2)/H,scale=max(sw/W,sh/H),opacity=row['opacity']))
    raw=dict(version=1,name='Owned native crop',width=W,height=H,fps=30,tracks=tracks,
             assets=[dict(id=a) for a in assets],clips=clips)
    import server
    return server.validate(raw,isolated_assets=assets),assets


@unittest.skipUnless(psd_icc.srgb(),'trusted native sRGB profile required')
class Native720Crop(unittest.TestCase):
    def test_exact_import_stage_and_export_plan_with_full_source_and_merge(self):
        raw=fixture()
        with tempfile.TemporaryDirectory() as temp:
            media=Path(temp)/'media';media.mkdir();prior=media/'prior';prior.write_bytes(b'prior')
            before=set(media.iterdir())
            status,report=psb_layers.confirmed(Handler(),fake_store,raw,media)
            self.assertEqual(status,409);self.assertEqual(report['report']['issues'],[dict(code='psb_editable_sparse',level='notice')])
            self.assertEqual(set(media.iterdir()),before)
            status,out=psb_layers.confirmed(Handler(True),fake_store,raw,media)
            self.assertEqual(status,201);rows=out['layers'];self.assertEqual([r['nativeRect'] for r in rows],RECTS)
            self.assertEqual([r['opacity'] for r in rows],[op/255 for op in OPS])
            layers=[]
            for i,(row,rect,rgba,op) in enumerate(zip(rows,RECTS,RGBA,OPS)):
                actual,pixels,icc=png(media/(row['asset']['id']+'.png'))
                self.assertEqual((actual,icc),(tuple(rect[2:]),psd_icc.srgb()))
                self.assertEqual(pixels,bytes(rgba)*rect[2]*rect[3])
                layers.append((row['name'],pixels,op,tuple(rect)))
            native,assets=project(rows)
            import server
            self.assertEqual(server.validate(native,isolated_assets=assets),native)
            w,h,plan=psb_export.plan(native,0)
            self.assertEqual((w,h),(W,H));self.assertEqual([r[3] for r in plan],RECTS)
            self.assertEqual([r[2] for r in plan],OPS)
            stream=io.BytesIO();psb_export.encode(stream,W,H,layers,psd_icc.srgb())
            reopened=psb_layers.read(stream.getvalue(),3,(W,H))[3]
            self.assertEqual([r['nativeRect'] for r in reopened],RECTS)
            for r,(_,pixels,op,_) in zip(reopened,layers):
                self.assertEqual(r['opacity'],op)
                self.assertEqual([bytes(r['channels'][k]) for k in (0,1,2,-1)],[pixels[i::4] for i in range(4)])
            self.assertEqual(stream.getvalue()[-3*P:],raw[-3*P:])
            self.assertEqual(prior.read_bytes(),b'prior')
            self.assertEqual(len(set(media.iterdir())-before),4)
            for changes in ({'x':161/W},{'x':160.5/W},{'scale':.9},{'opacity':.1},{'rotation':.1},{'maskShape':'rectangle'}):
                bad=copy.deepcopy(native);bad['clips'][1].update(changes)
                with self.subTest(changes=changes),self.assertRaises(ValueError):psb_export.plan(bad,0)

    def test_legacy_nonmatching_and_tolerated_difference_unchanged(self):
        good=fixture()
        for raw,matches in ((good,None),(good,(720,720)),(existing_fixture(W,H),(W,H)),(fixture(difference=1),(W,H))):
            records=psb_layers.read(raw,3,matches)[3]
            self.assertTrue(all('nativeRect' not in row for row in records))
        with self.assertRaises(ValueError):psb_layers.read(fixture(difference=2),3,(W,H))

    def test_no_extra_dense_count_budget_or_invalid_native_bounds(self):
        with self.assertRaises(psb_layers.MemoryBudget):
            psb_layers.read(existing_fixture(W,H,third=True,extra_count=1),4,(W,H))
        with self.assertRaises(ValueError):
            psb_export.encode(io.BytesIO(),W,H,[('Base',bytes(RGBA[0])*P,255,RECTS[0]),
                ('Odd',bytes(RGBA[1])*160*160,191,(81,80,160,160))],psd_icc.srgb())


if __name__=='__main__':unittest.main()
