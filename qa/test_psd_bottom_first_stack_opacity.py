"""Pure independent PSD wire/RGB/registration checks; no HTTP or SDK run."""
from fractions import Fraction
import hashlib,io,json,struct,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
import psd_bottom_first_stack as old
import psd_bottom_first_stack_opacity as product
import psd_bottom_first_pair as pair
import server

W,H=7,5

def rows(ops):
    return [('Layer '+str(k) if k!=1 else '한글 layer',
             bytes(v for i in range(W*H) for v in ((0,0,0,0) if k and (i+k)%3==0 else ((25+19*k+i)%256,(200-17*k+2*i)%256,(4+31*k+3*i)%256,255))),op)
            for k,op in enumerate(ops)]

def oracle(layers):
    # Independent top-to-bottom visibility-weight sum, exact rationals;
    # unlike product forward recurrence it never rounds intermediate layers.
    result=bytearray()
    for i in range(W*H):
        residual=Fraction(1);acc=[Fraction(0)]*3
        for _,raw,op in reversed(layers):
            eff=Fraction(op*raw[4*i+3],65025)
            weight=residual*eff;residual*=1-eff
            for k in range(3):acc[k]+=weight*raw[4*i+k]
        assert residual==0
        result.extend([round(x) for x in acc]+[255])
    return bytes(result)

def parse(data):
    assert struct.unpack_from('>4sH6sHIIHH',data)==(b'8BPS',1,bytes(6),3,H,W,8,3)
    pos=26
    for _ in range(2):pos+=4+struct.unpack_from('>I',data,pos)[0]
    lm=struct.unpack_from('>I',data,pos)[0];end_layer=pos+4+lm;pos+=4
    size,count=struct.unpack_from('>Ih',data,pos);end=pos+4+size;pos+=6;labels=[];opacities=[]
    for _ in range(count):
        assert struct.unpack_from('>iiiiH',data,pos)==(0,0,H,W,4);pos+=18
        for k in (0,1,2,-1):
            assert struct.unpack_from('>hI',data,pos)==(k,W*H+2);pos+=6
        assert data[pos:pos+8]==b'8BIMnorm' and data[pos+9:pos+12]==bytes(3)
        opacities.append(data[pos+8]);pos+=12
        extra=struct.unpack_from('>I',data,pos)[0];pos+=4;end_extra=pos+extra
        assert data[pos:pos+8]==bytes(8);pos+=8;n=data[pos];pos+=1+n+(-(1+n))%4
        assert data[pos:pos+8]==b'8BIMluni';pos+=8;size=struct.unpack_from('>I',data,pos)[0];pos+=4
        chars=struct.unpack_from('>I',data,pos)[0];pos+=4;assert size==4+2*chars
        labels.append(data[pos:pos+2*chars].decode('utf-16-be'));pos+=2*chars
        assert pos==end_extra
    layers=[]
    for name,op in zip(labels,opacities,strict=True):
        planes=[]
        for _ in range(4):
            assert data[pos:pos+2]==bytes(2);pos+=2;planes.append(data[pos:pos+W*H]);pos+=W*H
        layers.append((name,bytes(v for pixel in zip(*planes,strict=True) for v in pixel),op))
    assert end-pos in (0,1) and not any(data[pos:end]) and data[end:end_layer]==bytes(4)
    assert data[end_layer:end_layer+2]==bytes(2)
    return layers,data[end_layer+2:]

class Opacity(unittest.TestCase):
    def test_exact_independent_wire_and_composite(self):
        for ops in ((255,0),(255,1),(255,127),(255,254),(255,128,99),(255,255,0,77,132),(255,1,254,73,0,255,129,83)):
            layers=rows(ops);expected=oracle(layers);data=product.write(W,H,layers)
            self.assertEqual(product.compose(W,H,layers),expected)
            self.assertEqual(parse(data),(layers,b''.join(expected[k::4] for k in range(3))))
            self.assertEqual(product.read(data),(W,H,layers))
    def test_quantize_only_once_and_full_profile_identity(self):
        # Source-over repeated low opacity: stepwise 8bit rounding differs.
        layers=[('base',bytes((0,0,0,255))*(W*H),255),('one',bytes((1,1,1,255))*(W*H),127),('two',bytes((1,1,1,255))*(W*H),127)]
        self.assertEqual(product.compose(W,H,layers),bytes((1,1,1,255))*(W*H))
        self.assertEqual(product.compose(W,H,layers),oracle(layers))
        for count in range(2,9):
            layers=rows([255]*count)
            self.assertEqual(product.write(W,H,layers),old.write(W,H,[(name,raw) for name,raw,_ in layers]))
    def test_invalid_profile_and_tampered_record(self):
        base,top=rows((255,80));name,raw,op=top
        for bad in ([(*base[:2],254),top],[base,(name,raw,256)],[base,(name,raw,-1)],[base,(name,raw,True)],[base,(name,raw,127.0)],[base,(name,bytes((10,20,30,127))*(W*H),80)],[base,(name,bytes((10,20,30,0))+raw[4:],80)],[base,(name,bytes(W*H*4),80)]):
            with self.assertRaises(ValueError):product.write(W,H,bad)
        data=product.write(W,H,[base,top])
        for broken in (data.replace(b'8BIMnorm\x50',b'8BIMnorm\x51',1),data.replace(b'8BIMnorm',b'8BIMmul ',1),data.replace(b'8BIMnorm\x50\0\0',b'8BIMnorm\x50\0\x02',1),data[:-1]):
            with self.assertRaises(ValueError):product.read(broken)
    def test_exact_preview_digest_opacity_and_metadata_refusal(self):
        layers=rows((255,0,128,254));ids=[str(i+1)*32 for i in range(len(layers))]
        with tempfile.TemporaryDirectory() as td:
            media=Path(td)/'media';media.mkdir(mode=0o700)
            for ident,(name,raw,_) in zip(ids,layers,strict=True):
                pair.png(media/(ident+'.png'),W,H,raw)
                (media/(ident+'.json')).write_text(json.dumps(dict(id=ident,filename=ident+'.png',name=name+'.png',type='image',width=W,height=H,hasAudio=False,url='/media/'+ident)))
            selection=[{'assetId':ident,'name':name,'opacityByte':op} for ident,(name,_,op) in zip(ids,layers,strict=True)]
            req={'profile':product.PROFILE,'layers':selection}
            def handler(v):
                h=Mock();h.headers={};h.data.return_value=json.dumps(v).encode();h.payload.side_effect=lambda code,value:(code,value);h.wfile=io.BytesIO();return h
            with patch.object(server,'MEDIA',media):
                read=server.read_relink_asset_metadata;before={p.name:p.read_bytes() for p in media.iterdir()}
                h=handler(req);status,report=product.dispatch_export(h,read,media);self.assertEqual(status,409);h.send_response.assert_not_called()
                self.assertEqual(report['report']['opacityBytes'],[255,0,128,254])
                sha=lambda b:hashlib.sha256(b).hexdigest()
                binding={'profile':product.PROFILE,'width':W,'height':H,'layers':[{**r,'sha256':sha(before[r['assetId']+'.png']),'metadataSha256':sha(before[r['assetId']+'.json'])} for r in selection]}
                digest=sha(json.dumps(binding,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode());self.assertEqual(report['digest'],digest)
                h=handler({**req,'confirmationDigest':digest});product.dispatch_export(h,read,media);h.send_response.assert_called_once_with(200);self.assertEqual(parse(h.wfile.getvalue())[0],layers)
                self.assertEqual({p.name:p.read_bytes() for p in media.iterdir()},before)
                for bad in ({**req,'layers':[selection[0],{**selection[1],'opacityByte':1},*selection[2:]],'confirmationDigest':digest},{**req,'layers':[{**selection[0],'opacityByte':254},*selection[1:]]},{**req,'layers':[{**r,'opacityByte':255} for r in selection]},{**req,'layers':[selection[0],{**selection[1],'blendMode':'multiply'}]},{**req,'layers':[selection[0],{**selection[1],'opacityByte':False}]}):
                    h=handler(bad)
                    with self.assertRaises(ValueError):product.dispatch_export(h,read,media)
                    h.send_response.assert_not_called()
                path=media/(ids[-1]+'.json');path.write_bytes(before[path.name]+b' ')
                h=handler({**req,'confirmationDigest':digest})
                with self.assertRaises(ValueError):product.dispatch_export(h,read,media)
                h.send_response.assert_not_called()
                path.write_bytes(before[path.name])
                path=media/(ids[-1]+'.png');path.unlink();pair.png(path,W,H,bytes((23,45,67,255))*(W*H))
                h=handler({**req,'confirmationDigest':digest})
                with self.assertRaises(ValueError):product.dispatch_export(h,read,media)
                h.send_response.assert_not_called()

if __name__=='__main__':unittest.main()
