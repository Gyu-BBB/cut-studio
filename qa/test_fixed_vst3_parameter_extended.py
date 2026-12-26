"""Candidate gating and independent PCM verifier tests; never a real worker."""
import ast
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import wave

import fixed_vst3_parameter_extended as native
import fixed_vst3_local as fixed

ROOT=Path(__file__).resolve().parent


class ExtendedCopyQA(unittest.TestCase):
    def test_app_and_mcp_source_contract_without_server_import(self):
        root=ROOT.parent
        server=ast.parse((root/'server.py').read_text())
        route=next(n for n in ast.walk(server) if isinstance(n,ast.If) and ast.unparse(n.test)=="self.path == '/api/assets/fixed-vst3-parameter-gain-extended'")
        text=ast.unparse(route)
        for required in ('source_frames(source)','nativeWavSamples','captured_registration(temp, aid, result, recipe)','verify_inputs(source, source_path, recipe, previous)','publication.publish_pair','private_wav_import=True','publication_deadline'):
            self.assertIn(required,text)
        mcp=ast.parse((root/'cutstudio_mcp.py').read_text())
        def field(name):
            cls=next(n for n in ast.walk(mcp) if isinstance(n,ast.ClassDef) and n.name==name)
            return ast.unparse(next(n.annotation for n in cls.body if isinstance(n,ast.AnnAssign) and n.target.id=='frames'))
        self.assertEqual(field('ApprovedFixedVst3ExtendedCopyReceipt'),'Annotated[int, Field(strict=True, ge=1, le=192000)]')
        self.assertEqual(field('ApprovedFixedVst3CopyReceipt'),'Literal[24000]')
        self.assertEqual(field('ApprovedFixedVst3ParameterCopyReceipt'),'Literal[24000]')
        ui=(root/'static/fixed-vst3-parameter.js').read_text()
        self.assertIn('frames<=192000',ui);self.assertIn(native.SEGMENTED_SCHEMA,ui)
        self.assertIn('최대 4초',ui);self.assertIn('up to 4 seconds',ui)

    def test_legacy_http_routes_exact_base_and_ui_separate_availability(self):
        import hashlib
        root=ROOT.parent;source=(root/'server.py').read_text()
        for prefix,digest in (('if route==','e4fb61b8553077d997ca55969338752ccf5c04fd58cf91d28848448306357c22'),
                              ('if self.path==','bb4ac210aa099a8750ae6de60ca15f05cda3a19c2ffa52449dfc6a5f0048058d')):
            start=source.index('            '+prefix+"'"+"/api/assets/fixed-vst3-parameter-gain':")
            stop=source.index('            '+prefix+"'"+"/api/assets/fixed-vst3-parameter-gain-extended':",start)
            self.assertEqual(hashlib.sha256(source[start:stop].encode()).hexdigest(),digest)
        ui=(root/'static/fixed-vst3-parameter.js').read_text()
        self.assertIn('selectedExtended()?extendedReady:legacyReady',ui)
        self.assertIn('Promise.allSettled',ui)
        self.assertIn("extended?'/api/assets/fixed-vst3-parameter-gain-extended':'/api/assets/fixed-vst3-parameter-gain'",ui)
        self.assertIn("...(extended?{operationId}:{})",ui)
        self.assertIn('if(key)extendedReady=false',ui)
        self.assertIn('확장 작업 보관 한도는 기존 24,000프레임 사본에 적용되지 않아요',ui)

    def test_segmented_exact_frames_and_legacy_recipe(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve(strict=True)
            for frames,step in ((1,0),(23999,1),(24001,3),(48000,1),(192000,2)):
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
                for invalid in (0,-1,24000,192001,True,24001.0):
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
