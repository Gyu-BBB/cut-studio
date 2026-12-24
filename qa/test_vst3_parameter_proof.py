"""QA-only source/pins and independent PCM oracle checks, never compile/run C."""
import importlib.util
from pathlib import Path
import struct
import subprocess
import unittest
from unittest import mock

root=Path(__file__).resolve().parent/'vst3-parameter-proof'
spec=importlib.util.spec_from_file_location('parameter_queue_proof',root/'build_and_probe.py')
proof=importlib.util.module_from_spec(spec)
spec.loader.exec_module(proof)


class ParameterProofQA(unittest.TestCase):
    def test_source_pins_existing_worker_preserved_no_run(self):
        with mock.patch.object(subprocess,'run',side_effect=AssertionError('no compiler/worker')):
            proof.source_check()
        self.assertNotEqual(proof.OWN['gain.c'],proof.FIXED_OWN['gain.c'])
        self.assertNotEqual(proof.OWN['host.c'],proof.FIXED_OWN['host.c'])
        self.assertNotEqual(proof.OWN['Info.plist'],proof.FIXED_OWN['Info.plist'])
        self.assertEqual(proof.STATE,b'CSG1\x03\0\0\0')

    def test_oracle_boundary_and_state(self):
        result=proof.expected_pcm()
        self.assertEqual(len(result),8+2*proof.FRAMES*8)
        self.assertEqual(result[:8],proof.STATE)
        for frame,gain in ((0,.25),(63,.25),(64,.5),(127,.5),(128,.75),(191,.75),
                          (192,1.),(255,1.),(256,1.),(511,1.),(512,.5),(639,.5),(640,.75),(1023,.75)):
            self.assertEqual(proof.gain_at(frame),gain)
            for replay in (False,True):
                start=8+(frame+(proof.FRAMES if replay else 0))*8
                factor=.75 if replay else gain
                self.assertEqual(struct.unpack_from('<ff',result,start),
                                 (((frame*17%511)-255)/256*factor,((frame*31%509)-254)/256*factor))

    def test_acceptance_requires_exact_length_bytes_status_stderr(self):
        payload=proof.expected_pcm()
        def completed(code=0,stdout=payload,stderr=b''):
            return subprocess.CompletedProcess([],code,stdout,stderr)
        self.assertTrue(proof.accepted(completed()))
        for negative in (completed(code=73),completed(stderr=b'failed'),completed(stdout=payload[:-1]),
                         completed(stdout=payload[:-1]+bytes((payload[-1]^1,))),
                         completed(stdout=payload+b'x')):
            self.assertFalse(proof.accepted(negative))


if __name__=='__main__':unittest.main()
