"""Static proof pins and independent synthetic oracle shape, no SDK/runtime."""
import ast,hashlib,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
import psd_linux_stage as prior
import psd_stack_linux_stage as stage
from psd_stack_linux_product_pins import PINS
from psd_bottom_first_stack_sdk_oracle import layers_for
class StackStatic(unittest.TestCase):
    def test_exact_stage_scope(self):
        self.assertEqual(stage.WHEELS,prior.WHEELS)
        self.assertEqual(stage.DIR_PINS,prior.DIR_PINS)
        self.assertEqual(set(PINS),set(prior.PINS)|{'psd_bottom_first_stack.py'})
        self.assertEqual(len(PINS),18)
        for n,pin in PINS.items():self.assertEqual(hashlib.sha256((ROOT.parent/n).read_bytes()).hexdigest(),pin)
        for n,pin in stage.HELPERS.items():self.assertEqual(hashlib.sha256((ROOT/n).read_bytes()).hexdigest(),pin)
        self.assertEqual(set(stage.HELPERS),{'psd_linux_isolation.py','psd_linux_elf.py','psd_stack_linux_product_pins.py','psd_stack_linux_witness.py','psd_bottom_first_stack_sdk_oracle.py'})
        self.assertEqual(stage.HELPERS['psd_linux_isolation.py'],'6961d8760c252c7750d5cc930300e814ec11c9f5861c84cfeaa1de2329a018d0')
        src=(ROOT/'psd_stack_linux_stage.py').read_text();ast.parse(src)
        for fn in ('path_ok','validate_directory_inventory','selected','wheel','put'):
            trees=lambda s:[ast.dump(n) for n in ast.parse(s).body if isinstance(n,ast.FunctionDef) and n.name==fn]
            self.assertEqual(trees(src),trees((ROOT/'psd_linux_stage.py').read_text()))
        self.assertIn("len(all_files)==620 and len(native)==47 and closure(native)",src)
        self.assertIn("os.environ.get('GITHUB_REF')=='refs/heads/feature/psd-bottom-first-stack-sdk-205'",src)
    def test_identical_workflow_isolation(self):
        flow=(ROOT.parent/'.github/workflows/psd-stack-external-ci-205.yml').read_text()
        original=(ROOT.parent/'.github/workflows/psd-external-ci-199.yml').read_text()
        normalize=flow.replace('Fixed external PSD raster stack SDK proof','Fixed external PSD SDK proof').replace('feature/psd-bottom-first-stack-sdk-205','feature/psd-bottom-first-pair-202').replace('cut-psd-stack-external-205','cut-psd-external-199').replace('qa/psd_stack_linux_stage.py','qa/psd_linux_stage.py').replace('/app/psd_stack_linux_witness.py','/app/psd_linux_witness.py')
        needle='          test "$(uname -m)" = aarch64\n'
        start=normalize.index(needle)+len(needle);end=normalize.index('          d=',start)
        self.assertEqual(normalize[:start]+normalize[end:],original)
        self.assertIn(hashlib.sha256((ROOT/'psd_stack_linux_stage.py').read_bytes()).hexdigest(),flow)
        self.assertIn('test "$(git rev-parse HEAD)" = "$GITHUB_SHA"',flow)
    def test_independent_oracle_cases(self):
        body=(ROOT/'psd_stack_linux_witness.py').read_text();ast.parse(body)
        self.assertLess(body.index('guard=confine()'),body.index('import numpy,PIL,psd_tools,attrs'))
        self.assertLess(body.index('files()\n'),body.index('import numpy,PIL,psd_tools,attrs'))
        self.assertIn('BlendMode.NORMAL',body)
        oracle=(ROOT/'psd_bottom_first_stack_sdk_oracle.py').read_text();ast.parse(oracle)
        self.assertIn('ignore_preview=True,apply_icc=False',oracle)
        self.assertIn('layer.blend_mode==normal_blend',oracle)
        for n,opaque in ((2,False),(3,False),(5,False),(8,False),(8,True)):
            layers=layers_for(n,opaque);self.assertEqual(len(layers),n);self.assertEqual(layers[1][0],'한글 layer')
            # Distinct original colors in every row and exact binary alpha states.
            self.assertEqual(len({next(raw[i:i+3] for i in range(0,len(raw),4) if raw[i+3]) for _,raw in layers}),n)
            self.assertTrue(all(len(raw)==252 for _,raw in layers))
            self.assertEqual(set(layers[0][1][3::4]),{255})
            for i,(_,raw) in enumerate(layers[1:],1):self.assertEqual(set(raw[3::4]),{255} if opaque and i==n-1 else {0,255})
if __name__=='__main__':unittest.main()
