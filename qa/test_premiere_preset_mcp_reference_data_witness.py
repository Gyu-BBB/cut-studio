"""Pure source/fixture and exact-result witness tests; no actual worker."""
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from qa import premiere_preset_mcp_reference_data_witness as w
from mcp_approved_premiere_preset import _reference_pair,_reference_result

ROOT=Path(__file__).resolve().parents[1]

class FixedMcpReferenceWitness(unittest.TestCase):
    def test_pinned_product_projection_and_child_are_exact(self):
        self.assertEqual(w.ROOT,Path('/private/tmp/cut-hidden-ffmpeg-integrated-195'))
        raw={name:(ROOT/name).read_bytes() for name in w.PINS}
        for name,pin in w.PINS.items():self.assertEqual(w.digest(raw[name]),pin)
        with patch.object(w.subprocess,'run',side_effect=AssertionError('no child')) as run:
            inputs,validate=w.preflight(raw['mcp_approved_premiere_preset.py'],raw['qa/premiere_preset_diagnostic_synthetic.prfpset'])
            self.assertEqual(len(inputs),7)
            for body,(before,after) in zip(inputs,w.fixture_pairs(raw['qa/premiere_preset_diagnostic_synthetic.prfpset']),strict=True):
                self.assertEqual(json.loads(body),_reference_pair(w.pair(before,after)))
            for expected in w.declared_results():
                blob=json.dumps(expected).encode();self.assertEqual(validate(blob),_reference_result(blob))
            program=w.child(raw['native/premiere-preset-diagnostic.cjs'],raw['static/premiere-preset-inspect.js'])
            self.assertEqual(program.count(raw['static/premiere-preset-inspect.js'].decode()),1)
            self.assertNotIn("require('../static/premiere-preset-inspect.js')",program)
            self.assertIn('process.argv.slice(2)',program);self.assertIn("args[0]==='--reference'",program)
            self.assertIn('valuesReturned:false',program);run.assert_not_called()
        for name,incomplete in [('mcp_approved_premiere_preset.py',b'unknown'),('native/premiere-preset-diagnostic.cjs',b'unknown')]:
            with self.assertRaises(ValueError):
                if name.startswith('mcp_'):w.projected(incomplete)
                else:w.child(incomplete,raw['static/premiere-preset-inspect.js'])

    def test_exact_aggregate_proof_with_no_sdk_host_or_staged_store_claim(self):
        results=[SimpleNamespace(returncode=0,stderr=b'',stdout=json.dumps(value).encode()) for value in w.declared_results()]
        results.append(SimpleNamespace(returncode=1,stderr=b'',stdout=b''))
        proof=w.verify(results,_reference_result)
        self.assertEqual((proof['validAggregates'],proof['malformedGraphRefused'],proof['invalidPairOrDeclarationRefusedBeforeWorker']),(6,1,4))
        for flag in ('valuesReturned','pathsReturned','wholePresetEquivalenceVerified','applied','browserVerified','hostVerified','sdkVerified','mcpVerified','stagedStoreVerified','osContainmentVerified'):
            self.assertIs(proof[flag],False)
        for i,mutation in [(0,{'status':'recorded-match'}),(2,{'wholePresetEquivalenceVerified':True}),(3,{'differenceCount':2}),(4,{'differences':['PRIVATE_OPAQUE']})]:
            bad=list(results);value=w.declared_results()[i];value.update(mutation)
            bad[i]=SimpleNamespace(returncode=0,stderr=b'',stdout=json.dumps(value).encode())
            with self.assertRaises(ValueError):w.verify(bad,_reference_result)
