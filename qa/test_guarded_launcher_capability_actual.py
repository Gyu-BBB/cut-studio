"""Pure source/trace/oracle checks; never call main or child."""
import json
from types import SimpleNamespace
import unittest
from qa import guarded_launcher_capability_actual as w
import offline_media_routes as routes


class WitnessPure(unittest.TestCase):
    def trace(self):
        calls=[]
        body=b'\0'*4+b'ftyp'+b'\0'*150
        def run(args,data):
            calls.append((args,data))
            return SimpleNamespace(returncode=0,stdout=body if len(calls)==5 else b'h264\naac\n' if len(calls)==6 else b'fixture',stderr=b'')
        trace=w.Trace(run)
        for i,args in enumerate(w.sequences()):trace(args,body if i==5 else None)
        return trace,calls

    def fixture_report(self):
        inventory={}
        for requirements in routes.ROUTES.values():
            for req in requirements:
                kind,name=req.split(':');inventory.setdefault(kind,set()).add(name)
        return list(routes.report_rows(inventory,smoke=True))

    def test_exact_trace_and_aggregate_oracle(self):
        trace,calls=self.trace()
        self.assertEqual(trace.count,11)
        self.assertEqual(len(calls),11)
        proof=w.report_proof(self.fixture_report(),trace)
        self.assertEqual(w.valid_proof(json.dumps(proof).encode()),proof)
        self.assertEqual(proof['listed'],16)
        self.assertFalse(proof['optionalExecutionVerified'])
        self.assertFalse(proof['cleanInstallVerified'])
        self.assertFalse(proof['redistributionRightsVerified'])

    def test_altered_command_or_unbound_media_refused(self):
        trace=w.Trace(lambda *_:self.fail('unexpected subprocess'))
        with self.assertRaises(ValueError):trace([str(w.FFMPEG),'-protocols'])
        trace.count=5;trace.media=b'fixed'
        with self.assertRaises(ValueError):trace(w.sequences()[5],b'other')

    def test_wrong_probe_or_missing_output_refused(self):
        for output in (b'vp9\naac\n',b'h264\n'):
            trace=w.Trace(lambda *_:SimpleNamespace(returncode=0,stdout=output,stderr=b''))
            trace.count=5;trace.media=b'fixed'
            with self.assertRaises(ValueError):trace(w.sequences()[5],b'fixed')
        trace=w.Trace(lambda *_:SimpleNamespace(returncode=1,stdout=b'',stderr=b''))
        with self.assertRaises(ValueError):trace(w.sequences()[0])

    def test_missing_unknown_and_optional_execution_never_promoted(self):
        trace,_=self.trace();notes=self.fixture_report()
        notes[10]=notes[10].replace('목록 확인','목록 누락')
        result=w.report_proof(notes,trace)
        self.assertEqual(result['listed'],15);self.assertEqual(result['missing'],1)
        self.assertEqual(w.valid_proof(json.dumps(result).encode()),result)
        notes[10]=notes[10].replace('실행 미검증','출력 검사 통과')
        with self.assertRaises(ValueError):w.report_proof(notes,trace)
        result['optionalExecutionVerified']=True
        with self.assertRaises(ValueError):w.valid_proof(json.dumps(result).encode())

    def test_command_no_port_network_or_user_data(self):
        self.assertEqual(w.command(w.ROOT)[2],'15')
        self.assertIn('(deny network*)',w.PROFILE)
        self.assertIn('(deny file-write*)',w.PROFILE)
        self.assertIn('(deny file-read* (subpath "/Users"))',w.PROFILE)
        self.assertNotIn('allow network',w.PROFILE)
        self.assertTrue(all('http' not in a and 'localhost' not in a for args in w.sequences() for a in args))
        self.assertEqual(w.environment(w.ROOT)['CUT_STUDIO_MEDIA_BIN'],str(w.FFMPEG.parent))
        self.assertEqual(set(w.EXPECTED_LABELS),set(routes.ROUTE_LABELS.values()))


if __name__=='__main__':unittest.main()
