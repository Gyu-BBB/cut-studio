"""Pure guard and independent top-down PackBits witness; no actual server."""
import copy
import io
import json
from pathlib import Path
import unittest
from unittest.mock import Mock,patch
import psd_icc
import psd_ordinary_exact as native
from qa import guarded_psd_ordinary_exact_http as guard
from qa import psd_ordinary_exact_http_fixture as witness


def good(value=None):
    return '\n'.join([guard.PREFIX+s for s in guard.STAGES]+[guard.PROOF+json.dumps(guard.EXPECTED if value is None else value)])


class GuardedOrdinaryExact(unittest.TestCase):
    def test_exact_fixed_guard_and_no_host_or_ui_claim(self):
        self.assertEqual(guard.diagnostic(good())['proof'],guard.EXPECTED)
        for f in ('browserVerified','renderVerified','adobeHostVerified','mcpVerified'):
            self.assertIsNone(guard.diagnostic(good({**guard.EXPECTED,f:True}))['proof'])
        for f in ('mixedRawRleLayerInput','rleMergedInput','authoredTransparentBorderExact','editedOpacityExportExact','editedTrackLabelsExact','invalidLabelSaveRefused','rgbOnlyBaseMixedRegistrationExact','rgbOnlyBaseExplicitAlphaExportReimportExact'):
            self.assertIsNone(guard.diagnostic(good({**guard.EXPECTED,f:False}))['proof'])
        for f in ('rgbOnlyBasePreviewModes','rgbOnlyBaseMalformedRefused'):
            self.assertIsNone(guard.diagnostic(good({**guard.EXPECTED,f:0}))['proof'])
            self.assertIsNone(guard.diagnostic(good({k:v for k,v in guard.EXPECTED.items() if k!=f}))['proof'])
        self.assertIsNone(guard.diagnostic(good().replace(guard.PREFIX+'reexport\n',''))['proof'])
        owned=Path('/private/tmp/psd-ordinary-exact-http-owned-mock')
        self.assertEqual(guard.command(owned),[guard.MAC,'-p',guard.FILTER,guard.PY,'-I','-B',
            str(guard.ROOT/'qa/psd_ordinary_exact_http_fixture.py'),'--fixture',str(owned)])
        env=guard.environment(owned)
        for k in (guard.OPT,'CUT_STUDIO_QA_LOOPBACK_ONLY','CUT_STUDIO_QA_OWNED_GROUP'):self.assertEqual(env[k],'1')
        for k in ('CUT_STUDIO_DATA','PYTHONPATH','DYLD_LIBRARY_PATH','HTTP_PROXY'):self.assertNotIn(k,env)
    @unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
    def test_independent_tiny_mixed_rle_and_edited_raw_export(self):
        w,h=32,24
        source=witness.build(w,h)
        rects,codes,comp=witness.inspect_input(source)
        self.assertEqual((rects,set(codes),comp),(list(reversed(witness.bounds(w,h))),{0,1},1))
        _,_,rows=native.read(source,4,(str(w),str(h)))
        self.assertEqual([r['bounds'] for r in rows],list(witness.bounds(w,h)))
        self.assertEqual([r['name'] for r in rows],list(witness.NAMES))
        for op in (witness.OPS,witness.EDIT):
            for row,v,name in zip(rows,op,witness.EDIT_NAMES if op==witness.EDIT else witness.NAMES):
                row['opacity']=v;row['name']=name
            out=io.BytesIO();native.write(out,w,h,rows);raw=out.getvalue()
            self.assertEqual(witness.exact_export(raw,w=w,h=h,op=op),len(raw))
            self.assertEqual(witness.inspect_input(raw)[1:],([0]*16,0))
            with self.assertRaises(AssertionError):witness.exact_export(raw[:-1]+bytes([raw[-1]^1]),w=w,h=h,op=op)
        for variant in witness.CASES:
            with self.subTest(variant=variant),self.assertRaises(ValueError):
                native.read(witness.build(w,h,invalid=variant),4,(str(w),str(h)))
    @unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
    def test_rgb_only_modes_and_exact_canonical_output_without_actual_files(self):
        w,h=32,24;api=Mock();prior={'kept':True}
        def reply(route,body,status,**kwargs):
            if status==409:return {'digest':witness.digest(body),'report':{'issues':[dict(code='ordinary_exact_ready',level='notice')]}}
            return {'error':'fixed','report':{'issues':[dict(code='ordinary_exact_block',level='block')]}}
        api.post.side_effect=reply
        with patch.object(witness,'inventory',return_value=prior):
            mixed=witness.rgb_preview(api,None,prior,w=w,h=h)
            self.assertEqual(mixed,witness.build(w,h,mode='mixed',rgb_only_base=True))
            self.assertEqual(witness.rgb_refusals(api,None,prior,w=w,h=h),4)
        self.assertEqual(api.post.call_count,11)
        for i,mode in enumerate(witness.RGB_MODES):
            source=witness.build(w,h,mode=mode,rgb_only_base=True)
            self.assertEqual(api.post.call_args_list[i].args,('/api/psd/ordinary-exact',source,409))
            _,_,rows=native.read(source,4,(str(w),str(h)))
            self.assertEqual(rows[0]['channels'][-1],b'\xff'*(w*h))
            out=io.BytesIO();native.write(out,w,h,rows);raw=out.getvalue()
            self.assertEqual(witness.exact_export(raw,w=w,h=h),len(raw))
            self.assertEqual(witness.inspect_input(raw)[1:],([0]*16,0))
        for i,case in enumerate(witness.RGB_CASES):
            bad=witness.build(w,h,rgb_only_base=True,invalid=case)
            with self.assertRaises(ValueError):native.read(bad,4,(str(w),str(h)))
            pre,confirm=api.post.call_args_list[3+i*2:5+i*2]
            self.assertEqual(pre.args,('/api/psd/ordinary-exact',bad,422))
            self.assertEqual(pre.kwargs,{'digest':None})
            self.assertEqual(confirm.args,pre.args);self.assertEqual(confirm.kwargs,{'digest':witness.digest(bad)})

    def test_saved_geometry_and_opacity_exact(self):
        layers=[dict(name=name,asset={'id':str(i+1)*32},opacity=op/255,
            psdRaster={'bounds':list(box),'ordinaryExact':True})
            for i,(name,op,box) in enumerate(zip(witness.NAMES,witness.OPS,witness.bounds(witness.W,witness.H)))]
        p=witness.project('a'*32,layers,witness.EDIT)
        self.assertEqual(witness.exact_graph(p,layers,witness.EDIT),[v/255 for v in witness.EDIT])
        self.assertEqual(tuple(t['name'] for t in p['tracks'][1:]),witness.EDIT_NAMES)
        self.assertEqual(guard.EXPECTED['punctuationTrackLabelsExact'],3)
        bad=copy.deepcopy(p);bad['tracks'][3]['psdRaster']['bounds'][0]+=1
        with self.assertRaises(AssertionError):witness.exact_graph(bad,layers,witness.EDIT)
        bad=copy.deepcopy(p);bad['clips'][2]['opacity']=1
        with self.assertRaises(AssertionError):witness.exact_graph(bad,layers,witness.EDIT)
        self.assertEqual(sum(b[2]*b[3] for b in witness.bounds(witness.W,witness.H)),guard.EXPECTED['storedSourceRasterPixelsExact'])


if __name__=='__main__':unittest.main()
