"""Pure contracts only: no servers, browser, downloads or media tools."""
import importlib.util, math, struct, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
root=Path(__file__).parent
def load(n):
    spec=importlib.util.spec_from_file_location(n,root/(n+'.py'));mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod
w=load('qa04_backend_worker');h=load('qa04_backend_hosted')

class Contract(unittest.TestCase):
    def test_pins(self):
        self.assertEqual(h.g.sha((root/'qa04_backend_worker.py').read_bytes()),h.WORKER_SHA)
        self.assertEqual(w.PORTS,{'edit':(23160,), 'psd':(23161,), 'exchange':(23162,23163)})
        self.assertEqual(len(h.g.locked()),15)
    def test_alpha_exact_and_refusal(self):
        raw=w.alpha_fixture();w.rgba_check(raw)
        for x,y in ((560,300),(640,360),(719,419),(559,300),(720,420),(1,1)):
            changed=bytearray(raw);changed[(y*w.W+x)*4+3]^=1
            with self.assertRaises(w.Refuse):w.rgba_check(changed)
        packet=w.psd_snapshot(raw);size=struct.unpack_from('>I',packet)[0]
        self.assertEqual(w.read_json(packet[4:4+size]),{'width':1280,'height':720,'names':['synthetic-layer']})
        self.assertEqual(packet[4+size:],raw+raw)
    def test_pcm(self):
        raw=struct.pack('<8000f',*(.1*math.sin(2*math.pi*421*i/8000) for i in range(8000)))
        self.assertGreater(w.amplitude(raw,421,800,6800),.035);self.assertLess(w.amplitude(raw,733,800,6800),.005)
        with self.assertRaises(w.Refuse):w.amplitude(raw[:12],421,800,6800)
    def test_psd_independent_layer(self):
        p=struct.pack;pixels=160*120
        descriptor=p('>iiiiH',300,560,420,720,4)+b''.join(p('>hI',i,pixels+2) for i in (0,1,2,-1))+b'8BIMnorm\xff\0\0\0'+p('>I',0)
        inner=p('>h',1)+descriptor+b''.join(b'\0\0'+bytes([v])*pixels for v in w.RGBA)
        if len(inner)%2:inner+=b'\0'
        head=p('>4sH6sHIIHH',b'8BPS',1,b'\0'*6,3,w.H,w.W,8,3)+bytes(8)
        body=head+p('>II',len(inner)+8,len(inner))+inner+bytes(6+w.W*w.H*3)
        w.psd_check(body)
        with self.assertRaises(w.Refuse):w.psd_check(body[:-1])
        changed=bytearray(body);at=len(head)+8+2+len(descriptor)+2;changed[at]^=0xff
        with self.assertRaises(w.Refuse):w.psd_check(changed)
    def test_request_boundaries(self):
        s=w.Session(23160,SimpleNamespace(poll=lambda:None),Path('/unused'),SimpleNamespace(overflow=False),SimpleNamespace(overflow=False))
        for route in ('https://example.com','//example.com','/api/shutdown','/api/project/../x','/media/x/y','/exports/a%2fb','/api/assets?bad','/api/assets\r\n'):
            with patch.object(w.http.client,'HTTPConnection') as conn:
                with self.assertRaises(w.Refuse):s.request(route)
                conn.assert_not_called()
        with patch.object(w.http.client,'HTTPConnection') as conn:
            with self.assertRaises(w.Refuse):s.request('/api/assets',b'x',name='unknown.txt')
            conn.assert_not_called()
    def test_client_cut_representation(self):
        a={'id':'source'}
        d=w.project('qa-edit','Offline edit',[a],[w.clip('left',a,'video',0,.5),w.clip('right',a,'video',.5,.5,.5,brightness=.25)])
        self.assertEqual([(c['start'],c['duration'],c['sourceIn']) for c in d['clips']],[(0,.5,0),(.5,.5,.5)])
if __name__=='__main__':unittest.main()
