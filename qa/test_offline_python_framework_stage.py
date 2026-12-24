"""Synthetic framework source and mocked rewrite/signing commands only."""
import copy
import hashlib
import io
from contextlib import redirect_stdout
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import offline_python_framework_stage as s
from qa import test_offline_python_framework_plan as fixture


def sha(data):return hashlib.sha256(data).hexdigest()

class FrameworkStage(unittest.TestCase):
    def setUp(self):
        self.fx=fixture.FrameworkPlan();self.fx.setUp();self.addCleanup(self.fx.doCleanups)
        self.destination=self.fx.root/'stage';self.receipt_path=self.fx.root/('stage.'+s.RECEIPT);self.plan=self.fx.plan();self.calls=[];self.commands={};self.signed=set();self.failure=None
        self.source_original={name:(self.fx.version/name).read_bytes() for name in self.plan['selectedFiles']}
        self.external_original=self.fx.lib.read_bytes()

    def runner(self,args):
        self.calls.append(args);tool=Path(args[0]).name
        if tool=='xcode-select':return self.fx.runner(args)
        target=Path(args[-1]);
        if not target.is_relative_to(self.destination):return self.fx.runner(args)
        name=target.relative_to(self.destination).as_posix()
        if tool=='install_name_tool':
            if self.failure=='rewrite':raise ValueError('synthetic header space failure')
            record=next(r for r in self.plan['nativeRecords'].values() if r['destination']==name)
            commands=copy.deepcopy(record['before']);items=args[1:-1]
            while items:
                op=items.pop(0)
                if op=='-change':
                    old,new=items.pop(0),items.pop(0);commands['loads']=[[cmd,new if dep==old else dep] for cmd,dep in commands['loads']]
                elif op=='-id':commands['identity']=items.pop(0)
                elif op=='-delete_rpath':commands['rpaths'].remove(items.pop(0))
                else:self.fail('unexpected rewrite operation')
            self.commands[name]=commands;return ''
        if tool=='codesign':
            if '--verify' in args:
                self.assertIn(name,self.signed)
                if self.failure=='root-strict-fail' and name=='.':raise ValueError('mock strict root signature invalid')
                if self.failure=='root-post-receipt-fail' and name=='.' and self.receipt_path.exists():raise ValueError('mock root invalid after adjacent receipt')
                return ''
            self.assertIn('--force',args);self.assertIn('--sign',args);self.assertNotIn('--deep',args)
            if self.failure=='sign':raise ValueError('mock ad hoc sign failure')
            if name==s.APP_BUNDLE:
                self.signed.add(name);self.signed.add(s.framework.APP)
                app_main=self.destination/s.framework.APP;app_main.write_bytes(app_main.read_bytes()+b'app-signed')
                folder=self.destination/s.SIGNATURE_DIR;folder.mkdir(mode=0o755)
                if self.failure=='signature-link':(self.destination/s.SIGNATURE_FILE).symlink_to(self.fx.outside/'secret.py')
                else:(self.destination/s.SIGNATURE_FILE).write_bytes(b'mock code resources')
                if self.failure in ('signature-extra','signature-extra-and-missing'):
                    extra=folder/'unexpected';extra.write_bytes(b'not-reported-content');extra.chmod(0o600)
                if self.failure=='signature-extra-and-missing':
                    missing=self.destination/'Resources/Python.app/Contents/Info.plist';missing.unlink()
                if self.failure=='root-sign-preexisting':
                    rogue=self.destination/s.ROOT_SIGNATURE_DIR;rogue.mkdir(mode=0o700);extra=self.destination/s.ROOT_SIGNATURE_FILE;extra.write_bytes(b'not from root signer');extra.chmod(0o600)
            elif name==s.framework.LIBRARY:
                self.assertIn(s.APP_BUNDLE,self.signed)
                self.assertTrue(all(r['destination'] in self.signed for r in self.plan['nativeRecords'].values() if r['destination']!=s.framework.LIBRARY),'all nested code signed before root')
                self.signed.add(name);self.signed.add('.')
                target.write_bytes(target.read_bytes()+b'root-signed')
                if self.failure!='root-sign-missing':
                    folder=self.destination/s.ROOT_SIGNATURE_DIR;folder.mkdir(mode=0o755)
                    signature=self.destination/s.ROOT_SIGNATURE_FILE
                    if self.failure=='root-sign-link':signature.symlink_to(self.fx.outside/'secret.py')
                    else:signature.write_bytes(b'mock root resource seal')
                    if self.failure=='root-sign-extra':extra=folder/'unexpected';extra.write_bytes(b'unapproved');extra.chmod(0o600)
            else:
                self.assertNotEqual(name,s.framework.APP,'embedded app executable must be signed as bundle')
                target.write_bytes(target.read_bytes()+b'native-signed');self.signed.add(name)
            return ''
        if tool=='lipo':return 'arm64\n'
        if tool=='otool':
            commands=self.commands.get(name)
            if commands is None:commands=next(r['before'] for r in self.plan['nativeRecords'].values() if r['destination']==name)
            return fixture.listing(target,[dep for _,dep in commands['loads']],commands['rpaths'],commands['identity'])
        self.fail('unexpected copied process/tool invocation')

    def display(self,target):
        self.assertIn(target,(self.destination,self.destination/s.framework.LIBRARY))
        signature=self.destination/s.ROOT_SIGNATURE_FILE;digest=sha(signature.read_bytes())
        if self.failure=='root-slot-mismatch':digest='0'*64
        result='Format=bundle with Mach-O thin (arm64)\nSignature=adhoc\nSealed Resources version=2 rules=13 files=42\n    -3='+digest+'\n'
        if self.failure=='root-slot-missing':result=result.split('    -3=')[0]
        if self.failure=='root-envelope-tamper':signature.write_bytes(b'tampered envelope')
        if self.failure=='root-false-format':result=result.replace('bundle with Mach-O thin','Mach-O thin')
        return result

    def stage(self,approve=True):return s.stage(self.plan,self.destination,approve=approve,runner=self.runner,display_runner=self.display)

    def assert_originals(self):
        self.assertEqual({name:(self.fx.version/name).read_bytes() for name in self.source_original},self.source_original)
        self.assertEqual(self.fx.lib.read_bytes(),self.external_original)
        self.assertEqual((self.fx.outside/'secret.py').read_bytes(),b'outside private data')

    def test_private_stage_preserves_layout_and_embedded_app_signing(self):
        r=self.stage();self.assertEqual(r['status'],'private_framework_version_root_static_verified')
        self.assertEqual(r['rootFrameworkLibrary'],'Python');self.assertEqual(r['embeddedInterpreter'],s.framework.APP)
        self.assertTrue(r['adHocNativeSignaturesVerified']);self.assertTrue(r['embeddedAppSignatureVerified'])
        self.assertFalse(r['completeFrameworkBundleSignatureVerified']);self.assertFalse(r['runtimeExecuted']);self.assertFalse(r['publishingPermitted'])
        self.assertEqual(r['files'][s.SIGNATURE_FILE]['kind'],'generated-app-signature');self.assertIsNone(r['files'][s.SIGNATURE_FILE]['sourceSha256'])
        self.assertEqual(r['files'][s.framework.APP]['sourceSha256'],sha(self.source_original[s.framework.APP]))
        self.assertNotEqual(r['files'][s.framework.APP]['sha256'],r['files'][s.framework.APP]['sourceSha256'])
        self.assertEqual(r['files'][s.framework.APP]['sha256'],sha((self.destination/s.framework.APP).read_bytes()))
        self.assertEqual((self.destination/(s.framework.STDLIB+'/os.py')).read_bytes(),self.source_original[s.framework.STDLIB+'/os.py'])
        self.assertFalse((self.destination/(s.framework.STDLIB+'/site-packages')).exists())
        self.assertEqual({k for k in r['directories'] if k==s.SIGNATURE_DIR},{s.SIGNATURE_DIR})
        self.assertTrue(r['versionRootStrictSignatureVerified'])
        self.assertEqual(r['versionRootResourceEnvelopeSha256'],sha((self.destination/s.ROOT_SIGNATURE_FILE).read_bytes()))
        self.assertEqual(r['files'][s.ROOT_SIGNATURE_FILE]['kind'],'generated-version-root-signature')
        self.assertEqual(r['receiptPlacement'],'adjacent-to-signed-version-root')
        self.assertEqual(r['versionRootName'],self.destination.name);self.assertEqual(r['receiptName'],self.receipt_path.name)
        self.assertEqual(json.loads(self.receipt_path.read_text()),r)
        self.assertFalse((self.destination/s.RECEIPT).exists())
        self.assertEqual([Path(c[-1]) for c in self.calls if Path(c[0]).name=='codesign' and '--force' in c][-1],self.destination/s.framework.LIBRARY)
        self.assert_originals()
        with self.assertRaises(ValueError):self.stage()
        self.assertTrue(self.receipt_path.is_file())

    def test_approval_and_tampered_layout_refused_before_writes(self):
        with self.assertRaises(ValueError):self.stage(approve=False)
        self.assertFalse(self.destination.exists());self.calls.clear()
        plan=copy.deepcopy(self.plan);next(iter(plan['nativeRecords'].values()))['destination']='../escape'
        with self.assertRaisesRegex(ValueError,'source plan differs'):s.stage(plan,self.destination,approve=True,runner=self.runner)
        self.assertFalse(self.destination.exists());self.assert_originals()

    def test_signing_or_rewrite_failure_cleans_only_private_destination(self):
        for fault in ('rewrite','sign','signature-extra','signature-link'):
            with self.subTest(fault=fault):
                self.failure=fault;self.commands={};self.signed=set()
                with self.assertRaises(ValueError):self.stage()
                self.assertFalse(self.destination.exists());self.assert_originals()

    def test_exact_signed_inventory_mismatch_reports_only_relative_paths_and_cleans(self):
        self.failure='signature-extra-and-missing'
        with self.assertRaises(s.StageInventoryMismatch) as caught:self.stage()
        diagnostic=caught.exception.evidence
        self.assertEqual(str(caught.exception),'unexpected file generated by embedded app signing')
        self.assertEqual(diagnostic['phase'],'signed-app-inventory')
        self.assertEqual(diagnostic['differences']['unexpectedFiles'],{'count':1,'relativePaths':[s.SIGNATURE_DIR+'/unexpected'],'omittedCount':0})
        self.assertEqual(diagnostic['differences']['missingFiles'],{'count':1,'relativePaths':['Resources/Python.app/Contents/Info.plist'],'omittedCount':0})
        self.assertNotIn('not-reported-content',json.dumps(diagnostic))
        self.assertNotIn(str(self.destination),json.dumps(diagnostic))
        self.assertFalse(self.destination.exists());self.assert_originals()
        self.assertFalse(any('--verify' in c for c in self.calls),'unexpected stage must be refused, not admitted to signature verification')

    def test_root_signature_only_exact_and_verified_before_adjacent_receipt(self):
        for fault in ('root-sign-missing','root-sign-extra','root-sign-link','root-sign-preexisting','root-strict-fail',
                      'root-slot-mismatch','root-slot-missing','root-false-format','root-envelope-tamper','root-post-receipt-fail'):
            with self.subTest(fault=fault):
                self.failure=fault;self.commands={};self.signed=set()
                with self.assertRaises((ValueError,OSError)):self.stage()
                self.assertFalse(self.destination.exists());self.assertFalse(self.receipt_path.exists());self.assert_originals()

    def test_adjacent_receipt_and_existing_destination_never_overwritten(self):
        self.receipt_path.write_bytes(b'prior private receipt')
        with self.assertRaisesRegex(ValueError,'already exists'):self.stage()
        self.assertEqual(self.receipt_path.read_bytes(),b'prior private receipt');self.assertFalse(self.destination.exists())
        self.receipt_path.unlink();self.destination.mkdir(mode=0o700);sentinel=self.destination/'sentinel';sentinel.write_bytes(b'prior root')
        with self.assertRaises(FileExistsError):self.stage()
        self.assertEqual(sentinel.read_bytes(),b'prior root');self.assertFalse(self.receipt_path.exists());self.assert_originals()

    def test_diagnostic_path_redaction_caps_and_cli_exit_still_one(self):
        expected=({'Resources'},set())
        extra={f'Resources/entry{i:02d}' for i in range(20)}|{'/private/user/secret','../escape','unrecognized-root','lib/'+('x'*200),'Resources/odd name'}
        error=s.StageInventoryMismatch('signed-framework-inventory',expected,({'Resources'},extra))
        rows=error.evidence['differences']['unexpectedFiles']
        self.assertEqual(rows['count'],25);self.assertEqual(len(rows['relativePaths']),s.DIAGNOSTIC_LIMIT);self.assertEqual(rows['omittedCount'],13)
        self.assertEqual(s.diagnostic_path('/private/user/secret'),'<redacted-relative-stage-member>')
        self.assertEqual(s.diagnostic_path('../escape'),'<redacted-relative-stage-member>')
        self.assertEqual(s.diagnostic_path('Resources/odd name'),'<redacted-relative-stage-member>')
        self.assertNotIn('/private/user',json.dumps(error.evidence));self.assertNotIn('unrecognized-root',json.dumps(error.evidence))
        out=io.StringIO()
        with patch.object(s.reloc,'read_plan',return_value=self.plan),patch.object(s,'stage',side_effect=error),redirect_stdout(out):
            self.assertEqual(s.main(['/unused','0'*64,'/unused','--approve-private-framework-stage']),1)
        report=json.loads(out.getvalue());self.assertEqual(report['status'],'blocked')
        self.assertEqual(report['inventoryDiagnostic'],error.evidence);self.assertFalse(report['runtimeExecuted']);self.assertFalse(report['publishingPermitted'])

    def test_source_mutation_after_plan_refused(self):
        path=self.fx.version/(s.framework.STDLIB+'/os.py');path.write_bytes(b'changed source')
        with self.assertRaisesRegex(ValueError,'source plan differs'):self.stage()
        self.assertFalse(self.destination.exists())
        self.assertEqual(path.read_bytes(),b'changed source')

if __name__=='__main__':unittest.main()
