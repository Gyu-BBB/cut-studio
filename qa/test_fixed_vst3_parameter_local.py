"""Candidate gating and independent PCM verifier tests; never a real worker."""
import importlib.util
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import wave

import fixed_vst3_parameter_local as native
import fixed_vst3_local as fixed
import project_package

ROOT=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('parameter_copy_proof',ROOT/'vst3-parameter-copy-proof'/'build_and_prove.py')
proof=importlib.util.module_from_spec(spec);spec.loader.exec_module(proof)


class ParameterCopyQA(unittest.TestCase):
    def test_source_and_copy_proof_pins_no_compiler(self):
        with patch.object(subprocess,'run',side_effect=AssertionError('never launch')):
            proof.source_check()
        for step in range(4):
            samples,expected=proof.vectors(step)
            self.assertEqual(len(samples),native.FRAMES*8)
            self.assertEqual(expected[:8],native.state(step))
            self.assertEqual(len(expected),8+native.FRAMES*8)

    def test_gate_precedes_worker_artifact_load_and_registration(self):
        with patch.object(native,'PINS',{}),patch.dict(os.environ,{native.ENABLE:'1'}), \
             patch.object(native,'checked_artifacts',side_effect=AssertionError('do not inspect')), \
             patch.object(native.subprocess,'run',side_effect=AssertionError('must not launch')):
            self.assertFalse(native.available())
            with self.assertRaises(ValueError):native.worker(b'',Path('/unused'),1)
            with self.assertRaises(ValueError):native.register_certified_build(Path('/unused'),{},b'')
        self.assertEqual(native.state(1),fixed.STATE)
        for step in (-1,4,True,1.0,'2'):
            with self.assertRaises(ValueError):native.checked_step(step)

    def test_independent_pcm_verifier_and_exact_replay_using_mock_only(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);sourcefile=root/'source.wav'
            original=struct.pack('<'+'h'*(native.FRAMES*2),*(i%511-255 for i in range(native.FRAMES*2)))
            with wave.open(str(sourcefile),'wb') as out:
                out.setnchannels(2);out.setsampwidth(2);out.setframerate(48000);out.writeframes(original)
            source={'id':'synthetic','type':'audio','filename':'synthetic.wav','appleEqPcmSource':{'bits':16,'frames':native.FRAMES}}
            pins={name:'a'*64 for name in fixed.PINS}
            def fake_worker(data,root,step):
                return struct.pack('<'+'f'*(native.FRAMES*2),*(sample*(step+1)/4 for sample in struct.unpack('<'+'f'*(native.FRAMES*2),data)))
            with patch.object(native,'PINS',pins),patch.object(native,'require_enabled'),patch.object(native,'checked_artifacts'),patch.object(native,'worker',side_effect=fake_worker):
                dest=root/'derived.wav';recipe=native.derive(source,sourcefile,dest,root,2)
                self.assertEqual(recipe['stateHex'],native.state(2).hex())
                self.assertEqual(recipe['stepIndex'],2);self.assertEqual(recipe['schema'],native.SCHEMA)
                self.assertEqual(fixed._pcm(sourcefile,16),original)
                repeat=root/'repeat.wav'
                result=native.derive(source,sourcefile,repeat,root,2,previous=({'fixedVst3Gain':recipe},dest))
                self.assertEqual(result,recipe);self.assertEqual(repeat.read_bytes(),dest.read_bytes())
                with self.assertRaises(ValueError):native.derive(source,sourcefile,root/'bad.wav',root,1,previous=({'fixedVst3Gain':recipe},dest))
                self.assertFalse((root/'bad.wav').exists())
                with self.assertRaisesRegex(ValueError,'VST3'):
                    project_package.dependencies({'assets':[{'fixedVst3Gain':recipe}],'clips':[]},'unused',[],[])
            with patch.object(native,'PINS',pins),patch.object(native,'require_enabled'),patch.object(native,'checked_artifacts'),patch.object(native,'worker',return_value=b'\x00'*(native.FRAMES*8)):
                with self.assertRaises(ValueError):native.derive(source,sourcefile,root/'wrong-output.wav',root,2)
                self.assertFalse((root/'wrong-output.wav').exists())


if __name__=='__main__':unittest.main()
