"""Pure independent literal fixture/guard check; no official SDK runtime."""
import ast,base64,gzip,hashlib,json,subprocess,unittest
from pathlib import Path
from premiere_declared_clock_plan import preview_request
ROOT=Path(__file__).resolve().parents[1]
PRIOR='d741aa624c06f114a8789942e5445d6951c8b87f'
class Static(unittest.TestCase):
    def source(self):
        tree=ast.parse((ROOT/'qa/test_mcp_premiere_declared_plan_sdk.py').read_text())
        allowed={'PROFILE','FPS','STEP','ORIGINS','CUTS','SECRET','CHILD','DEFAULT'}
        selected=[n for n in tree.body if isinstance(n,ast.Assign) and all(isinstance(t,ast.Name) and t.id in allowed for t in n.targets)
            or isinstance(n,ast.FunctionDef) and n.name in ('sha','uid','graph','clocks','pack','expected','scenarios','malformed')]
        env={'hashlib':hashlib,'json':json,'base64':base64,'gzip':gzip}
        exec(compile(ast.Module(body=selected,type_ignores=[]),'<independent-oracle>','exec'),env);return env
    def test_independent_raw_gzip_and_rebind_exact(self):
        env=self.source();cases=env['scenarios']();self.assertEqual(len(cases),3)
        for raw,want in cases:self.assertEqual(preview_request(raw),want)
        self.assertEqual(cases[0][1]['cuts'],cases[1][1]['cuts'])
        self.assertNotEqual(cases[0][1]['planDigest'],cases[1][1]['planDigest'])
        self.assertNotEqual(cases[0][1]['planDigest'],cases[2][1]['planDigest'])
        self.assertEqual(cases[2][1]['cuts'][0]['declaredSourceInFrame'],2)
        self.assertEqual(len(env['malformed']()),5)
        for raw in env['malformed']():
            with self.assertRaises(ValueError):preview_request(raw)
    def test_unchanged_prior_guard_and_exact_inventory(self):
        env=self.source()
        old=subprocess.check_output(['git','show',PRIOR+':qa/test_mcp_premiere_copy_capture_sdk.py'],cwd=ROOT).decode()
        child=next(ast.literal_eval(n.value) for n in ast.parse(old).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='CHILD' for t in n.targets))
        self.assertEqual(env['CHILD'],child)
        lock=(ROOT/'qa/mcp-sdk-arm64-ci-lock.txt').read_bytes()
        self.assertEqual(len(lock.splitlines()),28)
        self.assertEqual(hashlib.sha256(lock).hexdigest(),'d46dd07ad9d0490b0078b962909e4377955929d0aee788b6c49a00660c3c4c72')
        w=(ROOT/'.github/workflows/xch04-premiere-declared-plan-sdk-222.yml').read_text()
        oldw=subprocess.check_output(['git','show',PRIOR+':.github/workflows/xch15-copy-capture-sdk-219.yml'],cwd=ROOT).decode()
        needle='      - name: Provision exact official SDK wheels\n'
        self.assertEqual(w[w.index(needle):].replace('xch04-premiere-declared-plan-sdk-222','xch15-copy-capture-sdk-219')
            .replace('mcp_premiere_declared_plan_sdk_ci_proof.py','mcp_premiere_copy_capture_sdk_ci_proof.py'),oldw[oldw.index(needle):])
        self.assertIn('9fd83cc748c4b8bca619e3d7f8d7515cd408d0ef',w)
        self.assertNotIn('upload-artifact',w);self.assertNotIn('secrets.',w)
        h=(ROOT/'qa/mcp_premiere_declared_plan_sdk_ci_proof.py').read_text()
        oldh=subprocess.check_output(['git','show',PRIOR+':qa/mcp_premiere_copy_capture_sdk_ci_proof.py'],cwd=ROOT).decode()
        self.assertEqual(h[h.index('def denied():'):h.index('    print(json.dumps(')],oldh[oldh.index('def denied():'):oldh.index('    print(json.dumps(')])
        cases=next(ast.literal_eval(n.value) for n in ast.parse(h).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='CASES' for t in n.targets))
        self.assertEqual(cases,('test_mcp_premiere_declared_plan_sdk.DeclaredPlanProtocol.test_actual_sdk_default_unchanged_and_exact_declared_plan',))
if __name__=='__main__':unittest.main()
