import subprocess
import unittest

import exchange_preflight as qc


class ExchangePreflightTests(unittest.TestCase):
    def test_omit_serialized_payload(self):
        raw={'format':'fcpxml','project':{}}
        result=qc.check(raw,lambda *a:{'xml':'file:///Users/fixture/a.mp4','omittedMarkers':3,
            'omittedAudioCuts':2,'ignoredRange':True,'omittedEffects':False,'cuts':5})
        self.assertEqual(result,{'status':'review','format':'fcpxml','cuts':5,
            'warnings':[{'code':'source-audio','count':2},{'code':'markers','count':3},{'code':'export-range','count':1}]})

    def test_issue_and_validation(self):
        def fail(error):
            def export(*_):raise error
            return export
        raw={'format':'edl','project':{}}
        self.assertEqual(qc.check(raw,fail(ValueError('EDL은 논드롭 정수 24/25/30fps만 지원해요.')))['issue'],
                         'EDL은 논드롭 정수 24/25/30fps만 지원해요.')
        for error in (ValueError('bad /path'),OSError('failed: file:///test'),subprocess.TimeoutExpired(['/path'],1)):
            self.assertEqual(qc.check(raw,fail(error))['issue'],qc.CHECK_FAILED)
        self.assertEqual(qc.check(raw,fail(FileNotFoundError('/test')))['issue'],qc.MISSING)
        for req in ({'format':True,'project':{}},{'format':'edl','project':[]},{'format':'prproj','project':{}},None):
            with self.subTest(req=req),self.assertRaises(ValueError):
                qc.check(req,lambda *_:{})
