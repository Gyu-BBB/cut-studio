"""Independent fixed wire/visibility and exact source-stack publication tests."""
from fractions import Fraction
import hashlib,io,json,struct,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
import psd_bottom_first_stack_visibility as v
import psd_bottom_first_stack_opacity as old
import psd_bottom_first_pair as pair
import psd_bottom_first_stack_import as importer
import server

W,H=7,5
def rows(count):
    return [('Base' if k==0 else f'한글 {k}',bytes(x for i in range(W*H) for x in ((0,0,0,0) if k and (i+k)%3==0 else ((17+29*k+i)%256,(200-17*k+2*i)%256,(4+31*k+3*i)%256,255))),
             255 if k==0 else (k*91)%256,k==0 or k%2==0) for k in range(count)]

def expected(layers):
    out=bytearray()
    for i in range(W*H):
        remaining=Fraction(1);rgb=[Fraction(0)]*3
        for _,raw,op,visible in reversed(layers):
            weight=Fraction(op*raw[4*i+3],65025) if visible else Fraction(0)
            for c in range(3):rgb[c]+=remaining*weight*raw[4*i+c]
            remaining*=1-weight
        assert remaining==0
        out.extend([round(x) for x in rgb]+[255])
    return bytes(out)

def parse(data):
    assert struct.unpack_from('>4sH6sHIIHH',data)==(b'8BPS',1,bytes(6),3,H,W,8,3)
    pos=26
    for _ in range(2):pos+=4+struct.unpack_from('>I',data,pos)[0]
    end_layer=pos+4+struct.unpack_from('>I',data,pos)[0];pos+=4
    length,count=struct.unpack_from('>Ih',data,pos);end=pos+4+length;pos+=6;descriptors=[]
    for _ in range(count):
        assert struct.unpack_from('>iiiiH',data,pos)==(0,0,H,W,4);pos+=18
        for k in (0,1,2,-1):assert struct.unpack_from('>hI',data,pos)==(k,W*H+2);pos+=6
        op,clip,flag,pad=data[pos+8:pos+12];assert data[pos:pos+8]==b'8BIMnorm' and clip==pad==0 and flag in (0,2);pos+=12
        extra=struct.unpack_from('>I',data,pos)[0];pos+=4;end_extra=pos+extra
        assert data[pos:pos+8]==bytes(8);pos+=8;n=data[pos];pos+=1+n+(-(1+n))%4
        assert data[pos:pos+8]==b'8BIMluni';pos+=8
        size,chars=struct.unpack_from('>II',data,pos);pos+=8;assert size==4+2*chars
        descriptors.append((data[pos:pos+2*chars].decode('utf-16-be'),op,flag==0));pos+=2*chars
        assert pos==end_extra
    decoded=[]
    for name,op,visible in descriptors:
        planes=[]
        for _ in range(4):
            assert data[pos:pos+2]==bytes(2);pos+=2;planes.append(data[pos:pos+W*H]);pos+=W*H
        decoded.append((name,bytes(x for pixel in zip(*planes,strict=True) for x in pixel),op,visible))
    assert end-pos in (0,1) and not any(data[pos:end]) and data[end:end_layer]==bytes(4)
    assert data[end_layer:end_layer+2]==bytes(2)
    return decoded,data[end_layer+2:]

def handler(body,headers=None):
    h=Mock();h.headers=headers or {};h.data.return_value=body;h.payload.side_effect=lambda code,val:(code,val);h.wfile=io.BytesIO();return h

class Visibility(unittest.TestCase):
    def test_distinct_exact_wire_and_hidden_cache(self):
        for count in range(2,9):
            layers=rows(count);raw=v.write(W,H,layers);rgba=expected(layers)
            self.assertEqual(parse(raw),(layers,b''.join(rgba[k::4] for k in range(3))))
            self.assertEqual(v.read(raw),(W,H,layers))
            changed=list(layers);name,_,op,visible=changed[1];changed[1]=(name,bytes((9,8,7,255))*(W*H),op,visible)
            self.assertNotEqual(v.write(W,H,changed),raw);self.assertEqual(parse(v.write(W,H,changed))[1],parse(raw)[1])
            with self.assertRaises(ValueError):old.read(raw)
    def test_refusal(self):
        a,b=rows(2);n,raw,op,vis=b
        for bad in ([(*a[:3],False),b],[a,(n,raw,op,True)],[a,(n,raw,op,0)],[a,(n,raw,True,False)],[a,(n,bytes((1,2,3,0))*(W*H),op,False)],[a,(n,bytes((0,0,0,127))*(W*H),op,False)]):
            with self.assertRaises(ValueError):v.write(W,H,bad)
        data=v.write(W,H,[a,b]);tag=b'8BIMnorm'+bytes((op,0,2,0))
        for bad in (data.replace(tag,tag[:10]+b'\x04'+tag[11:],1),data.replace(tag,tag[:9]+b'\x01'+tag[10:],1),data[:-1],data[:-1]+bytes([data[-1]^1])):
            with self.assertRaises(ValueError):v.read(bad)
    def test_preview_confirm_import_reexport_and_metadata_binding(self):
        layers=rows(5);doc=v.write(W,H,layers)
        headers={importer.HEADER:v.IMPORT_PROFILE,'X-PSD-Max-Layers':'8'}
        with tempfile.TemporaryDirectory() as td:
            media=Path(td).resolve()/'media';media.mkdir(mode=0o700)
            h=handler(doc,headers);code,preview=v.dispatch_import(h,media);self.assertEqual(code,409);self.assertEqual(list(media.iterdir()),[])
            self.assertEqual(preview['report']['visibilities'],[x[3] for x in layers])
            self.assertEqual(preview['digest'],hashlib.sha256(doc).hexdigest())
            for bad in ({**headers,'X-PSD-Confirm-Loss':'1',importer.DIGEST:'0'*64},{**headers,'X-PSD-Max-Layers':'4'},{**headers,importer.HEADER:importer.PROFILE}):
                code,_=v.dispatch_import(handler(doc,bad),media);self.assertEqual(code,422);self.assertEqual(list(media.iterdir()),[])
            code,result=v.dispatch_import(handler(doc,{**headers,'X-PSD-Confirm-Loss':'1',importer.DIGEST:preview['digest']}),media)
            self.assertEqual(code,201);self.assertEqual(result['report'],preview['report']);self.assertEqual(len(list(media.iterdir())),10)
            request={'profile':v.PROFILE,'layers':[{'assetId':r['asset']['id'],'name':r['name'],'opacityByte':r['opacityByte'],'visible':r['visible']} for r in result['layers']]}
            self.assertEqual([r['visible'] for r in request['layers']],[x[3] for x in layers])
            before={p.name:p.read_bytes() for p in media.iterdir()}
            with patch.object(server,'MEDIA',media):
                read=server.read_relink_asset_metadata
                h=handler(json.dumps(request).encode());code,p=v.dispatch_export(h,read,media);self.assertEqual(code,409)
                digest=p['digest'];h=handler(json.dumps({**request,'confirmationDigest':digest}).encode())
                v.dispatch_export(h,read,media);h.send_response.assert_called_once_with(200);self.assertEqual(h.wfile.getvalue(),doc)
                for changed in ({**request,'layers':[request['layers'][0],{**request['layers'][1],'visible':True},*request['layers'][2:]]},{**request,'layers':[request['layers'][0],{**request['layers'][1],'opacityByte':255},*request['layers'][2:]]}):
                    h=handler(json.dumps({**changed,'confirmationDigest':digest}).encode())
                    with self.assertRaises(ValueError):v.dispatch_export(h,read,media)
                    h.send_response.assert_not_called()
                self.assertEqual(before,{p.name:p.read_bytes() for p in media.iterdir()})
                leaf=media/(request['layers'][1]['assetId']+'.json');leaf.write_bytes(leaf.read_bytes()+b' ')
                h=handler(json.dumps({**request,'confirmationDigest':digest}).encode())
                with self.assertRaises(ValueError):v.dispatch_export(h,read,media)
                h.send_response.assert_not_called()

if __name__=='__main__':unittest.main()
