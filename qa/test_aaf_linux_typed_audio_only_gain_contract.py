"""Pure exact source/plan proof contracts; no SDK, container or kernel calls."""
import hashlib,importlib.util,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def load(name):
    p=ROOT/'qa'/f'{name}.py';s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
w=load('aaf_linux_typed_audio_only_gain_witness');s=load('aaf_linux_audio_only_gain_stage')
def sha(b):return hashlib.sha256(b).hexdigest()
class Contract(unittest.TestCase):
    def test_exact_stage_and_product_pins(self):
        self.assertNotIn('aaf2',sys.modules);self.assertEqual(s.PRODUCT,w.PINS)
        for n,pin in s.PRODUCT.items():self.assertEqual(sha((ROOT/n).read_bytes()),pin)
        for n,pin in s.WITNESS_PINS.items():self.assertEqual(sha((ROOT/'qa'/n).read_bytes()),pin)
        self.assertEqual(s.WITNESS_PINS['aaf_linux_isolation.py'],'6961d8760c252c7750d5cc930300e814ec11c9f5861c84cfeaa1de2329a018d0')
        self.assertEqual(s.WHEEL_SHA,'67870dcce5239f463767f7acedcfab50f0a1e193525e3b6fa0889ebbeb0c55e6')
        text=(ROOT/'qa/aaf_linux_audio_only_gain_stage.py').read_text().replace('feature/aaf-typed-audio-only-clip-gain-210','feature/aaf-typed-audio-only-two-source-203').replace('cut-aaf-typed-audio-only-gain-210','cut-aaf-typed-audio-only-two-203')
        prior_product="PRODUCT={'aaf_export.py': '9dedb86015ffe035fd5ee3dc318642a3cf2ce78b2990741d28f8ad48e8c1d974', 'aaf_inspect.py': 'd3cd2b12e03cf09d88d065204d929e230089df5f97c663cef89afe6c383ca03f', 'aaf_gain.py': '005dd2bcbf5bb4efd9784983f6dbf58e941e93cdafe835ef00503b9f077aa9c3', 'aaf_stereo.py': 'd69458f52f10a61db087dc791dd9fef6a2b5d178afa657d6b2ab9749727f41d1', 'audio_copy_provenance.py': '5be8fdc30a4bd9730771c386cf7308a8d6eda4c7aab44e181b38fed7505dd078'}"
        prior_witness="WITNESS_PINS={'aaf_linux_isolation.py': '6961d8760c252c7750d5cc930300e814ec11c9f5861c84cfeaa1de2329a018d0', 'aaf_linux_typed_audio_only_two_witness.py': '33198da2b7d7fca1898391868496025e53e6261d7ab13719a471e047af0d054e'}"
        text=text.replace(next(l for l in text.splitlines() if l.startswith('PRODUCT=')),prior_product).replace(next(l for l in text.splitlines() if l.startswith('WITNESS_PINS=')),prior_witness)
        self.assertEqual(sha(text.encode()),'746467e24aee1de07175db7fb6d42b68a6e403754f56ac8b5c16d4e2c4afcef6')
    def test_same_exact_workflow_and_guard(self):
        old=(ROOT/'.github/workflows/aaf-linux-typed-audio-only-gain-210.yml').read_text().replace('audio-only clip gain','audio-only two-source').replace('feature/aaf-typed-audio-only-clip-gain-210','feature/aaf-typed-audio-only-two-source-203').replace('cut-aaf-typed-audio-only-gain-210','cut-aaf-typed-audio-only-two-203').replace('qa/aaf_linux_audio_only_gain_stage.py','qa/aaf_linux_audio_only_two_stage.py').replace('/app/aaf_linux_typed_audio_only_gain_witness.py','/app/aaf_linux_typed_audio_only_two_witness.py')
        self.assertEqual(sha(old.encode()),'15f5dd7e36bd5c92ab2e71ab6437653def2a1bb788878c4df2152964fcb380e6')
        body=(ROOT/'qa/aaf_linux_typed_audio_only_gain_witness.py').read_text();self.assertLess(body.index('guards=confine()'),body.index('import aaf2,aaf_inspect,aaf_export'))
        self.assertNotIn('aaf_gain.wrap',body);self.assertIn("operation['IsTimeWarp'].value is False",body)
    def test_exact_native_plan_and_legacy_refusal(self):
        import aaf_export
        self.assertEqual(w.GAINS,(0,500000,2000000,None));self.assertEqual(w.EDITED_GAINS,(0,750000,1250000,None))
        self.assertEqual(w.TOTALS,(86400,53760));self.assertEqual(w.ORIGIN,513)
        for rows,gains in ((w.ROWS,w.GAINS),(w.EDITED,w.EDITED_GAINS)):
            w.validate_rows(rows);r=w.expected_report(rows,gains);raw=w.native_from_report(r)
            self.assertEqual(raw['assets'],[{'id':x} for x in reversed(w.ASSET_IDS)])
            self.assertEqual(aaf_export.ready(raw,w.metadata_only_validator,audio_only=True,audio_only_gain=True),w.expected_plan(rows,gains))
            with self.assertRaises(aaf_export.ExportError):aaf_export.ready(raw,w.metadata_only_validator,audio_only=True)
        base=w.native_from_report(w.expected_report(w.ROWS,w.GAINS));edited=w.native_edited(base)
        self.assertEqual(aaf_export.ready(edited,w.metadata_only_validator,audio_only=True,audio_only_gain=True),w.expected_plan(w.EDITED,w.EDITED_GAINS))
        self.assertEqual(len(w.MUTATIONS),9);self.assertEqual(len(set(w.MUTATIONS)),9)
        self.assertIn('rendering',w.MUTATIONS);self.assertIn('nonExactRational',w.MUTATIONS)
if __name__=='__main__':unittest.main()
