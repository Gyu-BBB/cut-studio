"""Independent byte/plane and fixed local metadata tests, no actual HTTP/SDK."""
import hashlib,io,json,struct,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
import psd_bottom_first_stack as s
import psd_bottom_first_pair as pair
import server
W,H=9,7

def fixtures(count):
    rows=[]
    for k in range(count):
        name='Layer '+str(k) if k!=1 else '한글 layer'
        raw=bytes(v for i in range(W*H) for v in ((0,0,0,0) if k and (i+k)%4 else ((11+23*k)%256,(50+17*k)%256,(39+41*k)%256,255)))
        rows.append((name,raw))
    return rows

def expected(layers):
    # independent top-to-bottom lookup, not product source-over iteration.
    return bytes(v for i in range(W*H) for v in next(raw[i*4:i*4+4] for _,raw in reversed(layers) if raw[i*4+3]))

def wire(data):
    assert struct.unpack_from('>4sH6sHIIHH',data)==(b'8BPS',1,bytes(6),3,H,W,8,3)
    pos=26
    for _ in range(2):pos+=4+struct.unpack_from('>I',data,pos)[0]
    lm=struct.unpack_from('>I',data,pos)[0];end_layer=pos+4+lm;pos+=4
    size,count=struct.unpack_from('>Ih',data,pos);end=pos+4+size;pos+=6;names=[];lengths=[]
    assert 2<=count<=8
    for _ in range(count):
        assert struct.unpack_from('>iiiiH',data,pos)==(0,0,H,W,4);pos+=18;lens=[]
        for k in (0,1,2,-1):
            key,n=struct.unpack_from('>hI',data,pos);assert (key,n)==(k,W*H+2);lens.append(n);pos+=6
        assert data[pos:pos+12]==b'8BIMnorm\xff\0\0\0';pos+=12
        extra=struct.unpack_from('>I',data,pos)[0];pos+=4;end_extra=pos+extra
        assert data[pos:pos+8]==bytes(8);pos+=8;n=data[pos];pos+=1+n+(-(1+n))%4
        assert data[pos:pos+8]==b'8BIMluni';pos+=8;size=struct.unpack_from('>I',data,pos)[0];pos+=4
        chars=struct.unpack_from('>I',data,pos)[0];pos+=4;assert size==4+2*chars;names.append(data[pos:pos+2*chars].decode('utf-16-be'));pos+=2*chars
        assert pos==end_extra;lengths.append(lens)
    layers=[]
    for lens in lengths:
        planes=[]
        for n in lens:
            assert data[pos:pos+2]==bytes(2);planes.append(data[pos+2:pos+n]);pos+=n
        layers.append(bytes(v for pixel in zip(*planes,strict=True) for v in pixel))
    assert end-pos in (0,1) and not any(data[pos:end]);assert data[end:end_layer]==bytes(4)
    assert data[end_layer:end_layer+2]==bytes(2)
    return list(zip(names,layers,strict=True)),data[end_layer+2:]

class Stack(unittest.TestCase):
    def test_independent_wire_order_planes_names_composite(self):
        for count in range(2,9):
            layers=fixtures(count);composite=expected(layers);data=s.write(W,H,layers)
            self.assertEqual(wire(data),(layers,b''.join(composite[k::4] for k in range(3))))
            self.assertEqual(s.read(data),(W,H,layers));self.assertEqual(s.compose(W,H,layers),composite)
        # opaque upper layer masks all lower pixels but retains their planes
        rows=fixtures(4);rows[-1]=(rows[-1][0],bytes((80,90,100,255))*(W*H))
        self.assertEqual(wire(s.write(W,H,rows))[0],rows);self.assertEqual(s.compose(W,H,rows),rows[-1][1])

    def test_refuse_unsupported_geometry_alpha_names_and_wire(self):
        rows=fixtures(3)
        for bad in (rows[:1],fixtures(8)+[('Extra',rows[0][1])],[(rows[0][0],rows[1][1]),*rows[1:]],[(rows[0][0],rows[0][1]),(rows[0][0],rows[1][1])], [rows[0],('Partial',bytes((1,2,3,254))*(W*H))],[rows[0],('HiddenRGB',bytes((1,2,3,0))+rows[1][1][4:])],[rows[0],('All clear',bytes(W*H*4))]):
            with self.assertRaises(ValueError):s.write(W,H,bad)
        for dims in ((513,1,2),(512,512,5),(0,1,2),(1,1,9)):
            with self.assertRaises(ValueError):s.limits(*dims)
        data=s.write(W,H,rows)
        for bad in (data[:-1],data+b'\0',data[:-1]+bytes((data[-1]^1,)),data.replace(b'8BIMnorm\xff',b'8BIMnorm\x80',1),data.replace(b'8BIMnorm',b'8BIMmul ',1)):
            with self.assertRaises(ValueError):s.read(bad)

    def test_exact_digest_api_and_stale_refusal(self):
        rows=fixtures(4);ids=[str(i+1)*32 for i in range(4)]
        with tempfile.TemporaryDirectory() as td:
            media=Path(td)/'media';media.mkdir(mode=0o700)
            for ident,(name,raw) in zip(ids,rows,strict=True):
                pair.png(media/(ident+'.png'),W,H,raw)
                (media/(ident+'.json')).write_text(json.dumps(dict(id=ident,filename=ident+'.png',name=name+'.png',type='image',width=W,height=H,hasAudio=False,url='/media/'+ident)))
            selections=[{'assetId':ident,'name':name} for ident,(name,_) in zip(ids,rows,strict=True)]
            req={'profile':s.PROFILE,'layers':selections}
            def handler(v):
                h=Mock();h.headers={};h.data.return_value=json.dumps(v).encode();h.payload.side_effect=lambda code,value:(code,value);h.wfile=io.BytesIO();return h
            with patch.object(server,'MEDIA',media):
                read=server.read_relink_asset_metadata;before={p.name:p.read_bytes() for p in media.iterdir()};h=handler(req);status,result=s.dispatch_export(h,read,media)
                self.assertEqual(status,409);self.assertEqual(result['report']['wireOrder'],'bottom-to-top');self.assertEqual(result['report']['layerCount'],4);h.send_response.assert_not_called()
                binding={'profile':s.PROFILE,'width':W,'height':H,'layers':[{**r,'sha256':hashlib.sha256(before[r['assetId']+'.png']).hexdigest(),'metadataSha256':hashlib.sha256(before[r['assetId']+'.json']).hexdigest()} for r in selections]}
                digest=hashlib.sha256(json.dumps(binding,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest();self.assertEqual(result['digest'],digest)
                h=handler({**req,'confirmationDigest':digest});s.dispatch_export(h,read,media);h.send_response.assert_called_once_with(200);self.assertEqual(wire(h.wfile.getvalue())[0],rows)
                self.assertEqual({p.name:p.read_bytes() for p in media.iterdir()},before)
                for bad in ({**req,'confirmationDigest':'0'*64},{**req,'layers':list(reversed(selections)),'confirmationDigest':digest},{**req,'layers':[selections[0],selections[0]]},{**req,'layers':[selections[0],{**selections[1],'opacity':127}]},{**req,'smartTop':True},{**req,'layers':[selections[0],{'assetId':'../x','name':'Bad'}]}):
                    h=handler(bad)
                    with self.assertRaises(ValueError):s.dispatch_export(h,read,media)
                    h.send_response.assert_not_called()
                # Existing valid registration bytes are part of the preview
                # even when selection labels and all PNG bytes stay identical.
                meta_path=media/(ids[-1]+'.json')
                meta=json.loads(before[meta_path.name]);meta['name']='Renamed source.png'
                changed=json.dumps(meta).encode()
                for changed in (changed,before[meta_path.name]+b' '):
                    meta_path.write_bytes(changed)
                    h=handler({**req,'confirmationDigest':digest})
                    with self.assertRaises(ValueError):s.dispatch_export(h,read,media)
                    h.send_response.assert_not_called()
                    status,new_result=s.dispatch_export(handler(req),read,media)
                    self.assertEqual(status,409);self.assertNotEqual(new_result['digest'],digest)
                    self.assertNotIn('metadataSha256',json.dumps(new_result))
                meta_path.write_bytes(before[meta_path.name])
                path=media/(ids[-1]+'.png');path.unlink();pair.png(path,W,H,bytes((40,80,110,255))*(W*H))
                with self.assertRaises(ValueError):s.dispatch_export(handler({**req,'confirmationDigest':digest}),read,media)
                path.unlink();path.symlink_to(media/(ids[0]+'.png'))
                with self.assertRaises(ValueError):s.dispatch_export(handler(req),read,media)
                path.unlink();path.write_bytes(before[ids[-1]+'.png'])
                # Source mutated after first capture must be refused, even if
                # earlier bytes already captured and later source still valid.
                source=pair.source
                def mutate(r,*args):
                    result=source(r,*args)
                    if r['assetId']==ids[-1]:
                        p=media/(ids[0]+'.png');p.unlink();pair.png(p,W,H,bytes((40,80,110,255))*(W*H))
                    return result
                with patch.object(pair,'source',side_effect=mutate):
                    h=handler(req)
                    with self.assertRaises(ValueError):s.dispatch_export(h,read,media)
                    h.send_response.assert_not_called()
                # Metadata rewritten with identical bytes is still a changed
                # registration during the current transaction.
                p=media/(ids[0]+'.png');p.unlink();p.write_bytes(before[ids[0]+'.png'])
                def mutate_meta(r,*args):
                    result=source(r,*args)
                    if r['assetId']==ids[-1]:
                        p=media/(ids[0]+'.json');p.unlink();p.write_bytes(before[ids[0]+'.json'])
                    return result
                with patch.object(pair,'source',side_effect=mutate_meta):
                    h=handler(req)
                    with self.assertRaises(ValueError):s.dispatch_export(h,read,media)
                    h.send_response.assert_not_called()

if __name__=='__main__':unittest.main()
