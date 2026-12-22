"""Known RGB8 patch histogram; no video-range/encoding assumptions."""
from pathlib import Path
import struct
import tempfile
import unittest
import zlib

from mcp_approved_histogram import HEIGHT, WIDTH, _rgb_histogram


def _chunk(tag,data):
    return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(data,zlib.crc32(tag)))


class ApprovedHistogramMathTest(unittest.TestCase):
    def test_channel_order_code_endpoints_and_lowest_bin_tie(self):
        plan=((320,(90,100,250)),(320,(2,150,0)),(320,(2,150,3)),(320,(90,150,3)))
        row=b'\0'+b''.join(bytes((*rgb,255))*n for n,rgb in plan)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'fixture.png'
            path.write_bytes(b'\x89PNG\r\n\x1a\n'+_chunk(b'IHDR',struct.pack('>2I5B',WIDTH,HEIGHT,8,6,0,0,0))
                +_chunk(b'IDAT',zlib.compress(row*HEIGHT))+_chunk(b'IEND',b''))
            counts,dominant=_rgb_histogram(path)
        self.assertEqual(dominant,[2,150,3])
        self.assertEqual([{code:v for code,v in enumerate(channel) if v} for channel in counts],
            [{2:9000,90:9000},{100:4500,150:13500},{0:4500,3:9000,250:4500}])
