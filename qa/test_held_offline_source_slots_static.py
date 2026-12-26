"""Pure static source-witness contract; no app or runtime execution."""
import ast
import re
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
FILE=ROOT/'qa/held_offline_source_slots_acceptance.py'


class HeldSourceSlots(unittest.TestCase):
    def test_bound_archive_pins_and_commands(self):
        code=FILE.read_text();tree=ast.parse(code)
        assignments={t.id:n.value for n in tree.body if isinstance(n,ast.Assign) for t in n.targets if isinstance(t,ast.Name)}
        # Frozen roots are opaque placeholders for this pure read-only test.
        env={'OLD':'old','NEW':'new'}
        node=ast.Expression(assignments['FROZEN'])
        pins=eval(compile(node,str(FILE),'eval'),{'__builtins__':{}},env)
        self.assertEqual([(p['count'],p['archiveBytes'],p['expanded']) for p in pins],[(523,1691049,5370157),(545,1794268,5683627)])
        self.assertEqual([p['version'] for p in pins],['0.191.0','0.192.0'])
        self.assertNotEqual(pins[0]['archiveSha256'],pins[1]['archiveSha256'])
        for p in pins:
            for k in ('archiveSha256','manifestSha256','inventorySha256'):self.assertRegex(p[k],r'^[0-9a-f]{64}$')
        for token in ('protocol.allow=never','GIT_NO_LAZY_FETCH','GIT_NO_REPLACE_OBJECTS','source.build(pin[\x27root\x27],path)',
                      'archive_check(path,pin)','slots.prepare(root,path,pin[\x27archiveSha256\x27],approved=True)',
                      'networkDenied','qaCompleted\x27:False','runtimeExecuted\x27:False','ownedScratchRemoved',
                      'start_new_session=True','gone(proc.pid)','guard.enforce(sample,starting)','fresh_idle'):
            self.assertIn(token,code)
        self.assertNotIn('os.system(',code)
    def test_independent_gate_refusal_count_and_no_runtime(self):
        code=FILE.read_text();tree=ast.parse(code)
        funcs={n.name:n for n in tree.body if isinstance(n,ast.FunctionDef)}
        self.assertIn('refusals',funcs);self.assertIn('archive_check',funcs);self.assertIn('verify_independent',funcs)
        self.assertIn('counts==9',ast.get_source_segment(code,funcs['refusals']))
        archive=ast.get_source_segment(code,funcs['archive_check'])
        self.assertIn('io.BytesIO(raw)',archive);self.assertIn("pin['archiveSha256']",archive)
        self.assertNotIn('source.checked',archive)
        for forbidden in ('/api/','server.py','ffmpeg','ffprobe','subprocess.run('):
            self.assertNotIn(forbidden,ast.get_source_segment(code,funcs['main']))

if __name__=='__main__':unittest.main()
