"""Static/pure fixed-row and source-identity contract; never imports pyaaf2."""
import hashlib, importlib.util, sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def load(name):
    p=ROOT/'qa'/f'{name}.py';s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
w=load('aaf_linux_typed_stereo_witness');s=load('aaf_linux_stereo_stage');mono=load('aaf_linux_stage')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
class Contract(unittest.TestCase):
    def test_pins_and_stage(self):
        self.assertNotIn('aaf2',sys.modules)
        self.assertEqual(s.PRODUCT,mono.PRODUCT);self.assertEqual(w.PINS,s.PRODUCT)
        self.assertEqual(s.WHEEL_SHA,mono.WHEEL_SHA);self.assertEqual(s.PINS,mono.PINS)
        self.assertEqual(s.EMPTY_MEMBERS,mono.EMPTY_MEMBERS)
        for n,pin in s.PRODUCT.items():self.assertEqual(sha(ROOT/n),pin)
        for n,pin in s.WITNESS_PINS.items():self.assertEqual(sha(ROOT/'qa'/n),pin)
        self.assertEqual(s.WITNESS_PINS['aaf_linux_isolation.py'],'6961d8760c252c7750d5cc930300e814ec11c9f5861c84cfeaa1de2329a018d0')
    def test_workflow_exact_isolation(self):
        old=(ROOT/'.github/workflows/aaf-linux-typed-199.yml').read_text()
        expected=old.replace('Fixed disposable typed AAF proof','Fixed disposable typed paired-stereo AAF proof').replace('feature/aaf-typed-linux-proof-199','feature/aaf-typed-stereo-linux-proof-199').replace('cut-aaf-typed-199','cut-aaf-typed-stereo-199').replace('qa/aaf_linux_stage.py','qa/aaf_linux_stereo_stage.py').replace('/app/aaf_linux_typed_witness.py','/app/aaf_linux_typed_stereo_witness.py')
        self.assertEqual((ROOT/'.github/workflows/aaf-linux-typed-stereo-199.yml').read_text(),expected)
    def test_fixture_rows_and_edit(self):
        w.validate_plan_rows(w.PICTURE,w.PAIRED);w.validate_plan_rows(w.EDITED_PICTURE,w.EDITED_PAIRED)
        self.assertEqual(w.expected_end(w.PICTURE,w.PAIRED),24)
        self.assertEqual(w.SOURCE_BITS,(24,16));self.assertEqual(w.SOURCE_TOTALS,(48000,57600))
        self.assertEqual(w.ORIGIN,375);self.assertNotEqual(w.PICTURE,w.EDITED_PICTURE);self.assertNotEqual(w.PAIRED,w.EDITED_PAIRED)
        p=w.edited_plan();self.assertNotIn('audioOnly',p);self.assertEqual(p['compositionStartFrame'],375)
        self.assertEqual(p['tracks']['audio'],{'pairedStereo':True,'sourceTotals':[48000,57600],'sourceBits':[24,16],'cuts':[[at*1920,src*1920,n*1920,i] for at,src,n,i in w.EDITED_PAIRED]})
        self.assertEqual(p['tracks']['video']['cuts'],[list(row) for row in w.EDITED_PICTURE])
    def test_bad_fixed_rows(self):
        for replacement in ((2,3,3,1),(2,0,3,0),(2,23,3,0),(2,3,5,0),(2,3,3,2)):
            with self.assertRaises(RuntimeError):w.validate_plan_rows(w.PICTURE,(replacement,)+w.PAIRED[1:])
    def test_mutation_matrix(self):
        self.assertEqual(len(w.MUTATIONS),21);self.assertEqual(len({(where,key) for where,key,_ in w.MUTATIONS}),21)
        self.assertIn(('pcm-left','Locked',True),w.MUTATIONS)
        self.assertIn(('pcm-left','SequenceOffset',0),w.MUTATIONS)
        self.assertIn(('clip-right','StartTime',4*1920),w.MUTATIONS)
        self.assertIn(('multiple','LinkedSlotID',1),w.MUTATIONS)
        self.assertIn(('pcm-left','LinkedSlotID',2),w.MUTATIONS)
        self.assertEqual(len(w.PCM_MUTATIONS),11)
if __name__=='__main__':unittest.main()
