"""Pure fixed guard and independent source/opacity/matte export witness."""
import io
import json
from pathlib import Path
import unittest
from qa import guarded_psd_normal_matte_http as guard
from qa import psd_normal_matte_http_fixture as witness
import psd_icc
import psd_normal_matte as native


def good(value=None):
    return '\n'.join([guard.PREFIX+s for s in guard.STAGES]+[guard.PROOF+json.dumps(guard.EXPECTED if value is None else value)])


class GuardedNormalMatte(unittest.TestCase):
    def test_evidence_strict_and_no_host_claims(self):
        self.assertEqual(guard.diagnostic(good())['proof'],guard.EXPECTED)
        for field in ('browserVerified','renderVerified','adobeHostVerified','mcpVerified'):
            self.assertIsNone(guard.diagnostic(good({**guard.EXPECTED,field:True}))['proof'])
        self.assertIsNone(guard.diagnostic(good().replace(guard.PREFIX+'reexport\n',''))['proof'])
        self.assertIsNone(guard.diagnostic(good()+'\n'+guard.PROOF+json.dumps(guard.EXPECTED))['proof'])
    def test_fixed_existing_guard_command(self):
        owned=Path('/private/tmp/psd-normal-matte-http-owned-mock')
        self.assertEqual(guard.command(owned),[guard.MAC,'-p',guard.FILTER,guard.PY,'-I','-B',
            str(guard.ROOT/'qa/psd_normal_matte_http_fixture.py'),'--fixture',str(owned)])
        env=guard.environment(owned)
        for k in (guard.OPT,'CUT_STUDIO_QA_LOOPBACK_ONLY','CUT_STUDIO_QA_OWNED_GROUP'):self.assertEqual(env[k],'1')
        self.assertEqual(env['CUT_STUDIO_QA_OWNED_TEMP'],str(owned))
        for k in ('CUT_STUDIO_DATA','PYTHONPATH','DYLD_LIBRARY_PATH','HTTP_PROXY'):self.assertNotIn(k,env)
    @unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
    def test_independent_tiny_output_original_and_edited_opacity(self):
        w,h=5,3
        for op in (witness.OP,witness.EDIT):
            raw=witness.build(w,h,op=op)
            b,u,matte,_=witness.pattern(w,h,op=op)
            _,_,base,upper=native.read(raw,3,(str(w),str(h)))
            self.assertEqual((base['name'],upper['name']),('Base',witness.UPPER_LABEL))
            self.assertEqual(upper['opacity'],op);self.assertEqual(upper['planes'][-2],matte[3::4])
            target=io.BytesIO();native.encode(target,w,h,['Base',witness.UPPER_LABEL],b,u,matte[3::4],op,psd_icc.srgb())
            written=target.getvalue()
            self.assertEqual(witness.exact_export(written,raw,w=w,h=h,op=op),len(written))
            with self.assertRaises(AssertionError):
                witness.exact_export(written[:-1]+bytes([written[-1]^1]),raw,w=w,h=h,op=op)
    def test_exact_graph_and_matte(self):
        ids=['1'*32,'2'*32,'3'*32];p=witness.project('a'*32,ids)
        self.assertEqual(len(witness.exact_graph(p,ids)),3)
        bad=witness.project('a'*32,ids);bad['tracks'][1]['name']='short'
        with self.assertRaises(AssertionError):witness.exact_graph(bad,ids)
        p['assets']=[dict(id=aid,name=name,type='image',width=witness.W,height=witness.H,hasAudio=False)
                     for aid,name in zip(ids,('Base.png','U'*76+'.png','U'*70+' matte.png'),strict=True)]
        witness.exact_reopened_assets(p,ids)
        p['assets'][2]['name']='U'*80
        with self.assertRaises(AssertionError):witness.exact_reopened_assets(p,ids)
        self.assertEqual(guard.EXPECTED['longDisplayLabelExact'],80)
        self.assertEqual(guard.EXPECTED['invalidExportRefused'],4)
        for field in ('registeredMattePngNameUsable','shortMatteRefused'):
            self.assertIsNone(guard.diagnostic(good({**guard.EXPECTED,field:False}))['proof'])
        for key,val in (('opacity',.5),('x',.4),('trackMatte',{'track':'matte','mode':'luma'})):
            bad=witness.project('a'*32,ids);bad['clips'][1][key]=val
            with self.assertRaises(AssertionError):witness.exact_graph(bad,ids)


if __name__=='__main__':unittest.main()
