"""Pure exact independent wire oracle and immutable hosted protection; no SDK."""
import ast,hashlib,json,unittest
from pathlib import Path
from mcp_mlt_native_profile_plan import assess
from mcp_mlt_elementary_plan import assess as old

ROOT=Path(__file__).resolve().parents[1]
class HeldNativeProfileSdk(unittest.TestCase):
    def oracle(self):
        file=ROOT/'qa/test_mcp_mlt_native_profile_plan_sdk.py';tree=ast.parse(file.read_text())
        allowed={'SECRET','FORM','OLD','CASES'};selected=[]
        for n in tree.body:
            if isinstance(n,ast.Assign) and all(isinstance(t,ast.Name) and t.id in allowed for t in n.targets):selected.append(n)
            if isinstance(n,ast.FunctionDef) and n.name in ('authored','sha','expected'):selected.append(n)
        env={'hashlib':hashlib,'json':json};exec(compile(ast.Module(body=selected,type_ignores=[]),str(file),'exec'),env);return env
    def test_independent_literal_profiles_and_cross_scope(self):
        e=self.oracle()
        for i in range(3):
            raw=e['authored'](i);want=e['expected'](raw,i)
            self.assertEqual(assess(raw),want);self.assertEqual((want['cutCount'],want['cutFrames'],want['gapCount'],want['gapFrames'],want['totalFrames']),(3,6,2,3,9))
            if i<2:
                with self.assertRaises(ValueError):old(raw)
            else:
                self.assertEqual(old(raw),e['expected'](raw,i,e['OLD']))
                self.assertNotEqual(old(raw)['planSha256'],want['planSha256'])
        raw=e['authored'](0)
        for invalid in (raw.replace(b'display_aspect_num="9"',b'display_aspect_num="16"'),raw.replace(b'frame_rate_den="1"',b'frame_rate_den="1001"'),raw.replace(b'</playlist>',b'<filter/></playlist>'),raw.replace((e['SECRET']+'_one.mp4').encode(),b'https://never-open.invalid/private.mp4')):
            with self.assertRaises(ValueError):assess(invalid)
    def test_immutable_guard_lock_and_actual_case_inventory(self):
        lock=(ROOT/'qa/mcp-sdk-arm64-ci-lock.txt').read_bytes()
        self.assertEqual(hashlib.sha256(lock).hexdigest(),'d46dd07ad9d0490b0078b962909e4377955929d0aee788b6c49a00660c3c4c72');self.assertEqual(len(lock.splitlines()),28)
        workflow=(ROOT/'.github/workflows/mcp-mlt-native-profile-proof.yml').read_text()
        for token in ("branches: ['feature/mcp-mlt-native-profile-sdk-210']","github.ref == 'refs/heads/feature/mcp-mlt-native-profile-sdk-210'",
                      '83fb7e6c201b4ad0ab2edf8c5f64579f2436a353','runs-on: macos-26','Python/3.13.17/arm64/bin/python3',
                      '--only-binary=:all:','--require-hashes','--no-index','(deny network*)','persist-credentials: false'):
            self.assertIn(token,workflow)
        self.assertNotIn('upload-artifact',workflow);self.assertNotIn('secrets.',workflow)
        oldfile=ROOT/'qa/test_mcp_mlt_elementary_plan_sdk.py';oldtext=oldfile.read_text()
        tree=ast.parse(oldtext);child=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='CHILD' for t in n.targets))
        ast.parse(child);self.assertIn("s.bind(('127.0.0.1',0))",child);self.assertIn('errno.EPERM,errno.EACCES',child)
        code=(ROOT/'qa/test_mcp_mlt_native_profile_plan_sdk.py').read_text();ast.parse(code)
        for token in ("from test_mcp_mlt_elementary_plan_sdk import CHILD","args=['-I','-B','-c',CHILD","init.protocol_version,'2025-11-25'",'t.input_schema','t.output_schema','{TOOL,OLD_TOOL}','MLT_NATIVE_PROFILE_PLAN_DIGEST_MISMATCH','MLT_ELEMENTARY_PLAN_UNSUPPORTED'):
            self.assertIn(token,code)
        harness=(ROOT/'qa/mcp_mlt_native_profile_sdk_ci_proof.py').read_text();tree=ast.parse(harness)
        cases=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='CASES' for t in n.targets))
        self.assertEqual(cases,('test_mcp_readonly.ProtocolTest.test_sdk_initialize_discovery_read_and_rejections',
        'test_mcp_readonly.ProtocolTest.test_sdk_saved_guides_are_revision_pinned_and_redacted',
        'test_mcp_readonly.ProtocolTest.test_sdk_split_batch_exact_geometry_and_atomic_rejection',
        'test_mcp_approved_copy.ApprovedTest.test_protocol_default_and_scoped_real_write',
        'test_mcp_mlt_elementary_plan_sdk.MltProtocol.test_real_sdk_exclusive_plan_and_rejections',
        'test_mcp_mlt_native_profile_plan_sdk.NativeProfileProtocol.test_real_sdk_native_profile_scope_and_cross_preview'))
        for token in ('and not result.skipped',"'sourceMediaTested': False","'nativeImportTested': False","'renderTested': False","'externalHostTested': False","'allFeatureCoverage': False"):self.assertIn(token,harness)
if __name__=='__main__':unittest.main()
