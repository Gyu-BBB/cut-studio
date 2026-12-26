"""Pure profile and local refusal checks only, no CLI or native actions."""
import os
from pathlib import Path
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).with_name('aud10_ci_fixed_proof.py').resolve()
NS = {'__file__': str(SOURCE), '__name__': '_candidate'}
exec(compile(SOURCE.read_bytes(), str(SOURCE), 'exec'), NS)


class TestHeldCI(unittest.TestCase):
    def test_profile_exact_scope_no_network(self):
        stage=Path('/private/tmp/scratch')
        tool=Path('/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain')
        sdk=Path('/Applications/Xcode.app/Contents/Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk')
        clang=tool/'usr/bin/clang'
        s=NS['compiler_profile'](stage,tool,sdk,[clang])
        self.assertIn('(deny default)',s)
        self.assertIn('(deny network*)',s)
        self.assertIn(f'(allow process-exec (literal "{clang}"))',s)
        self.assertIn(f'(allow file-write* (subpath "{stage}"))',s)
        self.assertNotIn('(allow network',s)
        self.assertNotIn('(allow default',s)
        self.assertNotIn('(subpath "/Users',s)
        self.assertNotIn('(subpath "/private/tmp")', s)
        self.assertNotIn('(subpath "/")',s)

    def test_refuse_local_before_child(self):
        with patch.dict(os.environ,{},clear=True):
            with self.assertRaisesRegex(RuntimeError,'not fixed hosted proof'):
                NS['hosted']()

    def test_missing_policy_refuses_spawn(self):
        with patch('subprocess.Popen') as child:
            with self.assertRaisesRegex(RuntimeError,'missing strict policy'):
                NS['run'](['/usr/bin/true'],Path('/private/tmp/scratch'),policy=None)
            child.assert_not_called()

if __name__ == '__main__':
    unittest.main()
