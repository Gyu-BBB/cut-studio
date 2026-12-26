"""Pure source/fixture checks only, no external SDK import."""
import ast,hashlib,io,unittest
from pathlib import Path
from unittest.mock import patch
import sys
import psb_ordinary_exact as native
import psd_icc
from qa import psb_ordinary_bottom_first_wire as bottom
from qa import psb_ordinary_sdk_oracle as top
from qa.psb_bottom_linux_product_pins import PINS
# The deployed helpers are flat filenames; local pure tests bind those
# exact modules explicitly rather than adding an unrestricted search path.
with patch.dict(sys.modules,{'psb_ordinary_sdk_oracle':top,'psb_ordinary_bottom_first_wire':bottom}):
    from qa import psb_order_split_sdk_oracle as split
PROFILE=b'fixed synthetic data-only profile'

class Static(unittest.TestCase):
    def test_closed_product_and_helper_pins(self):
        root=Path(__file__).resolve().parents[1]
        for n,h in PINS.items():self.assertEqual(hashlib.sha256((root/n).read_bytes()).hexdigest(),h)
        stage=root/'qa/psb_bottom_linux_stage.py';tree=ast.parse(stage.read_text())
        helpers=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='HELPERS' for t in n.targets))
        for n,h in helpers.items():self.assertEqual(hashlib.sha256((root/'qa'/n).read_bytes()).hexdigest(),h)
        self.assertIn(hashlib.sha256(stage.read_bytes()).hexdigest(),(root/'.github/workflows/psb-bottom-external-ci-210.yml').read_text())
        self.assertEqual(helpers['psb_ordinary_sdk_oracle.py'],'96848a5bfcd35be81922b07674fd4ec161b92c7978dbdcaa11b8fa20fe028d72')
    def test_same_binary_alpha_diagnostic_independent_orders(self):
        rows=split.diagnostic_rows()
        for r in rows:self.assertLessEqual(set(r['rgba'][3::4]),{0,255})
        self.assertEqual(set(rows[0]['rgba'][3::4]),{255})
        with patch.object(psd_icc,'srgb',return_value=PROFILE):
            for author,chosen in [(top.author,False),(bottom.author,True)]:
                raw=author(rows,'raw',False,PROFILE)
                w,h,g=native.read(raw,5,(str(bottom.W),str(bottom.H)),bottom_first=chosen)
                bottom.native_equal(rows,g)
                with self.assertRaises(ValueError):native.read(raw,5,(str(bottom.W),str(bottom.H)),bottom_first=not chosen)
    def test_gate_closed_on_every_failed_or_mismatched_field(self):
        def good():
            return {name:dict(opened=True,headerExact=True,layerCount=3,countExact=True,
                      forwardNamesExact=name=='bottomFirst',reverseNamesExact=name=='topDown',
                      sourcePlanesExact=True,cachedRGBExact=True,forced={'opaqueAlphaExact':True,'differentRGBSamples':7,'maxRGBByteDelta':3,'rgbExact':False})
                    for name in ('topDown','bottomFirst')}
        self.assertTrue(split.gate(good()))
        for side in ('topDown','bottomFirst'):
            for k,v in good()[side].items():
                bad=good();bad[side][k]=False if v is True else True if v is False else None
                self.assertFalse(split.gate(bad))
        self.assertFalse(split.gate({'topDown':good()['topDown']}))
    def test_fixed_bottom_first_native_canonical_wire(self):
        with patch.object(psd_icc,'srgb',return_value=PROFILE):
            for n,mode,implicit in bottom.CASES:
                rows=bottom.source(n);raw=bottom.author(rows,mode,implicit,PROFILE)
                w,h,g=native.read(raw,5,(str(bottom.W),str(bottom.H)),bottom_first=True)
                out=io.BytesIO();native.write(out,w,h,g,bottom_first=True)
                self.assertTrue(bottom.canonical_wire(out.getvalue(),rows,PROFILE))
            for bad in bottom.BAD:
                with self.assertRaises(ValueError):native.read(bottom.author(bottom.source(4),'mixed',True,PROFILE,bad),5,(str(bottom.W),str(bottom.H)),bottom_first=True)

if __name__=='__main__':unittest.main()
