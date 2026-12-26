"""Pure exact source/fixture contract tests; no node executable/worker launch."""
import ast
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from qa import premiere_preset_reference_data_witness as w

ROOT=Path(__file__).resolve().parents[1]


class FixedReferenceWitness(unittest.TestCase):
    def test_exact_checked_in_synthetic_xml_and_source_scope(self):
        self.assertEqual(w.ROOT,Path('/private/tmp/cut-hidden-ffmpeg-integrated-195'))
        for name,pin in w.PINS.items():self.assertEqual(w.digest((ROOT/name).read_bytes()),pin)
        raw=(ROOT/'qa/premiere_preset_diagnostic_synthetic.prfpset').read_bytes()
        rows=w.fixtures(raw);self.assertEqual(len(rows),7)
        self.assertTrue(all(len(pair)==2 for pair in rows))
        with self.assertRaises(ValueError):w.fixtures(raw+b' ')
        child=w.child((ROOT/'static/premiere-preset-inspect.js').read_bytes())
        self.assertIn('process.stdin.on',child);self.assertIn('api.compareTrees',child)
        with self.assertRaises(ValueError):w.child(b'unknown')

    def test_existing_exact_xml_decoder_predicate(self):
        def fn(source,name):return next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name==name)
        before=fn((ROOT/'mcp_approved_premiere_preset.py').read_text(),'_tree');before.name='tree'
        after=fn((ROOT/'qa/premiere_preset_reference_data_witness.py').read_text(),'tree')
        self.assertEqual(ast.dump(before),ast.dump(after))

    def test_exact_result_and_refusals(self):
        def result(rows):return SimpleNamespace(returncode=0,stderr=b'',stdout=json.dumps(rows).encode())
        rows=w.expected();proof=w.verify_result(result(rows))
        self.assertEqual((proof['validComparisons'],proof['malformedGraphRefused'],proof['declarationRefusedBeforeWorker']),(6,1,2))
        for k in ('wholePresetEquivalenceVerified','applied','browserVerified','hostVerified','mcpVerified','osContainmentVerified'):
            self.assertIs(proof[k],False)
        for i,key,value in ((0,'status','recorded-match'),(2,'wholePresetEquivalenceVerified',True),
                            (3,'differenceCount',True),(5,'unrepresentedContent',False),(6,'refused',1)):
            altered=w.expected();altered[i][key]=value
            with self.subTest(i=i,key=key),self.assertRaises(ValueError):w.verify_result(result(altered))
        with self.assertRaises(ValueError):w.verify_result(SimpleNamespace(returncode=1,stderr=b'',stdout=b'[]'))
        duplicate=json.dumps(rows).replace('\"status\": \"inconclusive\"','\"status\": \"bad\", \"status\": \"inconclusive\"',1).encode()
        with self.assertRaises(ValueError):w.verify_result(SimpleNamespace(returncode=0,stderr=b'',stdout=duplicate))
