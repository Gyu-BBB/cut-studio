"""Pure proof schema, independent writer witness and owned fixture tests."""
import copy
import io
import json
import os
from pathlib import Path
import tempfile
import unittest

from qa import guarded_psb_720_crop_http as guard
from qa import psb_720_crop_http_fixture as witness
from qa.test_psb_720_crop import fixture, fake_store, Handler, W,H,P,RECTS,RGBA,OPS
import psb_layers
import psb_export
import psd_icc


def good_log(value=None):
    return '\n'.join([guard.PREFIX+s for s in guard.STAGES]+[guard.PROOF+json.dumps(guard.EXPECTED if value is None else value)])


class GuardedPSBCropTests(unittest.TestCase):
    def test_exact_evidence_and_no_host_claim(self):
        self.assertEqual(guard.diagnostic(good_log())['proof'],guard.EXPECTED)
        for field in ('serverDigestEnforced','browserVerified','renderVerified','mcpVerified','adobeHostVerified'):
            self.assertIsNone(guard.diagnostic(good_log({**guard.EXPECTED,field:True}))['proof'])
        self.assertIsNone(guard.diagnostic(good_log().replace(guard.PREFIX+'reexport\n',''))['proof'])
        self.assertIsNone(guard.diagnostic(good_log()+'\n'+guard.PROOF+json.dumps(guard.EXPECTED))['proof'])
        self.assertIsNone(guard.diagnostic(good_log({**guard.EXPECTED,'registeredPngPixelsExact':947201}))['proof'])

    def test_fixed_command_and_env(self):
        owned=Path('/private/tmp/psb-720-crop-http-owned-mock')
        self.assertEqual(guard.command(owned),
            [guard.MAC,'-p',guard.FILTER,guard.PY,'-I','-B',str(guard.ROOT/'qa/psb_720_crop_http_fixture.py'),'--fixture',str(owned)])
        e=guard.environment(owned)
        for key in (guard.OPT,'CUT_STUDIO_QA_LOOPBACK_ONLY','CUT_STUDIO_QA_OWNED_GROUP'):self.assertEqual(e[key],'1')
        self.assertEqual(e['CUT_STUDIO_QA_OWNED_TEMP'],str(owned))
        for key in ('CUT_STUDIO_DATA','PYTHONPATH','HTTP_PROXY','DYLD_LIBRARY_PATH'):self.assertNotIn(key,e)

    def test_exact_owned_stage_hardlink_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);owned=root/'owned';owned.mkdir(mode=0o700)
            file=owned/'source';file.write_bytes(b'owned');file.chmod(0o600)
            alias=owned/'alias';os.link(file,alias);self.assertEqual(guard.owned_sizes(owned),(10,5))
            alias.unlink();os.link(file,root/'external')
            with self.assertRaises(ValueError):guard.owned_sizes(owned)

    @unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
    def test_independent_raw_writer_and_registered_png_witnesses(self):
        raw=fixture()
        with tempfile.TemporaryDirectory() as tmp:
            media=Path(tmp)
            def store(path,ident,name,*,media_dir):
                asset=fake_store(path,ident,name,media_dir=media_dir)
                (media_dir/(ident+'.json')).write_text(json.dumps(dict(asset,filename=ident+'.png')))
                return asset
            status,out=psb_layers.confirmed(Handler(True),store,raw,media)
            self.assertEqual(status,201)
            ids=witness.exact_pixels(media,out['layers'])
            self.assertEqual(len(witness.exact_graph(witness.project('b'*32,ids),ids)),2)
            for changed in (('x',.1),('scale',.5),('opacity',.1)):
                p=witness.project('b'*32,ids);p['clips'][1][changed[0]]=changed[1]
                with self.assertRaises(AssertionError):witness.exact_graph(p,ids)
            target=io.BytesIO()
            psb_export.encode(target,W,H,[(r['name'],bytes(rgba)*rect[2]*rect[3],op,rect)
                for r,rect,rgba,op in zip(out['layers'],RECTS,RGBA,OPS)],psd_icc.srgb())
            exported=target.getvalue()
            self.assertEqual(witness.exact_export(exported,raw),len(exported))
            # Different merged sample must fail independently of product.
            changed=exported[:-1]+bytes([exported[-1]^1])
            with self.assertRaises(AssertionError):witness.exact_export(changed,raw)
            # Different original source channel sample but identical merged.
            # Locate first raw layer planar payload after known PSB record
            # geometry without relying on product export parser.
            import struct
            at=26+4
            n=struct.unpack_from('>I',exported,at)[0];at+=4+n+8+8+2
            for _ in range(2):
                at+=18+40+12;n=struct.unpack_from('>I',exported,at)[0];at+=4+n
            at+=2
            changed=exported[:at]+bytes([exported[at]^1])+exported[at+1:]
            self.assertEqual(changed[-3*P:],exported[-3*P:])
            with self.assertRaises(AssertionError):witness.exact_export(changed,raw)


if __name__=='__main__':unittest.main()
