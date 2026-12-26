"""Independent fixed PSB bottom-first fixture and scoped profile consent."""
import hashlib,io,json,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
import psb_ordinary_exact as native
import psd_icc
from qa import psb_ordinary_bottom_first_wire as oracle
from qa import test_psb_ordinary_exact as old_tests
from qa.test_psb_ordinary_exact import fixture as top_fixture,request,PROFILE,W,H

class PhysicalOrder(unittest.TestCase):
    def setUp(self):
        p=patch.object(psd_icc,'srgb',return_value=PROFILE);p.start();self.addCleanup(p.stop)
    def test_independent_bottom_first_exact_and_no_order_guess(self):
        for n,mode,implicit in oracle.CASES:
            with self.subTest(n=n,mode=mode,implicit=implicit):
                rows=oracle.source(n);raw=oracle.author(rows,mode,implicit,PROFILE)
                w,h,got=native.read(raw,5,(str(W),str(H)),bottom_first=True);self.assertEqual((w,h),(W,H))
                oracle.native_equal(rows,got)
                with self.assertRaises(ValueError):native.read(raw,5,(str(W),str(H)))
                out=io.BytesIO();native.write(out,w,h,got,bottom_first=True)
                self.assertTrue(oracle.canonical_wire(out.getvalue(),rows,PROFILE))
                _,_,again=native.read(out.getvalue(),5,(str(W),str(H)),bottom_first=True);oracle.native_equal(rows,again)
                with self.assertRaises(ValueError):native.read(out.getvalue(),5,(str(W),str(H)))
                top=top_fixture(n,mode,rgb_base=implicit)
                with self.assertRaises(ValueError):native.read(top,5,(str(W),str(H)),bottom_first=True)
                self.assertEqual(len(native.read(top,5,(str(W),str(H)))[2]),n)
    def test_different_route_approval_bound_and_readonly(self):
        raw=oracle.author(oracle.source(4),'mixed',True,PROFILE);digest=hashlib.sha256(raw).hexdigest()
        store=Mock();media=Path('/not-opened-synthetic')
        with patch.object(native,'registration',Mock(return_value=['synthetic'])) as reg:
            h=request(raw);status,result=native.dispatch_import(h,store,media,bottom_first=True)
            self.assertEqual((status,result['digest'],result['report']['issues'][0]['code']),(409,digest,'psb_ordinary_bottom_first_ready'))
            for h in (request(raw,'1',digest),request(raw,'1'),request(raw,'0'),request(raw,'1',capacity=3)):
                self.assertEqual(native.dispatch_import(h,store,media,bottom_first=True)[0],422)
            h=request(raw,'1');h.headers['X-PSB-Ordinary-Bottom-First-Digest']='f'*64
            self.assertEqual(native.dispatch_import(h,store,media,bottom_first=True)[0],422)
            reg.assert_not_called();store.assert_not_called()
            h=request(raw,'1');h.headers['X-PSB-Ordinary-Bottom-First-Digest']=digest
            self.assertEqual(native.dispatch_import(h,store,media,bottom_first=True),(201,{'layers':['synthetic'],'mode':'psb-ordinary-bottom-first'}))
            self.assertEqual(reg.call_args.kwargs,{'ordinary_exact':True});oracle.native_equal(oracle.source(4),reg.call_args.args[2])
            reg.reset_mock()
            h=request(top_fixture(),'1',hashlib.sha256(top_fixture()).hexdigest());h.headers['X-PSB-Ordinary-Bottom-First-Digest']=digest
            self.assertEqual(native.dispatch_import(h,store,media)[0],422);reg.assert_not_called()
    def test_scoped_export_consumes_exact_registered_png_bytes(self):
        rows=oracle.source(4)
        with tempfile.TemporaryDirectory() as folder:
            media=Path(folder).resolve()
            ids,records,raw=old_tests.FlatPsb.registry(media,rows)
            stack=[(r['name'],aid,r['opacity'],r['bounds'],True) for aid,r in zip(ids,rows,strict=True)]
            class Out:
                def __init__(self):self.wfile=io.BytesIO();self.headers={};self.status=None
                def data(self,n):return json.dumps({'project':raw,'frame':1}).encode()
                def send_response(self,status):self.status=status
                def safety(self):pass
                def send_header(self,k,v):self.headers[k]=v
                def end_headers(self):pass
            validator=Mock(side_effect=lambda p,**kw:p);out=Out()
            with patch.object(native.ordinary,'plan',return_value=(W,H,stack)):
                native.dispatch_export(out,validator,records.__getitem__,media,bottom_first=True)
                self.assertEqual(out.status,200)
                self.assertEqual(out.headers['Content-Disposition'],'attachment; filename="cut-studio-ordinary-bottom-first.psb"')
                self.assertTrue(oracle.canonical_wire(out.wfile.getvalue(),rows,PROFILE))
                self.assertEqual(set(validator.call_args.kwargs['isolated_assets']),set(ids))
                real_write=native.write
                def stale(*a,**kw):
                    real_write(*a,**kw)
                    p=media/(ids[0]+'.png');p.write_bytes(p.read_bytes()+b'stale')
                out=Out()
                with patch.object(native,'write',side_effect=stale),self.assertRaises(ValueError):
                    native.dispatch_export(out,validator,records.__getitem__,media,bottom_first=True)
                self.assertIsNone(out.status);self.assertEqual(out.wfile.getvalue(),b'')
    def test_declared_unsupported_cases(self):
        for bad in oracle.BAD:
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                native.read(oracle.author(oracle.source(4),'mixed',True,PROFILE,bad),5,(str(W),str(H)),bottom_first=True)
        with self.assertRaises(ValueError):native.read(b'',5,(str(W),str(H)),bottom_first=1)
if __name__=='__main__':unittest.main()
