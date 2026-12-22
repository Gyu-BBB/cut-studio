import pathlib
import struct
import tempfile
import unittest
from psd_io import HEADER,encode_rgb_psd
from psd_layers import rasterize
from psd_report import inspect,blocked


def section(blob):
    return struct.pack('>I',len(blob))+blob


def sample(w=1280,h=720,flags=0,with_mask=True):
    # Spec-based ordinary RGB + original alpha and independent 0/128/255 stencil.
    # Embedded composite is deliberately only a solid stand-in; strict layers
    # use the channel data rather than claim editability through the composite.
    payload=[(0,240),(1,40),(2,20),(-1,192)]
    channels={k:b'\0\0'+bytes([v])*(w*h) for k,v in payload}
    mask=b''
    if with_mask:
        row=bytes(w//3)+bytes([128])*(w//3)+bytes([255])*(w-2*(w//3))
        channels[-2]=b'\0\0'+row*h
        mask=struct.pack('>iiiiBBH',0,0,h,w,0,flags,0)
    extra=section(mask)+section(b'')+b'\5Layer\0\0'
    record=struct.pack('>iiiiH',0,0,h,w,len(channels))+b''.join(
        struct.pack('>hI',k,len(data)) for k,data in channels.items())
    layer=struct.pack('>h',1)+record+b'8BIMnorm\xff\0\0\0'+section(extra)+b''.join(channels.values())
    layer+=bytes(len(layer)%2)
    composite=encode_rgb_psd(w,h,bytes((255,255,255,255))*w*h)
    return composite[:HEADER.size+8]+section(section(layer)+section(b''))+composite[HEADER.size+12:]


class PSDRasterMatteTests(unittest.TestCase):
    def test_separate_native_colour_and_matte(self):
        data=sample(6,4)
        self.assertTrue(blocked(inspect(data,2)))
        report=inspect(data,2,allow_mask=True)
        self.assertFalse(blocked(report),report)
        self.assertEqual([i['code'] for i in report['issues']],['raster_matte'])
        with tempfile.TemporaryDirectory() as tmp:
            record,=rasterize(data,pathlib.Path(tmp),2,allow_mask=True)
            self.assertNotEqual(record['path'].read_bytes(),record['mask_path'].read_bytes())

    def test_missing_space_unsupported_and_absent_are_refused(self):
        self.assertTrue(blocked(inspect(sample(6,4),1,allow_mask=True)))
        self.assertTrue(blocked(inspect(sample(6,4,flags=2),2,allow_mask=True)))
        self.assertTrue(blocked(inspect(sample(6,4,with_mask=False),2,allow_mask=True)))
