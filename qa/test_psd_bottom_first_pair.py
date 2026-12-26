"""Independent bounded wire fixture and route/profile refusal; no SDK, host or network."""
import hashlib,io,struct,tempfile,unittest
from pathlib import Path
from unittest.mock import patch,Mock
import psd_bottom_first_pair as p
import psd_icc,psd_smart_raster
from psd_export_layers import encode
from qa.test_psd_smart_exact import make
from qa.test_psd_overlay_pair import fake_store
W,H=8,6
BASE=bytes((12,45,78,255))*(W*H)
TOP=bytes(v for i in range(W*H) for v in ((0,0,0,0) if i%4==0 else (209,33,101,255)))
EXPECTED=b''.join(BASE[4*i:4*i+4] if i%4==0 else TOP[4*i:4*i+4] for i in range(W*H))

def parse_wire(data):
    # Independent struct offsets rather than product Reader/document functions.
    pos=26
    for _ in range(2):pos+=4+struct.unpack_from('>I',data,pos)[0]
    lm=struct.unpack_from('>I',data,pos)[0];merged_at=pos+4+lm;pos+=4
    size,n=struct.unpack_from('>Ih',data,pos);end=pos+4+size;pos+=6
    assert n==2
    names=[];layout=[]
    for _ in range(2):
        assert struct.unpack_from('>iiiiH',data,pos)==(0,0,H,W,4);pos+=18
        lengths=[]
        for key in (0,1,2,-1):
            k,s=struct.unpack_from('>hI',data,pos);assert (k,s)==(key,W*H+2);pos+=6;lengths.append(s)
        assert data[pos:pos+10]==b'8BIMnorm\xff\0';pos+=12
        extra=struct.unpack_from('>I',data,pos)[0];pos+=4
        name_len=data[pos+8];names.append(data[pos+9:pos+9+name_len].decode('ascii'));pos+=extra;layout.append(lengths)
    layers=[]
    for lengths in layout:
        planes=[]
        for length in lengths:
            assert data[pos:pos+2]==b'\0\0';planes.append(data[pos+2:pos+length]);pos+=length
        layers.append(bytes(v for pix in zip(*planes,strict=True) for v in pix))
    assert end-pos in (0,1) and not any(data[pos:end])
    assert data[merged_at:merged_at+2]==b'\0\0'
    rgb=data[merged_at+2:]
    return names,layers,rgb

class Pair(unittest.TestCase):
    def setUp(self):self.assertIsNotNone(psd_icc.srgb())
    def test_exact_order_and_independent_pixels(self):
        data=p.write(W,H,'Base',BASE,'Top',TOP)
        self.assertEqual(parse_wire(data),(['Base','Top'],[BASE,TOP],b''.join(EXPECTED[k::4] for k in range(3))))
        self.assertEqual(p.read(data),(W,H,'Base',BASE,'Top',TOP,None))
        legacy=io.BytesIO();encode(legacy,W,H,memoryview(EXPECTED),[('Base',memoryview(BASE)),('Top',memoryview(TOP))],profile=psd_icc.srgb())
        with self.assertRaises(ValueError):p.read(legacy.getvalue())
        # Existing legacy writer remains top-first, explicit new writer differs.
        self.assertIn(b'Top',legacy.getvalue());self.assertNotEqual(data,legacy.getvalue())
    def test_exact_smart_payload_and_independent_pixels(self):
        for top in (TOP,bytes((209,33,101,255))*(W*H)):
            with tempfile.TemporaryDirectory() as root:
                src=Path(root)/'source.png';p.png(src,W,H,top);original=src.read_bytes()
                data=p.write(W,H,'Base',BASE,'Top',top,original)
                expected=b''.join((top if top[4*i+3] else BASE)[4*i:4*i+4] for i in range(W*H))
                self.assertEqual(parse_wire(data),(['Base','Top'],[BASE,top],b''.join(expected[k::4] for k in range(3))))
                self.assertEqual(p.read(data),(W,H,'Base',BASE,'Top',top,original))
                self.assertEqual(src.read_bytes(),original)
    def test_scope_refusal(self):
        for b,t in ((TOP,BASE),(BASE,bytes((1,0,0,0))+TOP[4:]),(BASE,bytes((1,2,3,254))+TOP[4:]),(BASE,bytes(len(TOP)))):
            with self.assertRaises(ValueError):p.write(W,H,'Base',b,'Top',t)
        with self.assertRaises(ValueError):p.write(W,H,'Same',BASE,'Same',TOP)
        data=p.write(W,H,'Base',BASE,'Top',TOP)
        for bad in (data[:-1],data+b'\0',data[:-1]+bytes((data[-1]^1,)),data.replace(b'8BIMnorm',b'8BIMmul ',1)):
            with self.assertRaises(ValueError):p.read(bad)
    def test_api_import_preview_and_consent(self):
        data=p.write(W,H,'Base',BASE,'Top',TOP)
        def request(headers):
            h=Mock();h.headers={'X-PSD-Wire-Order':p.PROFILE,'X-PSD-Max-Layers':'2',**headers};h.data.return_value=data;h.payload.side_effect=lambda code,obj:(code,obj);return h
        with tempfile.TemporaryDirectory() as root:
            media=Path(root)/'media';media.mkdir();store=Mock(side_effect=fake_store)
            result=p.dispatch_import(request({}),store,media);self.assertEqual(result[0],409);store.assert_not_called();self.assertEqual(list(media.iterdir()),[])
            for headers in ({'X-PSD-Wire-Order':'legacy'},{'X-PSD-Confirm-Loss':'1','X-PSD-Bottom-First-Digest':'0'*64}):
                self.assertEqual(p.dispatch_import(request(headers),store,media)[0],422);self.assertEqual(list(media.iterdir()),[])
            # Exact consent; fake registration is local test only.
            code,obj=p.dispatch_import(request({'X-PSD-Confirm-Loss':'1','X-PSD-Bottom-First-Digest':hashlib.sha256(data).hexdigest()}),store,media)
            self.assertEqual(code,201);self.assertEqual([(r['name'],r['originalLayerIndex'],r['smartSource']) for r in obj['layers']],[('Base',0,False),('Top',1,False)])
            self.assertEqual(len(list(media.iterdir())),4)
if __name__=='__main__':unittest.main()
