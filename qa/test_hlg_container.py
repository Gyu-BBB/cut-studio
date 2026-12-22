import struct
import tempfile
import unittest
from pathlib import Path
from hlg_container import plain_visual_entry, UnsupportedHLGContainer


def box(kind,data=b''):
    return struct.pack('>I4s',8+len(data),kind)+data


def sample(extra=b''):
    # Tiny metadata-only equivalent of a normal visual sample entry for
    # checking the metadata gate, not a video or a decoder testcase.
    entry=box(b'hvc1',bytes(78)+box(b'hvcC')+extra)
    d=box(b'stsd',bytes(4)+struct.pack('>I',1)+entry)
    for container in (b'stbl',b'minf',b'mdia',b'trak',b'moov'):
        d=box(container,d)
    return box(b'ftyp',b'isom'+bytes(4)+b'isom')+d


class ContainerTests(unittest.TestCase):
    def test_supported_plain_hlg_sample_entry_and_ambient_metadata_refusal(self):
        with tempfile.TemporaryDirectory() as directory:
            target=Path(directory)/'source.mp4'
            target.write_bytes(sample())
            plain_visual_entry(target)
            # ISO ambient viewing environment: illumination and x/y.
            target.write_bytes(sample(box(b'amve',struct.pack('>IHH',314000,15635,16450))))
            with self.assertRaises(UnsupportedHLGContainer):plain_visual_entry(target)


if __name__=='__main__':unittest.main()
