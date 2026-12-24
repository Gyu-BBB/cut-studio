"""Mock native inspection, exact layout/closure/preservation only; no interpreter execution."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import offline_python_home as p

MAGIC=bytes.fromhex('cffaedfe')
SYSTEM='/usr/lib/libSystem.B.dylib'


def listing(path,loads=(),rpaths=(),identity=None):
    commands=[('LC_LOAD_DYLIB','name',x) for x in loads]+[('LC_RPATH','path',x) for x in rpaths]
    if identity:commands.append(('LC_ID_DYLIB','name',identity))
    rows=[str(path)+':']
    for n,(cmd,label,value) in enumerate(commands):rows.extend((f'Load command {n}',f'    cmd {cmd}',f'   {label} {value} (offset 24)'))
    return '\n'.join(rows)+'\n'

class Home(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve();self.home=self.root/'home';self.home.mkdir();self.dest=self.root/'preserved'
        for name in p.REQUIRED:
            target=self.home/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(MAGIC+b'entry' if name==p.ENTRY else b'# data fixture\n')
        self.mod=p.DYNLOAD+'/_ssl.cpython-313-darwin.so';self.lib='lib/libpython3.13.dylib';self.crypto='lib/libcrypto.dylib'
        for name in (self.mod,self.lib,self.crypto):
            target=self.home/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(MAGIC+name.encode())
        self.calls=[]
        self.extra=None

    def runner(self,args):
        self.calls.append(args);tool=Path(args[0]).name
        if tool=='xcode-select':return '/existing/developer\n'
        if tool=='lipo':return 'arm64\n'
        self.assertEqual(tool,'otool');path=Path(args[-1]);name=path.name
        if name=='python3.13':return listing(path,['@loader_path/../lib/libpython3.13.dylib',SYSTEM],['@loader_path/../lib'])
        if name=='_ssl.cpython-313-darwin.so':return listing(path,[self.extra or '@rpath/libcrypto.dylib',SYSTEM])
        return listing(path,[SYSTEM],identity='@rpath/'+name)

    def inspect(self):return p.inspect(self.home,self.runner)

    def test_preserve_exact_layout_and_extension_closure(self):
        info=self.inspect();self.assertEqual(info['nativeModules'],[self.mod]);self.assertEqual(info['staticClosure'],{'nativeFiles':4,'staticEdges':2,'explicitRuntimeModules':1})
        self.assertFalse(info['runtimeExecuted']);self.assertFalse(info['dynamicLoadingVerified']);self.assertFalse(info['publishingPermitted'])
        original={name:(self.home/name).read_bytes() for name in info['files']}
        with self.assertRaises(ValueError):p.preserve(self.home,info,self.dest,runner=self.runner)
        self.assertFalse(self.dest.exists())
        r=p.preserve(self.home,info,self.dest,approve=True,runner=self.runner)
        self.assertEqual(r['status'],'private_python_home_preserved_static');self.assertEqual(self.dest.stat().st_mode&0o777,0o700)
        self.assertEqual({name:(self.dest/name).read_bytes() for name in original},original)
        self.assertEqual({name:(self.home/name).read_bytes() for name in original},original)
        self.assertEqual(p.verify(self.dest,info,self.runner),info)
        self.assertTrue(all(Path(call[0]).name in ('xcode-select','lipo','otool') for call in self.calls))
        with self.assertRaises(FileExistsError):p.preserve(self.home,info,self.dest,approve=True,runner=self.runner)
        self.assertTrue((self.dest/p.ENTRY).exists())

    def test_explicit_original_dependency_or_escape_refused(self):
        self.extra='/opt/homebrew/opt/openssl/lib/libcrypto.3.dylib'
        with self.assertRaisesRegex(ValueError,'external absolute Python native dependency'):self.inspect()
        self.extra='@loader_path/../../../../../outside.dylib'
        with self.assertRaisesRegex(ValueError,'escapes prepared home'):self.inspect()
        self.extra='@rpath/not-in-home.dylib'
        with self.assertRaisesRegex(ValueError,'missing or ambiguous'):self.inspect()

    def test_site_packages_symlink_and_unreachable_native_refused(self):
        external=self.root/'external';external.mkdir();site=self.home/(p.STDLIB+'/site-packages');site.symlink_to(external,target_is_directory=True)
        with self.assertRaisesRegex(ValueError,'symbolic link'):self.inspect()
        site.unlink();site.mkdir()
        with self.assertRaisesRegex(ValueError,'site packages'):self.inspect()
        site.rmdir();(self.home/'lib/orphan.dylib').write_bytes(MAGIC+b'orphan')
        with self.assertRaisesRegex(ValueError,'unreachable Mach-O'):self.inspect()

    def test_manifest_pin_and_source_mutation(self):
        info=self.inspect();file=self.root/'manifest.json';data=json.dumps(info).encode();file.write_bytes(data)
        self.assertEqual(p.read_manifest(str(file),hashlib.sha256(data).hexdigest()),info)
        with self.assertRaises(ValueError):p.read_manifest(str(file),'0'*64)
        (self.home/(p.STDLIB+'/os.py')).write_bytes(b'changed')
        with self.assertRaises(ValueError):p.preserve(self.home,info,self.dest,approve=True,runner=self.runner)
        self.assertFalse(self.dest.exists())

if __name__=='__main__':unittest.main()
