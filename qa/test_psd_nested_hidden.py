"""Explicit standard-v1 hidden child; independent wire and no silent exposure."""
import copy
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch

import psd_icc
import psd_nested_folders as native
from qa.test_psd_standard_nested import fixture,expected,inspect_top_down,Out,W,H
from qa.test_psd_nested_folders import request,graph,paths
from qa.test_psd_overlay_pair import fake_store
from qa.nested_psd_compression_wire import PROFILES


@unittest.skipUnless(psd_icc.srgb(),'trusted local sRGB required')
class HiddenNested(unittest.TestCase):
    def test_raw_compressed_hidden_exact_and_visible_output(self):
        for hidden in ((1,), (2,), (3,)):
            for compression in (*PROFILES,((0,0,0,0),0)):
                raw=fixture(hidden=hidden,compression=compression)
                with self.assertRaises(ValueError):native.read(raw,5,(str(W),str(H)),standard_order=True)
                w,h,rows=native.read(raw,5,(str(W),str(H)),standard_order=True,include_hidden=True)
                want=expected(True);self.assertEqual(paths(rows),paths(want))
                for i,(a,b) in enumerate(zip(rows,want,strict=True)):
                    self.assertEqual(a['visible'],i not in hidden)
                    self.assertEqual((a['name'],a['bounds'],a['opacity']),(b['name'],b['bounds'],b['opacity']))
                    self.assertEqual([a['channels'][k] for k in (0,1,2,-1)],[b['rgba'][j::4] for j in range(4)])
                out=io.BytesIO()
                with self.assertRaises(ValueError):native.write(out,w,h,rows,standard_order=True)
                native.write(out,w,h,rows,standard_order=True,include_hidden=True)
                inspect_top_down(out.getvalue(),want,hidden=hidden)
                _,_,again=native.read(out.getvalue(),5,(str(w),str(h)),standard_order=True,include_hidden=True)
                self.assertEqual([r['channels'] for r in again],[r['channels'] for r in rows])
                self.assertEqual([r['visible'] for r in again],[r['visible'] for r in rows])
                # Visibility is editable: explicitly reveal the child and export ordinary standard mode.
                rows[hidden[0]]['visible']=True
                out=io.BytesIO();native.write(out,w,h,rows,standard_order=True);inspect_top_down(out.getvalue(),want)

    def test_refusals_before_registration(self):
        valid=fixture(hidden=(2,)); malformed=[fixture(),fixture(hidden=(1,2)),fixture(hidden=(0,)),
            fixture(hidden=(2,),bad='wrongMerged'),fixture(hidden=(2,),bad='groupOpacity'),
            fixture(hidden=(2,),bad='concealed'),fixture(hidden=(2,),bad='wrongOrder')]
        # Base-hidden fixture authoring cannot match opaque base expectation, still refused.
        with patch.object(native,'registration') as register:
            for body in malformed:
                for confirm in (False,True):
                    req=request(body,confirm,hashlib.sha256(body).hexdigest() if confirm else None)
                    req.headers.update({'X-PSD-Standard-Layer-Order':'1','X-PSD-Include-Hidden':'1'})
                    self.assertEqual(native.dispatch_import(req,None,None)[0],422)
            for headers in ({'X-PSD-Include-Hidden':'1'}, {'X-PSD-Standard-Layer-Order':'1','X-PSD-Include-Hidden':'true'}, {'X-PSD-Standard-Layer-Order':'1'}):
                req=request(valid);req.headers.update(headers)
                self.assertEqual(native.dispatch_import(req,None,None)[0],422)
            req=request(valid);req.headers.update({'X-PSD-Standard-Layer-Order':'1','X-PSD-Include-Hidden':'1'})
            self.assertEqual(native.dispatch_import(req,None,None,version=2)[0],422)
            register.assert_not_called()

    def test_digest_registration_project_visibility_and_export(self):
        raw=fixture(hidden=(2,));pin=hashlib.sha256(raw).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            media=Path(tmp)/'media';media.mkdir();prior=media/'prior';prior.write_bytes(b'prior')
            def send(confirmed=False,digest=None):
                req=request(raw,confirmed,digest);req.headers.update({'X-PSD-Standard-Layer-Order':'1','X-PSD-Include-Hidden':'1'})
                return native.dispatch_import(req,fake_store,media)
            status,body=send();self.assertEqual(status,409);self.assertEqual(body['digest'],pin)
            self.assertEqual(body['report']['issues'],[{'code':'nested_hidden_exact_ready','level':'notice'}])
            self.assertEqual(send(True,'0'*64)[0],422);self.assertEqual(set(media.iterdir()),{prior})
            status,result=send(True,pin);self.assertEqual(status,201)
            layers=result['layers'];self.assertEqual([x['visible'] for x in layers],[True,True,False,True,True])
            p=graph(layers)
            for track,row in zip(p['tracks'],layers,strict=True):track['muted']=not row['visible']
            a={a['id']:a for a in p['assets']}; read=lambda aid:(a[aid],media/(aid+'.png'))
            for extra in ({},{'standardLayerOrder':True},{'includeHidden':True},{'standardLayerOrder':True,'includeHidden':False}):
                fake=Mock();out=Out({'project':p,'frame':1,**extra})
                with self.assertRaises(ValueError):native.dispatch_export(out,lambda p:p,fake)
                fake.assert_not_called();self.assertIsNone(out.status)
            req={'project':p,'frame':1,'standardLayerOrder':True,'includeHidden':True}
            out=Out(req);native.dispatch_export(out,lambda p:p,read)
            self.assertEqual(out.status,200);self.assertIn('includes-hidden.psd',out.headers['Content-Disposition'])
            inspect_top_down(out.wfile.getvalue(),expected(True),hidden=(2,))
            self.assertEqual(prior.read_bytes(),b'prior')
            # Real native validator and serialization shape preserve muted/folder metadata.
            from server import validate
            p=graph(layers,1280,720)
            for track,row in zip(p['tracks'],layers,strict=True):track['muted']=not row['visible']
            assets={a['id']:({**a,'width':1280,'height':720},None) for a in p['assets']}
            checked=validate(p,isolated_assets=assets);reopened=validate(json.loads(json.dumps(checked)),isolated_assets=assets)
            self.assertEqual([t['muted'] for t in reopened['tracks']],[False,False,True,False,False])
            self.assertEqual([t['psdRaster'] for t in reopened['tracks']],[t['psdRaster'] for t in checked['tracks']])
            self.assertEqual([r[5] for r in native.plan(reopened,1,include_hidden=True)[2]],[True,True,False,True,True])
