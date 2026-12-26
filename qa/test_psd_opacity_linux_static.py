"""Static provenance and independent opacity comparator checks only."""
import ast,hashlib,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
import psd_opacity_linux_stage as stage
from psd_opacity_linux_product_pins import PINS
from psd_stack_opacity_sdk_oracle import W,H,CASES,layers_for,oracle,compare
import psd_bottom_first_stack_opacity as writer
import psd_bottom_first_stack as old_writer

PRIOR_STAGE='4dd4151b7569052ba171a8682cd067d4c733089eb730880e6fc29895fe43877c'
PRIOR_FLOW='79c551ba41544e8452ec92610d2d73dbaec8e37f6154f3f0c970683d3072d2eb'
PRIOR_HELPERS={'psd_linux_isolation.py':'6961d8760c252c7750d5cc930300e814ec11c9f5861c84cfeaa1de2329a018d0','psd_linux_elf.py':'c20e1312f51b54c77ab33d3fa16ee856192247fc3e360de547d13fa7e93c21cc','psd_stack_linux_product_pins.py':'7a9f3ad76d396d5b693dabf80220a6018a34514488ffc675ed8cd0311d262ed9','psd_stack_linux_witness.py':'2a7e2225c460f920c6248b6e20c0a6f2307a43736015a9542df3dd1525784599','psd_bottom_first_stack_sdk_oracle.py':'1999748d91e4b81ad62ecce7dfebc293af4ef17357532bbee1e3ed6ccf8f8813'}
sha=lambda b:hashlib.sha256(b).hexdigest()

class Static(unittest.TestCase):
    def test_prior_locked_stage_and_guard_exact(self):
        src=(ROOT/'psd_opacity_linux_stage.py').read_text();ast.parse(src)
        oldline=next(l for l in src.splitlines() if l.startswith('HELPERS='))
        normalized=src.replace(oldline,'HELPERS='+repr(PRIOR_HELPERS)).replace('psd_opacity_linux_product_pins','psd_stack_linux_product_pins').replace('refs/heads/feature/psd-opacity-stack-sdk-206','refs/heads/feature/psd-bottom-first-stack-sdk-205').replace('cut-psd-opacity-external-206','cut-psd-stack-external-205')
        self.assertEqual(sha(normalized.encode()),PRIOR_STAGE)
        self.assertEqual(len(stage.WHEELS),4)
        self.assertEqual(len(stage.HELPERS),6)
        self.assertEqual(stage.HELPERS['psd_linux_elf.py'],PRIOR_HELPERS['psd_linux_elf.py'])
        self.assertEqual(stage.HELPERS['psd_linux_isolation.py'],PRIOR_HELPERS['psd_linux_isolation.py'])
        self.assertEqual(stage.HELPERS['psd_stack_full_opacity_sdk_oracle.py'],PRIOR_HELPERS['psd_bottom_first_stack_sdk_oracle.py'])
        for n,h in stage.HELPERS.items():self.assertEqual(sha((ROOT/n).read_bytes()),h)
        self.assertEqual(len(PINS),19)
        for n,h in PINS.items():self.assertEqual(sha((ROOT.parent/n).read_bytes()),h)
        self.assertEqual(PINS['psd_bottom_first_stack_opacity.py'],'c66214152c5e5e06e34f7ebf79e30837fade24dd3ea1b93d2ccdcf0ce65f6d28')
    def test_exact_workflow_only_names_and_stage_pin_change(self):
        flow=(ROOT.parent/'.github/workflows/psd-opacity-external-ci-206.yml').read_text()
        stage_hash=sha((ROOT/'psd_opacity_linux_stage.py').read_bytes())
        self.assertIn(stage_hash,flow)
        normalized=flow.replace('Fixed external PSD opacity stack SDK proof','Fixed external PSD raster stack SDK proof').replace('feature/psd-opacity-stack-sdk-206','feature/psd-bottom-first-stack-sdk-205').replace('cut-psd-opacity-external-206','cut-psd-stack-external-205').replace('qa/psd_opacity_linux_stage.py','qa/psd_stack_linux_stage.py').replace('/app/psd_opacity_linux_witness.py','/app/psd_stack_linux_witness.py').replace(stage_hash,PRIOR_STAGE)
        self.assertEqual(sha(normalized.encode()),PRIOR_FLOW)
        body=(ROOT/'psd_opacity_linux_witness.py').read_text();ast.parse(body)
        self.assertLess(body.index('guard=confine()'),body.index('import numpy,PIL,psd_tools,attrs'))
        self.assertLess(body.index('files()\n'),body.index('import numpy,PIL,psd_tools,attrs'))
        self.assertIn("need((file_count,native_count)==(620,47))",body)
        self.assertIn("legacy=verify_stack(",body)
    def test_fixed_rational_oracle_and_discrepancy_metrics(self):
        self.assertEqual([len(ops) for ops in CASES],[2,2,3,5,8])
        for ops in CASES:
            layers=layers_for(ops);expected=oracle(layers)
            self.assertEqual(writer.compose(W,H,layers),expected)
            all255=[(name,raw,255) for name,raw,_ in layers]
            self.assertEqual(writer.write(W,H,all255),old_writer.write(W,H,[(name,raw) for name,raw,_ in layers]))
            self.assertEqual(compare(expected,expected),{'rgbSamples':W*H*3,'differentRGBSamples':0,'maxRGBByteDelta':0,'exact':True})
            actual=bytearray(expected);actual[0]^=1;actual[5]^=4
            self.assertEqual(compare(expected,bytes(actual)),{'rgbSamples':W*H*3,'differentRGBSamples':2,'maxRGBByteDelta':4,'exact':False})
            actual[3]=254
            with self.assertRaises(RuntimeError):compare(expected,bytes(actual))
        source=(ROOT/'psd_stack_opacity_sdk_oracle.py').read_text();ast.parse(source)
        self.assertIn('ignore_preview=True,apply_icc=False',source)
        self.assertIn('im.tobytes()==raw',source)
        self.assertIn('layer.opacity==op',source)
        self.assertIn('cached.tobytes()==',source)
        self.assertIn('forcedMaxRGBByteDelta',source)
if __name__=='__main__':unittest.main()
