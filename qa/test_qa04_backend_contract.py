"""Pure contracts only: no servers, browser, downloads or media tools."""
import importlib.util, io, json, math, struct, unittest, zipfile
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
    def test_dual_immutable_live_head(self):
        rows=h.g.locked();head='a'*40;version=b'Homebrew 7.0.21';pins={n:r['manifest_sha256'] for n,r in rows.items()}
        def metadata():
            return {'formulae':[{'name':n,'tap_git_head':head,'versions':{'stable':r['stable']},'revision':r['revision'],'version_scheme':r['version_scheme'],'ruby_source_checksum':{'sha256':r['ruby_source_sha256']},'dependencies':r['dependencies'],'recommended_dependencies':[],'bottle':{'stable':{'manifest_sha256':r['manifest_sha256'],'rebuild':r['rebuild'],'files':{r['bottle_tag']:r['bottle']}}},**{k:r[k] for k in ('license','requirements','uses_from_macos','uses_from_macos_bounds','ruby_source_path')}} for n,r in sorted(rows.items())]}
        valid=metadata()
        with patch.object(h,'public_formula_info',return_value=valid),patch.object(h,'verify_live_formula') as verify,patch.object(h,'verify_registry_index',side_effect=lambda r:r['manifest_sha256']) as registry:
            cli=metadata();del cli['formulae'][0]['bottle']['stable']['manifest_sha256']
            self.assertEqual(h.bind_live(rows,cli,version),(head,pins))
            self.assertEqual(registry.call_count,15)
            self.assertEqual(verify.call_count,15)
            self.assertEqual({c.args[1] for c in verify.call_args_list},{head})
        with patch.object(h,'public_formula_info',return_value=valid),patch.object(h,'verify_live_formula',side_effect=h.g.Refuse('source mismatch')) as verify,patch.object(h,'verify_registry_index') as registry:
            with self.assertRaises(h.g.Refuse):h.bind_live(rows,valid,version)
            registry.assert_not_called()
            self.assertEqual(verify.call_count,1)
        for field,bad in [('tap_git_head','b'*40),('tap_git_head','A'*40),('revision',-1),('dependencies',['unexpected']),('ruby_source_checksum',{'sha256':'0'*64}),('license','unknown'),('requirements',[{'name':'unknown'}]),('ruby_source_path','other')]:
            invalid=metadata();invalid['formulae'][0][field]=bad
            with patch.object(h,'public_formula_info',return_value=invalid),patch.object(h,'verify_live_formula') as verify:
                with self.assertRaises(h.g.Refuse):h.bind_live(rows,valid,version)
                verify.assert_not_called()
        for field,bad in [('manifest_sha256','0'*64),('rebuild',-1),('files',{'all':{'sha256':'0'*64}})]:
            invalid=metadata();invalid['formulae'][0]['bottle']['stable'][field]=bad
            with patch.object(h,'public_formula_info',return_value=invalid),patch.object(h,'verify_live_formula') as verify:
                with self.assertRaises((h.g.Refuse,KeyError)):h.bind_live(rows,valid,version)
                verify.assert_not_called()
        changed=metadata()
        for x in changed['formulae']:x['tap_git_head']='b'*40
        with self.assertRaisesRegex(h.g.Refuse,'brew live head changed during proof'):h.compare_live(rows,changed,head)
    def test_live_source_exact_bytes(self):
        # Mock remote metadata only. No network fetch in unit tests.
        payload=b'pinned bottle hash '+b'a'*64+b'\n  manifest_sha256 "'+b'c'*64+b'"\n'
        row={'ruby_source_path':'Formula/x/x.rb','ruby_source_sha256':h.g.sha(payload),'bottle':{'sha256':'a'*64},'manifest_sha256':'c'*64}
        head='b'*40;url='https://raw.githubusercontent.com/Homebrew/homebrew-core/'+head+'/Formula/x/x.rb'
        class Response(io.BytesIO):
            status=200
            def geturl(self):return url
        for body,ok in ((payload,True),(payload+b'x',False),(b'?'*len(payload),False)):
            opener=SimpleNamespace(open=lambda *a,**kw:Response(body))
            with patch.object(h.urllib.request,'build_opener',return_value=opener):
                if ok:h.verify_live_formula(row,head,len(payload))
                else:
                    with self.assertRaisesRegex(h.g.Refuse,'brew immutable live source mismatch'):h.verify_live_formula(row,head,len(payload))
    def test_cli_manifest_omission_is_only_exception(self):
        rows=h.g.locked();head='a'*40;version=b'Homebrew 7.0.21';pins={n:r['manifest_sha256'] for n,r in rows.items()}
        def metadata():
            return {'formulae':[{'name':n,'tap_git_head':head,'versions':{'stable':r['stable']},'revision':r['revision'],'version_scheme':r['version_scheme'],'ruby_source_checksum':{'sha256':r['ruby_source_sha256']},'dependencies':r['dependencies'],'recommended_dependencies':[],'bottle':{'stable':{'manifest_sha256':r['manifest_sha256'],'rebuild':r['rebuild'],'files':{r['bottle_tag']:r['bottle']}}},**{k:r[k] for k in ('license','requirements','uses_from_macos','uses_from_macos_bounds','ruby_source_path')}} for n,r in sorted(rows.items())]}
        present=metadata();missing=metadata();del missing['formulae'][0]['bottle']['stable']['manifest_sha256']
        self.assertEqual(len(h.compare_cli(rows,present,head,pins,version)),15)
        self.assertEqual(len(h.compare_cli(rows,missing,head,pins,version)),15)
        self.assertNotIn('manifest_sha256',missing['formulae'][0]['bottle']['stable'])
        with self.assertRaises(h.g.Refuse):h.compare_cli(rows,missing,head,{},version)
        with self.assertRaises(h.g.Refuse):h.compare_cli(rows,missing,head,pins,b'Homebrew 7.0.22')
        different=metadata();different['formulae'][0]['bottle']['stable']['manifest_sha256']='0'*64
        with self.assertRaises(h.g.Refuse):h.compare_cli(rows,different,head,pins,version)
        for key in ('ruby_source_checksum','dependencies','recommended_dependencies','license','requirements','ruby_source_path'):
            bad=metadata();del bad['formulae'][0][key]
            with self.assertRaises((h.g.Refuse,KeyError)):h.compare_cli(rows,bad,head,pins,version)
        bad=metadata();del bad['formulae'][0]['bottle']['stable']['rebuild']
        with self.assertRaises((h.g.Refuse,KeyError)):h.compare_cli(rows,bad,head,pins,version)
        with patch.object(h,'public_formula_info',return_value=present),patch.object(h,'verify_live_formula'),patch.object(h,'verify_registry_index',side_effect=h.g.Refuse('index mismatch')):
            with self.assertRaises(h.g.Refuse):h.bind_live(rows,missing,version)
    def test_oci_exact_index_and_selector(self):
        r={'name':'x','stable':'1.2','revision':1,'rebuild':2,'bottle_tag':'arm64_tahoe','bottle':{'sha256':'a'*64,'url':'https://ghcr.io/v2/homebrew/core/x/blobs/sha256:'+'a'*64}}
        selected={'mediaType':'application/vnd.oci.image.manifest.v1+json','digest':'sha256:'+'b'*64,'annotations':{'org.opencontainers.image.ref.name':'1.2_1.arm64_tahoe.2','sh.brew.bottle.digest':'a'*64}}
        def record(items):
            body=json.dumps({'schemaVersion':2,'manifests':items}).encode();digest=h.g.sha(body)
            return {**r,'manifest_sha256':digest},body,{'Docker-Content-Digest':'sha256:'+digest,'Content-Type':'application/vnd.oci.image.index.v1+json'}
        row,body,headers=record([selected])
        self.assertEqual(h.verify_index_bytes(row,body,headers),row['manifest_sha256']);self.assertEqual(h.index_repository(row),'homebrew/core/x')
        for bad in (body+b' ',b''):
            with self.assertRaises(h.g.Refuse):h.verify_index_bytes(row,bad,headers)
        with self.assertRaises(h.g.Refuse):h.verify_index_bytes(row,body,{**headers,'Docker-Content-Digest':'sha256:'+'0'*64})
        for items in ([selected,selected],[{**selected,'annotations':{**selected['annotations'],'sh.brew.bottle.digest':'0'*64}}],[]):
            with self.assertRaises(h.g.Refuse):h.verify_index_bytes(*record(items))
    def test_brew_install_closed_diagnostics(self):
        private=b'/private/path Authorization: Bearer secret'
        expected={
          b'sandbox-exec: sandbox_apply: Operation not permitted':('nestedSandbox','permission'),
          b"Couldn't find manifest matching bottle checksum.":('manifest',),
          b'attestation verification failed: invalid':('attestation',),
          b'SHA256 mismatch':('checksum',),
          b'Failed to download resource':('networkOrCache',),
          b'--force-bottle passed but x has no bottle!':('bottleUnavailable',),
          b'unsatisfied dependency':('dependency',),
          b'Bottle destination already exists: ':('relocationOrExtract',),
          b'Permission denied':('permission',),
          b'unknown reason':('unknown',)}
        for literal,cats in expected.items():
            self.assertEqual(h.classify_brew_install(private+literal,b''),cats)
            self.assertEqual(h.classify_brew_install(b'',private+literal),cats)
        with self.assertRaises(h.g.Refuse):h.classify_brew_install(bytes(2097153),b'')
        def failed(phase,args,env,cwd,seconds,cap,*,failure_probe):
            self.assertEqual(phase,'brewInstallOffline')
            self.assertEqual(args,[h.g.SANDBOX,'-p',h.g.POLICY,h.g.BREW,'install','--force-bottle','--formula','ffmpeg'])
            self.assertEqual((seconds,cap),(180,2097152))
            failure_probe(private,b'Permission denied')
            raise h.g.CommandRefusal('phase=brewInstallOffline reason=nonzeroExit')
        with patch.object(h.g,'command',side_effect=failed):
            with self.assertRaisesRegex(h.g.CommandRefusal,'^phase=brewInstallOffline reason=nonzeroExit categories=permission$'):h.diagnostic_install({},Path('/'))
        def cleanup_failed(*args,**kwargs):
            kwargs['failure_probe'](private,b'Permission denied')
            raise h.g.CommandRefusal('phase=brewInstallOffline reason=cleanupUnverified')
        with patch.object(h.g,'command',side_effect=cleanup_failed):
            with self.assertRaisesRegex(h.g.CommandRefusal,'^phase=brewInstallOffline reason=cleanupUnverified$'):h.diagnostic_install({},Path('/'))
        with patch.object(h.g,'run') as run:
            with self.assertRaisesRegex(h.g.Refuse,'diagnostic phase scope'):h.g.command('witnessEdit',[],{},Path('/'),failure_probe=lambda *x:None)
            run.assert_not_called()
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
