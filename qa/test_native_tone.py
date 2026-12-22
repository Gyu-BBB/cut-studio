from pathlib import Path
import struct
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

import native_tone as tone


class ToneContract(unittest.TestCase):
    def setUp(self):
        self.scratch=tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.root=Path(self.scratch.name)
        self.image=self.root/'source.png'
        self.raw=bytes([255,0,0,255, 0,255,0,128, 0,0,255,0, 201,51,99,240])
        self.image.write_bytes(tone.encode(2,2,b'\x00',self.raw))

    @unittest.skipUnless(sys.platform=='darwin' and tone.COMPILER.exists(),'local macOS clang required')
    def test_native_build_and_exact_neutral_mono_contrast(self):
        with patch.multiple(tone,ROOT=self.root,INSTALL=self.root/'local'):
            self._built_exact()

    def _built_exact(self):
        self.assertFalse(tone.available())
        with patch.object(tone.subprocess,'run') as process:
            with self.assertRaisesRegex(tone.ToneError,'unavailable'):
                tone.derive(self.image,'neutral',self.root)
            process.assert_not_called()
        tone.build()
        self.assertTrue(tone.available())
        with self.assertRaisesRegex(tone.ToneError,'unavailable'):tone.build()
        self.assertEqual(tone.decode(tone.derive(self.image,'neutral',self.root)),(2,2,b'\x00',self.raw))
        got=tone.decode(tone.derive(self.image,'mono',self.root))
        self.assertEqual(got[:3],(2,2,b'\x00'))
        self.assertEqual(got[3],bytes([54,54,54,255, 182,182,182,128, 18,18,18,0, 86,86,86,240]))
        contrast=tone.decode(tone.derive(self.image,'contrast',self.root))[3]
        self.assertEqual(contrast,bytes([255,0,0,255, 0,255,0,128, 0,0,255,0, 219,32,92,240]))
        self.assertEqual(set(self.root.iterdir()),{self.image,tone.INSTALL})
        receipt=tone.INSTALL/'receipt.json';worker=tone.INSTALL/'worker'
        original=receipt.read_bytes()
        for patch_record in ({'architecture':'x86_64'},{'workerSize':1},{'sourceSha256':'0'*64},{'workerSha256':'f'*64}):
            receipt.write_text(json.dumps({**json.loads(original),**patch_record}))
            self.assertFalse(tone.available())
        receipt.write_bytes(original)
        worker.chmod(0o755);self.assertFalse(tone.available());worker.chmod(0o700)
        os.link(worker,self.root/'hardlink');self.assertFalse(tone.available());(self.root/'hardlink').unlink()
        receipt.rename(self.root/'receipt-copy')
        receipt.symlink_to(self.root/'receipt-copy')
        self.assertFalse(tone.available())
        receipt.unlink();(self.root/'receipt-copy').rename(receipt)
        self.assertTrue(tone.available())

    def test_failure_never_returns_or_modifies_input(self):
        before=self.image.read_bytes()
        valid=bytes([54,54,54,255, 182,182,182,128, 18,18,18,0, 86,86,86,240])
        for status,stdout,stderr in ((-11,valid,b''),(70,valid,b''),(0,valid[:-1],b''),
                                    (0,valid,b'unexpected'),(0,valid[:3]+b'\x00'+valid[4:],b''),
                                    (0,b'\x01\x01\x01'+valid[3:],b'')):
            with self.subTest(status=status,stdout=stdout),patch.object(tone,'_run',return_value=subprocess.CompletedProcess([],status,stdout,stderr)):
                with self.assertRaisesRegex(tone.ToneError,'engine'):tone.derive(self.image,'mono',self.root)
            self.assertEqual(self.image.read_bytes(),before)
            self.assertEqual(list(self.root.iterdir()),[self.image])

    def test_source_rejection_and_unfilter(self):
        chunk=tone._chunk
        signature=tone.SIGNATURE
        rgba=struct.pack('>IIBBBBB',2,1,8,2,0,0,0)
        # Hand-built RGB Sub row: second pixel is encoded as channel deltas.
        payload=signature+chunk(b'IHDR',rgba)+chunk(b'IDAT',zlib.compress(bytes([1,20,40,60,10,254,7])))+chunk(b'IEND',b'')
        self.assertEqual(tone.decode(payload),(2,1,None,bytes([20,40,60,255,30,38,67,255])))
        bad=[payload+b'suffix',payload[:-1],payload[:33]+chunk(b'gAMA',struct.pack('>I',100000))+payload[33:],
             signature+chunk(b'IHDR',struct.pack('>IIBBBBB',513,1,8,6,0,0,0))+payload[33:],
             signature+chunk(b'IHDR',rgba)+chunk(b'IDAT',zlib.compress(bytes(1000)))+chunk(b'IEND',b'')]
        for source in bad:
            self.image.write_bytes(source)
            with patch.object(tone,'_run') as worker, self.assertRaises(tone.ToneError):
                tone.derive(self.image,'mono',self.root)
            worker.assert_not_called()
