"""Synthetic framework source and mocked rewrite/signing commands only."""
import copy
import hashlib
import json
from pathlib import Path
import unittest
import offline_python_framework_stage as s
from qa import test_offline_python_framework_plan as fixture


def sha(data):return hashlib.sha256(data).hexdigest()

class FrameworkStage(unittest.TestCase):
    def setUp(self):
        self.fx=fixture.FrameworkPlan();self.fx.setUp();self.addCleanup(self.fx.doCleanups)
        self.destination=self.fx.root/'stage';self.plan=self.fx.plan();self.calls=[];self.commands={};self.signed=set();self.failure=None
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
                self.assertIn(name,self.signed);return ''
            self.assertIn('--force',args);self.assertIn('--sign',args);self.assertNotIn('--deep',args)
            if self.failure=='sign':raise ValueError('mock ad hoc sign failure')
            if name==s.APP_BUNDLE:
                self.signed.add(name);self.signed.add(s.framework.APP)
                app_main=self.destination/s.framework.APP;app_main.write_bytes(app_main.read_bytes()+b'app-signed')
                folder=self.destination/s.SIGNATURE_DIR;folder.mkdir(mode=0o755)
                if self.failure=='signature-link':(self.destination/s.SIGNATURE_FILE).symlink_to(self.fx.outside/'secret.py')
                else:(self.destination/s.SIGNATURE_FILE).write_bytes(b'mock code resources')
                if self.failure=='signature-extra':(folder/'unexpected').write_bytes(b'unapproved')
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

    def stage(self,approve=True):return s.stage(self.plan,self.destination,approve=approve,runner=self.runner)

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
        self.assertEqual(json.loads((self.destination/s.RECEIPT).read_text()),r)
        self.assert_originals()
        with self.assertRaises(FileExistsError):self.stage()
        self.assertTrue((self.destination/s.RECEIPT).is_file())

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

    def test_source_mutation_after_plan_refused(self):
        path=self.fx.version/(s.framework.STDLIB+'/os.py');path.write_bytes(b'changed source')
        with self.assertRaisesRegex(ValueError,'source plan differs'):self.stage()
        self.assertFalse(self.destination.exists())
        self.assertEqual(path.read_bytes(),b'changed source')

if __name__=='__main__':unittest.main()
