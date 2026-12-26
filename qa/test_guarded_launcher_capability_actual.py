"""Pure source/trace/oracle checks; never call main or child."""
import json
from types import SimpleNamespace
import unittest
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch
from qa import guarded_launcher_capability_bootstrap as boot
from qa import guarded_launcher_capability_actual as w
import offline_media_routes as routes


class WitnessPure(unittest.TestCase):
    def trace(self):
        calls=[]
        body=b'\0'*4+b'ftyp'+b'\0'*150
        def run(args,data):
            calls.append((args,data))
            return SimpleNamespace(returncode=0,stdout=body if len(calls)==5 else b'h264\naac\n' if len(calls)==6 else b'fixture',stderr=b'')
        trace=w.Trace(run)
        for i,args in enumerate(w.sequences()):trace(args,body if i==5 else None)
        return trace,calls

    def fixture_report(self):
        inventory={}
        for requirements in routes.ROUTES.values():
            for req in requirements:
                kind,name=req.split(':');inventory.setdefault(kind,set()).add(name)
        return list(routes.report_rows(inventory,smoke=True))

    def test_exact_trace_and_aggregate_oracle(self):
        trace,calls=self.trace()
        self.assertEqual(trace.count,11)
        self.assertEqual(len(calls),11)
        proof=w.report_proof(self.fixture_report(),trace)
        self.assertEqual(w.valid_proof(json.dumps(proof).encode()),proof)
        self.assertEqual(proof['listed'],16)
        self.assertFalse(proof['optionalExecutionVerified'])
        self.assertFalse(proof['cleanInstallVerified'])
        self.assertFalse(proof['redistributionRightsVerified'])

    def test_altered_command_or_unbound_media_refused(self):
        trace=w.Trace(lambda *_:self.fail('unexpected subprocess'))
        with self.assertRaises(ValueError):trace([str(w.FFMPEG),'-protocols'])
        trace.count=5;trace.media=b'fixed'
        with self.assertRaises(ValueError):trace(w.sequences()[5],b'other')

    def test_wrong_probe_or_missing_output_refused(self):
        for output in (b'vp9\naac\n',b'h264\n'):
            trace=w.Trace(lambda *_:SimpleNamespace(returncode=0,stdout=output,stderr=b''))
            trace.count=5;trace.media=b'fixed'
            with self.assertRaises(ValueError):trace(w.sequences()[5],b'fixed')
        trace=w.Trace(lambda *_:SimpleNamespace(returncode=1,stdout=b'',stderr=b''))
        with self.assertRaises(ValueError):trace(w.sequences()[0])

    def test_missing_unknown_and_optional_execution_never_promoted(self):
        trace,_=self.trace();notes=self.fixture_report()
        notes[10]=notes[10].replace('목록 확인','목록 누락')
        result=w.report_proof(notes,trace)
        self.assertEqual(result['listed'],15);self.assertEqual(result['missing'],1)
        self.assertEqual(w.valid_proof(json.dumps(result).encode()),result)
        notes[10]=notes[10].replace('실행 미검증','출력 검사 통과')
        with self.assertRaises(ValueError):w.report_proof(notes,trace)
        result['optionalExecutionVerified']=True
        with self.assertRaises(ValueError):w.valid_proof(json.dumps(result).encode())

    def test_closed_stage_prefix_and_no_raw_stderr_disclosure(self):
        def framed(names):
            return b'\n'.join(w.STAGE_PREFIX+x.encode() for x in names)
        self.assertEqual(w.CHILD_STAGES[:5],boot.BOOTSTRAP_STAGES)
        for n in range(len(w.CHILD_STAGES)+1):
            result=w.stage_diagnostic(b'private /Users/secret\n'+framed(w.CHILD_STAGES[:n]))
            self.assertEqual(result,{'sequenceValid':True,'lastChildStage':w.CHILD_STAGES[n-1] if n else None,
                                     'complete':n==len(w.CHILD_STAGES)})
        for raw in (framed(('bootstrapBoundary',)),framed(('bootstrapEntry','bootstrapEntry')),
                    framed(w.CHILD_STAGES)+b'\n'+w.STAGE_PREFIX+b'bad private detail'):
            self.assertEqual(w.stage_diagnostic(raw),{'sequenceValid':False,'lastChildStage':None,'complete':False})
        with self.assertRaises(ValueError):w.stage_diagnostic(b'x'*(w.CAP+1))
        self.assertEqual([w.exit_class(v) for v in (None,0,1,-9,True)],['unknown','zero','nonzero','signal','unknown'])

    def test_parent_phases_and_exact_command_markers(self):
        status={'parentPhase':'beforeIdle'}
        with self.assertRaises(ValueError):w.set_parent_phase(status,'spawned')
        for phase in w.PARENT_PHASES[1:]:w.set_parent_phase(status,phase)
        self.assertEqual(status['parentPhase'],'accepted')
        stages=[];count=0
        def run(args,data):
            nonlocal count
            count+=1
            return SimpleNamespace(returncode=0,stdout=(b'\0'*4+b'ftyp'+b'\0'*150 if count==5 else
                 b'h264\naac\n' if count==6 else b'fixture'),stderr=b'')
        trace=w.Trace(run,stages.append)
        for i,args in enumerate(w.sequences()):trace(args,trace.media if i==5 else None)
        self.assertEqual(stages,[f'command{i}' for i in range(11)])
        self.assertEqual(trace.count,11)
        with self.assertRaises(ValueError):trace(w.sequences()[0])
        self.assertEqual(len(stages),11)

    def test_command_no_port_network_or_user_data(self):
        self.assertEqual(w.command(w.ROOT,('a'*40,'b'*64,'c'*64))[2],'15')
        self.assertIn('(deny network*)',w.PROFILE)
        self.assertIn('(deny file-write*)',w.PROFILE)
        self.assertIn('(deny file-read* (subpath "/Users"))',w.PROFILE)
        self.assertNotIn('allow network',w.PROFILE)
        self.assertTrue(all('http' not in a and 'localhost' not in a for args in w.sequences() for a in args))
        self.assertEqual(w.environment(w.ROOT)['CUT_STUDIO_MEDIA_BIN'],str(w.FFMPEG.parent))
        self.assertEqual(set(w.EXPECTED_LABELS),set(routes.ROUTE_LABELS.values()))

    def test_captured_sources_never_use_repo_import_or_bytecode(self):
        original=list(sys.path)
        with patch.dict(sys.modules,{},clear=False):
            names=('media_toolchain','offline_media_routes','launcher_preflight','chunk_export_resource_guard','guarded_hidden_psd_browser')
            for name in names:sys.modules.pop(name,None)
            sources={}
            for file,pin in {**w.SOURCE_PINS,**w.GUARD_PINS}.items():
                sources[file]=w.checked_pin(w.ROOT/file,pin,capture=True)
            product=w.product_modules(sources)
            owner,idle=w.guard_modules(sources)
            self.assertEqual(product.__file__,str(w.ROOT/'launcher_preflight.py'))
            self.assertIs(owner.guard,sys.modules['chunk_export_resource_guard'])
            self.assertEqual(idle.__code__.co_filename,str(w.ROOT/'qa/offline_editor_execution.py'))
            self.assertEqual(sys.path,original)
            self.assertNotIn('offline_editor_execution',sys.modules)
            self.assertNotIn('offline_editor_smoke_plan',sys.modules)
            # Already-loaded even valid named module is refused; no stale reuse.
            with self.assertRaises(ValueError):w.product_modules(sources)

    def test_captured_idle_helper_exact_two_argument_binding_and_refusals(self):
        with patch.dict(sys.modules,{},clear=False):
            for name in ('chunk_export_resource_guard','guarded_hidden_psd_browser'):sys.modules.pop(name,None)
            sources={file:w.checked_pin(w.ROOT/file,pin,capture=True) for file,pin in w.GUARD_PINS.items()}
            _,idle=w.guard_modules(sources)
            self.assertEqual(idle.__globals__['need'].__code__.co_filename,str(w.ROOT/'offline_runtime_manifest.py'))
            with patch.object(w.subprocess,'check_output',return_value=b'"HIDIdleTime" = 90000000000') as run:
                w.require_idle(idle)
                run.assert_called_once_with(['/usr/sbin/ioreg','-r','-d','1','-c','IOHIDSystem'],timeout=3)
            for body in (b'"HIDIdleTime" = 89999999999',b'',b'"HIDIdleTime" = 90000000000\n"HIDIdleTime" = 90000000000',
                         b'"HIDIdleTime" = '+b'9'*21,b'x'*(256*1024)+b'"HIDIdleTime" = 90000000000'):
                with self.subTest(body=body[:60]),patch.object(w.subprocess,'check_output',return_value=body):
                    with self.assertRaisesRegex(ValueError,'^Mac user idle unavailable$'):idle()
                    with self.assertRaisesRegex(w.IdleUnavailable,'^userIdleUnavailable$'):w.require_idle(idle)
            with patch.object(w.subprocess,'check_output',side_effect=OSError('private diagnostic string')):
                with self.assertRaisesRegex(w.IdleUnavailable,'^userIdleUnavailable$'):w.require_idle(idle)

    def test_bootstrap_canonical_prefix_independent_of_stage_marker(self):
        import contextlib,io
        expected=boot.PY.parent.parent
        self.assertEqual(boot.PREFIX,expected)
        self.assertIsInstance(boot.PREFIX,Path)
        self.assertEqual(boot.STAGE_PREFIX,w.STAGE_PREFIX.decode('ascii'))
        stderr=io.StringIO()
        with contextlib.redirect_stderr(stderr):boot.child_stage('bootstrapEntry')
        self.assertEqual(stderr.getvalue(),'CUT_CAPABILITY_STAGE:bootstrapEntry\n')
        with self.assertRaises(ValueError):boot.child_stage('invalid')
        stdlib=[str(expected/'lib/python313.zip'),str(expected/'lib/python3.13'),str(expected/'lib/python3.13/lib-dynload')]
        flags=SimpleNamespace(isolated=True,no_site=True,no_user_site=True,dont_write_bytecode=True,
                              ignore_environment=True,safe_path=True,optimize=0)
        head,pin,wpin='a'*40,'b'*64,'c'*64
        # Run the exact boundary expression with mocked runtime identity;
        # capture returns inert source, Git check is mocked, no program run.
        for paths,accepted in ((stdlib,True),(stdlib+[str(boot.ROOT)],False)):
            argv=[str(boot.SELF),'--parent',head,pin,wpin,'--approve-fixed-capability-actual']
            with patch.dict(sys.modules,{},clear=False),patch.dict(boot.os.environ,{boot.MODE:'1'},clear=True),patch.object(boot.sys,'argv',argv),patch.object(boot.sys,'flags',flags),patch.object(boot.sys,'path',paths),patch.object(boot.sys,'platform','darwin'),patch.object(boot.sys,'version_info',(3,13,3)),patch.object(boot.sys,'executable',str(boot.PY)),patch.object(boot.os,'uname',return_value=SimpleNamespace(machine='arm64')),patch.object(Path,'cwd',return_value=boot.ROOT),patch.object(boot,'capture',return_value=b'pass') as capture,patch.object(boot,'clean_head') as clean:
                sys.modules.pop('site',None)
                if accepted:
                    boot.main()
                    self.assertEqual(capture.call_args_list[0].args,(boot.SELF,pin))
                    self.assertEqual(capture.call_args_list[1].args,(boot.WITNESS,wpin))
                    clean.assert_called_once_with(head)
                else:
                    with self.assertRaises(ValueError):boot.main()
                    capture.assert_not_called();clean.assert_not_called()

    def test_bootstrap_exact_clean_head_and_bound_child(self):
        head='a'*40
        result=lambda body:SimpleNamespace(returncode=0,stdout=body,stderr=b'')
        with patch.object(boot.subprocess,'run',side_effect=[result(head.encode()+b'\n'),result(b'')]) as run:
            boot.clean_head(head)
            self.assertEqual(run.call_count,2)
            self.assertIn('core.fsmonitor=false',run.call_args_list[0].args[0])
            self.assertEqual(run.call_args_list[1].args[0][-2:],['--porcelain=v1','--untracked-files=all'])
        for dirty in (b' M qa/file.py\n',b'?? stale.pyc\n'):
            with patch.object(boot.subprocess,'run',side_effect=[result(head.encode()+b'\n'),result(dirty)]):
                with self.assertRaises(ValueError):boot.clean_head(head)
        with patch.object(boot.subprocess,'run',return_value=result(b'b'*40+b'\n')):
            with self.assertRaises(ValueError):boot.clean_head(head)
        cmd=w.command(w.ROOT,(head,'b'*64,'c'*64))
        self.assertEqual(cmd[-6:],[str(w.BOOTSTRAP),'--child',head,'b'*64,'c'*64,str(w.ROOT)])
        with self.assertRaises(ValueError):w.command(w.ROOT,('bad','b'*64,'c'*64))

    def test_no_source_file_reopened_for_execution(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder).resolve()/'module.py'
            data=b'x=1\n';path.write_bytes(data)
            captured=boot.capture(path,__import__('hashlib').sha256(data).hexdigest())
            path.write_bytes(b'x=2\n')
            self.assertEqual(captured,data)
            with self.assertRaises(ValueError):boot.capture(path,__import__('hashlib').sha256(data).hexdigest())
            module_name='_fixed_capability_pure_capture'
            with patch.dict(sys.modules,{},clear=False):
                m=w.source_module({'module.py':captured},module_name,'module.py')
                self.assertEqual(m.x,1)


if __name__=='__main__':unittest.main()
