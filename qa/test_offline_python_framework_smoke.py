"""Source-only fixture tests; never execute a copied interpreter."""
import copy
import hashlib
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import offline_python_framework_smoke as s
from qa import test_offline_python_framework_stage as fixture


class Smoke(unittest.TestCase):
    def setUp(self):
        self.fx=fixture.FrameworkStage();self.fx.setUp();self.addCleanup(self.fx.doCleanups)
        self.receipt=self.fx.stage()
        self.root=self.fx.destination;self.plan_path=self.fx.fx.root/'smoke-plan.json'
        self.plan_path.write_text(json.dumps(self.fx.plan));self.plan_path.chmod(0o600)
        self.plan_pin=hashlib.sha256(self.plan_path.read_bytes()).hexdigest()
        self.receipt_pin=hashlib.sha256(self.fx.receipt_path.read_bytes()).hexdigest()

    def verify(self):
        return s.verify_static(self.root,self.plan_path,self.plan_pin,self.receipt_pin,self.fx.runner,self.fx.display)

    def test_unapproved_execution_refused_before_paths(self):
        with patch.object(s,'verify_static',side_effect=AssertionError('no verification allowed')):
            with self.assertRaises(ValueError):s.smoke('/unused','/unused','0'*64,'0'*64,[],approve=False)

    def test_static_exact_pins_strict_and_no_execution(self):
        with patch.object(s.subprocess,'Popen',side_effect=AssertionError('copied interpreter execution forbidden')):
            plan,receipt=self.verify()
        self.assertEqual(plan,self.fx.plan);self.assertEqual(receipt,self.receipt)
        self.assertIn(['/usr/bin/codesign','--verify','--strict',str(self.root)],self.fx.calls)
        self.assertIn(['/usr/bin/codesign','--verify','--strict',str(self.root/s.framework.LIBRARY)],self.fx.calls)
        self.assertIn(['/usr/bin/codesign','--verify','--strict',str(self.root/s.stage.APP_BUNDLE)],self.fx.calls)
        self.assertFalse(receipt['runtimeExecuted'])

    def test_receipt_pin_and_data_tamper(self):
        with self.assertRaises(ValueError):
            s.load_pins(self.root,self.plan_path,self.plan_pin,'0'*64)
        p=self.root/s.framework.STDLIB/'os.py';p.write_bytes(b'changed')
        with self.assertRaises(ValueError):self.verify()

    def test_extra_file_and_strict_root_failure(self):
        p=self.root/'unexpected';p.write_bytes(b'x');p.chmod(0o600)
        with self.assertRaises(ValueError):self.verify()
        p.unlink();self.fx.failure='root-strict-fail'
        with self.assertRaises(ValueError):self.verify()

    def test_root_signature_slot_and_receipt_link_denied(self):
        self.fx.failure='root-slot-mismatch'
        with self.assertRaises(ValueError):self.verify()
        self.fx.failure=None
        original=self.fx.receipt_path;copy_path=original.with_suffix('.copy')
        original.rename(copy_path);original.symlink_to(copy_path)
        with self.assertRaises(ValueError):self.verify()

    def test_profile_exact_exec_and_default_deny(self):
        policy=s.profile(self.root,self.receipt,self.fx.fx.root/'scratch',[Path('/opt/homebrew')])
        self.assertIn('(deny default)',policy);self.assertIn('(deny network*)',policy);self.assertIn('(deny file-write*)',policy)
        exec_line=next(line for line in policy.splitlines() if line.startswith('(allow process-exec '))
        self.assertEqual(exec_line,'(allow process-exec '+' '.join('(literal '+json.dumps(str(self.root/name))+')' for name in s.EXECUTABLES)+')')
        self.assertNotIn('(subpath "'+str(self.root)+'")',policy)
        self.assertIn('(deny file-read* process-exec (subpath "/opt/homebrew"))',policy)
        self.assertNotIn('(allow file-write',policy);self.assertNotIn('(allow network',policy)
        self.assertNotIn(str(self.fx.receipt_path),policy)
        self.assertNotIn(str(self.fx.fx.version/s.framework.STUB),policy)

    def test_report_requires_exact_native_paths_and_denial(self):
        # Synthetic report schema, not proof of an actual import.
        receipt=copy.deepcopy(self.receipt);plan=copy.deepcopy(self.fx.plan)
        origins={name:'frozen' for name in s.MODULES}
        for name in s.NATIVE_MODULES:
            path=s.DYNLOAD+'/'+name+'.cpython-313-darwin.so';origins[name]=path
            receipt['files'][path]={'kind':'mach-o'};plan['explicitNativeModules'].append(path)
        report={'version':[3,13,3],'origins':origins,'executable':s.framework.STUB,'baseExecutable':s.framework.APP,
                **{k:True for k in ('prefixesPrivate','isolatedPath','unrelatedReadDenied','writeDenied','ownedLoopbackDenied','inMemoryChecks')}}
        self.assertEqual(s.verify_report(json.dumps(report),receipt,plan),report)
        for key in ('ownedLoopbackDenied','writeDenied','isolatedPath','prefixesPrivate'):
            modified=copy.deepcopy(report);modified[key]=False
            with self.assertRaises(ValueError):s.verify_report(json.dumps(modified),receipt,plan)
        for origin in ('built-in','/opt/homebrew/lib/_ssl.so',origins['_hashlib']):
            modified=copy.deepcopy(report);modified['origins']['_ssl']=origin
            with self.assertRaises(ValueError):s.verify_report(json.dumps(modified),receipt,plan)

    def test_guard_refusal_no_child(self):
        sample={'outsideCPU':999,'freePercent':80,'rssMiB':0,'outsideWorkers':False,'childNice':None,'diskGiB':30,'stageBytes':0,'maxStageFileBytes':0}
        with patch.object(s.guard,'sample',return_value=sample),patch.object(s.subprocess,'Popen',side_effect=AssertionError('no child allowed')):
            with self.assertRaises(s.SmokeGuardBlocked) as caught:
                s.guarded_python(self.root,self.receipt,self.fx.fx.root,Path('/unused'),s.framework.STUB,Path('/unused'),Path('/unused'),1234)
        self.assertEqual(caught.exception.evidence['stage'],'python-stub')
        self.assertEqual(caught.exception.evidence['violatedField'],'outsideCPU')
        self.assertEqual(caught.exception.evidence['phase'],'before-start')

if __name__=='__main__':unittest.main()
