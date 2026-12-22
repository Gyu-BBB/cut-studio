import io
import unittest

import psb_export
import psb_layers
import psd_icc


@unittest.skipUnless(psd_icc.srgb(),'native sRGB profile required')
class PSBExport(unittest.TestCase):
    def test_up_to_three_layers_with_separate_opacity(self):
        base=bytes((255,0,0,255))*6
        upper=bytes((0,255,0,128))*6
        blue=bytes((0,0,255,128))*6
        stack=[('lower',base,255),('위 레이어',upper,191),('blue',blue,255)]
        for n in range(1,4):
            rows=stack[:n]
            out=io.BytesIO()
            psb_export.encode(out,3,2,rows,psd_icc.srgb())
            w,h,profile,layers=psb_layers.read(out.getvalue(),3)
            self.assertEqual((w,h,profile),(3,2,psd_icc.srgb()))
            self.assertEqual([r['name'] for r in layers],[r[0] for r in rows])
            self.assertEqual([r['opacity'] for r in layers],[r[2] for r in rows])
            for rec,(_,raw,_) in zip(layers,rows):
                self.assertEqual([bytes(rec['channels'][k]) for k in (0,1,2,-1)],[raw[k::4] for k in range(4)])

    def test_translucent_base_refused(self):
        with self.assertRaises(ValueError):
            psb_export.encode(io.BytesIO(),1,1,[('base',bytes((1,2,3,254)),255)],psd_icc.srgb())


if __name__=='__main__':
    unittest.main()
