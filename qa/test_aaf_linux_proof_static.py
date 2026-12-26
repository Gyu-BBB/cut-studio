"""Pure source/shape tests only. Never invoke the kernel or SDK."""
import importlib.util
import pathlib
import unittest
from unittest.mock import patch
ROOT=pathlib.Path(__file__).parent
def load(name):
    s=importlib.util.spec_from_file_location(name,ROOT/(name+'.py'))
    m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
class StaticProof(unittest.TestCase):
    def test_filter_exact_arm64(self):
        m=load('aaf_linux_isolation');b=m.bpf()
        self.assertEqual(b[:4],[(0x20,0,0,4),(0x15,1,0,0xc00000b7),(0x06,0,0,0x80000000),(0x20,0,0,0)])
        self.assertEqual(tuple(b[i][3] for i in range(4,len(b)-1,2)),(198,199,220,221,281,425,426,427,435))
        self.assertTrue(all(b[i]==(0x06,0,0,0x50001) for i in range(5,len(b)-1,2)))
        self.assertEqual(b[-1],(0x06,0,0,0x7fff0000))
        self.assertEqual(m.HANDLED,32767);self.assertFalse(m.READONLY&m.WRITE);self.assertFalse(m.SCRATCH&m.EXEC)
    def test_negative_control(self):
        m=load('aaf_linux_isolation')
        with self.assertRaises(m.Refuse):m.denied(lambda:None,(1,))
        def fail():raise OSError(1,'denied')
        m.denied(fail,(1,))
        with self.assertRaises(m.Refuse):m.denied(fail,(2,))
    def test_unpinned_wheel_and_invalid_zip(self):
        m=load('aaf_linux_stage')
        with self.assertRaises(RuntimeError):m.parse_wheel(b'test')
        raw=b'z'*105656
        with patch.object(m,'WHEEL_SHA',m.sha(raw)):
            with self.assertRaises(Exception):m.parse_wheel(raw)
    def test_exact_empty_members(self):
        from types import SimpleNamespace
        import stat
        m=load('aaf_linux_stage')
        def member(name,size=0,mode=stat.S_IFREG,flags=0):
            return SimpleNamespace(filename=name,file_size=size,external_attr=mode<<16,flag_bits=flags)
        entries=[member('aaf2/model/__init__.py'),member('aaf2/model/ext/__init__.py'),member('aaf2/mobslots.py',1)]
        m.validate_members(entries)
        for bad in (entries[1:],entries+[member('aaf2/unexpected.py')],[member('aaf2/model/__init__.py',1),*entries[1:]],[member('aaf2/model/__init__.py',mode=stat.S_IFLNK),*entries[1:]],[member('aaf2/model/__init__.py',flags=1),*entries[1:]]):
            with self.subTest(bad=bad):
                with self.assertRaises(RuntimeError):m.validate_members(bad)
        self.assertEqual(m.sha(b''),m.EMPTY_SHA)
    def test_workflow_requires_container_guard(self):
        source=(ROOT.parent/'.github/workflows/aaf-linux-typed-199.yml').read_text()
        for required in ('--network none','--read-only','--cap-drop ALL','--security-opt no-new-privileges','--pids-limit 1','--pull never','--platform linux/arm64','--entrypoint /usr/local/bin/python3.13','--user "$u:$g"'):
            self.assertIn(required,source)
        self.assertNotIn('--privileged',source)
        self.assertIn('--log-driver local --log-opt max-size=32k --log-opt max-file=1 --log-opt compress=false',source)
        body=(ROOT/'aaf_linux_typed_witness.py').read_text()
        self.assertLess(body.index('guards=confine()'),body.index('import aaf2,aaf_inspect,aaf_export'))
if __name__=='__main__':unittest.main()
