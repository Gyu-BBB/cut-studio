import struct
import tempfile
import unittest
import zlib
from pathlib import Path

import psb_composite as psb
import psd_report


def fixture(w=6,h=4,raw=True,opaque_layers=False,channels=3,depth=8,mode=3,code=None):
    header=struct.pack('>4sH6sHIIHH',b'8BPS',2,bytes(6),channels,h,w,depth,mode)
    if opaque_layers:
        # PSB length fields: outer and inner layer info are 64-bit, masks 32-bit.
        # Layer info contains no records; opaque global mask bytes are not interpreted.
        layer_data=bytes(8)+struct.pack('>I',13)+bytes(13)
    else:layer_data=b''
    top=header+bytes(8)+struct.pack('>Q',len(layer_data))+layer_data
    if code is not None:return top+struct.pack('>H',code)
    rows=[bytes((11+30*c+y,))*w for c in range(3) for y in range(h)]
    if raw:return top+bytes(2)+b''.join(rows)
    packed=[]
    for row in rows:
        packed.append(b''.join(bytes((257-k,row[0])) if k>1 else bytes((0,row[0]))
            for k in [*([128]*(w//128)),*([w%128] if w%128 else [])]))
    return top+b'\x00\x01'+b''.join(struct.pack('>I',len(q)) for q in packed)+b''.join(packed)


def png_rows(p):
    wire=p.read_bytes(); i=8; data=[]
    while i<len(wire):
        size,tag=struct.unpack_from('>I4s',wire,i);i+=8
        payload=wire[i:i+size];i+=size+4
        if tag==b'IDAT':data.append(payload)
    return zlib.decompress(b''.join(data))


class PSBTests(unittest.TestCase):
    def test_raw_and_rle_and_report(self):
        with tempfile.TemporaryDirectory() as d:
            for raw in (True,False):
                blob=fixture(raw=raw,opaque_layers=True)
                p=Path(d)/(str(raw)+'.png')
                psb.decode(blob,p)
                self.assertEqual(png_rows(p),b''.join(bytes((0,))+bytes((11+y,41+y,71+y))*6 for y in range(4)))
                report=psd_report.inspect(blob,12)
                self.assertEqual((report['format'],report['width'],report['height']),('PSB',6,4))
                self.assertTrue(report['canFlatten'] and psd_report.blocked(report) and psd_report.needs_composite_consent(report))

    def test_source_wider_than_4k_stays_exact(self):
        blob=fixture(w=4097,h=3,raw=False)
        p=psb.inspect(blob)
        self.assertEqual((p.width,p.height,p.compression),(4097,3,1))
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'wide.png';psb.decode(blob,f)
            self.assertEqual(png_rows(f),b''.join(bytes((0,))+bytes((11+y,41+y,71+y))*4097 for y in range(3)))

    def test_bounded_length_and_mode_rejections(self):
        raw=fixture()
        for data,reason in (
            (fixture(w=8193,code=0),'psb_size'),(fixture(w=5000,h=4000,code=0),'psb_size'),
            (fixture(channels=4),'psb_rgb'),(fixture(depth=16),'psb_rgb'),(fixture(mode=4),'psb_rgb'),
            (fixture(code=2),'psb_compression'),(raw[:-1],'no_composite'),
            (raw[:34]+struct.pack('>Q',2**63)+raw[42:],'structure'),
            (fixture(raw=False)[:-1],'psb_row'),
        ):
            with self.subTest(reason=reason):
                report=psd_report.inspect(data,12)
                self.assertFalse(report['canFlatten'])
                self.assertEqual(report['issues'][0]['code'],reason)

    def test_large_header_preflight_guard(self):
        def header(w,h):return struct.pack('>4sH6sHIIHH',b'8BPS',2,bytes(6),3,h,w,8,3)
        h=header(5000,3000)
        passed=psb.header_report(h,850000)
        self.assertEqual(passed['issues'],[])
        self.assertTrue(passed['headerOnly'])
        self.assertFalse(passed['canFlatten'])
        self.assertEqual(passed['estimatedRgbaBytes'],60_000_000)
        self.assertEqual(psb.header_report(h,psb.MAX_PSD+1)['issues'][0]['code'],'psb_upload_size')
        self.assertEqual(psb.header_report(header(6200,4000),850000)['issues'][0]['code'],'psb_size')

    def test_advisory_primary_layer_record_bounds(self):
        base=fixture()
        def wrap(info):
            section=struct.pack('>Q',len(info))+info+bytes(4)
            return base[:34]+struct.pack('>Q',len(section))+section+base[42:]
        pixels=bytes((0,0,30,0,0,40,0,0,50))
        spec=struct.pack('>iiiiH',0,0,1,1,3)
        chans=b''.join(struct.pack('>hQ',i,3) for i in range(3))
        blend=struct.pack('>4s4sBBBBI',b'8BIM',b'norm',255,0,0,0,0)
        record=spec+chans+blend
        known=psd_report.inspect(wrap(struct.pack('>h',-1)+record+pixels+bytes(3)),12)
        self.assertEqual(known['layerRecords'],1)
        self.assertTrue(psd_report.blocked(known) and known['canFlatten'])
        for bad in (struct.pack('>h',513),struct.pack('>h',1)+record+pixels[:-1],
                    struct.pack('>h',1)+record+pixels+b'x',struct.pack('>h',1)+record+pixels+bytes(4)):
            invalid=psd_report.inspect(wrap(bad),12)
            self.assertIsNone(invalid['layerRecords'])
            self.assertTrue(psd_report.blocked(invalid) and invalid['canFlatten'])

    def test_bad_packed_pixels_refused(self):
        blob=bytearray(fixture(raw=False));blob[-2:-1]=bytes((249,))
        with tempfile.TemporaryDirectory() as d, self.assertRaises(psb.PSBError) as e:
            psb.decode(blob,Path(d)/'bad.png')
        self.assertEqual(e.exception.code,'psb_row')


if __name__=='__main__':unittest.main()
