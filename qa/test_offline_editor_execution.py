"""Pure/mocked QA; no runtime child, copied archive extraction, or media render."""
from pathlib import Path
import json
import os
import tempfile
import unittest
from unittest.mock import Mock, patch

from qa import offline_editor_execution as p

GOOD={'outsideCPU':1,'freePercent':80,'rssMiB':1,'stageBytes':0,'maxStageFileBytes':0,
      'diskGiB':90,'outsideWorkers':False,'childNice':15}


def frames():
    streams=[{'index':0,'codec_type':'video','codec_name':'h264','pix_fmt':'yuv420p',
              'width':p.W,'height':p.H,'avg_frame_rate':'30/1','time_base':'1/15360','start_pts':0,'duration_ts':3072},
             {'index':1,'codec_type':'audio','codec_name':'aac','sample_rate':'48000','channels':2,
              'time_base':'1/48000','start_pts':0,'duration_ts':9600}]
    rows=[{'media_type':'video','stream_index':0,'best_effort_timestamp':i*512} for i in range(6)]
    rows.extend({'media_type':'audio','stream_index':1,'best_effort_timestamp':i*1024,'nb_samples':1024}
                for i in range(10))
    return {'streams':streams,'frames':rows}


class ProofTests(unittest.TestCase):
    def test_fixture_is_deterministic_owned_stills_and_ordinary_three_frame_clips(self):
        a=p.fixture();b=p.fixture()
        self.assertEqual(a,b)
        self.assertEqual(set(a),{'data/media/red.png','data/media/red.json','data/media/blue.png',
                                'data/media/blue.json','data/projects/offline-proof.cutstudio.json'})
        self.assertNotEqual(a['data/media/red.png'],a['data/media/blue.png'])
        self.assertEqual(a['data/media/red.png'][:8],b'\x89PNG\r\n\x1a\n')
        proj=json.loads(a['data/projects/offline-proof.cutstudio.json'])
        self.assertEqual([(round(c['start']*30),round(c['duration']*30)) for c in proj['clips']],[(0,3),(3,3)])
        self.assertEqual([c['kind'] for c in proj['clips']],['image','image'])

    def test_clock_accepts_declared_audio_with_bounded_padding(self):
        m=frames();self.assertEqual(p.clock_proof(p.encode_json(m)),10240)
        for field,value in [('start_pts',1),('duration_ts',9601),('sample_rate','44100')]:
            bad=frames();bad['streams'][1][field]=value
            with self.assertRaises(ValueError):p.clock_proof(p.encode_json(bad))
        for idx,field,value in [(2,'best_effort_timestamp',1300),(7,'best_effort_timestamp',1025),(9,'nb_samples',1025)]:
            bad=frames();bad['frames'][idx][field]=value
            with self.assertRaises(ValueError):p.clock_proof(p.encode_json(bad))

    def test_aac_packet_priming_contiguous_and_partial_final_access_unit(self):
        packets=[{'codec_type':'video'} for _ in range(p.FRAMES)]
        packets.append({'codec_type':'audio','pts':-1024,'dts':-1024,'duration':1024,
                        'side_data_list':[{'side_data_type':'Skip Samples','skip_samples':1024,'discard_padding':0}]})
        for i in range(10):
            pts=i*1024
            packets.append({'codec_type':'audio','pts':pts,'dts':pts,'duration':min(1024,9600-pts)})
        p.packet_audio_proof(p.encode_json({'packets':packets}))
        bad=json.loads(p.encode_json({'packets':packets}));bad['packets'][6]['side_data_list'][0]['skip_samples']=512
        with self.assertRaises(ValueError):p.packet_audio_proof(p.encode_json(bad))
        bad=json.loads(p.encode_json({'packets':packets}));bad['packets'][-1]['duration']=1024
        with self.assertRaises(ValueError):p.packet_audio_proof(p.encode_json(bad))

    def test_idle_probe_requires_exact_unambiguous_90_seconds(self):
        for raw,ok in [(b'"HIDIdleTime" = 90000000000',True),(b'"HIDIdleTime" = 89999999999',False),
                       (b'"HIDIdleTime" = 100000000000\n"HIDIdleTime" = 100000000000',False),(b'unknown',False)]:
            with patch.object(p.subprocess,'check_output',return_value=raw):
                if ok:p.fresh_idle()
                else:
                    with self.assertRaises(ValueError):p.fresh_idle()

    def test_pixel_and_audio_oracles_are_independent_and_strict(self):
        raw=(bytes((253,0,0))*p.W*p.H*3+bytes((0,0,254))*p.W*p.H*3)
        p.pixel_proof(raw)
        bad=bytearray(raw);bad[-1]=0
        with self.assertRaises(ValueError):p.pixel_proof(bad)
        with self.assertRaises(ValueError):p.pixel_proof(raw[:-1])
        p.audio_proof(bytes(10240*4),10240)
        bad=bytearray(10240*4);bad[-1]=1
        with self.assertRaises(ValueError):p.audio_proof(bad,10240)
        with self.assertRaises(ValueError):p.audio_proof(bytes(9600*4),10240)

    def test_render_report_cannot_substitute_numeric_bools_or_extra_claims(self):
        prefix=b'\n'.join(p.MARK+x.encode('ascii') for x in p.WORKER_STAGES)+b'\n'
        p.check_render(prefix+p.encode_json(p.EXPECTED_RENDER))
        with self.assertRaises(ValueError):p.check_render(prefix+p.encode_json(p.EXPECTED_RENDER|{'ordinaryRenderComplete':1}))
        with self.assertRaises(ValueError):p.check_render(prefix+p.encode_json(p.EXPECTED_RENDER|{'cleanMacVerified':True}))
        with self.assertRaises(ValueError):p.check_render(p.encode_json(p.EXPECTED_RENDER))
        with self.assertRaises(ValueError):p.check_render(prefix+p.encode_json(p.EXPECTED_RENDER)+b'\nprivate-noise')

    def test_sanitized_worker_stage_diagnostic_never_echoes_private_text(self):
        prefix=b'\n'.join(p.MARK+x.encode('ascii') for x in p.WORKER_STAGES[:4])+b'\n'
        raw=prefix+p.FAIL+b'source-import:IMPORT\n'
        evidence=p.diagnostic('ordinary-render',raw,b'Permission denied: /private/user/project')
        self.assertEqual(evidence['workerLastEnteredStage'],'source-import')
        self.assertEqual(evidence['workerFailureCode'],'IMPORT')
        self.assertEqual(evidence['stderrIndicators'],['PERMISSION_REPORTED'])
        self.assertNotIn('private',json.dumps(evidence))
        invalid=p.diagnostic('ordinary-render',prefix+p.FAIL+b'source-import:private/path',b'private stdio')
        self.assertFalse(invalid['workerSequenceValid']);self.assertIsNone(invalid['workerFailureCode'])
        self.assertEqual(invalid['stderrIndicators'],['UNCLASSIFIED_STDERR'])
        self.assertNotIn('private',json.dumps(invalid))
        startup=p.diagnostic('ordinary-render',b'',b'sandbox-exec: sandbox_apply: Operation not permitted')
        self.assertIsNone(startup['workerLastEnteredStage'])
        self.assertEqual(startup['stderrIndicators'],['SEATBELT_APPLY_REPORTED','PERMISSION_REPORTED'])
        spawn=p.diagnostic('ordinary-render',b'',b'python3.13: posix_spawn: /owned/private/Python')
        self.assertEqual(spawn['stderrIndicators'],['LAUNCHER_SPAWN_REPORTED'])
        self.assertIsNone(spawn['workerLastEnteredStage'])
        self.assertNotIn('private',json.dumps(spawn))
        oversized=p.diagnostic('ordinary-render',None,None)
        self.assertFalse(oversized['stdoutBounded']);self.assertFalse(oversized['stderrBounded'])

    def test_worker_source_compiles_without_running_and_output_oracle_is_sanitized(self):
        compile(p.WORKER,'<owned-worker-source>','exec')
        with self.assertRaises(p.ExecutionFailure) as exc:
            p.checked_oracle('output-clock',p.clock_proof,b'{"private-secret":1}')
        self.assertEqual(exc.exception.stage,'output-clock')
        self.assertEqual(str(exc.exception),'oracleRefused')
        self.assertEqual(exc.exception.stage_evidence,{'outputOracleAccepted':False})

    def test_worker_sequence_is_ordered_and_failure_is_exactly_one(self):
        self.assertFalse(p.worker_sequence(p.MARK+b'ordinary-render\n')[3])
        raw=b'\n'.join(p.MARK+x.encode('ascii') for x in p.WORKER_STAGES[:10])+b'\n'
        failed=raw+p.FAIL+b'ordinary-render:FFMPEG_FAILED\n'
        self.assertEqual(p.worker_sequence(failed)[1],'FFMPEG_FAILED')
        self.assertFalse(p.worker_sequence(failed+p.FAIL+b'ordinary-render:OTHER')[3])
        self.assertFalse(p.worker_sequence(failed+b'untrusted')[3])

    def test_combined_policy_exact_reads_and_exec_only_two_scratch_write_subpaths(self):
        root=Path('/private/tmp/proof-owned');app=root/'app';scratch=root/'scratch'
        pr=Path('/private/tmp/copied-py');fr=Path('/private/tmp/copied-media')
        py={'files':{'bin/python3.13':{},p.plan.python.framework.APP:{},'lib/python3.13/a.py':{}},
            'directories':['bin','lib','lib/python3.13','Resources','Resources/Python.app',
                           'Resources/Python.app/Contents','Resources/Python.app/Contents/MacOS']}
        ff={'files':{'bin/ffmpeg':{},'bin/ffprobe':{},'lib/d0001.dylib':{}}}
        profile=p.sandbox_profile(app,{'server.py':b''},pr,py,fr,ff,scratch,p.fixture(),[Path('/opt/homebrew')])
        self.assertIn('(deny network*)',profile);self.assertIn('(deny default)',profile)
        self.assertIn('(allow process-fork)',profile)
        execution=next(line for line in profile.splitlines() if line.startswith('(allow process-exec'))
        self.assertEqual(execution,
            '(allow process-exec (literal "/private/tmp/copied-py/Resources/Python.app/Contents/MacOS/Python") '
            '(literal "/private/tmp/copied-media/bin/ffmpeg") (literal "/private/tmp/copied-media/bin/ffprobe"))')
        self.assertNotIn('bin/python3.13',execution)
        # The pinned stub remains readable and immutable but is not executable.
        self.assertIn('(literal "/private/tmp/copied-py/bin/python3.13")',profile)
        write=next(line for line in profile.splitlines() if line.startswith('(allow file-write'))
        self.assertEqual(write,'(allow file-write* (subpath "/private/tmp/proof-owned/scratch/tmp") '
                              '(subpath "/private/tmp/proof-owned/scratch/data/exports"))')
        self.assertNotIn('(subpath "/private/tmp/proof-owned/app")',profile)
        self.assertIn('(literal "/private/tmp/proof-owned/app/server.py")',profile)
        self.assertIn('(deny file-read* process-exec (subpath "/opt/homebrew"))',profile)

    def test_verifier_policy_has_no_python_source_input_write_or_fork(self):
        owned=Path('/private/tmp/proof-owned');scratch=owned/'scratch';out=scratch/'data/exports'/p.VERIFIER_OUTPUT_NAME
        profile=p.sandbox_profile(owned/'app',{'server.py':b''},Path('/private-python'),{},
                                  Path('/private-media'),{'files':{'bin/ffmpeg':{},'bin/ffprobe':{},'lib/d0001.dylib':{}}},
                                  scratch,p.fixture(),[Path('/opt/homebrew')],verifier_output=out)
        self.assertNotIn('/private-python',profile);self.assertNotIn('/app/server.py',profile)
        self.assertNotIn('/data/media/red.png',profile)
        self.assertNotIn('(allow file-write',profile);self.assertNotIn('(allow process-fork)',profile)
        self.assertIn('(literal "/private-media/bin/ffprobe")',profile)
        self.assertIn('(literal '+json.dumps(str(out))+')',profile)
        self.assertTrue(profile.isascii())
        self.assertNotIn('\\u00b7',profile)
        self.assertNotIn('(subpath '+json.dumps(str(out.parent))+')',profile)
        with self.assertRaises(ValueError):
            p.sandbox_profile(owned/'app',{},Path('/private-python'),{},Path('/private-media'),
                              {'files':{'bin/ffmpeg':{},'bin/ffprobe':{}}},scratch,{},[Path('/opt/homebrew')],
                              verifier_output=out.parent/'offline-proof · 20261224-123456-abcdef.mp4')

    def test_private_output_rename_preserves_inode_mode_length_and_hash(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();directory=root/'data'/'exports';directory.mkdir(mode=0o700,parents=True)
            source=directory/'offline-proof · 20261224-123456-abcdef.mp4'
            source.write_bytes(b'owned synthetic proof bytes');source.chmod(0o600)
            before=p.pinned_output(source)
            out,pin=p.prepare_verifier_output(root)
            self.assertEqual(out,directory/p.VERIFIER_OUTPUT_NAME)
            self.assertEqual(pin,before);self.assertEqual(p.pinned_output(out),before)
            self.assertEqual(out.read_bytes(),b'owned synthetic proof bytes')
            self.assertEqual(list(directory.iterdir()),[out]);self.assertFalse(source.exists())

    def test_private_output_rename_refuses_existing_target_or_invalid_inventory(self):
        for scenario in ('target','wrongname','symlink','hardlink','badmode','empty'):
            with self.subTest(scenario=scenario),tempfile.TemporaryDirectory() as td:
                root=Path(td).resolve();directory=root/'data'/'exports';directory.mkdir(mode=0o700,parents=True)
                source=directory/'offline-proof · 20261224-123456-abcdef.mp4'
                if scenario=='wrongname':source=directory/'wrong-name.mp4'
                target=directory/p.VERIFIER_OUTPUT_NAME
                external=root/'other';external.write_bytes(b'untouched');external.chmod(0o600)
                if scenario=='symlink':source.symlink_to(external)
                elif scenario=='hardlink':source.hardlink_to(external)
                else:
                    source.write_bytes(b'' if scenario=='empty' else b'owned')
                    source.chmod(0o644 if scenario=='badmode' else 0o600)
                if scenario=='target':target.write_bytes(b'do not overwrite');target.chmod(0o600)
                with self.assertRaises((ValueError,OSError)):p.prepare_verifier_output(root)
                self.assertEqual(external.read_bytes(),b'untouched')
                self.assertTrue(source.exists())
                if scenario=='target':self.assertEqual(target.read_bytes(),b'do not overwrite')

    def test_recursive_inventory_counts_nested_files_and_rejects_links(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);nested=root/'a'/'b';nested.mkdir(mode=0o700,parents=True)
            (root/'a').chmod(0o700)
            (nested/'sample').write_bytes(b'abc');(nested/'sample').chmod(0o600)
            self.assertEqual(p.safe_tree(root),{'a/b/sample':3})
            (root/'link').symlink_to(nested)
            with self.assertRaises(ValueError):p.safe_tree(root)
            (root/'link').unlink()
            (root/'hard').hardlink_to(nested/'sample')
            with self.assertRaises(ValueError):p.safe_tree(root)

    def test_recursive_guard_keeps_existing_process_and_stage_limits(self):
        with patch.object(p.guard,'sample',return_value=GOOD.copy()),\
             patch.object(p.plan.media,'owned_dir'),patch.object(p,'safe_tree',return_value={'nested/file':p.guard.MAX_STAGE_FILE_BYTES+1}),\
             patch.object(Path,'iterdir',return_value=iter(())):
            with self.assertRaises(p.ownership.Blocked) as exc:p.checkpoint(Path('/x'),Path('/x/empty'),'child-active',23)
            self.assertEqual(exc.exception.evidence['violatedField'],'maxStageFileBytes')
        with patch.object(p.guard,'sample',return_value=dict(GOOD,outsideCPU=201)),\
             patch.object(p.plan.media,'owned_dir'),patch.object(p,'safe_tree',return_value={'x':1}),patch.object(Path,'iterdir',return_value=iter(())):
            with self.assertRaises(p.ownership.Blocked) as exc:p.checkpoint(Path('/x'),Path('/x/empty'),'child-active',23)
            self.assertEqual(exc.exception.evidence['violatedField'],'outsideCPU')
        with patch.object(p.guard,'sample',return_value=GOOD.copy()),\
             patch.object(p.plan.media,'owned_dir'),patch.object(p,'safe_tree',return_value={str(i):p.guard.MAX_STAGE_FILE_BYTES for i in range(7)}),\
             patch.object(Path,'iterdir',return_value=iter(())):
            with self.assertRaises(p.ownership.Blocked) as exc:p.checkpoint(Path('/x'),Path('/x/empty'),'child-active',23)
            self.assertEqual(exc.exception.evidence['violatedField'],'stageBytes')

    def test_fixed_command_has_no_installed_media_or_arbitrary_paths(self):
        app=Path('/app');scratch=Path('/scratch');pr=Path('/private-python');fr=Path('/private-media')
        args=p.commands(app,scratch,pr,fr)['ordinary-render']
        self.assertEqual(args[0],str(pr/p.plan.python.framework.APP))
        self.assertIn("Path(sys.executable)==embedded and Path(sys._base_executable)==embedded",args[5])
        self.assertNotIn("stub=pr/'bin/python3.13'",args[5])
        self.assertEqual(args[1:5],['-I','-S','-B','-c'])
        self.assertIn('server.render(project,token)',args[5])
        self.assertNotIn('/opt/homebrew',repr(args))
        with self.assertRaises(ValueError):p.commands(app,scratch,pr,fr,Path('/user/output.mp4'))
        out=scratch/'data/exports'/p.VERIFIER_OUTPUT_NAME
        cmd=p.commands(app,scratch,pr,fr,out)
        self.assertEqual(cmd['output-clock'][0],str(fr/'bin/ffprobe'))
        self.assertEqual(cmd['video-decode'][0],str(fr/'bin/ffmpeg'))
        self.assertEqual(cmd['audio-decode'][0],str(fr/'bin/ffmpeg'))
        self.assertEqual(set(cmd),{'output-clock','output-packets','video-decode','audio-decode'})
        for path in (out.parent/'offline-proof · 20261224-123456-abcdef.mp4',out.parent/'other.mp4'):
            with self.assertRaises(ValueError):p.commands(app,scratch,pr,fr,path)


    def test_combined_report_requires_exact_pending_metadata_status(self):
        base={'status':'bound_metadata_preflight_only','exactRuntimeBytesChecked':True,
              **{k:False for k in (*p.plan.FLAGS,'runtimeExecuted','editorExecuted','executionReady',
                                     'sourceExtractionPerformed','staticSignatureRechecked')}}
        p.same_report(base,base.copy())
        with self.assertRaises(ValueError):p.same_report(base,base|{'executionReady':True})
        invalid=base|{'executionReady':True}
        with self.assertRaises(ValueError):p.same_report(invalid,invalid.copy())

    def test_unapproved_execution_never_loads_metadata_or_launches(self):
        with patch.object(p,'eligible') as eligible,patch.object(p.subprocess,'Popen') as launch:
            with self.assertRaises(ValueError):p.execute({},'/unapproved','x',approve=False)
        eligible.assert_not_called();launch.assert_not_called()

    def test_initial_execute_guard_keeps_evidence_and_removes_only_owned_tree(self):
        block=p.ownership.Blocked('before-start','outsideCPU',dict(GOOD,outsideCPU=201))
        with tempfile.TemporaryDirectory() as td:
            parent=Path(td).resolve();owned=parent/'owned';owned.mkdir(mode=0o700)
            neighbor=parent/'unrelated';neighbor.write_bytes(b'untouched')
            with patch.object(p.sys,'platform','darwin'),patch.object(p.os,'uname',return_value=Mock(machine='arm64')),\
                 patch.dict(p.os.environ,{p.MODE:'1'}),patch.object(Path,'is_file',return_value=True),\
                 patch.object(p,'eligible',return_value={}),patch.object(p.tempfile,'mkdtemp',return_value=str(owned)),\
                 patch.object(p,'checkpoint',side_effect=block),patch.object(p,'recheck_static') as static,\
                 patch.object(p.subprocess,'Popen') as launch:
                with self.assertRaises(p.ExecutionFailure) as caught:p.execute({},'ignored','pin',approve=True)
            exc=caught.exception
            self.assertEqual(exc.stage,'initial-resource-guard');self.assertEqual(str(exc),'guardBlocked')
            self.assertEqual(exc.guard_evidence['violatedField'],'outsideCPU');self.assertTrue(exc.cleanup)
            self.assertFalse(owned.exists());self.assertEqual(neighbor.read_bytes(),b'untouched')
            static.assert_not_called();launch.assert_not_called()

    def test_bound_eligibility_has_fixed_pin_recompute_equality_stages(self):
        for final in (False,True):
            prefix='final' if final else 'initial'
            for step in ('combined-pin','plan-recompute','combined-equality'):
                with self.subTest(final=final,step=step),\
                     patch.object(p.plan,'pinned',return_value=b'{}') as pin,\
                     patch.object(p.plan,'plan',return_value={}) as plan,\
                     patch.object(p,'same_report') as equal:
                    dict(zip(('combined-pin','plan-recompute','combined-equality'),(pin,plan,equal)))[step].side_effect=ValueError('private raw text')
                    with self.assertRaises(p.ExecutionFailure) as caught:p.eligible({},'unused','x',final=final)
                    self.assertEqual(caught.exception.stage,prefix+'-'+step)
                    self.assertEqual(caught.exception.stage_evidence,{'outerFailureClass':'VALIDATION'})
                    self.assertNotIn('private raw text',str(caught.exception))

    def test_outer_failure_classes_no_private_payload(self):
        for exc,code in ((PermissionError('private'),'PERMISSION'),(FileNotFoundError('private'),'NOT_FOUND'),
                         (OSError('private'),'OS_ERROR'),(p.zipfile.BadZipFile('private'),'ZIP'),
                         (p.subprocess.TimeoutExpired('private',1),'SUBPROCESS'),(RecursionError('private'),'RECURSION'),
                         (ArithmeticError('private'),'ARITHMETIC'),(KeyError('private'),'KEY'),(TypeError('private'),'TYPE'),
                         (ValueError('private'),'VALIDATION'),(RuntimeError('private'),'RUNTIME')):
            failure=p.outer_failure('source-archive',exc)
            self.assertEqual(failure.stage_evidence,{'outerFailureClass':code})
            self.assertEqual(str(failure),'outerRefused')
            self.assertNotIn('private',json.dumps(failure.stage_evidence))
        with self.assertRaises(ValueError):p.outer_failure('private-stage',ValueError('private'))

    def test_outer_cleanup_failure_overrides_initial_refusal(self):
        with tempfile.TemporaryDirectory() as td:
            parent=Path(td).resolve();owned=parent/'owned';owned.mkdir(mode=0o700)
            with patch.object(p.sys,'platform','darwin'),patch.object(p.os,'uname',return_value=Mock(machine='arm64')),\
                 patch.dict(p.os.environ,{p.MODE:'1'}),patch.object(Path,'is_file',return_value=True),\
                 patch.object(p,'eligible',return_value={}),patch.object(p.tempfile,'mkdtemp',return_value=str(owned)),\
                 patch.object(p,'checkpoint',side_effect=ValueError('source-stage private')),\
                 patch.object(p.shutil,'rmtree',side_effect=OSError('cleanup private')),\
                 patch.object(p.subprocess,'Popen') as launch:
                with self.assertRaises(p.ExecutionFailure) as caught:p.execute({},'ignored','pin',approve=True)
            self.assertEqual(caught.exception.stage,'owned-cleanup');self.assertFalse(caught.exception.cleanup)
            self.assertEqual(str(caught.exception),'ownedCleanupUnverified');self.assertTrue(owned.exists())
            launch.assert_not_called()

    def test_guarded_stage_denial_reaps_exact_owned_group_and_no_output_accepted(self):
        proc=Mock(pid=5000,returncode=None)
        group=Mock()
        group.observe.return_value=([],[])
        block=p.ownership.Blocked('child-active','outsideCPU',dict(GOOD,outsideCPU=201))
        with tempfile.TemporaryDirectory() as td,patch.object(p,'checkpoint',side_effect=[None,block]),\
             patch.object(p.subprocess,'Popen',return_value=proc) as launch,\
             patch.object(p.ownership,'OwnedGroup',return_value=group),\
             patch.object(p.os,'getpgid',return_value=5000),patch.object(p.os,'getsid',return_value=5000),\
             patch.object(p.ownership,'processes',return_value=[]),patch.object(p.ownership,'peek_exit',return_value=None),\
             patch.object(p.ownership,'cleanup',return_value=True) as clean,\
             patch.object(p.ownership,'marker_absent',return_value=True):
            root=Path(td).resolve()
            with self.assertRaises(p.ExecutionFailure) as exc:
                p.guarded_run('ordinary-render',['fixed','/private-media'],root/'policy',root,root/'empty',root/'scratch',100)
            self.assertTrue(launch.call_args.kwargs['start_new_session'])
            self.assertEqual(launch.call_args.kwargs['env']['CUT_STUDIO_MEDIA_BIN'],'/private-media/bin')
            self.assertTrue(exc.exception.cleanup)
            self.assertEqual(exc.exception.guard_evidence['violatedField'],'outsideCPU')
            clean.assert_called_once_with(proc,group)

    def test_failed_child_reports_only_owned_bounded_markers_after_cleanup(self):
        proc=Mock(pid=5000,returncode=1);group=Mock()
        prefix=b'\n'.join(p.MARK+x.encode('ascii') for x in p.WORKER_STAGES[:4])+b'\n'
        def launch(*args,**kwargs):
            kwargs['stdout'].write(prefix+p.FAIL+b'source-import:IMPORT\n');kwargs['stdout'].flush()
            kwargs['stderr'].write(b'Permission denied: /private/private-source');kwargs['stderr'].flush()
            return proc
        with tempfile.TemporaryDirectory() as td,patch.object(p,'checkpoint'),\
             patch.object(p.subprocess,'Popen',side_effect=launch),patch.object(p.ownership,'OwnedGroup',return_value=group),\
             patch.object(p.os,'getpgid',return_value=5000),patch.object(p.os,'getsid',return_value=5000),\
             patch.object(p.ownership,'processes',return_value=[]),patch.object(p.ownership,'peek_exit',return_value=1),\
             patch.object(p.ownership,'cleanup',return_value=True),patch.object(p.ownership,'marker_absent',return_value=True):
            root=Path(td).resolve()
            with self.assertRaises(p.ExecutionFailure) as exc:
                p.guarded_run('ordinary-render',['fixed','/private-media'],root/'policy',root,root/'empty',root/'scratch',100)
            self.assertTrue(exc.exception.cleanup)
            self.assertEqual(exc.exception.stage_evidence['workerLastEnteredStage'],'source-import')
            self.assertEqual(exc.exception.stage_evidence['workerFailureCode'],'IMPORT')
            self.assertNotIn('private-source',json.dumps(exc.exception.stage_evidence))

    def test_unverified_cleanup_fails_closed_even_if_child_completed(self):
        proc=Mock(pid=5000,returncode=0);group=Mock();group.empty.return_value=True
        with tempfile.TemporaryDirectory() as td,patch.object(p,'checkpoint'),\
             patch.object(p.subprocess,'Popen',return_value=proc),patch.object(p.ownership,'OwnedGroup',return_value=group),\
             patch.object(p.os,'getpgid',return_value=5000),patch.object(p.os,'getsid',return_value=5000),\
             patch.object(p.ownership,'processes',return_value=[]),patch.object(p.ownership,'peek_exit',return_value=0),\
             patch.object(p.ownership,'cleanup',return_value=False):
            root=Path(td).resolve()
            with self.assertRaises(p.ExecutionFailure) as exc:
                p.guarded_run('ordinary-render',['fixed','/private-media'],root/'policy',root,root/'empty',root/'scratch',100)
            self.assertFalse(exc.exception.cleanup)
            self.assertEqual(str(exc.exception),'ownedCleanupUnverified')

    def test_before_start_guard_never_launches(self):
        block=p.ownership.Blocked('before-start','outsideCPU',dict(GOOD,outsideCPU=201))
        with patch.object(p,'checkpoint',side_effect=block),patch.object(p.subprocess,'Popen') as launch:
            with self.assertRaises(p.ExecutionFailure) as exc:
                p.guarded_run('ordinary-render',['fixed'],Path('/no'),Path('/no'),Path('/no'),Path('/no'),100)
        launch.assert_not_called();self.assertEqual(exc.exception.guard_evidence['violatedField'],'outsideCPU')


if __name__=='__main__':unittest.main()
