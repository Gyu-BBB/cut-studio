"""Independent ordinary PSD wire fixtures, pure RGB background import."""
import io
import hashlib
import unittest
from unittest.mock import Mock,patch
import psd_icc
import psd_ordinary_exact as native
from qa.test_psd_ordinary_exact import fixture,source_rows,W,H,merged,request


@unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
class RgbOnlyBase(unittest.TestCase):
    def semantic(self,rows):return [{k:v for k,v in row.items() if k!='layout'} for row in rows]
    def test_independent_rgb_background_raw_rle_semantic_roundtrip(self):
        for mode in ('raw','rle','mixed'):
            with self.subTest(mode=mode):
                raw=fixture(mode=mode,rgb_only_base=True)
                w,h,rows=native.read(raw,5,(str(W),str(H)))
                canonical=native.read(fixture(mode=mode),5,(str(W),str(H)))[2]
                self.assertEqual(self.semantic(rows),self.semantic(canonical))
                self.assertEqual({k for k,_ in rows[0]['layout']},{0,1,2})
                self.assertEqual(rows[0]['channels'][-1],b'\xff'*(W*H))
                out=io.BytesIO();native.write(out,w,h,rows)
                again=native.read(out.getvalue(),5,(str(w),str(h)))[2]
                self.assertEqual(self.semantic(again),self.semantic(rows))
                self.assertEqual({k for k,_ in again[0]['layout']},{0,1,2,-1})
                rgb=merged(source_rows(W,H,4),W,H)
                self.assertEqual(out.getvalue()[-3*W*H:],b''.join(rgb[k::4] for k in range(3)))

    def test_preview_entrypoint_and_invalid_confirmed_before_registration(self):
        raw=fixture(rgb_only_base=True);store=Mock()
        with patch.object(native,'registration') as registration:
            code,report=native.dispatch_import(request(raw),store,None)
            self.assertEqual(code,409)
            self.assertEqual(report['digest'],hashlib.sha256(raw).hexdigest())
            invalid=fixture(rgb_only_base=True,invalid='rgbOnlyUpper')
            code,_=native.dispatch_import(request(invalid,True,hashlib.sha256(invalid).hexdigest()),store,None)
            self.assertEqual(code,422)
            registration.assert_not_called();store.assert_not_called()

    def test_only_opaque_full_canvas_bottom_and_exact_merge(self):
        for invalid in ('rgbOnlyUpper','rgbBaseFractional','rgbBaseCropped','badMerged'):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                native.read(fixture(rgb_only_base=True,invalid=invalid),5,(str(W),str(H)))


if __name__=='__main__':unittest.main()
