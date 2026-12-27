"""Prepared independent PNG source admission and stale/refusal contracts."""
import os,struct,tempfile,unittest,zlib
from pathlib import Path
import vignette_source as v

def chunk(k,data):return struct.pack('>I',len(data))+k+data+struct.pack('>I',zlib.crc32(k+data))
def png(*,depth=8,ctype=2,extra=b'',raw=None):
    body=raw if raw is not None else b'\0'+bytes([200,100,50])*2
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',2,1,depth,ctype,0,0,0))+extra+chunk(b'IDAT',zlib.compress(body))+chunk(b'IEND',b'')
class Source(unittest.TestCase):
    def test_real_single_png_and_refusals(self):
        v.png(png(),2,1);v.png(png(ctype=6,raw=b'\0'+bytes([200,100,50,127])*2),2,1)
        for bad in (b'not png',png(extra=chunk(b'acTL',struct.pack('>II',2,0))),png(depth=16),png(ctype=3),png(raw=b'\0'*100),png(raw=b'\5'+bytes(6)),png()+b'extra',png(extra=chunk(b'iCCP',b'unknown'))):
            with self.assertRaises(ValueError):v.png(bad,2,1)
        with self.assertRaises(ValueError):v.png(png(),3,1)
    def test_owned_capture_source_unchanged_and_alias_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve();source=root/'source.png';source.write_bytes(png())
            original=source.read_bytes();target,n=v.capture(source,{'width':2,'height':1},root,0,v.MAX_STAGE)
            self.assertEqual((target.read_bytes(),n,source.read_bytes()),(original,len(original),original))
            link=root/'alias.png';link.symlink_to(source)
            with self.assertRaises(ValueError):v.capture(link,{'width':2,'height':1},root,1,v.MAX_STAGE)
            with self.assertRaises(ValueError):v.capture(source,{'width':2,'height':1},root,1,1)
            os.link(source,root/'hard.png')
            with self.assertRaises(ValueError):v.capture(source,{'width':2,'height':1},root,1,v.MAX_STAGE)
            self.assertFalse((root/'vignette-source-1.png').exists())
