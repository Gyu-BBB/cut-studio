"""Pure witness manifest and report checks, no actual authored package read."""
import json
import unittest
from unittest import mock
from qa import approved_vst3_static_witness as w
import fixed_vst3_local as fixed


class StaticWitnessContract(unittest.TestCase):
    def test_exact_prior_pins_and_inventory_only(self):
        files = {w.NAME+'/'+r['path']:r['sha256'] for r in w.RECORDS if r['kind']=='file'}
        self.assertEqual(files,{p:v for p,v in fixed.PINS.items() if p.startswith(w.NAME+'/')})
        self.assertNotIn('HostProof',files)
        self.assertEqual(w.exact_inventory(list(w.RECORDS)),w.EXPECTED_INVENTORY)
        for bad in (list(w.RECORDS[:-1]), [*w.RECORDS,{'path':'extra','kind':'dir','mode':0o700}],
                    [{**r,'mode':0o700} if r['path']=='' else r for r in w.RECORDS]):
            with self.assertRaises(ValueError):
                w.exact_inventory(bad)

    def test_exact_typed_redacted_report_and_mismatch(self):
        self.assertTrue(w.exact_response(json.dumps(w.EXPECTED),0))
        self.assertTrue(w.exact_response(json.dumps(w.REFUSAL),2,refusal=True))
        for key,value in (('workerExecuted',True),('declaredMachOBinaries',True),
                          ('runtimeDependenciesVerified',True),('bundleLocalLoadEdges',1)):
            with self.assertRaises(ValueError):
                w.exact_response(json.dumps({**w.EXPECTED,key:value}),0)
        with self.assertRaises(ValueError):
            w.exact_response(json.dumps(w.REFUSAL),0,refusal=True)
        with self.assertRaises(ValueError):
            w.exact_response('{"schema":"x","schema":"y"}',0)

    def test_no_opt_in_or_extra_arguments_never_reads_source(self):
        with mock.patch.dict(w.os.environ,{},clear=True), mock.patch.object(w,'witness',side_effect=AssertionError('source read')):
            self.assertEqual(w.main([]),2)
        with mock.patch.dict(w.os.environ,{w.OPT:'1'}), mock.patch.object(w,'witness',side_effect=AssertionError('source read')):
            self.assertEqual(w.main(['arbitrary-path']),2)


if __name__ == '__main__':
    unittest.main()
