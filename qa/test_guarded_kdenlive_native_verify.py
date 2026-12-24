"""Pure verify-only policy and command contract; no processes or media."""
from pathlib import Path
import unittest
from qa import guarded_kdenlive_native_verify as q
from qa import kdenlive_native_migration as m

ROOT=Path('/private/tmp/cut-kden-migration-fixture')
BUNDLE=Path('/Users/test/fixture/kdenlive.app')
BINARY=BUNDLE/'Contents/MacOS/kdenlive'


class GuardedKdenlivePolicy(unittest.TestCase):
    def test_strict_separate_policies(self):
        sig=q.fixed_policy('signature',BUNDLE,BINARY,ROOT)
        verify=q.fixed_policy('native-verify',BUNDLE,BINARY,ROOT)
        for policy in (sig,verify):
            self.assertIn('(deny default)',policy)
            self.assertIn('(deny network*)',policy)
            self.assertIn('(deny file-write*)',policy)
            self.assertNotIn('(allow default)',policy)
            self.assertNotIn('(allow process-fork)',policy)
            self.assertNotIn('(subpath "/Users")',policy)
            self.assertNotIn('(subpath "/private/tmp")',policy)
        self.assertIn('(allow process-exec (literal "/usr/bin/codesign"))',sig)
        self.assertNotIn('red.mp4',sig)
        self.assertNotIn('(allow file-write*',sig)
        self.assertIn('(allow process-exec (literal "'+str(BINARY)+'"))',verify)
        for name in m.SOURCE_NAMES.values():
            self.assertIn('(literal "'+str(ROOT/name)+'")',verify)
        write_lines=[r for r in verify.splitlines() if r.startswith('(allow file-write*')]
        self.assertEqual(len(write_lines),1)
        self.assertNotIn('fixture.kdenlive',write_lines[0])
        self.assertNotIn('.mp4',write_lines[0])
        for name in ('home','data','config','cache','tmp'):
            self.assertIn('(subpath "'+str(ROOT/'proof'/name)+'")',write_lines[0])

    def test_fixed_commands_and_environment(self):
        self.assertEqual(q.fixed_command('signature',BUNDLE,BINARY,ROOT)[6:],
                         ['/usr/bin/codesign','--verify','--deep','--strict',str(BUNDLE)])
        verify=q.fixed_command('native-verify',BUNDLE,BINARY,ROOT)
        self.assertEqual(verify[6:],[str(BINARY),'--no-welcome','--config',
                          str(ROOT/'proof/config/kdenliverc'),'--verify-file',
                          str(ROOT/'proof/fixture.kdenlive')])
        self.assertNotIn('--render',verify)
        env=q.fixed_environment(ROOT)
        self.assertEqual(env['QT_QPA_PLATFORM'],'offscreen')
        self.assertEqual(env['HOME'],str(ROOT/'proof/home'))
        self.assertNotIn('CUT_STUDIO_DATA',env)
        with self.assertRaises(ValueError):
            q.fixed_command('render',BUNDLE,BINARY,ROOT)
        with self.assertRaises(ValueError):
            q.fixed_policy('render',BUNDLE,BINARY,ROOT)
