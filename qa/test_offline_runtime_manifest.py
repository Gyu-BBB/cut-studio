import hashlib
from pathlib import Path
import tempfile
import unittest
from offline_runtime_manifest import verify,parse_commands


def listing(path, commands):
    return str(path)+':\n'+''.join(f'Load command {i}\n  cmd {cmd}\n  cmdsize 80\n  {"path" if cmd=="LC_RPATH" else "name"} {value} (offset 24)\n' for i,(cmd,value) in enumerate(commands))


class ManifestQA(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve();self.commands={};self.arch='arm64';self.manifest={'format':'cut-studio.arm64-runtime-manifest-v1','system_roots':['/usr/lib/'],'files':{},'components':{'dev':{'source_url':'https://example.invalid/source','version':'fixture','license':['NOTICE'],'corresponding_source':['source.tar'],'build_config':['build.txt']}},'entries':{}}
        for name,kind in [('NOTICE','license'),('source.tar','corresponding_source'),('build.txt','build_config')]:self.add(name,kind,b'fixture')
        for role in ('python','ffmpeg','ffprobe'):
            p='bin/'+role;self.add(p,'mach-o');self.manifest['entries'][role]={'path':p,'explicit_dynamic_modules':[]}
            self.commands[p]=[('LC_RPATH','@executable_path/../lib'),('LC_LOAD_DYLIB','@rpath/one.dylib')]
        self.add('lib/one.dylib','mach-o');self.add('lib/two.dylib','mach-o');self.commands['lib/one.dylib']=[('LC_LOAD_DYLIB','@loader_path/two.dylib')];self.commands['lib/two.dylib']=[('LC_LOAD_DYLIB','/usr/lib/libSystem.B.dylib')]
    def add(self,name,kind,data=b'\xcf\xfa\xed\xfe fixture'):
        p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data);self.manifest['files'][name]={'sha256':hashlib.sha256(data).hexdigest(),'kind':kind,'component':'dev'}
    def runner(self,args):
        if args[0].endswith('xcode-select'):return '/tools\n'
        if args[0].endswith('lipo'):return self.arch+'\n'
        name=Path(args[-1]).relative_to(self.root).as_posix()
        return listing(name,self.commands[name])
    def check(self):return verify(self.root,self.manifest,self.runner)
    def test_transitive_and_relocated(self):
        self.add('lib/module.so','mach-o');self.commands['lib/module.so']=[('LC_LOAD_DYLIB','@rpath/two.dylib')];self.manifest['entries']['python']['explicit_dynamic_modules']=['lib/module.so']
        result=self.check();self.assertEqual(result['mach_o_files'],6);self.assertEqual(result['static_edges'],5);self.assertFalse(result['redistribution_rights_verified']);self.assertFalse(result['independent_runtime_verified'])
    def test_external_transitive(self):
        self.commands['lib/two.dylib']=[('LC_LOAD_WEAK_DYLIB','/opt/homebrew/lib/x')]
        with self.assertRaisesRegex(ValueError,'external'):self.check()
    def test_ambiguous_rpath(self):
        self.add('other/one.dylib','mach-o');self.commands['bin/python'].insert(0,('LC_RPATH','@executable_path/../other'))
        with self.assertRaisesRegex(ValueError,'ambiguous'):self.check()
    def test_escaping_and_linked(self):
        self.commands['lib/two.dylib']=[('LC_LOAD_DYLIB','@loader_path/../../outside')]
        with self.assertRaisesRegex(ValueError,'escapes'):self.check()
        (self.root/'linked').symlink_to('NOTICE')
        with self.assertRaisesRegex(ValueError,'symbolic link'):self.check()
    def test_provenance_digest_and_arch(self):
        self.arch='arm64 arm64e'
        with self.assertRaisesRegex(ValueError,'architecture'):self.check()
        self.arch='arm64';(self.root/'NOTICE').write_bytes(b'tampered')
        with self.assertRaisesRegex(ValueError,'digest'):self.check()
        self.add('NOTICE','license',b'fixture');self.add('build.txt','build_config',b'--enable-nonfree')
        with self.assertRaisesRegex(ValueError,'nonfree'):self.check()
    def test_untracked_or_missing_module(self):
        self.add('lib/unbound.so','mach-o');self.commands['lib/unbound.so']=[('LC_LOAD_DYLIB','/usr/lib/libSystem.B.dylib')]
        with self.assertRaisesRegex(ValueError,'unreachable'):self.check()
        (self.root/'extra').write_bytes(b'x')
        with self.assertRaisesRegex(ValueError,'inventory'):self.check()

if __name__=='__main__':unittest.main()
