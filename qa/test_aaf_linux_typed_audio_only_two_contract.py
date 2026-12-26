"""Pure static exact-source/row/plan checks; no SDK or kernel calls."""
import hashlib,importlib.util,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def load(name):
    p=ROOT/'qa'/f'{name}.py';s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
w=load('aaf_linux_typed_audio_only_two_witness');s=load('aaf_linux_audio_only_two_stage')
def sha(b):return hashlib.sha256(b).hexdigest()
class Contract(unittest.TestCase):
    def test_pins_and_exact_prior_stage(self):
        self.assertNotIn('aaf2',sys.modules);self.assertEqual(s.PRODUCT,w.PINS)
        for n,pin in s.PRODUCT.items():self.assertEqual(sha((ROOT/n).read_bytes()),pin)
        for n,pin in s.WITNESS_PINS.items():self.assertEqual(sha((ROOT/'qa'/n).read_bytes()),pin)
        self.assertEqual(s.WITNESS_PINS['aaf_linux_isolation.py'],'6961d8760c252c7750d5cc930300e814ec11c9f5861c84cfeaa1de2329a018d0')
        text=(ROOT/'qa/aaf_linux_audio_only_two_stage.py').read_text();old=text.replace('feature/aaf-typed-audio-only-two-source-203','feature/aaf-typed-stereo-linux-proof-199').replace('cut-aaf-typed-audio-only-two-203','cut-aaf-typed-stereo-199')
        prior_product="PRODUCT={'aaf_export.py':'e4047d8acb79bc08965dbcaf7988a2395a1740378cf8e0f6ca2f8fe38577a845','aaf_inspect.py':'383e3b118786e37a619bcdcc10397f3c6550884b6fae236465fa0e2aa27b82f1','aaf_gain.py':'005dd2bcbf5bb4efd9784983f6dbf58e941e93cdafe835ef00503b9f077aa9c3','aaf_stereo.py':'d69458f52f10a61db087dc791dd9fef6a2b5d178afa657d6b2ab9749727f41d1'}"
        prior_witness="WITNESS_PINS={'aaf_linux_isolation.py': '6961d8760c252c7750d5cc930300e814ec11c9f5861c84cfeaa1de2329a018d0', 'aaf_linux_typed_stereo_witness.py': 'd085fde10fc96d2bd24100137cb3ac7f6ed226067cc444ff1106e5dd3559e362'}"
        old=old.replace(next(l for l in old.splitlines() if l.startswith('PRODUCT=')),prior_product).replace(next(l for l in old.splitlines() if l.startswith('WITNESS_PINS=')),prior_witness)
        self.assertEqual(sha(old.encode()),'611998ed51fdb4d0a89a44fdcb33e9ca8ac8b41b941fc97fd4f97145be9a6a69')
    def test_same_exact_workflow_isolation(self):
        old=(ROOT/'.github/workflows/aaf-linux-typed-audio-only-two-203.yml').read_text().replace('audio-only two-source','paired-stereo').replace('feature/aaf-typed-audio-only-two-source-203','feature/aaf-typed-stereo-linux-proof-199').replace('cut-aaf-typed-audio-only-two-203','cut-aaf-typed-stereo-199').replace('qa/aaf_linux_audio_only_two_stage.py','qa/aaf_linux_stereo_stage.py').replace('/app/aaf_linux_typed_audio_only_two_witness.py','/app/aaf_linux_typed_stereo_witness.py')
        self.assertEqual(sha(old.encode()),'59c0a0926a4788ec84335962f5b1bfc4fadb9465d37f8ededbd7572fe80a529b')
        body=(ROOT/'qa/aaf_linux_typed_audio_only_two_witness.py').read_text();self.assertLess(body.index('guards=confine()'),body.index('import aaf2,aaf_inspect,aaf_export'))
    def test_fixture_native_plan(self):
        import aaf_export
        self.assertEqual(w.TOTALS,(86400,53760));self.assertEqual(w.ORIGIN,513);self.assertNotEqual(w.ROWS,w.EDITED)
        for rows in (w.ROWS,w.EDITED):
            w.validate_rows(rows);r=w.expected_report(rows);raw=w.native_from_report(r);self.assertEqual(raw['assets'],[{'id':x} for x in reversed(w.ASSET_IDS)])
            self.assertEqual(aaf_export.ready(raw,w.metadata_only_validator,audio_only=True),w.expected_plan(rows))
        base=w.native_from_report(w.expected_report(w.ROWS));edited=w.native_edited(base);self.assertNotEqual(edited,base)
        self.assertEqual(aaf_export.ready(edited,w.metadata_only_validator,audio_only=True),w.expected_plan(w.EDITED))
    def test_refused_rows_and_mutations(self):
        for first in ((2,7,4,1),(0,7,4,0),(2,0,4,0),(2,44,4,0),(2,7,7,0),(2,7,4,2)):
            with self.assertRaises(RuntimeError):w.validate_rows((first,)+w.ROWS[1:])
        self.assertEqual(len(w.MUTATIONS),19);self.assertEqual(len({(p,k) for p,k,_ in w.MUTATIONS}),19)
        self.assertIn(('cut-second','StartTime',25*1920),w.MUTATIONS)
        self.assertIn(('cut-second','SourceMobSlotID',65535),w.MUTATIONS)
        self.assertIn(('master-second-link','StartTime',1920),w.MUTATIONS)
if __name__=='__main__':unittest.main()
