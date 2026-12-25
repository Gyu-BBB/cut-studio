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

    def test_hidden_proof_separate_from_both_prior_modes(self):
        hidden=good(guard.HIDDEN_EXPECTED)
        self.assertEqual(guard.diagnostic(hidden,hidden_mode=True)['proof'],guard.HIDDEN_EXPECTED)
        self.assertIsNone(guard.diagnostic(hidden)['proof'])
        self.assertIsNone(guard.diagnostic(hidden,zip_mode=True)['proof'])
        self.assertIsNone(guard.diagnostic(good(),hidden_mode=True)['proof'])
        self.assertIsNone(guard.diagnostic(good(guard.ZIP_EXPECTED),hidden_mode=True)['proof'])
        for key in ('hiddenExplicitRegistrationExact','hiddenNativeSaveReopen','hiddenExplicitRawReexportReimportExact','hiddenUnmutedDefaultExportExact','hiddenWithoutConsentRefused','hiddenRefusalsUnchanged'):
            self.assertIsNone(guard.diagnostic(good({**guard.HIDDEN_EXPECTED,key:False}),hidden_mode=True)['proof'])
        owned=Path('/private/tmp/psd-ordinary-exact-http-owned-mock')
        self.assertEqual(guard.command(owned,hidden_mode=True),guard.command(owned)[:-2]+['--hidden-fixture',str(owned)])
        with self.assertRaises(ValueError):guard.command(owned,hidden_mode=True,zip_mode=True)
        with self.assertRaises(ValueError):guard.diagnostic(hidden,hidden_mode=True,zip_mode=True)
        self.assertEqual(guard.runner.WALL,75)

    @unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
    def test_hidden_fixture_independent_wire_and_refusal_oracle(self):
        w,h=32,24;hidden=(2,)
        raw=witness.build(w,h,hidden=hidden)
        self.assertEqual(witness.inspect_input(raw,hidden=hidden)[1:],([int((i+j)%2==0) for i in range(3,-1,-1) for j in range(4)],1))
        self.assertNotEqual(witness.merged(w,h,hidden=hidden),witness.merged(w,h))
        _,_,rows=native.read(raw,4,(str(w),str(h)),include_hidden=True)
        self.assertEqual([r['visible'] for r in rows],[True,True,False,True])
        out=io.BytesIO();native.write(out,w,h,rows,include_hidden=True)
        hidden_raw=out.getvalue()
        self.assertEqual(witness.exact_export(hidden_raw,w=w,h=h,hidden=hidden),len(hidden_raw))
        self.assertEqual(witness.inspect_input(hidden_raw,hidden=hidden)[1:],([0]*16,0))
        with self.assertRaises(AssertionError):witness.exact_export(hidden_raw,w=w,h=h)
        rows[2]['visible']=True
        out=io.BytesIO();native.write(out,w,h,rows)
        self.assertEqual(witness.exact_export(out.getvalue(),w=w,h=h),len(out.getvalue()))
        self.assertNotEqual(hidden_raw,out.getvalue())
        api=Mock();prior={'kept':True}
        api.post.return_value={'error':'fixed','report':{'issues':[dict(code='ordinary_exact_block',level='block')]}}
        with patch.object(witness,'inventory',return_value=prior):
            self.assertEqual(witness.hidden_refusals(api,None,prior,w=w,h=h),6)
        self.assertEqual(api.post.call_count,12)
        for i,(hidden,bad) in enumerate(witness.HIDDEN_CASES):
            raw=witness.build(w,h,hidden=hidden,invalid=bad)
            with self.assertRaises(ValueError):native.read(raw,4,(str(w),str(h)),include_hidden=True)
            pre,confirm=api.post.call_args_list[2*i:2*i+2]
            self.assertEqual(pre.args,('/api/psd/ordinary-exact',raw,422))
            self.assertEqual(pre.kwargs,{'digest':None,'include_hidden':True})
            self.assertEqual(confirm.args,pre.args)
            self.assertEqual(confirm.kwargs,{'digest':witness.digest(raw),'include_hidden':True})

    def test_zip_proof_cannot_be_substituted_for_existing_proof(self):
        self.assertEqual(guard.diagnostic(good(guard.ZIP_EXPECTED),zip_mode=True)['proof'],guard.ZIP_EXPECTED)
        self.assertIsNone(guard.diagnostic(good(guard.ZIP_EXPECTED))['proof'])
        self.assertIsNone(guard.diagnostic(good(),zip_mode=True)['proof'])
        for key in ('zipMixedRegistrationExact','zipPredictedMergedVerified','zipNativeSaveReopen','zipCanonicalRawReexportReimportExact','zipPreviewConfirmedRefusalsUnchanged'):
            self.assertIsNone(guard.diagnostic(good({**guard.ZIP_EXPECTED,key:False}),zip_mode=True)['proof'])
            self.assertIsNone(guard.diagnostic(good({k:v for k,v in guard.ZIP_EXPECTED.items() if k!=key}),zip_mode=True)['proof'])
        self.assertIsNone(guard.diagnostic(good({**guard.ZIP_EXPECTED,'zipMalformedRefused':7}),zip_mode=True)['proof'])
        owned=Path('/private/tmp/psd-ordinary-exact-http-owned-mock')
        normal=guard.command(owned);zip_cmd=guard.command(owned,zip_mode=True)
        self.assertEqual(zip_cmd,normal[:-2]+['--zip-fixture',normal[-1]])
        self.assertEqual(guard.runner.WALL,75)

    @unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
    def test_zip_preview_and_confirmed_malformed_routes_with_independent_oracle(self):
        w,h=32,24;api=Mock();prior={'kept':True}
        def reply(route,body,status,**kwargs):
            if status==409:return {'digest':witness.digest(body),'report':{'issues':[dict(code='ordinary_exact_ready',level='notice')]}}
            return {'error':'fixed','report':{'issues':[dict(code='ordinary_exact_block',level='block')]}}
        api.post.side_effect=reply
        with patch.object(witness,'inventory',return_value=prior):
            mixed=witness.zip_preview(api,None,prior,w=w,h=h)
            self.assertEqual(mixed,witness.build(w,h,mode='zip-mixed'))
            self.assertEqual(witness.zip_refusals(api,None,prior,w=w,h=h),8)
        self.assertEqual(api.post.call_count,19)
        for i,mode in enumerate(witness.ZIP_MODES):
            source=witness.build(w,h,mode=mode)
            self.assertEqual(api.post.call_args_list[i].args,('/api/psd/ordinary-exact',source,409))
            _,codes,comp=witness.inspect_input(source)
            self.assertEqual(set(codes),{'zip':{2},'zip-prediction':{3},'zip-mixed':{0,1,2,3}}[mode])
            self.assertEqual(comp,2 if mode=='zip' else 3)
            _,_,rows=native.read(source,4,(str(w),str(h)))
            out=io.BytesIO();native.write(out,w,h,rows);raw=out.getvalue()
            self.assertEqual(witness.exact_export(raw,w=w,h=h),len(raw))
            self.assertEqual(witness.inspect_input(raw)[1:],([0]*16,0))
        for i,case in enumerate(witness.ZIP_CASES):
            bad=witness.build(w,h,mode='zip-mixed',invalid=case)
            with self.assertRaises(ValueError):native.read(bad,4,(str(w),str(h)))
            pre,confirm=api.post.call_args_list[3+i*2:5+i*2]
            self.assertEqual(pre.args,('/api/psd/ordinary-exact',bad,422))
            self.assertEqual(pre.kwargs,{'digest':None})
            self.assertEqual(confirm.args,pre.args)
            self.assertEqual(confirm.kwargs,{'digest':witness.digest(bad)})
        self.assertEqual(sum(b[2]*b[3] for b in witness.bounds(witness.W,witness.H)),guard.ZIP_EXPECTED['zipSourceRasterPixelsExact'])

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
