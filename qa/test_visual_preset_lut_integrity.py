import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import visual_presets as presets


class PresetLutIntegrity(unittest.TestCase):
    def test_existing_digest_path_is_verified_and_never_replaced(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Path(tmp)/'luts'
            payload=b'canonical synthetic test bytes'
            key=hashlib.sha256(payload).hexdigest()
            presets._install_lut(store,payload,key)
            lut=store/(key+'.cube')
            self.assertEqual(lut.read_bytes(),payload)
            presets._install_lut(store,payload,key)
            lut.write_bytes(b'modified local file')
            with self.assertRaisesRegex(ValueError,'무결성'):
                presets._install_lut(store,payload,key)
            self.assertEqual(lut.read_bytes(),b'modified local file')
            self.assertEqual(list(store.iterdir()),[lut])

    def test_failed_publication_leaves_no_staged_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=Path(tmp)/'luts'
            with patch.object(presets.os,'fsync',side_effect=OSError('synthetic sync problem')):
                with self.assertRaisesRegex(ValueError,'무결성'):
                    presets._install_lut(store,b'test',hashlib.sha256(b'test').hexdigest())
            self.assertEqual(list(store.iterdir()),[])
