"""Offline synthetic negative and positive evidence tests. Never a host run."""
import json
from pathlib import Path
import tempfile
import unittest
from qa import premiere_host_acceptance as h

class AcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.dir=self.tmp/'fixture';h.prepare(self.dir)
        # Inert placeholder bytes stand in for opaque evidence, deliberately not .prproj.
        for i,name in enumerate((*h.SOURCES,h.ORIGINAL)):
            (self.dir/name).write_bytes(bytes([i+1])*40)
        self.put('original-before.json',h.INITIAL)
    def put(self,name,rows):
        (self.dir/name).write_text(json.dumps(h.expected(rows)),encoding='utf8')
    def finish(self):
        h.record_original(self.dir,'26.5.0+123')
        (self.dir/h.COPY).write_bytes(b'not a real project - fixture only')
        for name,rows in h.CAPTURES.items():
            if name!='original-before.json':self.put(name,rows)
    def test_exact_four_capture_oracles_and_explicit_non_host_claim(self):
        self.finish();r=h.verify(self.dir)
        self.assertTrue(r['allEvidenceChecksMatch'])
        self.assertFalse(r['hostRunIndependentlyVerified'])
        self.assertFalse(r['nativeProjectFormatImplemented'])
        self.assertFalse(r['actualRenderParityVerified'])
        self.assertIn('audio',r['excluded']);self.assertIn('markers',r['excluded'])
        self.put('copy-after-reopen.json',h.INITIAL)
        r=h.verify(self.dir);self.assertFalse(r['allEvidenceChecksMatch'])
        self.assertFalse(r['checks']['copy-after-reopen'])
    def test_source_and_original_tamper_and_baseline_integrity(self):
        self.finish()
        (self.dir/h.ORIGINAL).write_bytes(b'edited original')
        (self.dir/h.SOURCES[0]).write_bytes(b'edited source')
        original=self.dir/'original-before.json'
        original.write_text(original.read_text()+' ',encoding='utf8')
        r=h.verify(self.dir)
        for name in ('originalProjectBytesUnchanged','sourceABytesUnchanged','originalBeforeCaptureUnchanged'):
            self.assertFalse(r['checks'][name])
        self.assertFalse(r['allEvidenceChecksMatch'])
    def test_bad_version_late_baseline_and_no_overwrite(self):
        with self.assertRaises(ValueError):h.record_original(self.dir,'26.2.0')
        (self.dir/h.COPY).write_bytes(b'copy')
        with self.assertRaises(ValueError):h.record_original(self.dir,'26.5.0')
        (self.dir/h.COPY).unlink()
        h.record_original(self.dir,'26.5.0')
        with self.assertRaises(FileExistsError):h.record_original(self.dir,'26.5.0')
        with self.assertRaises(FileExistsError):h.prepare(self.dir)
    def test_bad_manifest_and_symlink_refusal(self):
        self.finish()
        wrong=self.dir/'copy-after-reopen.json'
        wrong.write_text(json.dumps(h.expected(h.EDITED)|{'path':'never-read'}))
        self.assertFalse(h.verify(self.dir)['allEvidenceChecksMatch'])
        wrong.unlink();wrong.symlink_to(self.dir/'expected-copy-after-reopen.json')
        with self.assertRaises(ValueError):h.verify(self.dir)
    def test_normalized_source_order_only_and_wrong_timing(self):
        d=h.expected(h.INITIAL)
        d['sources']=[{'id':'src1','name':'source-b.mp4'},{'id':'src2','name':'source-a.mp4'}]
        for c in d['cuts']:c['sourceId']='src2' if c['sourceId']=='src1' else 'src1'
        self.assertTrue(h.evidence(json.dumps(d),h.INITIAL))
        d['cuts'][0]['sourceIn']+=h.STEP;d['cuts'][0]['sourceOut']+=h.STEP
        self.assertFalse(h.evidence(json.dumps(d),h.INITIAL))
if __name__=='__main__':unittest.main()
