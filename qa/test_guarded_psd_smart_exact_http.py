"""Pure fixed guard, independent exact descriptor and source-export oracles."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import Mock,patch
import psd_icc
import psd_smart_exact as native
from qa import guarded_psd_smart_exact_http as guard
from qa import psd_smart_exact_http_fixture as witness


def good(value=None):
    return '\n'.join([guard.PREFIX+s for s in guard.STAGES]+[guard.PROOF+json.dumps(guard.EXPECTED if value is None else value)])


class GuardedSmartExact(unittest.TestCase):
    def test_exact_guard_profile_and_no_browser_host_claim(self):
        self.assertEqual(guard.diagnostic(good())['proof'],guard.EXPECTED)
        for f in ('browserVerified','renderVerified','adobeHostVerified','mcpVerified'):
            self.assertIsNone(guard.diagnostic(good({**guard.EXPECTED,f:True}))['proof'])
        for f in ('knownDescriptorSchemaExact','embeddedPngBytesExact','replacementAndRestoreViaProjectDataOnly','rawLabelRefused','trailingUnicodeLabelRefused','wireRefusalsUnchangedBeforeRegistration'):
            self.assertIsNone(guard.diagnostic(good({**guard.EXPECTED,f:False}))['proof'])
        for f in ('invalidWirePreviewRefused','invalidWireConfirmedRefused'):
            for bad in (9,True):
                self.assertIsNone(guard.diagnostic(good({**guard.EXPECTED,f:bad}))['proof'])
            older={k:v for k,v in guard.EXPECTED.items() if k!=f}
            self.assertIsNone(guard.diagnostic(good(older))['proof'])
        self.assertIsNone(guard.diagnostic(good().replace(guard.PREFIX+'reexport\n',''))['proof'])
        owned=Path('/private/tmp/psd-smart-exact-http-owned-mock')
        self.assertEqual(guard.command(owned),[guard.MAC,'-p',guard.FILTER,guard.PY,'-I','-B',
            str(guard.ROOT/'qa/psd_smart_exact_http_fixture.py'),'--fixture',str(owned)])
        env=guard.environment(owned)
        for k in (guard.OPT,'CUT_STUDIO_QA_LOOPBACK_ONLY','CUT_STUDIO_QA_OWNED_GROUP'):self.assertEqual(env[k],'1')
        for k in ('CUT_STUDIO_DATA','PYTHONPATH','DYLD_LIBRARY_PATH','HTTP_PROXY'):self.assertNotIn(k,env)
    @unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
    def test_independent_exact_descriptor_bytes_png_and_cache(self):
        for changed in (False,True):
            w,h=8,6
            original,rgba,png=witness.authored(w,h,changed)
            written=native.write(w,h,witness.LABEL,png,rgba)
            self.assertEqual(witness.exact_export(written,original,rgba,png,w=w,h=h),len(written))
            with self.assertRaises(AssertionError):
                witness.exact_export(written[:-1]+bytes([written[-1]^1]),original,rgba,png,w=w,h=h)
    @unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
    def test_invalid_label_fixture_has_only_extra_unicode_code_unit(self):
        raw,rgba,png=witness.authored(8,6)
        malformed,rgba2,png2=witness.authored(8,6,invalid='luniTrailing')
        self.assertEqual((rgba2,png2),(rgba,png))
        self.assertEqual(len(malformed)-len(raw),12+4+len(witness.LABEL)*2+2)
        self.assertIn(b'8BIMluni',malformed)
        self.assertTrue(malformed.endswith(raw[-3*8*6:]))
    @unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
    def test_all_wire_cases_preview_and_correct_digest_apply_before_registration(self):
        body,rgba,png=witness.authored(8,6);changed,_,_=witness.authored(8,6,changed=True)
        first=Mock();first.read_bytes.return_value=body
        second=Mock();second.read_bytes.return_value=changed
        api=Mock();api.post.return_value={'error':'fixed','report':{'issues':[dict(code='smart_exact_block',level='block')]}}
        initial={'projects/prior.cutstudio.json':('file',1,'fixed')}
        with patch.object(witness,'inventory',return_value=initial) as inv:
            self.assertEqual(witness.wire_refusals(api,None,initial,first,second,body,changed,rgba,png,w=8,h=6),(10,10))
        self.assertEqual(api.post.call_count,20);self.assertEqual(inv.call_count,20)
        self.assertEqual(first.read_bytes.call_count,20);self.assertEqual(second.read_bytes.call_count,20)
        from psd_smart_raster import read
        for i,variant in enumerate(witness.WIRE_CASES):
            bad,pixels,encoded=witness.authored(8,6,invalid=variant)
            self.assertEqual((pixels,encoded),(rgba,png))
            self.assertEqual(read(bad)[5],png)
            with self.assertRaises(ValueError):read(bad,exact=True)
            preview,apply=api.post.call_args_list[2*i:2*i+2]
            self.assertEqual(preview.args,('/api/psd/smart-exact',bad,422));self.assertEqual(preview.kwargs,{'digest':None})
            self.assertEqual(apply.args,preview.args);self.assertEqual(apply.kwargs,{'digest':witness.digest(bad)})
        # A single unexpected mutation cannot be reported as accepted.
        with patch.object(witness,'inventory',return_value={'changed':True}):
            with self.assertRaises(AssertionError):
                witness.wire_refusals(api,None,initial,first,second,body,changed,rgba,png,w=8,h=6)

    def test_saved_linked_source_replacement_and_restore_identity(self):
        p=witness.project('a'*32,'1'*32,'2'*32)
        self.assertEqual(witness.exact_graph(p,'1'*32,'2'*32),('2'*32,'1'*32))
        restored=witness.project('b'*32,'1'*32,'1'*32)
        self.assertEqual(witness.exact_graph(restored,'1'*32,'1'*32),('1'*32,'1'*32))
        bad=copy.deepcopy(p);bad['clips'][0]['linkedSource']['originalId']='2'*32
        with self.assertRaises(AssertionError):witness.exact_graph(bad,'1'*32,'2'*32)


if __name__=='__main__':unittest.main()
