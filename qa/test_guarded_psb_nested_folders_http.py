"""Pure guard, small independent PSD oracle and saved hierarchy witness."""
import copy
import io
import json
from pathlib import Path
import unittest
import psd_icc
import psd_nested_folders as native
from qa import guarded_psb_nested_folders_http as guard
from qa import psb_nested_folders_http_fixture as witness


def good(value=None):
    return '\n'.join([guard.PREFIX+s for s in guard.STAGES]+[guard.PROOF+json.dumps(guard.EXPECTED if value is None else value)])


class GuardedNestedFolders(unittest.TestCase):
    def test_exact_fixed_guard_and_no_ui_host_claim(self):
        self.assertEqual(guard.diagnostic(good())['proof'],guard.EXPECTED)
        for f in ('browserVerified','renderVerified','adobeHostVerified','mcpVerified'):
            self.assertIsNone(guard.diagnostic(good({**guard.EXPECTED,f:True}))['proof'])
        for f in ('nestedRenameViaProjectDataOnly','punctuationFolderLabelsExact','disjointReopenSaveRefused','psb64BitFramingExact','topDownRecordsExact'):
            self.assertIsNone(guard.diagnostic(good({**guard.EXPECTED,f:False}))['proof'])
        self.assertIsNone(guard.diagnostic(good({**guard.EXPECTED,'punctuationLeafLabelsExact':3}))['proof'])
        self.assertIsNone(guard.diagnostic(good().replace(guard.PREFIX+'reexport\n',''))['proof'])
        owned=Path('/private/tmp/psb-nested-folders-http-owned-mock')
        self.assertEqual(guard.command(owned),[guard.MAC,'-p',guard.FILTER,guard.PY,'-I','-B',
            str(guard.ROOT/'qa/psb_nested_folders_http_fixture.py'),'--fixture',str(owned)])
        env=guard.environment(owned)
        for k in (guard.OPT,'CUT_STUDIO_QA_LOOPBACK_ONLY','CUT_STUDIO_QA_OWNED_GROUP'):self.assertEqual(env[k],'1')
        for k in ('CUT_STUDIO_DATA','PYTHONPATH','DYLD_LIBRARY_PATH','HTTP_PROXY'):self.assertNotIn(k,env)
    @unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
    def test_tiny_independent_nested_source_and_renamed_export(self):
        w,h=32,24
        body=witness.build(w,h)
        _,_,rows=native.read(body,4,(str(w),str(h)),version=2)
        self.assertEqual(tuple(r['name'] for r in rows),witness.NAMES)
        for renamed in (False,True):
            for row in rows:
                for node in row['folderPath']:
                    if node['name']==witness.OUTER[0]:node['name']=witness.RENAME if renamed else witness.OUTER[0]
            out=io.BytesIO();native.write(out,w,h,rows,version=2);raw=out.getvalue()
            self.assertEqual(witness.exact_export(raw,w=w,h=h,renamed=renamed),len(raw))
            self.assertEqual(raw[-3*w*h:],body[-3*w*h:])
            with self.assertRaises(AssertionError):witness.exact_export(raw[:-1]+bytes([raw[-1]^1]),w=w,h=h,renamed=renamed)
        for variant in ('wrong','concealed','opaque','unclosed','thirdDepth','untagged','wrongOrder','wideLength','pad','fallback'):
            with self.subTest(variant=variant),self.assertRaises(ValueError):
                native.read(witness.build(w,h,invalid=variant),4,(str(w),str(h)),version=2)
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
