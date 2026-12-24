"""Pure exact Overlay writer witness and fixed guard evidence; no server."""
import io
import json
from pathlib import Path
import tempfile
import unittest

import psd_blend_import as native
import psd_export_layers as writer
from qa import guarded_psd_overlay_pair_http as guard
from qa import psd_overlay_pair_http_fixture as witness
from qa.test_psd_overlay_pair import fixture,pixels,W,H
import psd_icc


def good(value=None):
    return '\n'.join([guard.PREFIX+s for s in guard.STAGES]+[guard.PROOF+json.dumps(guard.EXPECTED if value is None else value)])


class GuardedOverlayTests(unittest.TestCase):
    def test_exact_evidence_and_no_host_or_render_claim(self):
        self.assertEqual(guard.diagnostic(good())['proof'],guard.EXPECTED)
        for field in ('browserVerified','renderVerified','adobeHostVerified','mcpVerified'):
            self.assertIsNone(guard.diagnostic(good({**guard.EXPECTED,field:True}))['proof'])
        self.assertIsNone(guard.diagnostic(good().replace(guard.PREFIX+'reexport\n',''))['proof'])
        self.assertIsNone(guard.diagnostic(good()+'\n'+guard.PROOF+json.dumps(guard.EXPECTED))['proof'])

    def test_fixed_existing_guard_command(self):
        owned=Path('/private/tmp/psd-overlay-pair-http-owned-mock')
        self.assertEqual(guard.command(owned),[guard.MAC,'-p',guard.FILTER,guard.PY,'-I','-B',
            str(guard.ROOT/'qa/psd_overlay_pair_http_fixture.py'),'--fixture',str(owned)])
        env=guard.environment(owned)
        for k in (guard.OPT,'CUT_STUDIO_QA_LOOPBACK_ONLY','CUT_STUDIO_QA_OWNED_GROUP'):self.assertEqual(env[k],'1')
        self.assertEqual(env['CUT_STUDIO_QA_OWNED_TEMP'],str(owned))
        for k in ('CUT_STUDIO_DATA','PYTHONPATH','DYLD_LIBRARY_PATH','HTTP_PROXY'):self.assertNotIn(k,env)

    @unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
    def test_independent_binary_snapshot_witness(self):
        raw=fixture();target=io.BytesIO()
        writer.encode(target,*writer.snapshot(witness.packet(w=W,h=H)),profile=psd_icc.srgb())
        written=target.getvalue()
        self.assertEqual(witness.exact_export(written,raw,w=W,h=H),len(written))
        with self.assertRaises(AssertionError):
            witness.exact_export(written[:-1]+bytes([written[-1]^1]),raw,w=W,h=H)
        self.assertEqual([r['blendMode'] for r,_ in native.read(written,2,(str(W),str(H)))[2]],['normal','overlay'])
        # Independent pattern construction is correct for uneven row/width.
        b,f,m=pixels(5,3);self.assertEqual((len(b),len(f),len(m)),(60,60,60))
        self.assertEqual(b[:4],b[16:20])

    def test_saved_graph_position_opacity_and_mode_exact(self):
        ids=['1'*32,'2'*32];project=witness.project('a'*32,ids)
        self.assertEqual(len(witness.exact_graph(project,ids)),2)
        for k,v in (('blendMode','multiply'),('opacity',.99),('x',.4),('assetId',ids[0])):
            bad=witness.project('a'*32,ids);bad['clips'][1][k]=v
            with self.assertRaises(AssertionError):witness.exact_graph(bad,ids)


if __name__=='__main__':unittest.main()
