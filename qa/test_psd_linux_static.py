"""Pure source tests only, no SDK import or actual sandbox execution."""
import ast,hashlib,importlib.util,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from psd_linux_elf import closure,elf,Refuse,exact_entry,XAU_NAME,XAU_SHA
import psd_linux_stage as stage
from psd_linux_product_pins import PINS
class Static(unittest.TestCase):
    def test_module_pins(self):
        self.assertEqual(len(PINS),17)
        for n,pin in PINS.items():self.assertEqual(hashlib.sha256((ROOT.parent/n).read_bytes()).hexdigest(),pin)
    def test_elf_closure(self):
        self.assertTrue(closure({'numpy/core/test.so':(('libm.so.6','libowned.so.1'),('$ORIGIN/../../numpy.libs',),()),'numpy.libs/libowned.so.1':(('libc.so.6',),(),('libowned.so.1',))}))
        for bad in ('/tmp','/usr/lib','$ORIGIN/../../../outside','$ORIGIN/../..'):
            with self.subTest(bad=bad),self.assertRaises(Refuse):closure({'numpy/core/test.so':(('libm.so.6',),(bad,),())})
        with self.assertRaises(Refuse):closure({'numpy/core/test.so':(('libunexpected.so',),(),())})
        with self.assertRaises(Refuse):elf(b'\x7fELF')
    def test_exact_entry_exception(self):
        allowed=(XAU_NAME,134585,XAU_SHA,3888,True)
        self.assertTrue(exact_entry(*allowed))
        for index,other in enumerate(('pillow.libs/another.so',134584,'0'*64,3889,False)):
            changed=list(allowed);changed[index]=other
            with self.subTest(index=index):self.assertFalse(exact_entry(*changed))
    def test_exact_directory_metadata(self):
        from types import SimpleNamespace
        def item(name='PIL/',**kw):
            attrs=dict(filename=name,create_system=3,external_attr=0o40755<<16,file_size=0,compress_size=0,CRC=0,flag_bits=0,compress_type=0,is_dir=lambda:True)
            attrs.update(kw);return SimpleNamespace(**attrs)
        pin=(1,stage.sha(b'PIL/'))
        f=SimpleNamespace(filename='PIL/Image.py',is_dir=lambda:False)
        self.assertEqual(stage.validate_directory_inventory([item(),f],pin),[f])
        for dirs in ([],[item('other/')],[item('../PIL/')],[item('/PIL/')],[item('PIL//')],[item(create_system=0)],[item(external_attr=0o120755<<16)],[item(file_size=1)],[item(compress_size=1)],[item(CRC=1)],[item(flag_bits=1)],[item(compress_type=8)],[item(),item()]):
            with self.subTest(dirs=dirs),self.assertRaises(RuntimeError):stage.validate_directory_inventory(dirs+[f],pin)
        with self.assertRaises(RuntimeError):stage.validate_directory_inventory([item(),SimpleNamespace(filename='PIL',is_dir=lambda:False)],pin)
    def test_paths_and_scope(self):
        for n in ('../x','foo/../x','/foo','foo//bar','foo/./x','foo\x00bar',''):
            self.assertFalse(stage.path_ok(n))
        self.assertTrue(stage.path_ok('numpy/core/foo.so'))
        self.assertTrue(stage.selected('numpy/core/test.so','numpy.dist-info',('numpy','numpy.libs')))
        self.assertFalse(stage.selected('numpy/tests/a.py','numpy.dist-info',('numpy','numpy.libs')))
        self.assertFalse(stage.selected('numpy.data/scripts/f2py','numpy.dist-info',('numpy','numpy.libs')))
        self.assertFalse(stage.selected('numpy/run.pth','numpy.dist-info',('numpy','numpy.libs')))
    def test_exact_branch_binding(self):
        expected='feature/psd-bottom-first-pair-202'
        workflow=(ROOT.parent/'.github/workflows/psd-external-ci-199.yml').read_text()
        branches=[line.strip() for line in workflow.splitlines() if line.strip().startswith('branches:')]
        self.assertEqual(branches,[f'branches: [{expected}]'])
        tree=ast.parse((ROOT/'psd_linux_stage.py').read_text())
        comparisons=[node for node in ast.walk(tree) if isinstance(node,ast.Compare) and
                     ast.unparse(node.left)=="os.environ.get('GITHUB_REF')"]
        self.assertEqual(len(comparisons),1)
        compare=comparisons[0]
        self.assertEqual(len(compare.ops),1);self.assertIsInstance(compare.ops[0],ast.Eq)
        self.assertEqual(len(compare.comparators),1);self.assertIsInstance(compare.comparators[0],ast.Constant)
        self.assertEqual(compare.comparators[0].value,'refs/heads/'+expected)
    def test_guard_unchanged_and_order(self):
        self.assertEqual(hashlib.sha256((ROOT/'psd_linux_isolation.py').read_bytes()).hexdigest(),'6961d8760c252c7750d5cc930300e814ec11c9f5861c84cfeaa1de2329a018d0')
        body=(ROOT/'psd_linux_witness.py').read_text();ast.parse(body)
        self.assertLess(body.index('guard=confine()'),body.index('import numpy,PIL,psd_tools,attrs'))
        flow=(ROOT.parent/'.github/workflows/psd-external-ci-199.yml').read_text()
        for flag in ('--network none','--read-only','--cap-drop ALL','--security-opt no-new-privileges','--pids-limit 1','--pull never','--log-opt compress=false','--user "$u:$g"','--env OPENBLAS_NUM_THREADS=1'):
            self.assertIn(flag,flow)
        self.assertNotIn('--privileged',flow)
if __name__=='__main__':unittest.main()
