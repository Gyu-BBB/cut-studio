"""Synthetic framework and mock static metadata; never execute an installed runtime."""
import hashlib
from pathlib import Path
import tempfile
import unittest
import offline_python_framework_plan as f

MAGIC=bytes.fromhex('cffaedfe')
SYSTEM='/usr/lib/libSystem.B.dylib'


def listing(path,loads=(),rpaths=(),identity=None):
    commands=[('LC_LOAD_DYLIB','name',x) for x in loads]+[('LC_RPATH','path',x) for x in rpaths]
    if identity:commands.append(('LC_ID_DYLIB','name',identity))
    rows=[str(path)+':']
    for n,(cmd,label,value) in enumerate(commands):rows.extend((f'Load command {n}',f'  cmd {cmd}',f'  {label} {value} (offset 24)'))
    return '\n'.join(rows)+'\n'

class FrameworkPlan(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve();self.trusted=self.root/'trusted';self.version=self.trusted/'Python.framework/Versions/3.13';self.version.mkdir(parents=True)
        for name in f.LANDMARKS:
            p=self.version/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(MAGIC+name.encode() if name in f.ROOT_FILES else b'fixture data')
        self.mod=f.DYNLOAD+'/_ssl.cpython-313-darwin.so';(self.version/self.mod).parent.mkdir(parents=True);(self.version/self.mod).write_bytes(MAGIC+b'extension')
        self.lib=self.trusted/'dependency/libcrypto.dylib';self.lib.parent.mkdir();self.lib.write_bytes(MAGIC+b'crypto')
        self.calls=[];self.mutate=False;self.other=None
        outside=self.root/'outside';outside.mkdir();(outside/'secret.py').write_bytes(b'outside private data')
        self.outside=outside
        (self.version/(f.STDLIB+'/site-packages')).symlink_to(outside,target_is_directory=True)
        cache=self.version/(f.STDLIB+'/__pycache__');cache.mkdir();(cache/'cached.pyc').write_bytes(b'generated')
        config=self.version/(f.STDLIB+'/config-3.13-darwin');config.symlink_to(outside,target_is_directory=True)
        signature=self.version/'Resources/Python.app/Contents/_CodeSignature';signature.mkdir();(signature/'CodeResources').write_bytes(b'old signature')

    def runner(self,args):
        self.calls.append(args);tool=Path(args[0]).name
        if tool=='xcode-select':return '/developer\n'
        if tool=='lipo':return 'arm64\n'
        self.assertEqual(tool,'otool');p=Path(args[-1]);library=self.version/f.LIBRARY
        if p==self.version/f.STUB:return listing(p,[str(library),SYSTEM])
        if p==self.version/f.APP:return listing(p,[str(library),SYSTEM],[str(self.lib.parent)])
        if p==library:return listing(p,[SYSTEM],[str(self.other or self.lib.parent)],identity=str(p))
        if p==self.version/self.mod:
            if self.mutate:(self.version/(f.STDLIB+'/os.py')).write_bytes(b'new bytes')
            return listing(p,['@rpath/libcrypto.dylib',SYSTEM])
        return listing(p,[SYSTEM],identity=str(p))

    def plan(self):return f.inspect(self.version,[str(self.trusted)],self.runner)

    def test_preserves_real_framework_layout_and_contextual_dependencies(self):
        info=self.plan();self.assertFalse(info['copyPerformed']);self.assertFalse(info['runtimeExecuted']);self.assertFalse(info['publishingPermitted'])
        self.assertEqual(info['rootFrameworkLibrary'],'Python');self.assertEqual(info['launcherStub'],'bin/python3.13')
        self.assertEqual(info['embeddedInterpreter'],'Resources/Python.app/Contents/MacOS/Python')
        self.assertEqual(info['explicitNativeModules'],[self.mod]);self.assertEqual(info['nativeGraph']['nativeImages'],5)
        self.assertIn(f.STDLIB+'/site-packages',info['excludedDuringWalk']);self.assertIn(f.STDLIB+'/__pycache__',info['excludedDuringWalk'])
        self.assertIn(f.STDLIB+'/config-3.13-darwin',info['excludedDuringWalk']);self.assertFalse(any('secret.py' in key for key in info['selectedFiles']))
        self.assertEqual(info['selectedFiles'][f.STUB]['sourceSha256'],hashlib.sha256((self.version/f.STUB).read_bytes()).hexdigest())
        records=info['nativeRecords'];stub=records[str(self.version/f.STUB)];app=records[str(self.version/f.APP)]
        self.assertEqual(stub['after']['loads'][0][1],'@loader_path/../Python')
        self.assertEqual(app['after']['loads'][0][1],'@loader_path/../../../../Python')
        self.assertEqual(records[str(self.version/self.mod)]['destination'],self.mod)
        self.assertEqual(records[str(self.lib)]['destination'],'lib/cut-private-native/d0001.dylib')
        self.assertEqual(records[str(self.lib)]['sourceSha256'],hashlib.sha256(self.lib.read_bytes()).hexdigest())
        self.assertTrue(all(Path(c[0]).name in ('xcode-select','lipo','otool') for c in self.calls))
        self.assertEqual(self.plan(),info)

    def test_unexpected_selected_symlink_escape_and_pth_refused(self):
        symlink=self.version/(f.STDLIB+'/bad.py');symlink.symlink_to(self.outside/'secret.py')
        with self.assertRaisesRegex(ValueError,'unexpected selected framework symbolic link'):self.plan()
        symlink.unlink();pth=self.version/(f.STDLIB+'/a.pth');pth.write_text('/external/path')
        with self.assertRaisesRegex(ValueError,'external import path file'):self.plan()

    def test_conflicting_app_and_framework_inherited_context_refused(self):
        self.other=self.trusted/'other';self.other.mkdir();(self.other/'libcrypto.dylib').write_bytes(MAGIC+b'alternate')
        with self.assertRaisesRegex(ValueError,'ambiguous contextual rpath'):self.plan()

    def test_selected_source_mutation_and_wrong_layout_refused(self):
        self.mutate=True
        with self.assertRaisesRegex(ValueError,'source changed during plan'):self.plan()
        self.mutate=False;(self.version/f.APP).unlink()
        with self.assertRaisesRegex(ValueError,'landmark missing'):self.plan()

if __name__=='__main__':unittest.main()
