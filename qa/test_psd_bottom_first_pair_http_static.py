"""Pure contract/source checks only; no HTTP or installed runtime execution."""
import ast,hashlib,json,unittest
from pathlib import Path
from qa import guarded_psd_bottom_first_pair_http as p
from qa import psd_bottom_first_pair_http_fixture as f
from qa import psd_bottom_first_http_bootstrap as b
class Static(unittest.TestCase):
    def test_manifest_and_source(self):
        raw=(p.ROOT/'qa/psd_bottom_first_http_source_pins.json').read_bytes();self.assertEqual(hashlib.sha256(raw).hexdigest(),b.MANIFEST)
        d=json.loads(raw);self.assertIn('server.py',d);self.assertIn('psd_bottom_first_pair.py',d);self.assertIn('psd_normal_matte.py',d);self.assertIn('qa/psd_bottom_first_pair_http_fixture.py',d)
        for name,pin in d.items():self.assertEqual(hashlib.sha256((p.ROOT/name).read_bytes()).hexdigest(),pin)
    def test_closed_evidence(self):
        good='\n'.join(p.PREFIX+x for x in p.STAGES)+'\n'+p.PROOF+json.dumps(p.EXPECTED)
        self.assertEqual(p.diagnostic(good)['proof'],p.EXPECTED)
        self.assertIsNone(p.diagnostic(good.replace('"nativeProjectCreated": false','"nativeProjectCreated": true'))['proof'])
        self.assertIsNone(p.diagnostic(good.replace(p.PREFIX+'preview\n',''))['proof'])
        self.assertEqual(p.EXPECTED['registeredPngPixelsExact'],6*f.W*f.H)
    def test_scope(self):
        self.assertNotIn('/api/save',(p.ROOT/'qa/psd_bottom_first_pair_http_fixture.py').read_text())
        self.assertIn("127.0.0.1",(p.ROOT/"qa/psd_bottom_first_pair_http_fixture.py").read_text())
        self.assertEqual(p.PY,'/opt/homebrew/bin/python3');self.assertEqual(len(b.RUNTIME),7)
        ast.parse((p.ROOT/'qa/psd_bottom_first_pair_http_fixture.py').read_text())
if __name__=='__main__':unittest.main()
