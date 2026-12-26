"""Prepared static wire-fixture and guard provenance inspection, no SDK execution."""
import ast
import hashlib
import subprocess
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
PRIOR='8c7311f9c65eabe11f0b6c4fd5544d58b56021e6'
def child(text):
    return next(ast.literal_eval(n.value) for n in ast.parse(text).body if isinstance(n,ast.Assign)
                and any(isinstance(t,ast.Name) and t.id=='CHILD' for t in n.targets))
class Static(unittest.TestCase):
    def prior(self,path):
        return subprocess.check_output(['git','show',PRIOR+':'+path],cwd=ROOT).decode()
    def test_guard_and_wheel_pins_unchanged(self):
        test=(ROOT/'qa/test_mcp_project_note_links_sdk.py').read_text()
        self.assertEqual(child(test),child(self.prior('qa/test_mcp_premiere_declared_plan_sdk.py')))
        lock=(ROOT/'qa/mcp-sdk-arm64-ci-lock.txt').read_bytes()
        self.assertEqual(len(lock.splitlines()),28)
        self.assertEqual(hashlib.sha256(lock).hexdigest(),'d46dd07ad9d0490b0078b962909e4377955929d0aee788b6c49a00660c3c4c72')
        workflow=(ROOT/'.github/workflows/mcp-project-note-links-sdk-232.yml').read_text()
        old=self.prior('.github/workflows/xch04-premiere-declared-plan-sdk-222.yml')
        needle='      - name: Provision exact official SDK wheels\n'
        self.assertEqual(workflow[workflow.index(needle):].replace('mcp-project-note-links-sdk-232','xch04-premiere-declared-plan-sdk-222').replace('mcp_project_note_links_sdk_ci_proof.py','mcp_premiere_declared_plan_sdk_ci_proof.py'),old[old.index(needle):])
        self.assertIn('c2d060f42eb07ef2287d8b1035a35fe6bb63cc4b',workflow)
        self.assertNotIn('upload-artifact',workflow);self.assertNotIn('secrets.',workflow)
        h=(ROOT/'qa/mcp_project_note_links_sdk_ci_proof.py').read_text()
        oldh=self.prior('qa/mcp_premiere_declared_plan_sdk_ci_proof.py')
        self.assertEqual(h[h.index('def denied():'):h.index('    print(json.dumps(')],oldh[oldh.index('def denied():'):oldh.index('    print(json.dumps(')])
        cases=next(ast.literal_eval(n.value) for n in ast.parse(h).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='CASES' for t in n.targets))
        self.assertEqual(cases,('test_mcp_project_note_links_sdk.NoteLinksProtocol.test_actual_sdk_exact_note_anchors_and_isolation',))
if __name__=='__main__':unittest.main()
