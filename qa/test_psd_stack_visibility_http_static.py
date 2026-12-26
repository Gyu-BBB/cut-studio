"""Fixed independent synthetic PSD visibility proof data, never actual HTTP."""
import ast,hashlib,json,unittest
from qa import psd_stack_visibility_http_bootstrap as bootstrap
from qa import psd_stack_visibility_http_fixture as fixture
from qa import guarded_psd_stack_visibility_http as guard

class Static(unittest.TestCase):
    def test_independent_wire_and_product_readback(self):
        import psd_bottom_first_stack_visibility as product
        import psd_bottom_first_stack_import as importer
        icc=fixture.profile_bytes();rgba_count=rgb_count=hidden_count=hidden_bytes=0
        for spec in fixture.CASES:
            layers=fixture.authored_layers(spec);raw=fixture.authored_wire(layers,icc)
            fixture.inspect_wire(raw,layers);fixture.hidden_exclusion(layers,icc)
            self.assertEqual(product.read(raw),(fixture.W,fixture.H,layers))
            self.assertEqual(product.write(fixture.W,fixture.H,layers),raw)
            self.assertEqual(product.report(fixture.W,fixture.H,layers),fixture.export_report(layers))
            rows,files=importer.prepared(fixture.W,fixture.H,[(n,p,o) for n,p,o,_ in layers])
            for row,(name,pixels,op,visible) in zip(rows,layers,strict=True):
                self.assertEqual((row['name'],row['opacityByte']),(name,op))
                self.assertEqual(fixture.inspect_png(files[row['asset']['id']+'.png'],icc),pixels);rgba_count+=len(pixels)
                row['visible']=visible
                if not visible:hidden_count+=1;hidden_bytes+=len(pixels)
            request=fixture.export_request(rows,layers);self.assertEqual(product.selection(request),request);rgb_count+=fixture.W*fixture.H*3
        self.assertEqual((rgba_count,rgb_count,hidden_count,hidden_bytes),(2520,420,8,1120))
        p=fixture.independent_png(icc,bytes((55,66,77,255))*(fixture.W*fixture.H))
        self.assertEqual(fixture.inspect_png(p,icc),bytes((55,66,77,255))*(fixture.W*fixture.H))
    def test_invalid_wires_and_legacy_refuse(self):
        import psd_bottom_first_stack_visibility as product
        import psd_bottom_first_stack_import as old
        icc=fixture.profile_bytes();layers=fixture.authored_layers(fixture.CASES[1]);r=fixture.authored_wire(layers,icc)
        for bad in (r[:-1],r[:-1]+bytes((r[-1]^1,)),*fixture.invalid_wires(layers,icc)):
            with self.assertRaises(ValueError):product.read(bad)
        with self.assertRaises(ValueError):old.inspect(r,8)
    def test_closed_evidence_and_exact_source_manifest(self):
        log='\n'.join(guard.PREFIX+n for n in guard.STAGES)+'\n'+guard.PROOF+json.dumps(guard.EXPECTED)
        self.assertEqual(guard.diagnostic(log)['proof'],guard.EXPECTED)
        self.assertIsNone(guard.diagnostic(log.replace('"hiddenExcludedFromCacheExact": true','"hiddenExcludedFromCacheExact": false'))['proof'])
        self.assertIsNone(guard.diagnostic(guard.PROOF+json.dumps(guard.EXPECTED))['proof'])
        with self.assertRaises(ValueError):guard.exact_pins()
        raw=(bootstrap.ROOT/'qa/psd_stack_visibility_http_source_pins.json').read_bytes();self.assertEqual(hashlib.sha256(raw).hexdigest(),bootstrap.MANIFEST)
        pins=json.loads(raw);self.assertGreater(len(pins),1000)
        for name,pin in pins.items():self.assertEqual(hashlib.sha256((bootstrap.ROOT/name).read_bytes()).hexdigest(),pin,name)
        tree=ast.parse((bootstrap.ROOT/'qa/guarded_psd_stack_visibility_http.py').read_text())
        self.assertFalse(any(isinstance(n,ast.ImportFrom) and (n.module or '').startswith('qa') for n in tree.body))
        tree=ast.parse((bootstrap.ROOT/'qa/psd_stack_visibility_http_fixture.py').read_text())
        self.assertFalse(any(isinstance(n,ast.Import) and any(a.name.startswith('psd_') for a in n.names) for n in ast.walk(tree)))

if __name__=='__main__':unittest.main()
