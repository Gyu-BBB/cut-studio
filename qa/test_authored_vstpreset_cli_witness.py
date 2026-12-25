"""Pure mocked witness; no subprocess, filesystem output, SDK or plugin."""
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from qa import authored_vstpreset_cli_witness as w

class Witness(unittest.TestCase):
    def test_mocked_exact_cli_arguments_and_expected_results(self):
        raw=b'owned fixture';root=Path('/private/tmp/cut-fixture');cases=iter(w.cases());calls=[]
        def mocked(args,**kwargs):
            kind,expected_args,data,fixture,index=next(cases);calls.append(args)
            self.assertEqual(args[:6],[str(w.EXE),'-I','-S','-B','-c','isolated owned code'])
            self.assertEqual(tuple(args[6:]),expected_args);self.assertEqual(kwargs['input'],data)
            self.assertEqual(kwargs['cwd'],root);self.assertEqual(kwargs['timeout'],w.TIMEOUT)
            self.assertEqual(kwargs['env'],{'PATH':'/usr/bin:/bin','LC_ALL':'C','LANG':'C'})
            self.assertTrue(kwargs['capture_output']);self.assertFalse(kwargs['check'])
            if kind=='refuse':return SimpleNamespace(returncode=1,stdout=b'',stderr=w.ERROR)
            out=fixture if kind=='write' else json.dumps(w.expected_inspection(index)).encode()+b'\n'
            return SimpleNamespace(returncode=0,stdout=out,stderr=b'')
        with patch.object(w,'child_code',return_value='isolated owned code'):
            result=w.observe(raw,root,mocked)
        self.assertEqual(len(calls),14);self.assertEqual(result['refusedCount'],6)
        for k in ('sdkLoaded','pluginLoaded','controllerMutated','projectWritten','externalPresetCompatibilityVerified','publishingPermitted'):
            self.assertIs(result[k],False)

    def test_exact_fixtures_and_refusal_on_different_observation(self):
        self.assertEqual([len(x) for x in w.FIXTURES],[112]*4)
        for result in (SimpleNamespace(returncode=0,stdout=b'',stderr=b''),
                       SimpleNamespace(returncode=1,stdout=b'x',stderr=w.ERROR),
                       SimpleNamespace(returncode=1,stdout=b'',stderr=b'wrong')):
            with self.assertRaises(ValueError):w.check(result,'refuse',None,None)
        expected=w.expected_inspection(0);expected['pluginLoaded']=0
        with self.assertRaises(ValueError):w.check(SimpleNamespace(returncode=0,stdout=json.dumps(expected).encode()+b'\n',stderr=b''),'inspect',None,0)
        with self.assertRaises(ValueError):w.child_code(b'altered source')

    def test_unapproved_refusal_before_boundary_or_launch(self):
        with patch.dict(w.os.environ,{},clear=True),patch.object(w,'boundary') as boundary,patch.object(w,'observe') as observe,patch('builtins.print'):
            self.assertEqual(w.main(['--approve-authored-preset-cli-witness']),1)
            boundary.assert_not_called();observe.assert_not_called()

if __name__=='__main__':unittest.main()
