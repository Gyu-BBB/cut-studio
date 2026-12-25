"""Pure in-memory witness shape/independent expected oracle, no main or audit."""
import unittest
from qa import guarded_macos_deployment_floor_data as witness
from qa import offline_macos_deployment_floor as product


class FixedFloorWitness(unittest.TestCase):
    def test_fixed_oracle_and_no_runtime_claim(self):
        proof=witness.observe(product)
        self.assertEqual(proof,witness.EXPECTED)
        self.assertEqual(proof['maximumFloor'],'13.3.1')
        self.assertEqual(proof['destinationCases'],5)
        self.assertEqual(proof['malformedDeclarationsRefused'],16)
        self.assertEqual(proof['bindingRefusals'],7)
        self.assertFalse(proof['actualObservationCollected'])

    def test_fixture_is_in_memory_and_has_non_entry_floor(self):
        m,o=witness.fixture()
        self.assertEqual(set(o['observations']),{'bin/python','bin/ffmpeg','bin/ffprobe','lib/codec.dylib'})
        self.assertNotIn('lib/codec.dylib',{e['path'] for e in m['entries'].values()})
        self.assertIn('minos 13.3.1',o['observations']['lib/codec.dylib']['arm64LoadCommands'])
