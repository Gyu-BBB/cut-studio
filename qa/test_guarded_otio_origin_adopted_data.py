"""Pure source parity and manifest checks; no fixture or runtime launch."""
import hashlib
import inspect
import unittest
from qa import guarded_fcpxml_origin_adopted_data as earlier
from qa import guarded_otio_origin_adopted_data as guard


class GuardParity(unittest.TestCase):
    def test_fixed_manifest_and_exact_fixture_pins(self):
        raw=(guard.SOURCE/guard.MANIFEST).read_bytes()
        rows=guard.source_manifest(raw)
        self.assertEqual(len(rows),416)
        self.assertEqual(len(set(rows)-guard.QA_NAMES),411)
        self.assertEqual(guard.QA_NAMES,earlier.QA_NAMES|{'qa/otio_origin_adopted_data_contract.py'})
        self.assertEqual(guard.FILES,earlier.FILES)
        self.assertEqual(guard.ROOT,earlier.ROOT);self.assertEqual(guard.PREFIX,earlier.PREFIX)
        self.assertEqual(guard.ENV,{'PATH':'/usr/bin:/bin','LC_ALL':'C','LANG':'C',guard.MODE:'1'})
        for name,pin in rows.items():
            self.assertEqual(hashlib.sha256((guard.SOURCE/name).read_bytes()).hexdigest(),pin)
        shared=earlier.source_manifest((earlier.SOURCE/earlier.MANIFEST).read_bytes())
        self.assertEqual(set(rows)-set(shared),{'qa/otio_origin_adopted_data_contract.py'})
        self.assertEqual({k:rows[k] for k in shared},shared)
        with self.assertRaises(ValueError):guard.source_manifest(raw+b' ')

    def test_reader_audit_and_startup_source_unchanged(self):
        for name in ('need','sha','stamp','startup_environment','read_bound','unique','pinned_source_paths','read_fixture','AuditBoundary'):
            self.assertEqual(inspect.getsource(getattr(guard,name)),inspect.getsource(getattr(earlier,name)))
        text=inspect.getsource(guard.boundary)
        bound="/private/tmp/cut-hidden-ffmpeg-integrated-195"
        self.assertEqual(text.count(bound),1)
        self.assertEqual(text,inspect.getsource(earlier.boundary))
        text=inspect.getsource(guard.source_manifest)
        self.assertEqual(text.count('len(rows)==416'),1)
        self.assertEqual(text.replace('len(rows)==416','len(rows)==415',1),inspect.getsource(earlier.source_manifest))
        text=inspect.getsource(guard.execute)
        before="    from qa import otio_origin_adopted_data_contract as otio\n    need(otio.ROOT==ROOT and otio.PICTURE==ROOT/'Origin Picture.mp4')\n    proof=otio.roundtrip(bodies['sources.json'],"
        after="    proof=contract.roundtrip(bodies['sources.json'],"
        self.assertEqual(text.count(before),1)
        self.assertEqual(text.replace(before,after,1),inspect.getsource(earlier.execute))
