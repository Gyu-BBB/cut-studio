"""Pure independent authored VST3 wire and local dispatch tests."""
import hashlib,struct,unittest
from unittest.mock import patch
import vst3_preset_envelope as p

A='0123456789ABCDEF'*2;B='A'*32
def authored(cid,chunks,version=1):
    data=b''.join(x for _,x in chunks);offset=48+len(data)
    header=b'VST3'+version.to_bytes(4,'little',signed=True)+cid.encode('ascii')+offset.to_bytes(8,'little',signed=True)
    rows=[];start=48
    for tag,part in chunks:
        rows.append(tag+start.to_bytes(8,'little',signed=True)+len(part).to_bytes(8,'little',signed=True));start+=len(part)
    return header+data+b'List'+len(rows).to_bytes(4,'little',signed=True)+b''.join(rows)
def request(a,b=b''):return b'V3P1'+len(a).to_bytes(4,'little')+len(b).to_bytes(4,'little')+a+b
def sha(b):return hashlib.sha256(b).hexdigest()
class Handler:
    def __init__(self,raw,**other):self.raw=raw;self.headers={'Content-Type':'application/octet-stream',**other}
    def data(self,cap):
        if len(self.raw)>cap:raise ValueError()
        return self.raw
    def payload(self,status,data):return status,data

class Envelope(unittest.TestCase):
    def test_opaque_comp_cont_info_and_expected_declared_class(self):
        # Opaque synthetic bytes, including impermissible-looking XML/path bytes:
        # their contents must never be parsed, printed, resolved or executed.
        parts=[(b'Comp',b'arbitrary\0fixed'),(b'Cont',b''),(b'Info',b'<!ENTITY no SYSTEM "file:///never-opened">')]
        raw=authored(A,parts)
        result=p.analyze(request(raw),A)
        self.assertEqual(result['a'],{'processorClassId':A,'expectedProcessorMatches':True,'fileBytes':len(raw),'sha256':sha(raw),'containerVersion':1,
           'chunks':[{'kind':k.decode('ascii'),'bytes':len(v),'sha256':sha(v)} for k,v in parts]})
        self.assertIsNone(result['b']);self.assertIsNone(result['comparison'])
        self.assertNotIn('never-opened',repr(result))
        for k in ('stateDecoded','pluginLoaded','hostCompatibilityVerified','processorIdentityVerified','grantsApproval','projectWritten'):self.assertIs(result[k],False)
        self.assertFalse(p.analyze(request(raw),B)['a']['expectedProcessorMatches'])
    def test_comparison_same_state_different_metadata_and_class(self):
        one=authored(A,[(b'Comp',b'one'),(b'Cont',b'two'),(b'Info',b'old')])
        two=authored(A,[(b'Comp',b'one'),(b'Cont',b'two'),(b'Info',b'new')])
        c=p.analyze(request(one,two))['comparison']
        self.assertEqual(c,{'sameProcessorClassDeclaration':True,'sameFileBytes':False,'chunks':[{'kind':'Comp','status':'identical'},{'kind':'Cont','status':'identical'},{'kind':'Info','status':'different'}],'opaqueStateBytesMatch':True})
        other=authored(A,[(b'Comp',b'alt')])
        c=p.analyze(request(one,other))['comparison'];self.assertFalse(c['opaqueStateBytesMatch'])
        self.assertEqual([x['status'] for x in c['chunks']],['different','only-a','only-a'])
        c=p.analyze(request(other,one))['comparison'];self.assertEqual([x['status'] for x in c['chunks']],['different','only-b','only-b'])
        c=p.analyze(request(one,one))['comparison'];self.assertTrue(c['sameFileBytes']);self.assertTrue(c['opaqueStateBytesMatch'])
        c=p.analyze(request(one,authored(B,[(b'Comp',b'one')])) )['comparison'];self.assertFalse(c['sameProcessorClassDeclaration']);self.assertIsNone(c['opaqueStateBytesMatch']);self.assertTrue(all(x['status']=='different-processor' for x in c['chunks']))
    def test_invalid_shapes_no_partial_result(self):
        raw=authored(A,[(b'Comp',b'one'),(b'Cont',b'two')]);offset=int.from_bytes(raw[40:48],'little');first=offset+8
        def replace(at,b):return raw[:at]+b+raw[at+len(b):]
        invalid=[raw[:-1],raw+b'x',replace(0,b'junk'),replace(4,struct.pack('<i',2)),replace(8,b'0'*32),
                 replace(8,b'g'*32),replace(40,struct.pack('<q',-1)),replace(offset,b'junk'),replace(offset+4,struct.pack('<i',-1)),
                 replace(first,b'Prog'),replace(first,b'ABCD'),replace(first+20,b'Comp'),replace(first+4,struct.pack('<q',49)),
                 replace(first+24,struct.pack('<q',48)),replace(first+12,struct.pack('<q',-1)),replace(first+12,struct.pack('<q',9999999)),
                 authored(A,[(b'Cont',b'no')]),authored(A,[(b'Comp',b'')]),authored(A,[(b'Comp',b'one'),(b'Info',b'')]),
                 authored(A,[(b'Comp',b'one'),(b'Info',b'one'),(b'Cont',b'two')])]
        for bad in invalid:
            with self.subTest(length=len(bad)),self.assertRaises(ValueError):p.analyze(request(raw,bad))
        for bad in (request(raw)+b'x',request(raw)[:8],request(raw).replace(b'V3P1',b'XXXX',1),b'x'*(p.MAX_REQUEST+1)):
            with self.assertRaises(ValueError):p.analyze(bad)
        with self.assertRaises(ValueError):p.analyze(request(raw),'bad')
    def test_dispatch_exact_body_no_path_and_gate(self):
        raw=authored(A,[(b'Comp',b'x')])
        with patch('builtins.open',side_effect=AssertionError('no file access')):
            status,data=p.dispatch(Handler(request(raw),**{'X-VST3-Expected-Processor':A}));self.assertEqual(status,200)
            self.assertTrue(data['a']['expectedProcessorMatches'])
            self.assertEqual(p.dispatch(Handler(request(raw),Range='bytes=0-1')),(422,{'error':p.ERROR}))
            self.assertEqual(p.dispatch(Handler(request(raw),**{'Content-Type':'application/json'})),(422,{'error':p.ERROR}))
            self.assertTrue(p.GATE.acquire(blocking=False))
            try:self.assertEqual(p.dispatch(Handler(request(raw))),(429,{'error':p.ERROR}))
            finally:p.GATE.release()
if __name__=='__main__':unittest.main()
