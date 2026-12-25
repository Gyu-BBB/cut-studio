"""Pure mocked witness construction; never launch subprocess or plugin."""
import io
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from qa import vst3_parameter_snapshot_cli_witness as w
import audio_plugin_parameter_snapshot as codec

class Witness(unittest.TestCase):
    def test_exact_independent_fixtures_and_mock_subprocess_arguments(self):
        cases=iter(w.cases());root=Path('/private/tmp/owned-fixture');calls=[]
        def runner(args,**kw):
            kind,tail,body,expected=next(cases);calls.append(kind)
            self.assertEqual(args[:6],[str(w.EXE),'-I','-S','-B','-c','fixed owned code'])
            self.assertEqual(tuple(args[6:]),tail);self.assertEqual(kw['input'],body)
            self.assertEqual(kw['cwd'],root);self.assertEqual(kw['timeout'],w.TIMEOUT)
            self.assertEqual(kw['env'],{'PATH':'/usr/bin:/bin','LC_ALL':'C','LANG':'C'})
            self.assertTrue(kw['capture_output']);self.assertFalse(kw['check'])
            if kind=='refuse':return SimpleNamespace(returncode=1,stdout=b'',stderr=w.ERROR)
            return SimpleNamespace(returncode=0,stdout=expected,stderr=b'')
        with patch.object(w,'child_code',return_value='fixed owned code'):
            result=w.observe({},root,runner)
        self.assertEqual(len(calls),13);self.assertEqual(result['refusedCount'],9)
        for key in ('sdkLoaded','pluginLoaded','actualStateVerified','workerExecuted','projectWritten','publishingPermitted'):
            self.assertIs(result[key],False)

    def test_independent_expected_bytes_match_actual_in_memory_cli(self):
        for kind,args,body,expected in w.cases():
            out=io.BytesIO();err=io.StringIO()
            code=codec.main(list(args),input_bytes=io.BytesIO(body),output_bytes=out,error=err)
            w.check(SimpleNamespace(returncode=code,stdout=out.getvalue(),stderr=err.getvalue().encode()),kind,expected)

    def test_wrong_observation_and_unapproved_no_boundary(self):
        with self.assertRaises(ValueError):w.check(SimpleNamespace(returncode=0,stdout=b'',stderr=b''),'refuse',None)
        with self.assertRaises(ValueError):w.check(SimpleNamespace(returncode=1,stdout=b'',stderr=b'wrong'),'refuse',None)
        with self.assertRaises(ValueError):w.check(SimpleNamespace(returncode=0,stdout=b'{ }',stderr=b''),'export',b'{}')
        with self.assertRaises(ValueError):w.child_code({})
        with patch.dict(w.os.environ,{},clear=True),patch.object(w,'boundary') as boundary,patch.object(w,'observe') as observe,patch('builtins.print'):
            self.assertEqual(w.main(['--approve-vst3-snapshot-cli-witness']),1)
            boundary.assert_not_called();observe.assert_not_called()

if __name__=='__main__':unittest.main()
