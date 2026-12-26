"""Prepared static inspection only; actual SDK remains independently held."""
import ast
import hashlib
import subprocess
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
PRIOR='33a4d0bd2ac38bcf5f12620b4266613204cb5394'
def child(text):
    return next(ast.literal_eval(n.value) for n in ast.parse(text).body if isinstance(n,ast.Assign)
                and any(isinstance(t,ast.Name) and t.id=='CHILD' for t in n.targets))
class Static(unittest.TestCase):
    def prior(self,path):return subprocess.check_output(['git','show',PRIOR+':'+path],cwd=ROOT).decode()
    def test_exact_previous_guard_and_hash_lock(self):
        test=(ROOT/'qa/test_mcp_tagged_note_links_sdk.py').read_text()
        self.assertEqual(child(test),child(self.prior('qa/test_mcp_project_note_links_sdk.py')))
        lock=(ROOT/'qa/mcp-sdk-arm64-ci-lock.txt').read_bytes()
        self.assertEqual(len(lock.splitlines()),28)
        self.assertEqual(hashlib.sha256(lock).hexdigest(),'d46dd07ad9d0490b0078b962909e4377955929d0aee788b6c49a00660c3c4c72')
        workflow=(ROOT/'.github/workflows/mcp-tagged-note-links-sdk-233.yml').read_text()
        old=self.prior('.github/workflows/mcp-project-note-links-sdk-232.yml')
        needle='      - name: Provision exact official SDK wheels\n'
        self.assertEqual(workflow[workflow.index(needle):].replace('mcp-tagged-note-links-sdk-233','mcp-project-note-links-sdk-232').replace('mcp_tagged_note_links_sdk_ci_proof.py','mcp_project_note_links_sdk_ci_proof.py'),old[old.index(needle):])
        self.assertIn('3205a85e41d1cb475ab57e96a6413719ccba6421',workflow)
        self.assertNotIn('upload-artifact',workflow);self.assertNotIn('secrets.',workflow)
        h=(ROOT/'qa/mcp_tagged_note_links_sdk_ci_proof.py').read_text()
        oldh=self.prior('qa/mcp_project_note_links_sdk_ci_proof.py')
        self.assertEqual(h[h.index('def denied():'):h.index('    print(json.dumps(')],oldh[oldh.index('def denied():'):oldh.index('    print(json.dumps(')])
        cases=next(ast.literal_eval(n.value) for n in ast.parse(h).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='CASES' for t in n.targets))
        self.assertEqual(cases,('test_mcp_tagged_note_links_sdk.TaggedNoteLinksProtocol.test_actual_sdk_tagged_note_anchors_and_raw_gate',))
if __name__=='__main__':unittest.main()
