"""Pure source bootstrap regression; no actual HTTP/runtime or git/subprocess."""
import ast, tempfile, unittest, importlib.util
from pathlib import Path
from qa import psd_bottom_first_http_bootstrap as b
from qa import guarded_psd_bottom_first_pair_http as p
class Bootstrap(unittest.TestCase):
    def test_no_repo_import_before_binding(self):
        tree=ast.parse((b.ROOT/'qa/guarded_psd_bottom_first_pair_http.py').read_text())
        self.assertFalse(any(isinstance(n,ast.ImportFrom) and (n.module or '').startswith('qa') for n in tree.body))
        main=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='main')
        bind=next(i for i,n in enumerate(main.body) if isinstance(n,ast.Expr) and ast.unparse(n.value)=='exact_pins()')
        self.assertTrue(all(i>bind for i,n in enumerate(main.body) if isinstance(n,ast.ImportFrom) and (n.module or '').startswith('qa')))
        self.assertNotIn('sys.path[:0]',(b.ROOT/'qa/psd_bottom_first_pair_http_fixture.py').read_text())
        self.assertIn("'-I','-S','-B','-c'",(b.ROOT/'qa/psd_bottom_first_pair_http_fixture.py').read_text())
        with self.assertRaises(ValueError):p.exact_pins()
    def test_cache_and_shadow_refusal(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'good.py').write_bytes(b'x=1');b.reject_caches(root,{'good.py'})
            for name in ('bad.py','good.pyc','good.pyo','shadow.so','shadow.pyd','shadow.dylib'):
                path=root/name;path.write_bytes(b'bad')
                with self.assertRaises(ValueError):b.reject_caches(root,{'good.py'})
                path.unlink()
            (root/'__pycache__').mkdir()
            with self.assertRaises(ValueError):b.reject_caches(root,{'good.py'})
            (root/'__pycache__').rmdir();(root/'link').symlink_to(root/'good.py')
            with self.assertRaises(ValueError):b.reject_caches(root,{'good.py'})
    def test_two_separate_families_and_styled_binding(self):
        from qa import guarded_psd_styled_title_http as styled
        tree=ast.parse((b.ROOT/'qa/guarded_psd_styled_title_http.py').read_text())
        self.assertFalse(any(isinstance(n,ast.ImportFrom) and (n.module or '').startswith('qa') for n in tree.body))
        with self.assertRaises(ValueError):styled.verify_sources()
        # Both children use the same captured bootstrap, no direct -m path.
        t=(b.ROOT/'qa/psd_styled_title_http_fixture.py').read_text()
        self.assertNotIn('sys.path[:0]',t);self.assertIn("'-I','-S','-B','-c'",t)
        self.assertEqual(styled.EXPECTED['fourNativePngFrames'],4)
        self.assertFalse(styled.EXPECTED['browserVerified']);self.assertFalse(p.EXPECTED['nativeProjectCreated'])
    def test_captured_loader(self):
        f=b.RepoFinder({'qa/seatbelt_loopback_child.py':b'v=12','qa/example.py':b'value=73'})
        spec=f.find_spec('qa.example');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);self.assertEqual(m.value,73)
        self.assertEqual(f.find_spec('qa').submodule_search_locations,[])
        with self.assertRaises(ModuleNotFoundError):f.find_spec('qa.unapproved')
        self.assertIsNone(f.find_spec('stdlib_unknown'))
if __name__=='__main__':unittest.main()
