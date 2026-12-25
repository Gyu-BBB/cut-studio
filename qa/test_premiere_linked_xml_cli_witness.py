"""Pure witness invariants, no subprocess invocation."""
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from qa import premiere_linked_xml_cli_witness as w
import premiere_xml_linked_roundtrip as linked


class WitnessPure(unittest.TestCase):
    def test_independent_fixture_matches_exact_expected_schema(self):
        values=w.fixture_bytes()
        for variant,name in (('same','rewritten.xml'),('changed','changed.xml')):
            got=linked.compare(values['before.xml'].decode(),values[name].decode())
            self.assertEqual(got,w.expected(changed=variant=='changed'))
        with self.assertRaises(ValueError):
            linked.compare(values['before.xml'].decode(),values['invalid.xml'].decode())

    def test_parent_stdlib_path_allowlist_rejects_site_and_project_injection(self):
        prefix=w.PY_PREFIX
        safe=[str(prefix/'lib/python313.zip'),str(prefix/'lib/python3.13'),str(prefix/'lib/python3.13/lib-dynload')]
        w.trusted_stdlib_paths(safe)
        for bad in (safe+[''],safe+['relative'],safe+[str(w.ROOT)],safe+[str(prefix/'lib/python3.13/site-packages')],
                    safe+['/private/tmp/injected'],safe+[safe[1]],safe[:1]):
            with self.assertRaises(ValueError):w.trusted_stdlib_paths(bad)

    def test_fixed_cli_only_variants_and_private_output(self):
        owned=Path('/private/tmp/cut-premiere-linked-cli-test')
        self.assertEqual(w.command(owned,'same'),[w.PY,'-I','-S','-B',str(w.ROOT/'qa/premiere_xml_comparison.py'),
            '--linked-av',str(owned/'before.xml'),str(owned/'rewritten.xml')])
        self.assertNotIn('--linked-av',w.command(owned,'ordinary'))
        with self.assertRaises(ValueError):w.command(owned,'external')
        with self.assertRaises(ValueError):w.command(Path('/private/tmp/other'),'same')
        with patch('subprocess.run',side_effect=AssertionError('unexpected CLI launch')) as launch:
            good=SimpleNamespace(stdout=json.dumps(w.expected()).encode(),stderr=b'',returncode=0)
            w.verify_output(good,'same',owned)
            bad=w.expected();bad['projectWrapperLabelMatches']=True
            bad['mediaOpened']=True
            with self.assertRaises(ValueError):w.verify_output(SimpleNamespace(stdout=json.dumps(bad).encode(),stderr=b'',returncode=0),'same',owned)
            with self.assertRaises(ValueError):w.verify_output(SimpleNamespace(stdout=good.stdout,stderr=str(owned).encode(),returncode=0),'same',owned)
            with self.assertRaises(ValueError):w.verify_output(SimpleNamespace(stdout=good.stdout,stderr=b'',returncode=1),'same',owned)
            launch.assert_not_called()


if __name__=='__main__':unittest.main()
