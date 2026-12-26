"""Pure test manifest/selection verification, never imports the external SDK."""
import ast,importlib.util,pathlib,unittest
ROOT=pathlib.Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('targeted',ROOT/'mcp_192_targeted_regression.py')
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class TargetedStatic(unittest.TestCase):
    def test_exact_sources(self):
        m.verify_pins()
    def test_named_methods_exist(self):
        self.assertEqual(len(m.CASES),23)
        self.assertEqual(len(set(m.CASES)),23)
        for case in m.CASES:
            mod,cls,method=case.split('.')
            path=ROOT/(mod+'.py') if mod!='__main__' else ROOT/'mcp_192_targeted_regression.py'
            tree=ast.parse(path.read_text());klass=[n for n in tree.body if isinstance(n,ast.ClassDef) and n.name==cls]
            self.assertEqual(len(klass),1)
            self.assertEqual(sum(isinstance(n,ast.FunctionDef) and n.name==method for n in klass[0].body),1)
        self.assertNotIn('test_mcp_capability_report.CapabilityReportQA.test_real_mode_catalog_matches_tools_list_without_assets_or_projects',m.CASES)
    def test_existing_guard_preserved(self):
        path=ROOT.parent/'.github/workflows/mcp-192-targeted-regression.yml';s=path.read_text()
        self.assertIn("profile='(version 1)(allow default)(deny network*)'",s)
        self.assertEqual(s.count('/usr/bin/sandbox-exec -p "$profile"'),3)
        for token in ('--require-hashes','--only-binary=:all:','--no-index','persist-credentials: false','env -i','macos-26','CUT_MCP_PREFLIGHT_DIR="$GITHUB_WORKSPACE"'):
            self.assertIn(token,s)
        self.assertNotIn('upload-artifact',s)
if __name__=='__main__':unittest.main()
