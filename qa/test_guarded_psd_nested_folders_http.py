"""Pure guard, small independent PSD oracle and saved hierarchy witness."""
import copy
from unittest.mock import Mock,patch
import io
import json
from pathlib import Path
import unittest
import psd_icc
import psd_nested_folders as native
from qa import guarded_psd_nested_folders_http as guard
from qa import psd_nested_folders_http_fixture as witness


def good(value=None):
    return '\n'.join([guard.PREFIX+s for s in guard.STAGES]+[guard.PROOF+json.dumps(guard.EXPECTED if value is None else value)])


class GuardedNestedFolders(unittest.TestCase):
    def test_exact_fixed_guard_and_no_ui_host_claim(self):
        self.assertEqual(guard.diagnostic(good())['proof'],guard.EXPECTED)
        for f in ('browserVerified','renderVerified','adobeHostVerified','mcpVerified'):
            self.assertIsNone(guard.diagnostic(good({**guard.EXPECTED,f:True}))['proof'])
        for f in ('nestedRenameViaProjectDataOnly','punctuationFolderLabelsExact','disjointReopenSaveRefused'):
            self.assertIsNone(guard.diagnostic(good({**guard.EXPECTED,f:False}))['proof'])
        self.assertIsNone(guard.diagnostic(good({**guard.EXPECTED,'punctuationLeafLabelsExact':3}))['proof'])
        self.assertIsNone(guard.diagnostic(good().replace(guard.PREFIX+'reexport\n',''))['proof'])
        owned=Path('/private/tmp/psd-nested-folders-http-owned-mock')
        self.assertEqual(guard.command(owned),[guard.MAC,'-p',guard.FILTER,guard.PY,'-I','-B',
            str(guard.ROOT/'qa/psd_nested_folders_http_fixture.py'),'--fixture',str(owned)])
        env=guard.environment(owned)
        for k in (guard.OPT,'CUT_STUDIO_QA_LOOPBACK_ONLY','CUT_STUDIO_QA_OWNED_GROUP'):self.assertEqual(env[k],'1')
        for k in ('CUT_STUDIO_DATA','PYTHONPATH','DYLD_LIBRARY_PATH','HTTP_PROXY'):self.assertNotIn(k,env)
    @unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
    def test_tiny_independent_nested_source_and_renamed_export(self):
        w,h=32,24
        body=witness.build(w,h)
        _,_,rows=native.read(body,4,(str(w),str(h)))
        self.assertEqual(tuple(r['name'] for r in rows),witness.NAMES)
        for renamed in (False,True):
            for row in rows:
                for node in row['folderPath']:
                    if node['name']==witness.OUTER[0]:node['name']=witness.RENAME if renamed else witness.OUTER[0]
            out=io.BytesIO();native.write(out,w,h,rows);raw=out.getvalue()
            self.assertEqual(witness.exact_export(raw,w=w,h=h,renamed=renamed),len(raw))
            self.assertEqual(raw[-3*w*h:],body[-3*w*h:])
            with self.assertRaises(AssertionError):witness.exact_export(raw[:-1]+bytes([raw[-1]^1]),w=w,h=h,renamed=renamed)
        for variant in ('wrong','concealed','opaque','unclosed','thirdDepth','untagged'):
            with self.subTest(variant=variant),self.assertRaises(ValueError):
                native.read(witness.build(w,h,invalid=variant),4,(str(w),str(h)))
    def test_standard_explicit_proof_selection_excludes_legacy_proof(self):
        standard=good(guard.STANDARD_EXPECTED)
        self.assertEqual(guard.diagnostic(standard,standard_order=True)['proof'],guard.STANDARD_EXPECTED)
        self.assertIsNone(guard.diagnostic(standard)['proof'])
        self.assertIsNone(guard.diagnostic(good(),standard_order=True)['proof'])
        for key in ('standardInputTopDownExact','standardExplicitRegistrationExact','standardTopDownMarkersAndPlanesExact','standardNativeSaveReopen','standardReimportExact','legacyDefaultExportAndPreviewExact','standardWrongOrderRefusedBoth','refusalsUnchanged'):
            self.assertIsNone(guard.diagnostic(good({**guard.STANDARD_EXPECTED,key:False}),standard_order=True)['proof'])
        owned=Path('/private/tmp/psd-nested-folders-http-owned-mock')
        self.assertEqual(guard.command(owned,standard_order=True),guard.command(owned)[:-2]+['--standard-fixture',str(owned)])
        self.assertEqual(guard.runner.WALL,75)

    @unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
    def test_standard_input_and_output_independent_oracles(self):
        w,h=32,24
        source=witness.build(w,h,standard_order=True)
        self.assertEqual(witness.exact_export(source,w=w,h=h,standard_order=True,input_wire=True),len(source))
        with self.assertRaises(AssertionError):witness.exact_export(source,w=w,h=h)
        with self.assertRaises(ValueError):native.read(source,4,(str(w),str(h)))
        _,_,rows=native.read(source,4,(str(w),str(h)),standard_order=True)
        for renamed in (False,True):
            for row in rows:
                for node in row['folderPath']:
                    if node['name']==witness.OUTER[0]:node['name']=witness.RENAME if renamed else witness.OUTER[0]
            out=io.BytesIO();native.write(out,w,h,rows,standard_order=True);standard=out.getvalue()
            self.assertEqual(witness.exact_export(standard,w=w,h=h,renamed=renamed,standard_order=True),len(standard))
            with self.assertRaises(ValueError):native.read(standard,4,(str(w),str(h)))
            old=io.BytesIO();native.write(old,w,h,rows)
            self.assertEqual(witness.exact_export(old.getvalue(),w=w,h=h,renamed=renamed),len(old.getvalue()))
            with self.assertRaises(ValueError):native.read(old.getvalue(),4,(str(w),str(h)),standard_order=True)
            self.assertEqual(standard[-3*w*h:],old.getvalue()[-3*w*h:])
            self.assertNotEqual(standard,old.getvalue())

    @unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
    def test_standard_malformed_preview_and_digest_refusal_contract(self):
        w,h=32,24;api=Mock();prior={'kept':True}
        api.post.return_value={'error':'fixed','report':{'issues':[dict(code='nested_folder_block',level='block')]}}
        with patch.object(witness,'inventory',return_value=prior):
            self.assertEqual(witness.standard_refusals(api,None,prior,w=w,h=h),8)
        self.assertEqual(api.post.call_count,16)
        for i,bad in enumerate(witness.STANDARD_CASES):
            raw=witness.build(w,h,invalid=bad,standard_order=True)
            with self.assertRaises(ValueError):native.read(raw,4,(str(w),str(h)),standard_order=True)
            pre,confirm=api.post.call_args_list[2*i:2*i+2]
            self.assertEqual(pre.args,('/api/psd/nested-folders',raw,422))
            self.assertEqual(pre.kwargs,{'digest':None,'standard_order':True})
            self.assertEqual(confirm.args,pre.args)
            self.assertEqual(confirm.kwargs,{'digest':witness.digest(raw),'standard_order':True})

    def test_compressed_explicit_proof_selection_and_mode_separation(self):
        value=guard.STANDARD_COMPRESSED_EXPECTED
        self.assertEqual(guard.diagnostic(good(value),standard_order=True,compressed=True)['proof'],value)
        self.assertIsNone(guard.diagnostic(good(value),standard_order=True)['proof'])
        self.assertIsNone(guard.diagnostic(good(guard.STANDARD_EXPECTED),standard_order=True,compressed=True)['proof'])
        self.assertIsNone(guard.diagnostic(good(value))['proof'])
        for field,v in value.items():
            bad=not v if type(v)is bool else v+1
            self.assertIsNone(guard.diagnostic(good({**value,field:bad}),standard_order=True,compressed=True)['proof'])
        owned=Path('/private/tmp/psd-nested-folders-http-owned-mock')
        self.assertEqual(guard.command(owned,standard_order=True,compressed=True),[guard.MAC,'-p',guard.FILTER,guard.PY,'-I','-B',
            str(guard.ROOT/'qa/psd_nested_folders_http_fixture.py'),'--standard-compressed-fixture',str(owned)])
        with self.assertRaises(AssertionError):guard.command(owned,compressed=True)
        with self.assertRaises(AssertionError):guard.diagnostic(good(value),compressed=True)

    @unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
    def test_compact_independent_compressed_wire_and_canonical_raw(self):
        from qa.nested_psd_compression_wire import PROFILES
        w,h=32,24
        rawplanes=witness.pixels(w,h)
        for compression in PROFILES:
            raw=witness.build(w,h,standard_order=True,compression=compression)
            self.assertEqual(witness.exact_export(raw,w=w,h=h,standard_order=True,input_wire=True,compression=compression),len(raw))
            with self.assertRaises(AssertionError):
                witness.exact_export(raw+b'\x00',w=w,h=h,standard_order=True,input_wire=True,compression=compression)
            _,_,rows=native.read(raw,4,(str(w),str(h)),standard_order=True)
            self.assertEqual(tuple(r['name'] for r in rows),witness.NAMES)
            self.assertEqual(tuple(r['bounds'] for r in rows),witness.bounds(w,h))
            for r,p in zip(rows,rawplanes,strict=True):
                self.assertEqual([r['channels'][k] for k in (0,1,2,-1)],[p[k::4] for k in range(4)])
            out=io.BytesIO();native.write(out,w,h,rows,standard_order=True)
            self.assertEqual(witness.exact_export(out.getvalue(),w=w,h=h,standard_order=True),len(out.getvalue()))
            reverse=witness.build(w,h,compression=compression)
            for order in (False,True):
                with self.assertRaises(ValueError):native.read(reverse,4,(str(w),str(h)),standard_order=order)

    @unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
    def test_compressed_malformed_preview_and_digest_contract(self):
        from qa.nested_psd_compression_wire import RAW,PROFILES,COMPRESSED_CASES
        w,h=32,24;api=Mock();prior={'kept':True}
        api.post.return_value={'error':'fixed','report':{'issues':[dict(code='nested_folder_block',level='block')]}}
        with patch.object(witness,'inventory',return_value=prior):
            self.assertEqual(witness.standard_refusals(api,None,prior,w=w,h=h,compressed=True),21)
        self.assertEqual(api.post.call_count,42)
        for i,bad in enumerate((*witness.STANDARD_CASES,*COMPRESSED_CASES)):
            raw=witness.build(w,h,invalid=bad,standard_order=True,compression=PROFILES[1] if bad in witness.STANDARD_CASES else RAW)
            with self.subTest(case=bad):
                with self.assertRaises(ValueError):native.read(raw,4,(str(w),str(h)),standard_order=True)
                pre,confirm=api.post.call_args_list[2*i:2*i+2]
                self.assertEqual(pre.args,('/api/psd/nested-folders',raw,422))
                self.assertEqual(pre.kwargs,{'digest':None,'standard_order':True})
                self.assertEqual(confirm.args,pre.args)
                self.assertEqual(confirm.kwargs,{'digest':witness.digest(raw),'standard_order':True})

    def test_exact_saved_path_members_and_names(self):
        layers=[]
        for i,(name,op,box,path) in enumerate(zip(witness.NAMES,witness.OPS,witness.bounds(witness.W,witness.H),witness.PATHS)):
            layers.append(dict(name=name,asset={'id':str(i+1)*32},opacity=op/255,
                psdRaster={'bounds':box,'folderPath':[dict(id='outer' if f[0]==witness.OUTER[0] else 'inner',name=f[0],closed=f[1]) for f in path]}))
        p=witness.project('a'*32,layers,True)
        self.assertEqual(witness.exact_graph(p,layers,renamed=True),('outer','inner'))
        self.assertEqual(tuple(t['name'] for t in p['tracks'][1:]),witness.NAMES)
        bad=copy.deepcopy(p);bad['tracks'][1],bad['tracks'][2]=bad['tracks'][2],bad['tracks'][1]
        from psd_folder_spec import validate_nested_tracks
        with self.assertRaises(ValueError):validate_nested_tracks(bad['tracks'])
        self.assertEqual(guard.EXPECTED['invalidExportRefused'],6)
        for field,val in (('name','wrong'),('id','outer'),('closed',False)):
            altered=copy.deepcopy(p);altered['tracks'][3]['psdRaster']['folderPath'][1][field]=val
            with self.assertRaises(AssertionError):witness.exact_graph(altered,layers,renamed=True)
        self.assertEqual(sum(b[2]*b[3] for b in witness.bounds(witness.W,witness.H)),guard.EXPECTED['storedSourceRasterPixelsExact'])


if __name__=='__main__':unittest.main()
