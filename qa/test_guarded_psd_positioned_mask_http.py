"""Pure exact authored mask witness and existing strict guard contract."""
import copy
import io
import json
from pathlib import Path
import unittest
import psd_icc
import psd_positioned_mask as native
from qa import guarded_psd_positioned_mask_http as guard
from qa import psd_positioned_mask_http_fixture as witness
from qa.positioned_psd_wire import RAW,PROFILES,COMPRESSED_CASES


def good(value=None):
    return '\n'.join([guard.PREFIX+s for s in guard.STAGES]+[guard.PROOF+json.dumps(guard.EXPECTED if value is None else value)])


class GuardedPositionedMask(unittest.TestCase):
    def test_unchanged_guard_fixed_exact_profile(self):
        self.assertEqual(guard.diagnostic(good())['proof'],guard.EXPECTED)
        for f in ('browserVerified','renderVerified','adobeHostVerified','mcpVerified'):
            self.assertIsNone(guard.diagnostic(good({**guard.EXPECTED,f:True}))['proof'])
        for f in ('authoredMaskRectangleExact','originalRgbaAndOpacityIndependent','replacementViaProjectDataOnly','registeredPngLabelsUsable'):
            self.assertIsNone(guard.diagnostic(good({**guard.EXPECTED,f:False}))['proof'])
        self.assertIsNone(guard.diagnostic(good().replace(guard.PREFIX+'reexport\n',''))['proof'])
        owned=Path('/private/tmp/psd-positioned-mask-http-owned-mock')
        self.assertEqual(guard.command(owned),[guard.MAC,'-p',guard.FILTER,guard.PY,'-I','-B',
            str(guard.ROOT/'qa/psd_positioned_mask_http_fixture.py'),'--fixture',str(owned)])
        env=guard.environment(owned)
        for k in (guard.OPT,'CUT_STUDIO_QA_LOOPBACK_ONLY','CUT_STUDIO_QA_OWNED_GROUP'):self.assertEqual(env[k],'1')
        for k in ('CUT_STUDIO_DATA','PYTHONPATH','DYLD_LIBRARY_PATH','HTTP_PROXY'):self.assertNotIn(k,env)
    def test_explicit_compressed_proof_schema_is_separate(self):
        value=guard.COMPRESSED_EXPECTED
        self.assertEqual(guard.diagnostic(good(value),compressed=True)['proof'],value)
        self.assertIsNone(guard.diagnostic(good(value))['proof'])
        self.assertIsNone(guard.diagnostic(good(),compressed=True)['proof'])
        for key,val in value.items():
            bad=not val if type(val)is bool else val+1
            self.assertIsNone(guard.diagnostic(good({**value,key:bad}),compressed=True)['proof'])
        owned=Path('/private/tmp/psd-positioned-mask-http-owned-mock')
        self.assertEqual(guard.command(owned,compressed=True),[guard.MAC,'-p',guard.FILTER,guard.PY,'-I','-B',
            str(guard.ROOT/'qa/psd_positioned_mask_http_fixture.py'),'--compressed-fixture',str(owned)])
    @unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
    def test_compact_compressed_witness_roundtrip_and_malformed_sources(self):
        w,h=16,12
        for compression,d,changed,op in zip(PROFILES,(0,255,255),(False,False,True),(witness.OP,witness.OP,witness.EDIT),strict=True):
            raw=witness.build(w,h,default=d,changed=changed,op=op,compression=compression)
            self.assertEqual(witness.input_codes(raw,w,h),compression)
            _,_,row=native.read(raw,2,(str(w),str(h)))
            base,mask,_=witness.pixels(w,h,d,changed)
            self.assertEqual((row['bounds'],row['default'],row['mask'],row['opacity']),(witness.rect(w,h),d,mask,op))
            self.assertEqual([row['planes'][k] for k in (0,1,2,-1)],[base[k::4] for k in range(4)])
            out=io.BytesIO();native.write(out,w,h,witness.NAME,base,row['bounds'],d,mask,op)
            canonical=out.getvalue()
            self.assertEqual(witness.input_codes(canonical,w,h),RAW)
            self.assertEqual(witness.exact_export(canonical,w=w,h=h,default=d,changed=changed,op=op),len(canonical))
            self.assertEqual(native.read(canonical,2,(str(w),str(h)))[2],row)
        self.assertEqual(len(COMPRESSED_CASES),guard.COMPRESSED_EXPECTED['compressedMalformedRefusedBoth'])
        self.assertEqual(len(witness.CASES),guard.COMPRESSED_EXPECTED['existingMalformedRefusedBoth'])
        for case in (*COMPRESSED_CASES,*witness.CASES):
            with self.subTest(case=case),self.assertRaises(ValueError):
                native.read(witness.build(w,h,invalid=case,compression=RAW if case in COMPRESSED_CASES else PROFILES[1]),2,(str(w),str(h)))
    @unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
    def test_independent_compact_default_rectangle_and_replacement_opacity(self):
        w,h=16,12
        for d,changed,op in ((0,False,witness.OP),(255,False,witness.OP),(255,True,witness.EDIT)):
            raw=witness.build(w,h,default=d,changed=changed,op=op)
            _,_,r=native.read(raw,2,(str(w),str(h)))
            base,mask,_=witness.pixels(w,h,d,changed)
            self.assertEqual((r['bounds'],r['default'],r['opacity'],r['mask']),(witness.rect(w,h),d,op,mask))
            out=io.BytesIO();native.write(out,w,h,witness.NAME,base,r['bounds'],d,mask,op)
            written=out.getvalue()
            self.assertEqual(witness.exact_export(written,w=w,h=h,default=d,changed=changed,op=op),len(written))
            with self.assertRaises(AssertionError):witness.exact_export(written[:-1]+bytes([written[-1]^1]),w=w,h=h,default=d,changed=changed,op=op)
        for case in witness.CASES:
            with self.subTest(case=case),self.assertRaises(ValueError):native.read(witness.build(w,h,invalid=case),2,(str(w),str(h)))
    def test_saved_geometry_default_and_replacement(self):
        row=dict(name=witness.NAME,asset={'id':'1'*32},matteAsset={'id':'2'*32},opacity=witness.OP/255,
            psdMatteOrigin={'bounds':list(witness.rect()),'positionedMaskDefault':255})
        ma={'id':'3'*32};p=witness.project('a'*32,row,ma,witness.EDIT)
        self.assertEqual(witness.exact_graph(p,row,ma,witness.EDIT),(witness.EDIT/255,row['psdMatteOrigin']))
        bad=copy.deepcopy(p);bad['tracks'][1]['psdRaster']['positionedMaskDefault']=0
        with self.assertRaises(AssertionError):witness.exact_graph(bad,row,ma,witness.EDIT)
        l,t,w,h=witness.rect();self.assertEqual(w*h,guard.EXPECTED['authoredMaskPixelsExact'])
        for label in (*witness.LABELS,witness.EDIT_NAME):
            self.assertIn(label.encode('ascii'),witness.build(16,12,label=label))
        self.assertEqual(guard.EXPECTED['punctuationLabelsExact'],4)


if __name__=='__main__':unittest.main()
