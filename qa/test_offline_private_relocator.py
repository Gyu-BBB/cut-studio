"""Synthetic Mach-O header / mock developer-tools commands; no real copying of toolchains."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import offline_private_relocator as r

MAGIC=bytes.fromhex('cffaedfe')


def listing(path,commands):
    rows=[str(path)+':']
    pairs=commands['loads']+([['LC_ID_DYLIB',commands['identity']]] if commands['identity'] else [])+[['LC_RPATH',p] for p in commands['rpaths']]
    for i,(cmd,value) in enumerate(pairs):
        rows.extend([f'Load command {i}',f'      cmd {cmd}', '  cmdsize 64',f'     {"path" if cmd=="LC_RPATH" else "name"} {value} (offset 24)'])
    if not pairs:rows.extend(['Load command 0','      cmd LC_UUID','  cmdsize 24'])
    return '\n'.join(rows)+'\n'

class PrivateRelocator(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve();self.src=self.root/'trusted';self.src.mkdir()
        self.exe=self.src/'ffmpeg';self.dll=self.src/'libdep.1.dylib';self.alias=self.root/'alias.dylib';self.alias.symlink_to(self.dll)
        self.exe.write_bytes(MAGIC+b'entry');self.dll.write_bytes(MAGIC+b'dependency')
        self.sys='/usr/lib/libSystem.B.dylib'
        self.graph={str(self.exe):{'loads':[['LC_LOAD_DYLIB',str(self.alias)],['LC_LOAD_DYLIB',self.sys]],'identity':None,'rpaths':['/old/search']},
                    str(self.dll):{'loads':[['LC_LOAD_DYLIB',self.sys]],'identity':str(self.dll),'rpaths':[]}}
        self.calls=[];self.dest=self.root/'private';self.edited={};self.fail_rewrite=False

    def runner(self,args):
        self.calls.append(args);tool=Path(args[0]).name;p=args[-1]
        if tool=='xcode-select':return '/existing/developer/tools\n'
        if tool=='lipo':return 'arm64\n'
        if tool=='otool':
            graph=self.edited.get(p) or self.graph.get(p)
            if graph is None:
                data=Path(p).read_bytes();source=next(k for k in self.graph if Path(k).read_bytes()==data);graph=self.graph[source]
            return listing(p,graph)
        if tool=='install_name_tool':
            self.assertTrue(Path(p).is_relative_to(self.dest));self.assertFalse(Path(p).is_relative_to(self.src))
            if self.fail_rewrite:raise ValueError('mock insufficient Mach-O header padding')
            data=Path(p).read_bytes();source=next(k for k in self.graph if Path(k).read_bytes()==data)
            commands=copy.deepcopy(self.graph[source]);args=args[1:-1]
            while args:
                op=args.pop(0)
                if op=='-change':
                    old,new=args.pop(0),args.pop(0)
                    commands['loads']=[[cmd,new if name==old else name] for cmd,name in commands['loads']]
                elif op=='-id':commands['identity']=args.pop(0)
                elif op=='-delete_rpath':commands['rpaths'].remove(args.pop(0))
                else:self.fail('unexpected write command')
            self.edited[p]=commands
            return ''
        if tool=='codesign':
            self.assertTrue(Path(p).is_relative_to(self.dest))
            self.assertTrue('--sign' in args or '--verify' in args)
            return ''
        self.fail('forbidden tool execution')

    def plan(self):return r.discover([str(self.src)],{'ffmpeg':str(self.exe)},self.runner)

    def test_bounded_copy_rewrite_sign_and_original_unchanged(self):
        p=self.plan();self.assertEqual(p['binaryCount'],2);self.assertEqual(p['resolvedAliases'][str(self.alias)],str(self.dll))
        self.assertEqual(p['records'][str(self.exe)]['after']['loads'][0],['LC_LOAD_DYLIB','@loader_path/../lib/d0001.dylib'])
        self.assertEqual(p['records'][str(self.dll)]['after']['identity'],'@loader_path/d0001.dylib')
        originals={x:x.read_bytes() for x in (self.exe,self.dll)}
        with self.assertRaises(ValueError):r.apply(p,self.dest,runner=self.runner)
        self.assertFalse(self.dest.exists())
        result=r.apply(p,self.dest,approve=True,runner=self.runner)
        self.assertEqual(result['status'],'private_copied_static_closure_verified')
        self.assertEqual(result['entries'],{'ffmpeg':'bin/ffmpeg'})
        self.assertFalse(result['copiedBinaryExecuted']);self.assertFalse(result['independentRuntimeVerified']);self.assertFalse(result['publishingPermitted'])
        self.assertEqual(self.dest.stat().st_mode&0o777,0o700)
        self.assertTrue((self.dest/'RELOCATION.json').is_file())
        self.assertEqual({x:x.read_bytes() for x in originals},originals)
        with self.assertRaises(FileExistsError):r.apply(p,self.dest,approve=True,runner=self.runner)
        self.assertTrue((self.dest/'RELOCATION.json').is_file())

    def test_contextual_or_external_edge_refused(self):
        self.graph[str(self.exe)]['loads'][0][1]='@rpath/libdep.dylib'
        with self.assertRaises(ValueError):self.plan()
        outside=self.root/'unapproved';outside.write_bytes(MAGIC+b'external')
        self.graph[str(self.exe)]['loads'][0][1]=str(outside)
        with self.assertRaises(ValueError):self.plan()
        self.assertFalse(self.dest.exists())

    def test_unique_local_and_inherited_rpath_edges(self):
        third=self.src/'libthird.dylib';third.write_bytes(MAGIC+b'third')
        self.graph[str(third)]={'loads':[['LC_LOAD_DYLIB',self.sys]],'identity':str(third),'rpaths':[]}
        self.graph[str(self.exe)]['loads'][0][1]='@rpath/libdep.1.dylib'
        self.graph[str(self.exe)]['rpaths']=['@loader_path']
        self.graph[str(self.dll)]['loads'].insert(0,['LC_LOAD_DYLIB','@rpath/libthird.dylib'])
        doc=self.plan()
        self.assertEqual(doc['binaryCount'],3);self.assertEqual(doc['contextualEdgeCount'],2)
        self.assertEqual(doc['records'][str(self.dll)]['resolvedLoads']['@rpath/libthird.dylib'],str(third))
        self.assertEqual(doc['records'][str(self.dll)]['after']['loads'][0],['LC_LOAD_DYLIB','@loader_path/d0002.dylib'])
        self.assertEqual(self.graph[str(self.exe)]['rpaths'],['@loader_path'])
        result=r.apply(doc,self.dest,approve=True,runner=self.runner)
        self.assertEqual(result['status'],'private_copied_static_closure_verified')

    def test_ambiguous_rpath_and_alias_context_refused(self):
        another=self.src/'other';another.mkdir();duplicate=another/self.dll.name;duplicate.write_bytes(MAGIC+b'duplicate')
        self.graph[str(duplicate)]={'loads':[['LC_LOAD_DYLIB',self.sys]],'identity':str(duplicate),'rpaths':[]}
        self.graph[str(self.exe)]['loads'][0][1]='@rpath/libdep.1.dylib'
        self.graph[str(self.exe)]['rpaths']=['@loader_path','@loader_path/other']
        with self.assertRaisesRegex(ValueError,'ambiguous contextual rpath'):self.plan()
        self.graph[str(self.exe)]['rpaths']=['@loader_path']
        alias=self.root/'entry-alias';alias.symlink_to(self.exe)
        with self.assertRaisesRegex(ValueError,'inconsistent alias/canonical'):
            r.discover([str(self.src)],{'ffmpeg':str(alias)},self.runner)
        (self.root/self.dll.name).write_bytes(MAGIC+b'unapproved')
        self.graph[str(self.exe)]['rpaths']=[str(self.root)]
        with self.assertRaisesRegex(ValueError,'outside explicit trusted roots'):self.plan()

    def test_same_library_cannot_resolve_differently_by_executable(self):
        probe=self.src/'ffprobe';probe.write_bytes(MAGIC+b'probe')
        one=self.src/'a';two=self.src/'b';one.mkdir();two.mkdir()
        for directory in (one,two):
            target=directory/'dep.dylib';target.write_bytes(MAGIC+str(directory).encode())
            self.graph[str(target)]={'loads':[['LC_LOAD_DYLIB',self.sys]],'identity':str(target),'rpaths':[]}
        self.graph[str(self.exe)]['rpaths']=[str(one)]
        self.graph[str(probe)]={'loads':[['LC_LOAD_DYLIB',str(self.alias)]],'identity':None,'rpaths':[str(two)]}
        self.graph[str(self.dll)]['loads'].insert(0,['LC_LOAD_DYLIB','@rpath/dep.dylib'])
        with self.assertRaisesRegex(ValueError,'conflicting contextual dependency'):
            r.discover([str(self.src)],{'ffmpeg':str(self.exe),'ffprobe':str(probe)},self.runner)

    def test_pinned_change_and_failed_rewrite_remove_only_new_destination(self):
        p=self.plan();tampered=copy.deepcopy(p);tampered['records'][str(self.exe)]['destination']='../escape'
        with self.assertRaises(ValueError):r.apply(tampered,self.dest,approve=True,runner=self.runner)
        self.assertFalse(self.dest.exists())
        self.fail_rewrite=True
        with self.assertRaises(ValueError):r.apply(p,self.dest,approve=True,runner=self.runner)
        self.assertFalse(self.dest.exists());self.assertEqual(self.exe.read_bytes(),MAGIC+b'entry')
        self.dll.write_bytes(MAGIC+b'new dependency')
        with self.assertRaises(ValueError):r.apply(p,self.dest,approve=True,runner=self.runner)
        self.assertFalse(self.dest.exists())

    def test_exact_plan_pin(self):
        p=self.plan();data=json.dumps(p).encode();file=self.root/'plan.json';file.write_bytes(data)
        self.assertEqual(r.read_plan(str(file),hashlib.sha256(data).hexdigest()),p)
        with self.assertRaises(ValueError):r.read_plan(str(file),'0'*64)

if __name__=='__main__':unittest.main()
