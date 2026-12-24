"""Source pin, independent PCM/controller-state oracle tests only."""
import importlib.util
from pathlib import Path
import struct
import subprocess
import unittest
from unittest import mock

root=Path(__file__).resolve().parent/'vst3-controller-proof'
spec=importlib.util.spec_from_file_location('controller_proof',root/'build_and_probe.py')
proof=importlib.util.module_from_spec(spec);spec.loader.exec_module(proof)


class ControllerProofQA(unittest.TestCase):
    def test_distinct_source_pins_no_compile(self):
        with mock.patch.object(subprocess,'run',side_effect=AssertionError('no compile or worker')):
            proof.source_check()
        for name in proof.OWN:self.assertNotEqual(proof.OWN[name],proof.prior.OWN[name])
        self.assertEqual(proof.STATE,b'CSG1\x03\0\0\0CSG1\x02\0\0\0CSE1\x02\0\0\0')

    def test_independent_three_run_component_controller_oracle(self):
        payload=proof.expected_pcm()
        self.assertEqual(len(payload),24+3*proof.FRAMES*8)
        self.assertEqual(payload[:24],proof.STATE)
        schedule=((0,.25),(63,.25),(64,.5),(127,.5),(128,.75),(191,.75),
                  (192,1.),(255,1.),(256,1.),(511,1.),(512,.5),(639,.5),(640,.75),(1023,.75))
        for frame,queued in schedule:
            for run_index,gain in enumerate((queued,.75,.5)):
                self.assertEqual(proof.gain_at(frame,run_index),gain)
                pos=24+(frame+run_index*proof.FRAMES)*8
                self.assertEqual(struct.unpack_from('<ff',payload,pos),
                                 (((frame*17%511)-255)/256*gain,((frame*31%509)-254)/256*gain))

    def test_exact_output_and_failure_rejection_oracle(self):
        expected=proof.expected_pcm()
        def completed(code=0,output=expected,stderr=b''):
            return subprocess.CompletedProcess([],code,output,stderr)
        self.assertTrue(proof.accepted(completed()))
        # Even otherwise-valid audio cannot hide changed controller state.
        changed=bytearray(expected);changed[20]^=1
        for result in (completed(code=73),completed(stderr=b'failure'),completed(output=expected[:-1]),
                       completed(output=bytes(changed)),completed(output=expected+b'x')):
            self.assertFalse(proof.accepted(result))


if __name__=='__main__':unittest.main()
