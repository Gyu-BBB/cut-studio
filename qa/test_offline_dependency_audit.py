from pathlib import Path
import tempfile
import unittest

from offline_dependency_audit import audit, direct_link_counts


class OfflineDependencyAuditQA(unittest.TestCase):
    def test_classification_and_nonfree(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ('python','ffmpeg','ffprobe'):
                p=Path(folder)/name;p.touch();p.chmod(0o700)
            def runner(args):
                if args[0].endswith('xcode-select'):return '/tools\n'
                if args[0].endswith('lipo'):return 'arm64 x86_64\n'
                if args[0].endswith('otool'):
                    return f'{args[-1]}:\n\t/usr/lib/libSystem.B.dylib (compatibility version 1.0.0, current version 2.0.0)\n\t@executable_path/../Frameworks/lib a.dylib (compatibility version 1.0.0, current version 2.0.0)\n'
                name=Path(args[0]).name
                return f'{name} version 9.1\nconfiguration: --enable-nonfree --enable-gpl --enable-shared --prefix="/private path"\n'
            result=audit(folder,runner,Path(folder)/'python')
            self.assertEqual(result['status'],'known_blockers')
            self.assertEqual(result['direct_distribution_blockers'],[
                'python:relative_loader','ffmpeg:relative_loader','ffmpeg:nonfree_build',
                'ffprobe:relative_loader','ffprobe:nonfree_build'])
            self.assertFalse(result['redistribution_rights_verified'])
            self.assertFalse(result['independent_runtime_verified'])
            self.assertNotIn(folder,str(result))

    def test_clean_direct_links_still_not_certified(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ('python','ffmpeg','ffprobe'):
                p=Path(folder)/name;p.touch();p.chmod(0o700)
            def runner(args):
                if args[0].endswith('xcode-select'):return '/tools\n'
                if args[0].endswith('lipo'):return 'arm64\n'
                if args[0].endswith('otool'):return f'{args[-1]}:\n'
                return f'{Path(args[0]).name} version 9.1\nconfiguration: --enable-gpl\n'
            result=audit(folder,runner,Path(folder)/'python')
            self.assertEqual(result['status'],'requires_independent_validation')
            self.assertFalse(result['transitive_closure_verified'])
            self.assertFalse(result['redistribution_rights_verified'])

    def test_malformed_listing(self):
        for string in ('', 'x:\nnope\n', 'warning\n'):
            with self.assertRaises(ValueError):direct_link_counts(string)
        self.assertEqual(direct_link_counts('x:\n\t/opt/homebrew/lib/a.dylib (compatibility version 1, current version 2)\n')['absolute_external'],1)
