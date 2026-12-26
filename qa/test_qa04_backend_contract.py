"""Pure contracts only: no servers, browser, downloads or media tools."""
import importlib.util, io, math, struct, unittest, zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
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
    def test_stream_output_cap_and_success(self):
        class Stream:
            def __init__(self,fd):self.fd=fd
            def fileno(self):return self.fd
        class Select:
            def __init__(self):self.rows={}
            def __enter__(self):return self
            def __exit__(self,*a):pass
            def register(self,stream,mask):self.rows[stream.fd]=(SimpleNamespace(fileobj=stream,fd=stream.fd),mask)
            def unregister(self,stream):del self.rows[stream.fd]
            def get_map(self):return self.rows
            def select(self,timeout):return list(self.rows.values())
        for oversized in (False,True):
            out=Stream(10);err=Stream(11);child=SimpleNamespace(stdout=out,stderr=err,stdin=None,poll=lambda:0,wait=lambda timeout:0)
            calls={10:0,11:0}
            def fake_read(fd,n):
                calls[fd]+=1
                if fd==10 and calls[fd]==1:self.assertEqual(n,5);return b'abcd'
                if fd==10 and calls[fd]==2:self.assertEqual(n,1);return b'e' if oversized else b''
                return b''
            with patch.object(w.selectors,'DefaultSelector',Select),patch.object(w.os,'set_blocking'),patch.object(w.os,'read',side_effect=fake_read):
                if oversized:
                    with self.assertRaisesRegex(w.Refuse,'media output cap'):w.bounded_media_output(child,None,4)
                else:self.assertEqual(w.bounded_media_output(child,None,4),b'abcd')
    def test_tool_direct_owned_cleanup(self):
        child=MagicMock();child.poll.side_effect=[None,0]
        with patch.object(w.subprocess,'Popen',return_value=child),patch.object(w,'bounded_media_output',side_effect=w.Refuse('media output cap')):
            with self.assertRaisesRegex(w.Refuse,'media output cap'):w.tool(Path('/not/run'),[])
            child.terminate.assert_called_once_with();child.wait.assert_called_once_with(timeout=2);child.kill.assert_not_called()
    def test_package_pre_read_bounds(self):
        source=b'exact source'
        body=io.BytesIO()
        with zipfile.ZipFile(body,'w') as z:z.writestr('manifest.json',b'{}');z.writestr('media/000.mp4',source)
        with zipfile.ZipFile(body) as z:self.assertEqual(w.bounded_package(z,source),{'manifest.json':b'{}','media/000.mp4':source})
        for order,mutation in [
            (['manifest.json','media/000.mp4'],('manifest.json','file_size',2*1024*1024+1)),
            (['manifest.json','media/000.mp4'],('media/000.mp4','file_size',len(source)+1)),
            (['manifest.json','media/000.mp4'],('media/000.mp4','compress_type',zipfile.ZIP_DEFLATED)),
            (['manifest.json','media/000.mp4'],('media/000.mp4','flag_bits',1)),
            (['manifest.json','media/000.mp4','media/000.mp4'],None),
            (['manifest.json','../media/000.mp4'],None)]:
            infos=[]
            for n in order:
                i=zipfile.ZipInfo(n);i.file_size=i.compress_size=2 if n=='manifest.json' else len(source)
                if mutation and n==mutation[0]:setattr(i,mutation[1],mutation[2])
                infos.append(i)
            z=MagicMock();z.infolist.return_value=infos
            with self.assertRaises(w.Refuse):w.bounded_package(z,source)
            z.open.assert_not_called()
    def test_client_cut_representation(self):
        a={'id':'source'}
        d=w.project('qa-edit','Offline edit',[a],[w.clip('left',a,'video',0,.5),w.clip('right',a,'video',.5,.5,.5,brightness=.25)])
        self.assertEqual([(c['start'],c['duration'],c['sourceIn']) for c in d['clips']],[(0,.5,0),(.5,.5,.5)])
if __name__=='__main__':unittest.main()
