"""Independent PSB v2 compression, exact hierarchy and no-publication tests."""
import io
import hashlib
from pathlib import Path
import unittest
from unittest.mock import Mock,patch

import psd_icc
import psd_nested_folders as native
from psd_layers import Reader
from psd_ordinary_exact import rasters
from qa import psb_nested_folders_http_fixture as witness
from qa.nested_psb_compression_wire import PROFILES,CASES,RAW,stream
from qa.test_psd_overlay_pair import Handler


class NestedPsbCompression(unittest.TestCase):
    def test_psb_uint32_rle_exact_and_never_guessed_from_psd_uint16(self):
        raw=b'0123456789abcdef'
        good=stream(raw,4,4,1)
        self.assertEqual(b''.join(rasters(Reader(good),4,4,version=2)),raw)
        with self.assertRaises(ValueError):list(rasters(Reader(good),4,4))
        for bad in ('RleNarrow','RleWide','RleShort','RleTable'):
            with self.subTest(case=bad),self.assertRaises(ValueError):
                list(rasters(Reader(stream(raw,4,4,1,bad)),4,4,version=2))
        for bad_version in (True,3,'2'):
            with self.assertRaises(ValueError):list(rasters(Reader(good),4,4,version=bad_version))

    @unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
    def test_independent_psb_compressed_profiles_and_canonical_raw(self):
        w,h=32,24;raw=witness.build(w,h)
        _,_,baseline=native.read(raw,4,(str(w),str(h)),version=2)
        for profile in PROFILES:
            body=witness.build(w,h,compression=profile)
            with self.subTest(profile=profile):
                self.assertEqual(witness.exact_export(body,w=w,h=h,input_wire=True,compression=profile),len(body))
                self.assertNotEqual(body,raw)
                _,_,rows=native.read(body,4,(str(w),str(h)),version=2)
                for got,want,rgba in zip(rows,baseline,witness.pixels(w,h),strict=True):
                    self.assertEqual({k:got[k] for k in ('name','bounds','opacity','folderPath')},{k:want[k] for k in ('name','bounds','opacity','folderPath')})
                    self.assertEqual([got['channels'][k] for k in (0,1,2,-1)],[rgba[i::4] for i in range(4)])
                out=io.BytesIO();native.write(out,w,h,rows,version=2)
                self.assertEqual(witness.exact_export(out.getvalue(),w=w,h=h),len(out.getvalue()))
                _,_,again=native.read(out.getvalue(),4,(str(w),str(h)),version=2)
                self.assertEqual([r['channels'] for r in again],[r['channels'] for r in baseline])
                self.assertEqual([r['folderPath'] for r in again],[r['folderPath'] for r in baseline])
                for version,standard in ((1,False),(1,True),(2,True)):
                    with self.assertRaises(ValueError):native.read(body,4,(str(w),str(h)),version=version,standard_order=standard)
                with self.assertRaises(AssertionError):witness.exact_export(body+b'\0',w=w,h=h,input_wire=True,compression=profile)

    @unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
    def test_compressed_malformed_refused_before_registration_both_phases(self):
        w,h=32,24
        cases=(*CASES,'wrong','concealed','opaque','unclosed','thirdDepth','untagged','wrongOrder','wideLength','pad','fallback')
        store=Mock();media=Path('/not-opened-synthetic')
        with patch.object(native,'registration',Mock()) as register:
            for case in cases:
                body=witness.build(w,h,compression=RAW if case in CASES else PROFILES[-1],invalid=case)
                with self.subTest(case=case):
                    with self.assertRaises(ValueError):native.read(body,4,(str(w),str(h)),version=2)
                    for confirm in (False,True):
                        req=Handler(body,w=w,h=h,confirm=confirm)
                        req.headers['X-PSD-Max-Layers']='4'
                        if confirm:req.headers['X-PSB-Nested-Folder-Digest']=hashlib.sha256(body).hexdigest()
                        status,result=native.dispatch_import(req,store,media,version=2)
                        self.assertEqual(status,422);self.assertEqual(result['report']['issues'][0]['level'],'block')
            register.assert_not_called();store.assert_not_called()


if __name__=='__main__':unittest.main()
