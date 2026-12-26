"""Pure literal wire-case and source guard comparison; no SDK invocation."""
import ast,base64,hashlib,json,subprocess,unittest
from pathlib import Path
from mcp_approved_premiere_copy_capture import check_pair
from mcp_read_store import ReadFault
ROOT=Path(__file__).resolve().parents[1]
class HeldSdk(unittest.TestCase):
    def source(self):
        path=ROOT/'qa/test_mcp_premiere_copy_capture_sdk.py'
        tree=ast.parse(path.read_text());selected=[]
        for n in tree.body:
            if isinstance(n,ast.Assign) and all(isinstance(x,ast.Name) and x.id in ('PAIR','CHILD','DEFAULT') for x in n.targets):selected.append(n)
            if isinstance(n,ast.FunctionDef) and n.name in ('sha','capture','pair','expected','scenarios','malformed'):selected.append(n)
        env={'hashlib':hashlib,'json':json,'base64':base64}
        exec(compile(ast.Module(body=selected,type_ignores=[]),str(path),'exec'),env)
        return env
    def test_independent_literal_pairs_and_failures(self):
        env=self.source()
        self.assertEqual(len(env['scenarios']()),4)
        for raw,want in env['scenarios']():self.assertEqual(check_pair(raw),want)
        self.assertEqual(len(env['malformed']()),4)
        for raw in env['malformed']():
            with self.assertRaises(ReadFault):check_pair(raw)
    def test_exact_prior_child_wheel_and_hosted_boundary(self):
        env=self.source();old=subprocess.check_output(['git','show','ff2f430:qa/test_mcp_mlt_elementary_plan_sdk.py'],cwd=ROOT).decode()
        child=next(ast.literal_eval(n.value) for n in ast.parse(old).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='CHILD' for t in n.targets))
        self.assertEqual(env['CHILD'],child)
        lock=(ROOT/'qa/mcp-sdk-arm64-ci-lock.txt').read_bytes()
        self.assertEqual(len(lock.splitlines()),28)
        self.assertEqual(hashlib.sha256(lock).hexdigest(),'d46dd07ad9d0490b0078b962909e4377955929d0aee788b6c49a00660c3c4c72')
        workflow=(ROOT/'.github/workflows/xch15-copy-capture-sdk-219.yml').read_text()
        oldwf=subprocess.check_output(['git','show','ff2f430:.github/workflows/mcp-mlt-native-profile-proof.yml'],cwd=ROOT).decode()
        a='      - name: Provision exact official SDK wheels\n'
        current=workflow[workflow.index(a):].replace('xch15-copy-capture-sdk-219','mcp-mlt-native-profile-210').replace('mcp_premiere_copy_capture_sdk_ci_proof.py','mcp_mlt_native_profile_sdk_ci_proof.py')
        self.assertEqual(current,oldwf[oldwf.index(a):])
        self.assertIn('fccf893f41f973a6b2033c37a123e4c3960151bc',workflow)
        self.assertNotIn('upload-artifact',workflow);self.assertNotIn('secrets.',workflow)
        harness=(ROOT/'qa/mcp_premiere_copy_capture_sdk_ci_proof.py').read_text()
        oldh=subprocess.check_output(['git','show','ff2f430:qa/mcp_mlt_native_profile_sdk_ci_proof.py'],cwd=ROOT).decode()
        self.assertEqual(harness[harness.index('def denied():'):harness.index('    print(json.dumps(')],oldh[oldh.index('def denied():'):oldh.index('    print(json.dumps(')])
        parsed=ast.parse(harness);cases=next(ast.literal_eval(n.value) for n in parsed.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='CASES' for t in n.targets))
        self.assertEqual(cases,('test_mcp_premiere_copy_capture_sdk.CaptureProtocol.test_actual_sdk_default_unchanged_and_exact_pair_readonly',))
if __name__=='__main__':unittest.main()
