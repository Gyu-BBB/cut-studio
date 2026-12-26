"""Pure source tests only, no SDK import or actual sandbox execution."""
import ast,hashlib,importlib.util,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from psd_linux_elf import closure,elf,Refuse
import psd_linux_stage as stage
from psd_linux_product_pins import PINS
class Static(unittest.TestCase):
    def test_module_pins(self):
        self.assertEqual(len(PINS),16)
        for n,pin in PINS.items():self.assertEqual(hashlib.sha256((ROOT.parent/n).read_bytes()).hexdigest(),pin)
    def test_elf_closure(self):
        self.assertTrue(closure({'numpy/core/test.so':(('libm.so.6','libowned.so.1'),('$ORIGIN/../../numpy.libs',),()),'numpy.libs/libowned.so.1':(('libc.so.6',),(),('libowned.so.1',))}))
        for bad in ('/tmp','/usr/lib','$ORIGIN/../../../outside','$ORIGIN/../..'):
            with self.subTest(bad=bad),self.assertRaises(Refuse):closure({'numpy/core/test.so':(('libm.so.6',),(bad,),())})
        with self.assertRaises(Refuse):closure({'numpy/core/test.so':(('libunexpected.so',),(),())})
        with self.assertRaises(Refuse):elf(b'\x7fELF')
    def test_paths_and_scope(self):
        for n in ('../x','foo/../x','/foo','foo//bar','foo/./x','foo\x00bar',''):
            self.assertFalse(stage.path_ok(n))
        self.assertTrue(stage.path_ok('numpy/core/foo.so'))
        self.assertTrue(stage.selected('numpy/core/test.so','numpy.dist-info',('numpy','numpy.libs')))
        self.assertFalse(stage.selected('numpy/tests/a.py','numpy.dist-info',('numpy','numpy.libs')))
        self.assertFalse(stage.selected('numpy.data/scripts/f2py','numpy.dist-info',('numpy','numpy.libs')))
        self.assertFalse(stage.selected('numpy/run.pth','numpy.dist-info',('numpy','numpy.libs')))
    def test_guard_unchanged_and_order(self):
        self.assertEqual(hashlib.sha256((ROOT/'psd_linux_isolation.py').read_bytes()).hexdigest(),'6961d8760c252c7750d5cc930300e814ec11c9f5861c84cfeaa1de2329a018d0')
        body=(ROOT/'psd_linux_witness.py').read_text();ast.parse(body)
        self.assertLess(body.index('guard=confine()'),body.index('import numpy,PIL,psd_tools,attrs'))
        flow=(ROOT.parent/'.github/workflows/psd-external-ci-199.yml').read_text()
        for flag in ('--network none','--read-only','--cap-drop ALL','--security-opt no-new-privileges','--pids-limit 1','--pull never','--log-opt compress=false','--user "$u:$g"','--env OPENBLAS_NUM_THREADS=1'):
            self.assertIn(flag,flow)
        self.assertNotIn('--privileged',flow)
if __name__=='__main__':unittest.main()
