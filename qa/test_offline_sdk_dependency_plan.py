"""Pure synthetic RECORD, manifest, closure/receipt tests: no SDK import or copy."""
import base64
import csv
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import offline_sdk_dependency_plan as p


def record(data):
    encoded=base64.urlsafe_b64encode(bytes.fromhex(p.sha(data))).decode().rstrip('=')
    return ('sha256='+encoded,str(len(data)))


def write_fixture(root,*,prepared=False):
    dist='mcp-2.4.0.dist-info'
    meta=b'Metadata-Version: 2.4\nName: mcp\nVersion: 2.4.0\nLicense-Expression: MIT\nLicense-File: LICENSE\n\n'
    files={dist+'/METADATA':meta,dist+'/WHEEL':b'Wheel-Version: 1.0\nTag: py3-none-any\n\n',
           dist+'/licenses/LICENSE':b'owned synthetic license', 'mcp/__init__.py':b'# inert fixture\n'}
    rows=[[n,*record(raw)] for n,raw in files.items()]
    rows.extend([[dist+'/RECORD','',''],['mcp/__pycache__/__init__.cpython-313.pyc','',''],
                 ['../../../bin/mcp',*record(b'excluded console')]])
    stream=io.StringIO(newline='');csv.writer(stream).writerows(rows)
    files[dist+'/RECORD']=stream.getvalue().encode()
    if not prepared:files['mcp/__pycache__/__init__.cpython-313.pyc']=b'ignored cache'
    root.mkdir(mode=0o700)
    for name,raw in files.items():
        path=root/name;path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        # Explicit private modes in all staged dirs.
        for d in path.parents:
            if d==root:break
            d.chmod(0o700)
        path.write_bytes(raw);path.chmod(0o600)
    return meta,files


class SDKStaticPlanTests(unittest.TestCase):
    def test_exact_frozen_graph(self):
        result=p.positive_closure()
        self.assertIn('mcp',result);self.assertIn('cryptography',result);self.assertNotIn('pip',result)
        self.assertEqual(result,set(p.FROZEN)-{'pip'})
        with patch.object(p,'EDGES',{}),self.assertRaises(ValueError):p.positive_closure()

    def test_record_tamper_and_exclusion(self):
        self.assertEqual(p.record_rows(b'mcp/__pycache__/x.cpython-313.pyc,,\n')['mcp/__pycache__/x.cpython-313.pyc'][0],'cache-excluded')
        self.assertEqual(p.cache_source('__pycache__/typing_extensions.cpython-313.pyc'),'typing_extensions.py')
        for body in (b'../bad,,\n',b'../../../bin/evil,,\n',b'a.py,,\n',
                     b'x.pth,,\n',b'x.dist-info/RECORD,,\nx.dist-info/RECORD,,\n',b'a.py,md5=x,2\n'):
            with self.subTest(body=body),self.assertRaises(ValueError):p.record_rows(body)

    def test_native_closure_is_system_only(self):
        declarations={name:(8,('/usr/lib/libSystem.B.dylib',)) for name in p.NATIVE_PATHS}
        self.assertEqual(set(p.native_closure(declarations)),p.NATIVE_PATHS)
        for dep in ('/opt/homebrew/lib/libx.dylib','@loader_path/libx.dylib','/usr/lib/../bad'):
            changed=declarations|{next(iter(declarations)):(8,(dep,))}
            with self.assertRaises(ValueError):p.native_closure(changed)

    def test_same_descriptor_static_parse_and_path_swap_refused(self):
        import os,struct
        def binary(path,commands):
            table=b''.join(commands)
            return struct.pack('<IIIIIIII',0xfeedfacf,0x0100000c,0,8,len(commands),len(table),0,0)+table
        def command(code,name,offset=24):
            raw=name.encode()+b'\0';n=(offset+len(raw)+7)//8*8
            head=struct.pack('<IIIIII',code,n,offset,0,0,0) if offset==24 else struct.pack('<III',code,n,offset)
            return head+raw+bytes(n-offset-len(raw))
        data=binary(None,[command(0xc,'/usr/lib/libSystem.B.dylib')])
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve();path=root/'native.so';path.write_bytes(data);path.chmod(0o600)
            expected=p.signature(path.stat())
            raw,decl=p.read(path,expected=expected,probe=True)
            self.assertEqual(raw,data);self.assertEqual(decl,(8,('/usr/lib/libSystem.B.dylib',)))
            original=p.native_declarations
            def swap(fd,size):
                result=original(fd,size)
                changed=root/'replacement';changed.write_bytes(data);changed.chmod(0o600)
                os.replace(changed,path)
                return result
            with patch.object(p,'native_declarations',side_effect=swap),self.assertRaises(ValueError):
                p.read(path,expected=expected,probe=True)
            rpath=binary(None,[command(0x8000001c,'@loader_path',12)])
            path.write_bytes(rpath)
            with self.assertRaises(ValueError):p.read(path,probe=True)

    def test_tiny_independent_manifest_and_prepared_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            source=root/'installed';prepared=root/'prepared'
            meta,files=write_fixture(source);write_fixture(prepared,prepared=True)
            with patch.object(p,'FROZEN',{'mcp':('2.4.0',p.sha(meta)),'pip':('0','x')}),                 patch.object(p,'EDGES',{}),patch.object(p,'positive_closure',return_value={'mcp'}),                 patch.object(p,'NATIVE_PATHS',frozenset()):
                # Isolated tiny synthetic inventory includes only MCP; don't
                # use patched pretend pip metadata for installed root.
                with patch.object(p,'FROZEN',{'mcp':('2.4.0',p.sha(meta))}):
                    plan=p.build(source)
                    self.assertEqual(plan['plannedFileCount'],5)
                    self.assertNotIn('mcp/__pycache__/__init__.cpython-313.pyc',plan['files'])
                    self.assertEqual(plan['excludedConsoleScripts'],['mcp'])
                    self.assertEqual(plan['components']['mcp']['licensePaths'],['mcp-2.4.0.dist-info/licenses/LICENSE'])
                    raw=p.canonical_json(plan);pin=p.sha(raw)
                    receipt=p.receipt(prepared,raw,pin,approve=True)
                    self.assertIs(receipt['staticPlanRechecked'],True)
                    for field in p.FALSE_FLAGS:self.assertIs(receipt[field],False)
                    with self.assertRaises(ValueError):p.receipt(prepared,raw,'0'*64,approve=True)
                    with self.assertRaises(ValueError):p.receipt(prepared,raw,pin,approve=False)
                    (prepared/'mcp/__init__.py').write_bytes(b'tampered')
                    with self.assertRaises(ValueError):p.receipt(prepared,raw,pin,approve=True)
                    (source/'stray.py').write_bytes(b'unknown')
                    with self.assertRaises(ValueError):p.build(source)

    def test_private_stage_extra_directory_and_links_refused(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve();stage=root/'prepared'
            meta,_=write_fixture(stage,prepared=True)
            with patch.object(p,'FROZEN',{'mcp':('2.4.0',p.sha(meta))}),                 patch.object(p,'positive_closure',return_value={'mcp'}),patch.object(p,'NATIVE_PATHS',frozenset()),                 patch.object(p,'EDGES',{}):
                (stage/'empty').mkdir(mode=0o700)
                with self.assertRaises(ValueError):p.build(stage,prepared=True)
                (stage/'empty').rmdir()
                (stage/'mcp/alias').symlink_to(stage/'mcp/__init__.py')
                with self.assertRaises(ValueError):p.build(stage,prepared=True)

    def test_complete_tree_enumeration_and_final_stamps(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve();stage=root/'prepared'
            meta,_=write_fixture(stage,prepared=True)
            child=stage/'mcp';child.chmod(0)
            try:
                with self.assertRaises(ValueError):p.tree(stage,private=True)
            finally:child.chmod(0o700)
            def broken(*args,**kwargs):
                kwargs['onerror'](PermissionError('sensitive path'))
                yield
            with patch.object(p.os,'walk',side_effect=broken),self.assertRaisesRegex(ValueError,'enumeration failed'):
                p.tree(stage,private=True)
            initial=p.tree(stage,private=True)
            self.assertIn('mcp',initial[1]);self.assertIn('.',initial[2])
            with patch.object(p,'FROZEN',{'mcp':('2.4.0',p.sha(meta))}),patch.object(p,'positive_closure',return_value={'mcp'}),                 patch.object(p,'NATIVE_PATHS',frozenset()),patch.object(p,'EDGES',{}):
                original=p.native_closure
                def mutate(declarations):
                    (stage/'new-empty').mkdir(mode=0o700)
                    return original(declarations)
                with patch.object(p,'native_closure',side_effect=mutate),self.assertRaisesRegex(ValueError,'changed'):
                    p.build(stage,prepared=True)


if __name__=='__main__':unittest.main()
