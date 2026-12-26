"""Independent typed source/merged wire, no external decoder, browser or host."""
import hashlib
import json
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock,patch

import psd_icc
import psd_smart_exact as native
import psd_smart_raster as legacy
from qa.test_psd_smart_exact import make,request,graph,W,H
from qa.test_psd_overlay_pair import fake_store
from qa import psd_smart_exact_http_fixture as witness
from qa import guarded_psd_smart_exact_http as guard

BAD=witness.BINARY_CASES

@unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
class SmartBinaryAlpha(unittest.TestCase):
    def test_exact_independent_binary_wire_and_opaque_legacy(self):
        for changed in (False,True):
            raw,rgba,png=make(changed=changed,binary_alpha=True)
            self.assertEqual(set(rgba[3::4]),{0,255})
            self.assertTrue(all(rgba[i:i+3]==b'\0\0\0' for i in range(0,len(rgba),4) if rgba[i+3]==0))
            with tempfile.TemporaryDirectory() as root:
                src=Path(root)/'source.png'
                self.assertEqual(native.verify_document(raw,src),(W,H,'Proof smart'))
                self.assertEqual(src.read_bytes(),png)
                exported=native.write(W,H,'Proof smart',png,rgba)
                self.assertEqual(witness.exact_export(exported,raw,rgba,png,w=W,h=H,binary_alpha=True),len(exported))
                self.assertEqual(native.verify_document(exported,src),(W,H,'Proof smart'))
                self.assertEqual(src.read_bytes(),png)
                with self.assertRaises(ValueError):legacy.read(raw)
                with self.assertRaises(ValueError):legacy.read(raw,exact=True)
                with self.assertRaises(ValueError):legacy.read(raw,allow_binary_alpha=True)
                self.assertEqual(legacy.read(raw,exact=True,allow_binary_alpha=True)[7],b''.join(rgba[k::4] for k in range(4)))
        old,rgba,png=make()
        exported=native.write(W,H,'Proof smart',png,rgba)
        self.assertEqual(witness.exact_export(exported,old,rgba,png,w=W,h=H),len(exported))
        self.assertEqual(legacy.read(exported,exact=True)[7],b''.join(rgba[k::4] for k in range(3)))

    def test_refuse_binary_scope_before_registration_and_writer(self):
        for variant in BAD:
            with self.subTest(variant=variant),tempfile.TemporaryDirectory() as root:
                raw,rgba,png=make(binary_alpha=True,invalid=variant)
                media=Path(root)/'media';media.mkdir()
                for confirmation in (None,hashlib.sha256(raw).hexdigest()):
                    store=Mock()
                    h=request(raw,confirmation is not None,confirmation)
                    status,report=native.dispatch_import(h,store,media)
                    self.assertEqual(status,422);store.assert_not_called()
                    self.assertEqual(list(media.iterdir()),[])
                    self.assertEqual(report['report']['issues'],[dict(code='smart_exact_block',level='block')])
                if variant in ('binaryAllZero','binaryHiddenRgb','binaryPartial'):
                    with self.assertRaises(ValueError):native.write(W,H,'Proof smart',png,rgba)
        # Alpha 254 in old opaque framing remains refused.
        raw,rgba,png=make(invalid='alpha')
        with self.assertRaises(ValueError):native.write(W,H,'Proof smart',png,rgba)
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(ValueError):native.verify_document(raw,Path(root)/'source.png')

    def test_held_guard_mode_and_refusal_oracle(self):
        stages="\n".join(guard.PREFIX+x for x in guard.STAGES)
        def log(value):return stages+"\n"+guard.PROOF+json.dumps(value)
        self.assertEqual(guard.diagnostic(log(guard.BINARY_EXPECTED),binary_alpha=True)["proof"],guard.BINARY_EXPECTED)
        self.assertIsNone(guard.diagnostic(log(guard.EXPECTED),binary_alpha=True)["proof"])
        self.assertIsNone(guard.diagnostic(log(guard.BINARY_EXPECTED))["proof"])
        self.assertIsNone(guard.diagnostic(log(dict(guard.BINARY_EXPECTED,adobeHostVerified=True)),binary_alpha=True)["proof"])
        owned=Path("/private/tmp/psd-smart-exact-http-owned-mock")
        old=guard.command(owned);new=guard.command(owned,binary_alpha=True)
        self.assertEqual(old[:-2],new[:-2]);self.assertEqual(new[-2:],[ "--binary-fixture",str(owned)])
        body,_,_=witness.authored(W,H,binary_alpha=True);changed,_,_=witness.authored(W,H,True,binary_alpha=True)
        first=Mock();first.read_bytes.return_value=body
        second=Mock();second.read_bytes.return_value=changed
        api=Mock();api.post.return_value={"report":{"issues":[dict(code="smart_exact_block",level="block")]}}
        initial={"fixed":1}
        with patch.object(witness,"inventory",return_value=initial) as inv:
            self.assertEqual(witness.binary_refusals(api,None,initial,first,second,body,changed,w=W,h=H),11)
        self.assertEqual(api.post.call_count,22);self.assertEqual(inv.call_count,22)
        self.assertEqual(first.read_bytes.call_count,22);self.assertEqual(second.read_bytes.call_count,22)
        self.assertEqual(api.post.call_args_list[0].kwargs,{"digest":None})
        self.assertEqual(api.post.call_args_list[1].kwargs,{"digest":witness.digest(api.post.call_args_list[0].args[1])})

    def test_exact_linked_replace_restore_export_and_failed_digest(self):
        inputs=[make(binary_alpha=True,changed=c) for c in (False,True)]
        with tempfile.TemporaryDirectory() as root:
            media=Path(root)/'media';media.mkdir();ids=[];assets={}
            for raw,rgba,png in inputs:
                sha=hashlib.sha256(raw).hexdigest()
                before=set(media.iterdir())
                self.assertEqual(native.dispatch_import(request(raw),fake_store,media)[0],409)
                self.assertEqual(set(media.iterdir()),before)
                self.assertEqual(native.dispatch_import(request(raw,True,'0'*64),fake_store,media)[0],422)
                self.assertEqual(set(media.iterdir()),before)
                status,report=native.dispatch_import(request(raw,True,sha),fake_store,media)
                self.assertEqual(status,201);a=report['layers'][0]['asset'];ids.append(a['id'])
                assets[a['id']]=a
                self.assertEqual((media/(a['id']+'.png')).read_bytes(),png)
            before={p.name:p.read_bytes() for p in media.iterdir()}
            class Out:
                def __init__(self,project):
                    import io
                    self.project=project;self.wfile=io.BytesIO();self.status=None
                def data(self,n):
                    import json
                    return json.dumps({'project':self.project,'clipId':'clip'}).encode()
                def send_response(self,n):self.status=n
                def safety(self):pass
                def send_header(self,*args):pass
                def end_headers(self):pass
            def read_asset(aid):return assets[aid],media/(aid+'.png')
            for index in (0,1,0):
                raw,rgba,png=inputs[index]
                out=Out(graph(ids[0],ids[index]))
                native.dispatch_export(out,lambda p:p,read_asset)
                self.assertEqual(out.status,200)
                report=out.wfile.getvalue()
                self.assertEqual(witness.exact_export(report,raw,rgba,png,w=W,h=H,binary_alpha=True),len(report))
                self.assertEqual({p.name:p.read_bytes() for p in media.iterdir()},before)
            self.assertEqual(len(set(ids)),2)

if __name__=='__main__':unittest.main()
