from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import frei0r_local as f
import native_tone as tone

class FreiContract(unittest.TestCase):
    def test_fail_closed_publishing_candidate(self):
        rgba=bytes([12,34,56,123])*64
        correct=bytes([243,221,199,123])*64
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/'a.png';raw=tone.encode(8,8,None,rgba);src.write_bytes(raw)
            for status,payload,stderr in [(-11,correct,b''),(0,correct[:-4],b''),(0,correct,b'error'),
                                          (0,correct[:3]+b'\x00'+correct[4:],b''),(0,rgba,b'')]:
                with patch.object(f,'try_worker',return_value=subprocess.CompletedProcess([],status,payload,stderr)):
                    with self.assertRaisesRegex(tone.ToneError,'engine'):f.derive(src,root)
                    self.assertEqual(src.read_bytes(),raw)
                    self.assertEqual(list(root.iterdir()),[src])
        with patch.object(f,'checked') as load:
            with self.assertRaisesRegex(tone.ToneError,'externalGeometry'):
                f.try_worker(7,8,b'\x00'*(7*8*4),Path('/tmp'))
            load.assert_not_called()

    def test_pinned_bundle_no_guess_or_allowlist_fallback(self):
        with patch.object(f,'CHECK_SHA','0'*64), patch.object(f,'_receipt'):
            if not f.BUNDLE.is_file():self.skipTest('fixed package not installed')
            with self.assertRaisesRegex(tone.ToneError,'externalUnavailable'):f._bundle()
