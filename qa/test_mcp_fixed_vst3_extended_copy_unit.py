"""Exact MCP-step guard and native Python verifier/publisher with mocked worker."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave

import fixed_vst3_parameter_extended as native
import vst3_copy_publish as publication
from mcp_fixed_vst3_extended_copy import ApprovedFixedVst3ExtendedCopyStore,ReadFault

SOURCE='a'*32
PRIOR='b'*32
FRAMES=24001


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def make_wav(path,bits=16,frames=FRAMES):
    samples=(i%511-255 for i in range(frames*2))
    pcm=b''.join(v.to_bytes(bits//8,'little',signed=True) for v in samples)
    with wave.open(str(path),'wb') as out:
        out.setnchannels(2);out.setsampwidth(bits//8);out.setframerate(48000);out.writeframes(pcm)


def metadata(aid,bits,frames=FRAMES):
    return {'id':aid,'filename':aid+'.wav','url':'/media/'+aid,'type':'audio','duration':round(frames/48000,6),'hasAudio':True,
            'appleEqPcmSource':{'bits':bits,'frames':frames},'nativeWavSamples':frames}


def fake_worker(payload,root,step):
    return struct.pack('<'+'f'*(native.FRAMES*2),*(value*(step+1)/4 for value in struct.unpack('<'+'f'*(native.FRAMES*2),payload)))


def fake_store_media(out,aid,name,*,media_dir,source_ext,preview_timeout,private_wav_import):
    assert source_ext=='.wav' and private_wav_import is True
    shutil.copyfile(out,media_dir/(aid+'.wav'))
    with wave.open(str(out),'rb') as w:frames=w.getnframes()
    row=metadata(aid,24,frames)
    (media_dir/(aid+'.json')).write_text(json.dumps(row))
    return {k:v for k,v in row.items() if k!='filename'}


def fake_write_json(path,row):path.write_text(json.dumps(row))


class ApprovedParameterCopyQA(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup)
        self.root=Path(d.name);self.media=self.root/'media';self.media.mkdir(mode=0o700)
        (self.root/'projects').mkdir(mode=0o700)
        self.source=self.media/(SOURCE+'.wav');make_wav(self.source)
        self.row=self.media/(SOURCE+'.json');self.row.write_text(json.dumps(metadata(SOURCE,16)))
        self.digest=sha(self.source)
        self.before={p.name:p.read_bytes() for p in self.registry_files()}
        self.server=SimpleNamespace(store_media=fake_store_media,write_json=fake_write_json)

    def store(self,step=2,digest=None,prior='-',prior_digest='-'):
        s=ApprovedFixedVst3ExtendedCopyStore(self.root,(SOURCE,digest or self.digest,step,prior,prior_digest))
        self.addCleanup(s.close)
        return s

    def registry_files(self):
        for path in self.media.iterdir():
            if path.name==publication.RETENTION_ROOT:
                self.assertTrue(path.is_dir());self.assertFalse(path.is_symlink());self.assertEqual(path.stat().st_mode&0o777,0o700)
            else:yield path

    def unchanged(self):
        self.assertEqual({p.name:p.read_bytes() for p in self.registry_files()},self.before)
        self.assertEqual(list((self.root/'projects').iterdir()),[])

    def test_exact_step_and_one_use_success_with_native_verifier(self):
        s=self.store()
        with patch.object(native,'require_enabled'),patch.object(native,'checked_artifacts'), \
             patch.object(native,'worker',side_effect=fake_worker) as worker,patch.dict('sys.modules',{'server':self.server}):
            for step in (0,1,3,True,2.0):
                with self.assertRaisesRegex(ReadFault,'NOT_APPROVED'):s.apply(SOURCE,step,None)
            with self.assertRaisesRegex(ReadFault,'NOT_APPROVED'):s.apply(PRIOR,2,None)
            with self.assertRaisesRegex(ReadFault,'NOT_APPROVED'):s.apply(SOURCE,2,PRIOR)
            self.assertEqual(worker.call_count,0);self.unchanged()
            result=s.apply(SOURCE,2,None)
            self.assertEqual(result['stepIndex'],2);self.assertTrue(result['stateVerified'])
            self.assertEqual(set(result),{'id','sourceId','frames','channels','sampleRate','bitsPerSample','strictSeatbeltRequired','stateVerified','stepIndex','replay','retention'})
            self.assertEqual(worker.call_count,2)
            with self.assertRaisesRegex(ReadFault,'APPROVAL_ALREADY_USED'):s.apply(SOURCE,2,None)
        added=set(p.name for p in self.registry_files())-set(self.before)
        self.assertEqual(added,{result['id']+'.wav',result['id']+'.json'})
        self.assertTrue(all((self.media/name).read_bytes()==raw for name,raw in self.before.items()))
        recipe=json.loads((self.media/(result['id']+'.json')).read_text())['fixedVst3Gain']
        self.assertEqual(recipe['schema'],native.SEGMENTED_SCHEMA)
        self.assertEqual(recipe['stateHex'],native.state(2).hex())
        self.assertEqual(recipe['stepIndex'],2)
        self.assertEqual(list((self.root/'projects').iterdir()),[])

    def test_bad_digest_and_worker_failure_or_changed_witness_never_publish(self):
        with patch.object(native,'require_enabled'),patch.object(native,'checked_artifacts'), \
             patch.object(native,'worker',side_effect=AssertionError('must not run wrong source')):
            with self.assertRaisesRegex(ReadFault,'DIGEST_MISMATCH'):self.store(digest='0'*64).apply(SOURCE,2,None)
        self.unchanged()
        with patch.object(native,'require_enabled'),patch.object(native,'checked_artifacts'), \
             patch.object(native,'worker',side_effect=ValueError('simulated failure')):
            with self.assertRaisesRegex(ReadFault,'PROOF_UNAVAILABLE'):self.store().apply(SOURCE,2,None)
        self.unchanged()
        # Modify only the own temporary sidecar after staging, before publication.
        def mutate(out,aid,name,**kw):
            row=fake_store_media(out,aid,name,**kw)
            os.utime(self.row,ns=(self.row.stat().st_atime_ns,self.row.stat().st_mtime_ns+1_000_000))
            return row
        server=SimpleNamespace(store_media=mutate,write_json=fake_write_json)
        with patch.object(native,'require_enabled'),patch.object(native,'checked_artifacts'), \
             patch.object(native,'worker',side_effect=fake_worker),patch.dict('sys.modules',{'server':server}):
            with self.assertRaisesRegex(ReadFault,'INPUT_CHANGED'):self.store().apply(SOURCE,2,None)
        self.unchanged()

    def test_registered_pcm_mismatch_refuses_before_publication(self):
        def altered(out,aid,name,**kw):
            row=fake_store_media(out,aid,name,**kw)
            target=kw['media_dir']/(aid+'.wav');data=bytearray(target.read_bytes())
            data[44]^=1;target.write_bytes(data)
            return row
        server=SimpleNamespace(store_media=altered,write_json=fake_write_json)
        with patch.object(native,'require_enabled'),patch.object(native,'checked_artifacts'), \
             patch.object(native,'worker',side_effect=fake_worker),patch.dict('sys.modules',{'server':server}):
            with self.assertRaisesRegex(ReadFault,'OUTPUT_INVALID'):self.store().apply(SOURCE,2,None)
        self.unchanged()

    def test_prior_requires_same_schema_step_and_exact_recipe(self):
        # Make a derived, source-bound native recipe using independent fixture
        # PCM bytes, not an executed worker.
        original=native.pcm(self.source,16,FRAMES)
        values=struct.unpack('<'+'h'*(FRAMES*2),original)
        raw=b''.join((value*192).to_bytes(3,'little',signed=True) for value in values)
        prior_file=self.media/(PRIOR+'.wav')
        with wave.open(str(prior_file),'wb') as out:
            out.setnchannels(2);out.setsampwidth(3);out.setframerate(48000);out.writeframes(raw)
        recipe=native.recipe(metadata(SOURCE,16),hashlib.sha256(original).hexdigest(),hashlib.sha256(raw).hexdigest(),2)
        prior_row=self.media/(PRIOR+'.json')
        prior_row.write_text(json.dumps(metadata(PRIOR,24)|{'fixedVst3Gain':recipe}))
        self.before={p.name:p.read_bytes() for p in self.registry_files()}
        with patch.object(native,'require_enabled'),patch.object(native,'checked_artifacts'), \
             patch.object(native,'worker',side_effect=fake_worker),patch.dict('sys.modules',{'server':self.server}):
            with self.assertRaisesRegex(ReadFault,'DIGEST_MISMATCH'):
                self.store(prior=PRIOR,prior_digest='0'*64).apply(SOURCE,2,PRIOR)
            self.unchanged()
            with self.assertRaisesRegex(ReadFault,'INPUT_INVALID'):
                self.store(step=1,prior=PRIOR,prior_digest=sha(prior_file)).apply(SOURCE,1,PRIOR)
            self.unchanged()
            prior_row.write_text(json.dumps(metadata(PRIOR,24)|{'fixedVst3Gain':recipe|{'schema':'cut-studio.fixed-vst3-gain-copy.v1'}}))
            with self.assertRaisesRegex(ReadFault,'INPUT_INVALID'):
                self.store(prior=PRIOR,prior_digest=sha(prior_file)).apply(SOURCE,2,PRIOR)
            prior_row.write_text(json.dumps(metadata(PRIOR,24)|{'fixedVst3Gain':recipe|{'outputPcmSha256':'0'*64}}))
            with self.assertRaisesRegex(ReadFault,'PROOF_UNAVAILABLE'):
                self.store(prior=PRIOR,prior_digest=sha(prior_file)).apply(SOURCE,2,PRIOR)
            prior_row.write_bytes(self.before[prior_row.name]);self.unchanged()
            result=self.store(prior=PRIOR,prior_digest=sha(prior_file)).apply(SOURCE,2,PRIOR)
        self.assertTrue(result['replay'])
        self.assertEqual((self.media/(result['id']+'.wav')).read_bytes(),prior_file.read_bytes())
        self.assertTrue(all((self.media/name).read_bytes()==value for name,value in self.before.items()))

    def test_segmented_owner_approved_whole_source_and_replay(self):
        frames=24001
        make_wav(self.source,16,frames)
        self.row.write_text(json.dumps(metadata(SOURCE,16,frames)))
        self.digest=sha(self.source);self.before={p.name:p.read_bytes() for p in self.registry_files()}
        with patch.object(native,'require_enabled'),patch.object(native,'checked_artifacts'),patch.object(native,'worker',side_effect=fake_worker) as worker,patch.dict('sys.modules',{'server':self.server}):
            result=self.store().apply(SOURCE,2,None)
            self.assertEqual(worker.call_count,2)
            self.assertEqual(result['frames'],frames);self.assertFalse(result['replay'])
            new=result['id'];out=self.media/(new+'.wav');side=json.loads((self.media/(new+'.json')).read_text())
            recipe=side['fixedVst3Gain']
            self.assertEqual(recipe['schema'],native.SEGMENTED_SCHEMA)
            self.assertEqual((recipe['workerCalls'],recipe['paddedFrames']),(2,23999))
            raw=native.pcm(self.source,16,frames)
            samples=struct.unpack('<'+'h'*(frames*2),raw)
            self.assertEqual(native.pcm(out,24,frames),b''.join((v*192).to_bytes(3,'little',signed=True) for v in samples))
            replay=self.store(prior=new,prior_digest=sha(out)).apply(SOURCE,2,new)
            self.assertEqual(worker.call_count,4);self.assertTrue(replay['replay'])
            self.assertEqual((self.media/(replay['id']+'.wav')).read_bytes(),out.read_bytes())
            self.assertTrue(all((self.media/k).read_bytes()==v for k,v in self.before.items()))
            self.assertEqual(list((self.root/'projects').iterdir()),[])
    def test_post_create_marker_collision_consumes_and_leaves_private_uncertainty(self):
        s=self.store();real_new=publication.open_new
        # Inject only the synthetic final marker race; never a user path.
        def collision(fd,name):
            if name.endswith('.json') and len(name)==37:
                existing=real_new(fd,name)
                try:os.write(existing,b'collision')
                finally:os.close(existing)
            return real_new(fd,name)
        with patch.object(native,'require_enabled'),patch.object(native,'checked_artifacts'),patch.object(native,'worker',side_effect=fake_worker),patch.dict('sys.modules',{'server':self.server}),patch.object(publication,'open_new',side_effect=collision):
            with self.assertRaisesRegex(ReadFault,publication.UNCERTAIN):s.apply(SOURCE,2,None)
            with self.assertRaisesRegex(ReadFault,'APPROVAL_ALREADY_USED'):s.apply(SOURCE,2,None)
        added={p.name:p for p in self.registry_files() if p.name not in self.before}
        self.assertEqual(len(added),2)
        self.assertEqual(next(p for n,p in added.items() if n.endswith('.json')).read_bytes(),b'collision')
        self.assertTrue(next(p for n,p in added.items() if n.endswith('.wav')).is_file())
        self.assertTrue(all((self.media/n).read_bytes()==raw for n,raw in self.before.items()))
        self.assertEqual(list((self.root/'projects').iterdir()),[])
        self.assertEqual(len(list((self.media/publication.RETENTION_ROOT).iterdir())),1)

    def test_post_create_source_change_consumes_without_marker(self):
        s=self.store();real_write=publication.HeldOutput.write
        def mutate(output,body):
            real_write(output,body)
            if output.name.endswith('.wav') and len(output.name)==36 and output.name not in (SOURCE+'.wav',PRIOR+'.wav'):
                os.utime(self.row,ns=(self.row.stat().st_atime_ns,self.row.stat().st_mtime_ns+1_000_000))
        with patch.object(native,'require_enabled'),patch.object(native,'checked_artifacts'),patch.object(native,'worker',side_effect=fake_worker),patch.dict('sys.modules',{'server':self.server}),patch.object(publication.HeldOutput,'write',mutate):
            with self.assertRaisesRegex(ReadFault,publication.UNCERTAIN):s.apply(SOURCE,2,None)
            with self.assertRaisesRegex(ReadFault,'APPROVAL_ALREADY_USED'):s.apply(SOURCE,2,None)
        added={p.name:p for p in self.registry_files() if p.name not in self.before}
        self.assertEqual(len(added),1);self.assertTrue(next(iter(added.values())).name.endswith('.wav'))
        self.assertEqual(list((self.root/'projects').iterdir()),[])
    def test_full_extended_retention_cap_does_not_limit_legacy_24k_approval(self):
        import fixed_vst3_parameter_local as legacy
        from mcp_fixed_vst3_parameter_copy import ApprovedFixedVst3ParameterCopyStore
        for _ in range(publication.RETENTION_COUNT):
            with publication.private_stage(self.media.resolve(strict=True),{'derived.wav'}) as retained:
                publication.stage_write(retained.path/'derived.wav',b'synthetic',lambda:None)
        self.assertEqual(publication.retention_status(self.media.resolve(strict=True))['status'],'limit')
        with patch.object(native,'require_enabled'),patch.object(native,'checked_artifacts'),patch.object(native,'worker',side_effect=AssertionError('extended cap must refuse before worker')):
            with self.assertRaisesRegex(ReadFault,publication.RETENTION_LIMIT):self.store().apply(SOURCE,2,None)
        self.assertEqual(len(list((self.media/publication.RETENTION_ROOT).iterdir())),publication.RETENTION_COUNT)
        # Exact established 24k lane does not consult or reserve retention.
        make_wav(self.source,16,24000)
        self.row.write_text(json.dumps(metadata(SOURCE,16,24000)))
        self.digest=sha(self.source)
        old=ApprovedFixedVst3ParameterCopyStore(self.root,(SOURCE,self.digest,2,'-','-'));self.addCleanup(old.close)
        def legacy_worker(payload,root,step):
            return struct.pack('<'+'f'*(legacy.FRAMES*2),*(v*(step+1)/4 for v in struct.unpack('<'+'f'*(legacy.FRAMES*2),payload)))
        def legacy_store(out,aid,name,*,media_dir,source_ext,preview_timeout,private_wav_import):
            shutil.copyfile(out,media_dir/(aid+'.wav'));row=metadata(aid,24,24000)
            (media_dir/(aid+'.json')).write_text(json.dumps(row));return row
        fake=SimpleNamespace(store_media=legacy_store,write_json=fake_write_json)
        with patch.object(legacy,'require_enabled'),patch.object(legacy,'checked_artifacts'),patch.object(legacy,'worker',side_effect=legacy_worker),patch.dict('sys.modules',{'server':fake}),patch.object(publication,'private_stage',side_effect=AssertionError('legacy must not consult retention')):
            result=old.apply(SOURCE,2,None)
        self.assertEqual(result['frames'],24000);self.assertNotIn('retention',result)
        row=json.loads((self.media/(result['id']+'.json')).read_text())
        self.assertEqual(row['fixedVst3Gain']['schema'],legacy.SCHEMA);self.assertNotIn('workerCalls',row['fixedVst3Gain'])
        self.assertEqual(publication.retention_status(self.media.resolve(strict=True))['count'],12)
        with patch.object(native,'require_enabled'),patch.object(native,'checked_artifacts'),patch.object(native,'worker',side_effect=AssertionError('legacy frames must refuse extended')),patch.object(publication,'private_stage',side_effect=AssertionError('legacy frames must refuse before stage')):
            with self.assertRaises(ReadFault):self.store().apply(SOURCE,2,None)
    def test_invalid_approval_and_private_root_required(self):
        for step in (True,2.0,-1,4,'2'):
            with self.assertRaisesRegex(ReadFault,'INVALID_FIXED_VST3_EXTENDED_APPROVAL'):self.store(step=step)
        os.chmod(self.media,0o755)
        with self.assertRaisesRegex(ReadFault,'ROOT_NOT_PRIVATE'):self.store()
        os.chmod(self.media,0o700);self.unchanged()


if __name__=='__main__':unittest.main()
