import pathlib
import struct
import tempfile
import unittest
import zlib
from psd_io import HEADER,encode_rgb_psd
from psd_layers import rasterize
from psd_report import inspect,blocked


def section(blob):
    return struct.pack('>I',len(blob))+blob


def sample(w=1280,h=720,flags=0,with_mask=True,rect=None,default=0,zip_mask=False):
    # Spec-based ordinary RGB + original alpha and independent 0/128/255 stencil.
    # Embedded composite is deliberately only a solid stand-in; strict layers
    # use the channel data rather than claim editability through the composite.
    payload=[(0,240),(1,40),(2,20),(-1,192)]
    channels={k:b'\0\0'+bytes([v])*(w*h) for k,v in payload}
    mask=b''
    if with_mask:
        t,l,b,r=rect if rect is not None else (0,0,h,w)
        mw=r-l
        row=bytes(mw//3)+bytes([128])*(mw//3)+bytes([255])*(mw-2*(mw//3))
        plane=row*(b-t)
        channels[-2]=(b'\0\2'+zlib.compress(plane)) if zip_mask else b'\0\0'+plane
        mask=struct.pack('>iiiiBBH',t,l,b,r,default,flags,0)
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

    def test_absolute_position_default_and_channel_dimensions(self):
        from psd_layers import canvas_mask
        for default in (0,255):
            data=sample(12,8,rect=(1,2,6,11),default=default,zip_mask=True)
            self.assertTrue(blocked(inspect(data,2)))
            report=inspect(data,2,allow_mask=True)
            self.assertFalse(blocked(report),report)
            self.assertEqual([i['code'] for i in report['issues']],['positioned_raster_matte'])
            with tempfile.TemporaryDirectory() as tmp:
                record,=rasterize(data,pathlib.Path(tmp),2,allow_mask=True)
                self.assertEqual(record['mask'],(2,1,9,5,default))
            self.assertEqual(bytes(canvas_mask((1,1,2,1,default),b'\x40\xc0',4,3)),
                             bytes([default]*5+[64,192]+[default]*5))

    def test_missing_space_unsupported_and_absent_are_refused(self):
        self.assertTrue(blocked(inspect(sample(6,4),1,allow_mask=True)))
        self.assertTrue(blocked(inspect(sample(6,4,flags=2),2,allow_mask=True)))
        self.assertTrue(blocked(inspect(sample(6,4,with_mask=False),2,allow_mask=True)))
