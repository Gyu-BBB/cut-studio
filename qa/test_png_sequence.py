import struct
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile
import zlib

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import png_sequence as p


def rgba_png(w,h):
    def chunk(kind, data):
        return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data))
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,6,0,0,0))
            +chunk(b'IDAT',zlib.compress(b'\0'*(w*4+1)*h))+chunk(b'IEND',b''))


class SequenceLimit(unittest.TestCase):
    def test_marked_half_open_bounds_and_limits(self):
        one=p.plan((30,31),1280,720)
        self.assertEqual((one.count,p.filename(one.start)),(1,'frame_00000030.png'))
        for region in (None,(1,1),(True,2),[-1,1],(-1,2),(0,108001)):
            with self.subTest(region=region),self.assertRaisesRegex(ValueError,'구간에서만'):
                p.plan(region,1280,720)
        with self.assertRaisesRegex(ValueError,'512 MiB'):
            p.plan((0,17),3840,2160)
        with self.assertRaisesRegex(ValueError,'240장'):
            p.plan((0,241),320,320)
        head=p.MAX_PREFIX_PIXELS//(3840*2160)+1
        with self.assertRaisesRegex(ValueError,'앞당기세요'):
            p.plan((head-1,head),3840,2160)

    def test_zip_order_header_validation_and_cancellation(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);frames=root/'frames';frames.mkdir()
            job=p.plan((60,62),320,320)
            names=[p.filename(i) for i in (60,61)]
            blob=rgba_png(320,320)
            for n in reversed(names):(frames/n).write_bytes(blob)
            self.assertTrue(p.pack(frames,root/'output.zip',job,lambda percent: True))
            with ZipFile(root/'output.zip') as z:
                self.assertEqual(z.namelist(),names)
                self.assertEqual(z.read(names[0]),blob)
                self.assertEqual(z.getinfo(names[0]).date_time,(1980,1,1,0,0,0))
            existing=root/'already-there.zip';existing.write_bytes(b'previous')
            with self.assertRaisesRegex(ValueError,'이미 있어요'):
                p.publish(root/'output.zip',existing)
            self.assertEqual(existing.read_bytes(),b'previous')
            p.publish(root/'output.zip',root/'published.zip')
            self.assertEqual((root/'published.zip').read_bytes(),(root/'output.zip').read_bytes())
            ticks=iter((True,False))
            self.assertFalse(p.pack(frames,root/'canceled-private.zip',job,lambda percent:next(ticks)))
            (frames/names[0]).write_bytes(rgba_png(320,321))
            with self.assertRaisesRegex(ValueError,'RGBA 출력'):
                p.pack(frames,root/'bad-header.zip',job,lambda percent: True)
            (frames/'unexpected').write_bytes(b'not a frame')
            with self.assertRaisesRegex(ValueError,'프레임이 누락'):
                p.pack(frames,root/'bad-names.zip',job,lambda percent: True)

    def test_tiff_package_keeps_unassociated_alpha_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);frames=root/'frames';frames.mkdir()
            job=p.plan((3,4),320,320,p.TIFF)
            raw=bytes((189,14,30,125))*320*320
            bits=8+len(raw);ifd=bits+8
            def encoded(extra):
                fields={254:(4,1,0),256:(4,1,320),257:(4,1,320),258:(3,4,bits),
                        259:(3,1,1),262:(3,1,2),273:(4,1,8),277:(3,1,4),
                        278:(4,1,320),279:(4,1,len(raw)),296:(3,1,2),338:(3,1,extra)}
                return (b'II*\0'+struct.pack('<I',ifd)+raw+struct.pack('<5H',8,8,8,8,len(fields))
                        +b''.join(struct.pack('<HHII',tag,*data) for tag,data in fields.items())+bytes(4))
            name=p.filename(job.start,'tiff')
            (frames/name).write_bytes(encoded(2))
            out=root/'tiff.zip'
            self.assertTrue(p.pack(frames,out,job,lambda _:True))
            with ZipFile(out) as archive:
                self.assertEqual(archive.namelist(),[name])
                self.assertEqual(archive.read(name),encoded(2))
            ticks=iter((True,False))
            self.assertFalse(p.pack(frames,root/'canceled-tiff.zip',job,lambda _:next(ticks)))
            (frames/name).write_bytes(encoded(1))
            with self.assertRaisesRegex(ValueError,'TIFF 시퀀스'):
                p.pack(frames,root/'associated.zip',job,lambda _:True)


if __name__=='__main__':
    unittest.main()
