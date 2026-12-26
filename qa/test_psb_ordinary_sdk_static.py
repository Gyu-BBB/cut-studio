"""Pure checks only: never imports or installs external SDK / executes CI."""
import hashlib,io,unittest
from pathlib import Path
from unittest.mock import patch
import psb_ordinary_exact as native
import psd_icc
from qa import psb_ordinary_sdk_oracle as o
from qa.psb_ordinary_linux_product_pins import PINS
PROFILE=b'fixed synthetic data-only profile'

class Static(unittest.TestCase):
    def test_closed_source_pins(self):
        root=Path(__file__).resolve().parents[1]
        for name,h in PINS.items():self.assertEqual(hashlib.sha256((root/name).read_bytes()).hexdigest(),h)
        import ast
        stage=root/'qa/psb_ordinary_linux_stage.py'
        tree=ast.parse(stage.read_text());helpers=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='HELPERS' for t in n.targets))
        for name,h in helpers.items():self.assertEqual(hashlib.sha256((root/'qa'/name).read_bytes()).hexdigest(),h)
        self.assertIn(hashlib.sha256(stage.read_bytes()).hexdigest(),(root/'.github/workflows/psb-ordinary-external-ci-209.yml').read_text())
    def test_all_independent_fixtures_native_exact(self):
        with patch.object(psd_icc,'srgb',return_value=PROFILE):
            for count,mode,base in o.CASES:
                with self.subTest(count=count,mode=mode,base=base):
                    rows=o.source(count);raw=o.author(rows,mode,base,PROFILE);w,h,got=native.read(raw,5,(str(o.W),str(o.H)))
                    o.native_equal(rows,got);output=io.BytesIO();native.write(output,w,h,got)
                    self.assertTrue(o.canonical_wire(output.getvalue(),rows,PROFILE))
            for bad in o.BAD:
                with self.subTest(bad=bad),self.assertRaises(ValueError):native.read(o.author(o.source(4),'mixed',True,PROFILE,bad),5,(str(o.W),str(o.H)))

if __name__=='__main__':unittest.main()
