"""Candidate gating and independent PCM verifier tests; never a real worker."""
import ast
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
            root=Path(d).resolve(strict=True);sourcefile=root/'source.wav'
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


    def test_app_and_mcp_source_contract_without_server_import(self):
        root=ROOT.parent
        server=ast.parse((root/'server.py').read_text())
        route=next(n for n in ast.walk(server) if isinstance(n,ast.If) and ast.unparse(n.test)=="self.path == '/api/assets/fixed-vst3-parameter-gain'")
        text=ast.unparse(route)
        for required in ('source_frames(source)','nativeWavSamples','captured_registration(temp, aid, result, recipe)','verify_inputs(source, source_path, recipe, previous)','publication.publish_pair','private_wav_import=True','publication_deadline'):
            self.assertIn(required,text)
        mcp=ast.parse((root/'cutstudio_mcp.py').read_text())
        def field(name):
            cls=next(n for n in ast.walk(mcp) if isinstance(n,ast.ClassDef) and n.name==name)
            return ast.unparse(next(n.annotation for n in cls.body if isinstance(n,ast.AnnAssign) and n.target.id=='frames'))
        self.assertEqual(field('ApprovedFixedVst3ParameterCopyReceipt'),'Annotated[int, Field(strict=True, ge=1, le=192000)]')
        self.assertEqual(field('ApprovedFixedVst3CopyReceipt'),'Literal[24000]')
        ui=(root/'static/fixed-vst3-parameter.js').read_text()
        self.assertIn('frames<=192000',ui);self.assertIn(native.SEGMENTED_SCHEMA,ui)
        self.assertIn('최대 4초',ui);self.assertIn('up to 4 seconds',ui)

    def test_segmented_exact_frames_and_legacy_recipe(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve(strict=True)
            for frames,step in ((1,0),(23999,1),(24000,2),(24001,3),(48000,1),(192000,2)):
                with self.subTest(frames=frames):
                    sourcefile=root/('source-%s.wav'%frames);dest=root/('derived-%s.wav'%frames)
                    samples=tuple((-32768,32767,-1,0,1,257)[i%6] for i in range(frames*2))
                    raw=struct.pack('<'+'h'*len(samples),*samples)
                    with wave.open(str(sourcefile),'wb') as out:
                        out.setnchannels(2);out.setsampwidth(2);out.setframerate(48000);out.writeframes(raw)
                    source={'id':'synthetic','type':'audio','filename':sourcefile.name,'appleEqPcmSource':{'bits':16,'frames':frames}}
                    seen=[]
                    def fake_worker(data,_root,selected):
                        self.assertEqual(selected,step);self.assertEqual(len(data),native.FRAMES*8);seen.append(data)
                        return struct.pack('<'+'f'*(native.FRAMES*2),*(x*(selected+1)/4 for x in struct.unpack('<'+'f'*(native.FRAMES*2),data)))
                    with patch.object(native,'require_enabled'),patch.object(native,'checked_artifacts'),patch.object(native,'worker',side_effect=fake_worker):
                        result=native.derive(source,sourcefile,dest,root,step)
                        expected=b''.join((x*(step+1)*64).to_bytes(3,'little',signed=True) for x in samples)
                        self.assertEqual(native.pcm(dest,24,frames),expected)
                        self.assertEqual(native.pcm(sourcefile,16,frames),raw)
                        calls,pad=native.plan(frames);self.assertEqual(len(seen),calls)
                        if pad:self.assertEqual(seen[-1][-pad*8:],bytes(pad*8))
                        self.assertEqual(result['stateHex'],native.state(step).hex())
                        self.assertEqual(result['inputPcmSha256'],fixed.sha(raw));self.assertEqual(result['outputPcmSha256'],fixed.sha(expected))
                        self.assertEqual(result['frames'],frames)
                        if frames==native.FRAMES:
                            old={'schema':native.SCHEMA,'sourceId':'synthetic','frames':24000,'sampleRate':48000,'channels':2,
                                 'inputPcmSha256':fixed.sha(raw),'outputPcmSha256':fixed.sha(expected),'stateHex':native.state(step).hex(),
                                 'parameterId':0x01020304,'stepIndex':step,'discreteSteps':3,
                                 'hostSha256':native.PINS['HostProof'],'pluginSha256':native.PINS['GainProof.vst3/Contents/MacOS/GainProof'],'headerSha256':fixed.HEADER}
                            self.assertEqual(result,old)
                        else:
                            self.assertEqual(result['schema'],native.SEGMENTED_SCHEMA)
                            self.assertEqual((result['workerFrames'],result['workerCalls'],result['paddedFrames']),(24000,calls,pad))
                        if frames==24001:
                            replay=root/'replay.wav'
                            self.assertEqual(native.derive(source,sourcefile,replay,root,step,previous=({'fixedVst3Gain':result},dest)),result)
                            self.assertEqual(replay.read_bytes(),dest.read_bytes())

    def test_segmented_padding_failure_stale_and_bounds_no_publication(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve(strict=True);frames=24001;path=root/'source.wav'
            raw=struct.pack('<'+'h'*(frames*2),*([123,-321]*frames))
            with wave.open(str(path),'wb') as out:
                out.setnchannels(2);out.setsampwidth(2);out.setframerate(48000);out.writeframes(raw)
            source={'id':'synthetic','type':'audio','filename':'source.wav','appleEqPcmSource':{'bits':16,'frames':frames}}
            def good(data,_root,step):return struct.pack('<'+'f'*(native.FRAMES*2),*(v*(step+1)/4 for v in struct.unpack('<'+'f'*(native.FRAMES*2),data)))
            def failed(data,_root,step):raise ValueError(native.FAILED)
            calls=0
            def bad_padding(data,_root,step):
                nonlocal calls
                result=good(data,_root,step);calls+=1
                return result if calls==1 else result[:-4]+struct.pack('<f',.25)
            def late_failure(data,_root,step):
                nonlocal calls
                calls+=1
                return good(data,_root,step) if calls==1 else failed(data,_root,step)
            def stale(data,_root,step):
                os.utime(path,ns=(path.stat().st_atime_ns,path.stat().st_mtime_ns+1_000_000))
                return good(data,_root,step)
            with patch.object(native,'require_enabled'),patch.object(native,'checked_artifacts'):
                for fn in (bad_padding,late_failure,stale):
                    calls=0;dest=root/'refused.wav'
                    with patch.object(native,'worker',side_effect=fn):
                        with self.assertRaises(ValueError):native.derive(source,path,dest,root,2)
                    self.assertFalse(dest.exists())
                    self.assertEqual(native.pcm(path,16,frames),raw)
                    self.assertTrue(fixed.LOCK.acquire(blocking=False));fixed.LOCK.release()
                with patch.object(native,'worker',side_effect=good),patch.object(native.time,'monotonic',side_effect=[0,0,33]):
                    with self.assertRaises(ValueError):native.derive(source,path,root/'deadline.wav',root,2)
                self.assertFalse((root/'deadline.wav').exists())
                for invalid in (0,-1,192001,True,24001.0):
                    with patch.object(native,'worker',side_effect=AssertionError('must refuse before worker')):
                        with self.assertRaises(ValueError):native.derive(source|{'appleEqPcmSource':{'bits':16,'frames':invalid}},path,root/'bad.wav',root,2)
                self.assertFalse((root/'bad.wav').exists())
                existing=root/'existing.wav';existing.write_bytes(b'preserve')
                with patch.object(native,'worker',side_effect=AssertionError('must not overwrite')):
                    with self.assertRaises(ValueError):native.derive(source,path,existing,root,2)
                self.assertEqual(existing.read_bytes(),b'preserve')
                # A forged prior recipe consistent with changed prior bytes
                # still cannot be called an exact replay.
                prior=root/'forged.wav';prior_pcm=bytes(frames*6)
                with wave.open(str(prior),'wb') as out:
                    out.setnchannels(2);out.setsampwidth(3);out.setframerate(48000);out.writeframes(prior_pcm)
                forged=native.recipe(source,fixed.sha(raw),fixed.sha(prior_pcm),2)
                with patch.object(native,'worker',side_effect=good):
                    with self.assertRaises(ValueError):native.derive(source,path,root/'forged-replay.wav',root,2,previous=({'fixedVst3Gain':forged},prior))
                self.assertFalse((root/'forged-replay.wav').exists())


if __name__=='__main__':unittest.main()
