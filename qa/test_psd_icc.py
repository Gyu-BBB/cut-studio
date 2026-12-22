import struct
import unittest

import psd_icc
import psd_io
import psd_report


def stub(space=b'CMYK'):
    payload=bytearray(152)
    struct.pack_into('>I',payload,0,len(payload))
    payload[8:10]=bytes((4,0x20));payload[12:16]=b'prtr'
    payload[16:20]=space;payload[36:40]=b'acsp'
    struct.pack_into('>I4sII',payload,128,1,b'test',144,8)
    return bytes(payload)


class Tests(unittest.TestCase):
    def test_unverified_header_and_intentionally_untagged(self):
        self.assertEqual(psd_icc.policy([stub()],False,True),
                         {'state':'unverified','version':'4.2','space':'CMYK','class':'output'})
        self.assertEqual(psd_icc.policy([stub(),stub()],False,True),{'state':'ambiguous'})
        self.assertEqual(psd_icc.policy([stub()],True,True),{'state':'untagged'})
        for invalid in (b'',stub()[:-1],stub()[:136]+bytes(4)+stub()[140:]):
            self.assertEqual(psd_icc.policy([invalid],False,True),{'state':'invalid'})

    def test_nonmatching_color_mode_never_certified(self):
        raw=psd_icc.srgb()
        if raw is None:self.skipTest('macOS known profile not available')
        self.assertEqual(psd_icc.policy([raw],False,True)['state'],'srgb')
        self.assertEqual(psd_icc.policy([raw],False,False)['state'],'unverified')
        data=bytearray(psd_io.encode_rgb_psd(1,1,b'\x18\x42\x33\xff',profile=raw))
        self.assertEqual(psd_report.inspect(data,16)['iccProfile']['state'],'srgb')
        struct.pack_into('>H',data,22,16)
        report=psd_report.inspect(data,16)
        self.assertEqual(report['iccProfile']['state'],'unverified')
        self.assertTrue(any(i['code']=='depth' for i in report['issues']))

    def test_untagged_psd_keeps_backward_compatibility(self):
        data=psd_io.encode_rgb_psd(1,1,b'\x18\x42\x33\xff')
        self.assertNotIn('iccProfile',psd_report.inspect(data,16))
        self.assertEqual(data[-3:],b'\x18\x42\x33')


if __name__=='__main__':unittest.main()
