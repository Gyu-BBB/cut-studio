"""Independent fixture, pure dispatch and exact closed-proof tests only."""
import hashlib,json,unittest
from qa import vst3_preset_envelope_http_bootstrap as b
from qa import vst3_preset_envelope_http_fixture as f
from qa import guarded_vst3_preset_envelope_http as g
import vst3_preset_envelope as product

class Handler:
    def __init__(self,body,**kwargs):
        self.body=body;self.headers={'Content-Type':kwargs.get('content_type','application/octet-stream')}
        if 'expected' in kwargs:self.headers['X-VST3-Expected-Processor']=kwargs['expected']
        if 'range_value' in kwargs:self.headers['Range']=kwargs['range_value']
    def data(self,cap):
        assert len(self.body)<=cap
        return self.body
    def payload(self,status,data):return status,data

class Static(unittest.TestCase):
    def test_independent_wire_acceptance(self):
        parts,raws,other=f.fixtures();a,b,c,d=raws
        for i,expected in ((0,f.CID_A),(1,f.CID_B)):
            self.assertEqual(product.dispatch(Handler(f.framed(raws[i]),expected=expected)),(200,f.closed(f.expected_row(raws[i],f.CID_A,parts[i],expected))))
        rows=[f.expected_row(raw,f.CID_A,p,None) for raw,p in zip(raws,parts,strict=True)]
        ident=(('Comp','identical'),('Cont','identical'),('Info','identical'))
        cases=((b,b,rows[1],rows[1],f.compare(True,True,True,ident)),
               (b,c,rows[1],rows[2],f.compare(True,False,True,(('Comp','identical'),('Cont','identical'),('Info','different')))),
               (a,d,rows[0],rows[3],f.compare(True,False,False,(('Comp','different'),('Cont','only-b'),('Info','only-b')))),
               (b,other,rows[1],f.expected_row(other,f.CID_B,parts[1],None),f.compare(False,False,None,tuple((k,'different-processor') for k in ('Comp','Cont','Info')))))
        for left,right,la,rb,cmp in cases:self.assertEqual(product.dispatch(Handler(f.framed(left,right))),(200,f.closed(la,rb,cmp)))
    def test_fixed_refusals(self):
        _,raws,other=f.fixtures()
        requests=f.bad_requests(raws[1],other);self.assertEqual(len(requests),12)
        for bad,kwargs in requests:self.assertEqual(product.dispatch(Handler(bad,**kwargs)),(422,{'error':product.ERROR}))
    def test_manifest_and_closed_proof(self):
        raw=(b.ROOT/'qa/vst3_preset_envelope_http_source_pins.json').read_bytes();self.assertEqual(hashlib.sha256(raw).hexdigest(),b.MANIFEST)
        for name,pin in json.loads(raw).items():self.assertEqual(hashlib.sha256((b.ROOT/name).read_bytes()).hexdigest(),pin,name)
        log='\n'.join(g.PREFIX+s for s in g.STAGES)+'\n'+g.PROOF+json.dumps(g.EXPECTED)
        self.assertEqual(g.diagnostic(log)['proof'],g.EXPECTED)
        self.assertIsNone(g.diagnostic(log.replace('"pluginLoaded": false','"pluginLoaded": true'))['proof'])
        self.assertIsNone(g.diagnostic(log.replace('"invalidRefusals": 12','"invalidRefusals": 11'))['proof'])
        with self.assertRaises(ValueError):g.exact_pins()
if __name__=='__main__':unittest.main()
