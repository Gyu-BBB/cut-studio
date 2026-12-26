"""Static witness contract only; never launches native, SDK, or browser."""
import ast,hashlib,json
from pathlib import Path
import unittest
from qa import project_notes_http_bootstrap as boot
from qa import guarded_project_notes_http as guard

class ProjectNotesWitnessStatic(unittest.TestCase):
    def test_exact_full_nonmedia_namespace(self):
        root=boot.ROOT
        inv=(root/'qa/project_notes_http_tracked_inventory.json').read_bytes()
        raw=(root/'qa/project_notes_http_source_pins.json').read_bytes()
        self.assertEqual(hashlib.sha256(inv).hexdigest(),boot.INVENTORY)
        self.assertEqual(hashlib.sha256(raw).hexdigest(),boot.MANIFEST)
        names=json.loads(inv);pins=json.loads(raw)
        self.assertEqual(names,sorted(set(names)))
        self.assertEqual(set(pins),set(names)-boot.DEMO_MEDIA-{
            'qa/project_notes_http_bootstrap.py','qa/project_notes_http_source_pins.json','qa/project_notes_http_tracked_inventory.json'})
        self.assertEqual(len(pins),boot.PIN_COUNT)
        self.assertEqual(len(boot.DEMO_MEDIA),5)
        for n,h in pins.items():self.assertEqual(hashlib.sha256(boot.read(root/n)).hexdigest(),h,n)
        source=(root/'qa/project_notes_http_bootstrap.py').read_text()
        calls=[n for n in ast.walk(ast.parse(source)) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='git_head']
        self.assertEqual(len(calls),1)
        self.assertIn('if parent:need(git_head()==head)',source)
        self.assertIn("'rev-parse','HEAD'",source)
        self.assertNotIn("'status','--porcelain'",source)
        self.assertNotIn("'ls-files'",source)
        fixture=(root/'qa/project_notes_http_fixture.py').read_text()
        self.assertNotIn('sys.path[:0]',fixture)
        self.assertIn("'--child'",source)
        self.assertIn("sys._cut_project_notes_bootstrap_code,'serve'",fixture)
        self.assertIn("sys._cut_project_notes_bootstrap_code,'control'",fixture)
    def test_closed_evidence_and_scope(self):
        log='\n'.join(guard.PREFIX+s for s in guard.STAGES)+'\n'+guard.PROOF+json.dumps(guard.EXPECTED)
        self.assertEqual(guard.diagnostic(log)['proof'],guard.EXPECTED)
        for key in ('browserVerified','uiUndoRedoVerified','staleUiRevisionRuntimeVerified','mcpVerified'):
            self.assertIs(guard.EXPECTED[key],False)
            self.assertIsNone(guard.diagnostic(log.replace('"'+key+'": false','"'+key+'": true'))['proof'])
        with self.assertRaises(ValueError):guard.exact_pins()

if __name__=='__main__':unittest.main()
