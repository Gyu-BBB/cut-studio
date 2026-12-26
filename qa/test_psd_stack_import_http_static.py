"""Pure fixed fixture/data/source assertions, no HTTP/OS/FFmpeg execution."""
import ast,hashlib,json,unittest
from pathlib import Path
from qa import psd_stack_import_http_bootstrap as bootstrap
from qa import psd_stack_import_http_fixture as fixture
from qa import guarded_psd_stack_import_http as guard

class Static(unittest.TestCase):
    def test_independent_input_wire_and_product_readback(self):
        import psd_bottom_first_stack_import as product
        import psd_bottom_first_stack_opacity as writer
        import psd_bottom_first_stack as full
        icc=fixture.profile_bytes();rgba_count=rgb_count=0
        for ops in fixture.CASES:
            layers=fixture.authored_layers(ops);raw=fixture.authored_wire(layers,icc);fixture.inspect_wire(raw,layers)
            self.assertEqual(product.inspect(raw,8),(fixture.report(layers),layers))
            self.assertEqual(writer.write(fixture.W,fixture.H,layers),raw)
            if all(op==255 for op in ops):self.assertEqual(full.write(fixture.W,fixture.H,[(n,p) for n,p,_ in layers]),raw)
            rows,files=product.prepared(fixture.W,fixture.H,layers)
            for r,(name,pixels,op) in zip(rows,layers,strict=True):
                self.assertEqual((r['name'],r['opacityByte']),(name,op))
                self.assertEqual(fixture.inspect_png(files[r['asset']['id']+'.png'],icc),pixels);rgba_count+=len(pixels)
            route,req=fixture.export_request(rows,layers)
            self.assertEqual(route,fixture.FULL_EXPORT if all(op==255 for op in ops) else fixture.PARTIAL_EXPORT)
            self.assertEqual(len(req['layers']),len(layers));rgb_count+=fixture.W*fixture.H*3
        self.assertEqual((rgba_count,rgb_count),(2520,420))
        p=fixture.independent_png(icc,bytes((55,66,77,255))*(fixture.W*fixture.H));self.assertEqual(fixture.inspect_png(p,icc),bytes((55,66,77,255))*(fixture.W*fixture.H))
    def test_refusal_wire_and_data_only(self):
        import psd_bottom_first_stack_import as product
        icc=fixture.profile_bytes();r=fixture.authored_wire(fixture.authored_layers(fixture.CASES[1]),icc)
        for bad in (r[:-1],r[:-1]+bytes((r[-1]^1,))):
            with self.assertRaises(ValueError):product.inspect(bad,8)
        with self.assertRaises(ValueError):product.inspect(r,2)
    def test_closed_evidence_and_exact_source_manifest(self):
        log='\n'.join(guard.PREFIX+n for n in guard.STAGES)+'\n'+guard.PROOF+json.dumps(guard.EXPECTED)
        self.assertEqual(guard.diagnostic(log)['proof'],guard.EXPECTED)
        self.assertIsNone(guard.diagnostic(log.replace('"adobeHostVerified": false','"adobeHostVerified": true'))['proof'])
        self.assertIsNone(guard.diagnostic(guard.PROOF+json.dumps(guard.EXPECTED))['proof'])
        with self.assertRaises(ValueError):guard.exact_pins()
        raw=(bootstrap.ROOT/'qa/psd_stack_import_http_source_pins.json').read_bytes();self.assertEqual(hashlib.sha256(raw).hexdigest(),bootstrap.MANIFEST)
        pins=json.loads(raw);self.assertGreater(len(pins),1000)
        for name,pin in pins.items():self.assertEqual(hashlib.sha256((bootstrap.ROOT/name).read_bytes()).hexdigest(),pin,name)
        tree=ast.parse((bootstrap.ROOT/'qa/guarded_psd_stack_import_http.py').read_text())
        self.assertFalse(any(isinstance(n,ast.ImportFrom) and (n.module or '').startswith('qa') for n in tree.body))
        tree=ast.parse((bootstrap.ROOT/'qa/psd_stack_import_http_fixture.py').read_text())
        self.assertFalse(any(isinstance(n,ast.Import) and any(a.name.startswith('psd_') for a in n.names) for n in ast.walk(tree)))

if __name__=='__main__':unittest.main()
