"""Pure profile and local refusal checks only, no CLI or native actions."""
import datetime
import json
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

    def test_owned_crash_closed_discriminator(self):
        path='/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin/clang'
        t=datetime.datetime(2026,12,26,5,0,tzinfo=datetime.timezone.utc)
        start=t.timestamp()-.01; end=start+.5
        report={'pid':42,'procName':'clang','procPath':path,
                'procLaunch':'2026-12-26 05:00:00.000 +0000',
                'captureTime':'2026-12-26 05:00:01.001 +0000',
                'termination':{'namespace':'DYLD','reasons':["file system sandbox blocked mmap() of '/private/secret'"]}}
        def classify(obj):
            return NS['report_json'](b'{}\n'+json.dumps(obj).encode(),42,{('clang',path)},start,end)
        self.assertEqual(classify(report),{'processMatch':'exact','terminationNamespace':'DYLD','dyldMmap':'sandbox'})
        self.assertNotIn('secret',str(classify(report)))
        report['termination']['reasons']=["code signing blocked mmap() of 'secret'"]
        self.assertEqual(classify(report)['dyldMmap'],'signing')
        report['termination']['reasons'].append('file system sandbox blocked mmap() of X')
        self.assertEqual(classify(report)['dyldMmap'],'ambiguous')
        report['termination']['namespace']='secret'
        self.assertEqual(classify(report),{'processMatch':'exact','terminationNamespace':'other','dyldMmap':'notExplicit'})
        for key,value in [('pid',43),('pid',True),('procName','shell'),('procPath','/usr/bin/clang'),
                          ('captureTime','2026-12-26 05:00:20.000 +0000'),('procLaunch','2026-12-25 05:00:00.000 +0000')]:
            self.assertIsNone(classify({**report,key:value}),key)
        self.assertIsNone(NS['report_json'](b'{}\n{"secret":{},"secret":{}}',42,{('clang',path)},start,end))
        self.assertIsNone(NS['report_json'](b'broken',42,{('clang',path)},start,end))

    def test_diagnostic_refuses_nonhost(self):
        with patch.dict(os.environ,{},clear=True):
            self.assertIsNone(NS['report_snapshot']())

if __name__ == '__main__':
    unittest.main()
