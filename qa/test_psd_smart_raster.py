import hashlib
import os
from pathlib import Path
import struct
import tempfile
import unittest

from psd_matte_export import decode
from psd_smart_raster import embedded, prove, read

SOURCE=os.getenv('CUT_STUDIO_SMART_PSD_DIR')


class SmartRasterProof(unittest.TestCase):
    @unittest.skipUnless(SOURCE,'optional independently pinned PSD fixture')
    def test_known_pixels_and_source_bytes(self):
        dir_=Path(SOURCE)
        body=(dir_/'identity.psd').read_bytes()
        self.assertEqual(hashlib.sha256(body).hexdigest(),'f451b816bb5292564eaad9a29eb7543c3b2ad6b5dc35d1babc0a4c799502ee01')
        w,h,name,bounds,channels,png,profile=read(body)
        self.assertEqual((w,h,name,bounds),(32,32,'Smart object',(5,5,27,28)))
        self.assertEqual(hashlib.sha256(png).hexdigest(),'582ae5daa72a495b9d8fcee8593d5253f62ea268c357d0816b3bd00b5065267c')
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/'source.png';target.write_bytes(png)
            raw=decode({'type':'image','width':w,'height':h},target,'/opt/homebrew/bin/ffmpeg',w,h,profile)
            prove(raw,w,h,bounds,channels)
            with self.assertRaises(ValueError):
                prove(bytes([255])*w*h*4,w,h,bounds,channels)
        with self.assertRaises(ValueError):
            read((dir_/'unsupported.psd').read_bytes())

    def test_reject_link_discriminators_without_reading_payload(self):
        for kind in (b'liFE',b'liFA'):
            with self.assertRaises(ValueError):
                embedded(struct.pack('>Q4sI',8,kind,7),b'a'*36)
