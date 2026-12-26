"""Pure proof-source checks; no actual official SDK/import or sandbox process."""
import ast,hashlib,struct,unittest
from pathlib import Path
import psd_icc,psd_bottom_first_pair as native
ROOT=Path(__file__).resolve().parents[1]


class Static(unittest.TestCase):
    def test_exact_wire_oracle_and_independent_png_author(self):
        path=ROOT/'qa/test_mcp_psd_bottom_first_pair_sdk.py';tree=ast.parse(path.read_text())
        selected=[]
        for n in tree.body:
            if isinstance(n,ast.Assign) and all(isinstance(t,ast.Name) and t.id in ('W','H','TOKEN','PROFILE','SECRET','BASE','OPAQUE','BINARY') or isinstance(t,ast.Tuple) and all(isinstance(x,ast.Name) and x.id in ('W','H') for x in t.elts) for t in n.targets):selected.append(n)
            if isinstance(n,ast.FunctionDef) and n.name in ('png','independent_wire'):selected.append(n)
        import zlib
        env={'struct':struct,'zlib':zlib}
        exec(compile(ast.Module(body=selected,type_ignores=[]),str(path),'exec'),env)
        profile=psd_icc.srgb();self.assertIsNotNone(profile)
        w,h=env['W'],env['H'];base=env['BASE'];name=env['SECRET']
        for top,smart in [(env['OPAQUE'],False),(env['BINARY'],True)]:
            source=env['png'](top,profile)
            data=native.write(w,h,name+' base',base,name+' top',top,source if smart else None)
            env['independent_wire'](data,top,smart,source,profile)
            with self.assertRaises(AssertionError):env['independent_wire'](data[:-1]+bytes([data[-1]^1]),top,smart,source,profile)
    def test_immutable_lock_and_exact_host_boundary(self):
        lock=(ROOT/'qa/mcp-sdk-arm64-ci-lock.txt').read_bytes()
        self.assertEqual(hashlib.sha256(lock).hexdigest(),'d46dd07ad9d0490b0078b962909e4377955929d0aee788b6c49a00660c3c4c72')
        workflow=(ROOT/'.github/workflows/mcp-psd-pair-proof.yml').read_text()
        for item in ("branches: ['feature/mcp-psd-bottom-first-sdk-204']","github.ref == 'refs/heads/feature/mcp-psd-bottom-first-sdk-204'",'c25da66c7a9de0be383b7b64cb1b175024fb2789','runs-on: macos-26','Python/3.13.17/arm64/bin/python3','--only-binary=:all:','--require-hashes','--no-index','(deny network*)','persist-credentials: false'):
            self.assertIn(item,workflow)
        self.assertNotIn('upload-artifact',workflow);self.assertNotIn('secrets.',workflow)
        code=(ROOT/'qa/test_mcp_psd_bottom_first_pair_sdk.py').read_text();tree=ast.parse(code)
        child=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='CHILD' for t in n.targets));ast.parse(child)
        self.assertIn("s.bind(('127.0.0.1',0))",child);self.assertIn('errno.EPERM,errno.EACCES',child)
        self.assertIn("args=['-I','-B','-c',CHILD",code)
        self.assertIn("init.protocol_version,'2025-11-25'",code)
        self.assertNotIn('init.protocolVersion',code)
        harness=(ROOT/'qa/mcp_psd_pair_sdk_ci_proof.py').read_text();self.assertIn("'test_mcp_psd_bottom_first_pair_sdk.PairProtocol.test_real_sdk_preview_separate_export_and_rejections'",harness);self.assertIn('and not result.skipped',harness)
if __name__=='__main__':unittest.main()
