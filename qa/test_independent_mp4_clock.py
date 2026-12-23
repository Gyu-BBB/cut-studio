"""Tiny synthetic ISO BMFF tables; no media payload or FFmpeg dependency."""
import struct
import tempfile
import unittest
from pathlib import Path
from qa.independent_mp4_clock import read_clock

def box(tag, payload):
    return struct.pack('>I4s',8+len(payload),tag)+payload

def clock_box(tag, duration):
    return box(tag,struct.pack('>IIIII',0,0,0,1000,duration))

def fixture(rate=1):
    stts=box(b'stts',struct.pack('>IIIIIIII',0,3,2,20,1,100,1,20))
    # Signed version-1 composition offsets deliberately reorder two samples.
    ctts=box(b'ctts',struct.pack('>II Ii Ii Ii',1<<24,3,1,20,1,-20,2,0))
    edits=box(b'elst',struct.pack('>II Iihh Iihh',0,2,30,-1,1,0,160,0,rate,0))
    handler=box(b'hdlr',bytes(8)+b'vide')
    media=box(b'mdia',clock_box(b'mdhd',160)+handler+
              box(b'minf',box(b'stbl',stts+ctts)))
    return box(b'moov',clock_box(b'mvhd',190)+box(b'trak',box(b'edts',edits)+media))

class IndependentMP4Clock(unittest.TestCase):
    def inspect(self,raw):
        with tempfile.TemporaryDirectory() as folder:
            f=Path(folder)/'sample-tables.mp4';f.write_bytes(raw)
            return read_clock(f)
    def test_signed_ctts_and_empty_edit_and_variable_interval(self):
        result=self.inspect(fixture())
        self.assertEqual(result['movieTimescale'],1000)
        t=result['tracks'][0]
        self.assertEqual(t['decodeSamples'],4)
        self.assertEqual(t['presentationSamples'],4)
        self.assertEqual(t['pts'],[.03,.05,.07,.17])
        self.assertEqual(t['compositionOffsets'],{20:1,-20:1,0:2})
        self.assertEqual(t['intervalTicks'],{20:2,100:1})
        self.assertEqual(t['gapTimes'],[(.07,.17,.1)])
    def test_truncated_parent_and_unsupported_edit_rate_refused(self):
        for raw in (fixture()[:-1],fixture(rate=2)):
            with self.subTest(raw=raw[-16:]):
                with self.assertRaises((AssertionError,ValueError,struct.error)):
                    self.inspect(raw)

if __name__=='__main__':unittest.main()
