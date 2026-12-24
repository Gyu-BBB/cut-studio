"""Pure/mocked long final route; no real media children, large files or samples."""
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from qa import long_chunk_plan as q
from qa import long_chunk_store as storage
from qa import long_chunk_worker as worker
from qa import long_final_assembly as a
from qa import long_final_guard as g
import chunk_export_resource_guard as short
from qa.test_long_chunk_plan import make_plan,record,observation


def state():
    p=make_plan();ledger=q.Ledger(p.binding,tuple(record(p,i) for i in range(600)))
    return p,ledger,a.assembly_plan(p,ledger,q.digest(q.encode(p,ledger)))


def store_fixture(parent,p,ledger,assembly):
    store=object.__new__(storage.Store)
    store.parent=parent;store.plan=p;store.anchor=assembly.state_sha256
    store._state=lambda:ledger
    store.snapshot=lambda:(ledger,frozenset())
    store._unchanged=lambda:None
    return store


class Guard(unittest.TestCase):
    def sample(self,files=None,**changes):
        files=files or {}
        return {'outsideCPU':50,'freePercent':70,'rssMiB':1000,'outsideWorkers':False,
                'childNice':15,'diskGiB':10,'stageBytes':sum(files.values()),
                'maxStageFileBytes':max(files.values(),default=0)}|changes
    def test_limits_preserve_short_cpu_memory_and_full_output(self):
        files={'continuous.f32':g.PCM_BYTES,'final.mp4':q.MAX_TOTAL_BYTES}
        for starting in (True,False):
            idle=90 if starting else 15
            g.enforce(self.sample(files),idle,files,starting)
            for k,bad in (('outsideCPU',186 if starting else 201),('freePercent',64 if starting else 44),
                          ('rssMiB',short.MAX_RSS_MIB+1),('outsideWorkers',True),('diskGiB',1.999)):
                with self.subTest(k=k,starting=starting),self.assertRaisesRegex(ValueError,g.ERROR):
                    g.enforce(self.sample(files,**{k:bad}),idle,files,starting)
            with self.assertRaises(ValueError):g.enforce(self.sample(files),idle-1,files,starting)
        with self.assertRaises(ValueError):g.enforce(self.sample(files,childNice=11),15,files,False)
        for name,cap in g.FILE_CAPS.items():
            larger={name:cap+1}
            with self.assertRaises(ValueError):g.enforce(self.sample(larger),90,larger,True)
        with self.assertRaises(ValueError):g.enforce(self.sample({'unknown.mp4':1}),90,{'unknown.mp4':1},True)

    def test_active_writer_adjacent_bounded_samples(self):
        files={'final.mp4':1024}
        # Both adjacent size observations are bounded; active growth is normal.
        g.enforce(self.sample({'final.mp4':512}),15,files,False,stdout_bytes=512,cap=1024)
        with self.assertRaises(ValueError):g.enforce(self.sample({'final.mp4':512}),90,files,True)
        with self.assertRaises(ValueError):g.enforce(self.sample(files),15,files,False,stdout_bytes=1025,cap=1024)
        with self.assertRaises(ValueError):g.enforce(self.sample(files),15,files,False,stderr_bytes=g.STDERR_CAP+1)

    def test_unknown_files_and_no_spawn_on_denial(self):
        with tempfile.TemporaryDirectory() as t:
            stage=Path(t);stage.chmod(0o700)
            (stage/'unexpected').write_bytes(b'x')
            with self.assertRaises(ValueError):g.inventory(stage)
        with patch.object(g,'check',side_effect=ValueError(g.ERROR)),patch.object(g.subprocess,'Popen') as pop:
            with self.assertRaisesRegex(ValueError,g.ERROR):g.checked_run(['never'],Path('/never'),1,1024)
            pop.assert_not_called()


class Assembly(unittest.TestCase):
    def test_exact_complete_manifest_and_fixed_copy_commands(self):
        p,ledger,assembly=state();raw=assembly.manifest()
        lines=raw.decode().splitlines()
        self.assertEqual(len(lines),1+600*4)
        self.assertEqual(lines[0],'ffconcat version 1.0')
        self.assertEqual(lines[1],"file '../qa03-long-checkpoint-v1/part000.mp4'")
        self.assertEqual(lines[-4],"file '../qa03-long-checkpoint-v1/part599.mp4'")
        self.assertEqual(sum(line=='option enable_drefs 0' for line in lines),600)
        self.assertLess(len(raw),g.MANIFEST_CAP)
        with self.assertRaisesRegex(ValueError,'QA03_FINAL_STATE_CHANGED'):
            a.assembly_plan(p,q.initial(p),q.digest(q.encode(p,q.initial(p))))
        with self.assertRaises(ValueError):a.assembly_plan(p,ledger,'0'*64)
        stage=Path('/isolated/stage')
        mux=a.mux_command(stage)
        self.assertEqual(mux[mux.index('-c')+1],'copy')
        self.assertNotIn('hevc_videotoolbox',mux);self.assertNotIn('-vf',mux)
        self.assertEqual(mux[mux.index('-safe')+1],'0')
        self.assertEqual(mux[mux.index('-fs')+1],str(q.MAX_TOTAL_BYTES))
        self.assertEqual([mux[i+1] for i,x in enumerate(mux) if x=='-i'],
                         [str(stage/a.MANIFEST),str(stage/a.AUDIO)])
        ac=a.continuous_aac_command(stage)
        self.assertEqual(ac[ac.index('-t')+1],'600');self.assertEqual(ac[ac.index('-c:a')+1],'aac')
        self.assertIn('alimiter=limit=.97:latency=1',ac[ac.index('-filter_complex')+1])
        src=a.source_pcm_command(Path('/stage/source.mp4'))
        self.assertIn('atrim=end_sample=576000',src[src.index('-af')+1])
        self.assertEqual(src[src.index('-c:a')+1],'pcm_f32le')

    def test_audio_span_order_and_exact_sample_offsets(self):
        p,ledger,assembly=state()
        spans=[a.AudioSpan(i,s.body_sha256,s.metadata_sha256,i*576000,576000,'1'*64)
               for i,s in enumerate(p.sources)]
        r=a.audio_receipt(p,assembly,spans,'2'*64)
        self.assertEqual((r['samples'],r['bytes']),(28800000,230400000))
        self.assertEqual(r['spans'][-1][3]+r['spans'][-1][4],q.TOTAL_SAMPLES)
        self.assertFalse(r['nativeContinuousParityVerified'])
        for bad in (spans[:-1],list(reversed(spans)),spans[:-1]+[replace(spans[-1],samples=575999)],
                    spans[:-1]+[replace(spans[-1],source_sha256='f'*64)]):
            with self.assertRaises(ValueError):a.audio_receipt(p,assembly,bad,'2'*64)
        with self.assertRaises(ValueError):
            a.check_piece(p,a.AudioPiece(spans[0],b'tiny-not-PCM'),0)

    def test_mocked_one_source_pcm_piece_not_50_sources(self):
        p,ledger,assembly=state()
        body=bytes(a.SOURCE_PCM_BYTES)  # bounded mock bytes in RAM only
        s=p.sources[17];source=worker.BoundSource(p.revision,s.metadata_sha256,s.body_sha256,b'tiny-source')
        with tempfile.TemporaryDirectory() as t:
            store=store_fixture(Path(t),p,ledger,assembly)
            with patch.object(a,'enabled'),patch.object(short,'sample',return_value={}),patch.object(short,'enforce'),\
                 patch.object(worker,'_config',return_value=p.config_sha256),\
                 patch.object(worker,'_bound_source',return_value=source) as read,patch.object(worker,'_stage_write'),\
                 patch.object(worker,'_probe'),patch.object(worker,'_verify_source'),\
                 patch.object(worker,'_stage_read',return_value=source.body),\
                 patch.object(short,'checked_run',return_value=body) as child:
                piece=a.prepare_audio_piece(store,assembly,17)
                self.assertEqual(piece.span.start_sample,17*576000)
                a.check_piece(p,piece,17)
                self.assertEqual([call.args[1] for call in read.call_args_list],[17*12,17*12])
                child.assert_called_once()
                self.assertEqual(child.call_args.args[3],a.SOURCE_PCM_BYTES)

    def test_incomplete_ledger_refuses_stage_creation(self):
        p,_,assembly=state()
        with tempfile.TemporaryDirectory() as t:
            parent=Path(t);store=store_fixture(parent,p,q.initial(p),assembly)
            with patch.object(a,'enabled'):
                with self.assertRaises(ValueError):a.create_stage(store,assembly.state_sha256)
            self.assertFalse((parent/a.STAGE).exists())

    def test_mux_candidate_explicitly_not_final_acceptance(self):
        p,ledger,assembly=state()
        with tempfile.TemporaryDirectory() as t:
            stage=Path(t);store=store_fixture(stage,p,ledger,assembly)
            audio={'codec_type':'audio','codec_name':'aac','profile':'LC','sample_rate':'48000','channel_layout':'stereo',
                   'channels':2,'time_base':'1/48000','start_pts':0,'duration_ts':q.TOTAL_SAMPLES}
            v=dict(zip(q.STREAM_FIELDS,ledger.records[0].stream))|{'codec_type':'video','nb_frames':'18000'}
            with patch.object(a,'enabled'),patch.object(a,'_stage',return_value=stage),patch.object(g,'check'),\
                 patch.object(g,'inventory',return_value={a.MANIFEST:1,a.PCM:1,'audio-receipt.json':1}),\
                 patch.object(a,'_manifest_matches'),patch.object(a,'_checked_audio_receipt',return_value={'pin':'mock'}),\
                 patch.object(a,'_recheck_sources') as sources,patch.object(a,'_hash_file',return_value=(123,'a'*64)),\
                 patch.object(a,'_probe_streams',side_effect=[[audio],[v,audio]]),\
                 patch.object(a,'_pcm_digest',return_value=(q.TOTAL_SAMPLES+384,'1'*64)),\
                 patch.object(g,'checked_run',return_value=b'') as commands:
                r=a.mux_candidate(store,assembly,'f'*64)
                self.assertEqual(commands.call_count,2)
                self.assertEqual(sources.call_count,2)
                self.assertTrue(r['streamCopyAudioMatchedOwnContinuousAAC'])
                self.assertFalse(r['nativeContinuousParityVerified'])
                self.assertFalse(r['allVideoWindowsVerified'])
                self.assertFalse(r['finalAccepted'])
            with patch.object(a,'enabled'),patch.object(a,'_stage',return_value=stage),patch.object(g,'check'),\
                 patch.object(g,'inventory',return_value={a.MANIFEST:1,a.PCM:1,'audio-receipt.json':1}),\
                 patch.object(a,'_manifest_matches'),patch.object(a,'_checked_audio_receipt',return_value={}),\
                 patch.object(a,'_recheck_sources'),patch.object(a,'_hash_file',return_value=(123,'a'*64)),\
                 patch.object(a,'_probe_streams',side_effect=[[audio],[v,audio]]),\
                 patch.object(a,'_pcm_digest',side_effect=[(q.TOTAL_SAMPLES,'1'*64),(q.TOTAL_SAMPLES,'2'*64)]),\
                 patch.object(g,'checked_run',return_value=b''):
                with self.assertRaisesRegex(ValueError,'QA03_AUDIO_MISMATCH'):a.mux_candidate(store,assembly,'f'*64)

    def test_final_observation_contract_requires_native_reference_and_all_windows(self):
        p,ledger,assembly=state()
        candidate={'binding':p.binding,'stateSha256':assembly.state_sha256,'executorSha256':assembly.executor_sha256,
                   'size':123,'sha256':'a'*64,'outputPcmSha256':'1'*64,'decodedAudioSamples':q.TOTAL_SAMPLES,
                   'finalAccepted':False}
        summary={'size':123,'sha256':'a'*64,'videoFrames':18000,'videoPackets':18000,'streamCount':2,
                 'audioCodec':'aac','audioSampleRate':'48000','audioChannels':2,'audioTimeBase':'1/48000',
                 'declaredAudioSamples':q.TOTAL_SAMPLES,'decodedAudioSamples':q.TOTAL_SAMPLES,
                 'referenceDecodedAudioSamples':q.TOTAL_SAMPLES,'outputPcmSha256':'1'*64,'referencePcmSha256':'1'*64}
        def windows(n=600):
            for i in range(n):yield (i,*observation(i*30))
        native=a.NativeReferenceObservation(p.binding,p.revision,assembly.state_sha256,
                   'independent-native-continuous-output',q.TOTAL_SAMPLES,'1'*64)
        with self.assertRaisesRegex(ValueError,'QA03_NATIVE_REFERENCE_REQUIRED'):
            a.validate_final_candidate(p,assembly,candidate,candidate,summary,windows())
        r=a.validate_final_candidate(p,assembly,candidate,native,summary,windows())
        self.assertTrue(r['suppliedObservationsValid'])
        self.assertFalse(r['independentMediaVerificationPerformed'])
        with self.assertRaisesRegex(ValueError,'QA03_AUDIO_MISMATCH'):
            a.validate_final_candidate(p,assembly,candidate,replace(native,pcm_sha256='2'*64),summary|{'referencePcmSha256':'2'*64},windows())
        with self.assertRaisesRegex(ValueError,'QA03_FINAL_WINDOW_SET_CHANGED'):
            a.validate_final_candidate(p,assembly,candidate,native,summary,windows(599))


if __name__=='__main__':unittest.main()
