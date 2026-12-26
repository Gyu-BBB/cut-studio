"""Held exact synthetic native preset/apply/save/reopen/render fixture."""
import contextlib,hashlib,http.client,json,os,re,selectors,signal,stat,subprocess,sys,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OPT='CUT_STUDIO_QA_GUARDED_PST03_KEYS_HTTP'
CAP=2*1024*1024
FF="/opt/homebrew/bin/ffmpeg"
FP="/opt/homebrew/bin/ffprobe"
ID=re.compile(r"[0-9a-f]{32}")
FPS=30;W,H=1280,720;FRAMES=6
SOURCE_NAME='fixed-opacity.png'
PRESET_PIN='531b5a1431373fea5ee71b1394f4bf3ed0dd9b34a1c586d5e35723629f5208ba'
KEYS=[{'t':0,'v':0,'ease':'linear'},{'t':.5,'v':1,'ease':'linear'},{'t':1,'v':0,'ease':'linear'}]
PRIOR='a'*32;TARGET='b'*32



def stage(name):print('PST03_KEYS HTTP stage: '+name,flush=True)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def owned(mode,directory):
    assert mode in ('--fixture','--serve') and ROOT==Path('/private/tmp/cut-pst03-keys-http-209')==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('pst03-keys-http-owned-')
    s=directory.lstat();assert stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700
    assert all(os.environ.get(k)==str(directory) for k in ('TMPDIR','TMP','TEMP')) and Path(os.environ['HOME'])==directory/'home'
    assert Path(sys.executable).resolve(strict=True)==Path('/opt/homebrew/bin/python3').resolve(strict=True)
    if mode=='--fixture':assert os.getpid()==os.getsid(0)==os.getpgrp() and 'CUT_STUDIO_DATA' not in os.environ
    else:
        assert os.getpid()!=os.getsid(0) and os.getsid(0)==os.getpgrp()
        data=directory/'data';assert Path(os.environ['CUT_STUDIO_DATA'])==data==data.resolve(strict=True)
        assert stat.S_IMODE(data.lstat().st_mode)==0o700 and data.lstat().st_uid==os.geteuid() and not list(data.iterdir())
    assert callable(getattr(sys,'_cut_pst03_binding',None));sys._cut_pst03_binding()


def serve(directory):
    owned('--serve',directory)
    from seatbelt_loopback_child import reserved_denied
    reserved_denied()
    import server
    assert server.ROOT==ROOT and server.DATA==directory/'data'
    assert server.FFMPEG=='/opt/homebrew/bin/ffmpeg' and server.FFPROBE=='/opt/homebrew/bin/ffprobe'
    for folder in (server.MEDIA,server.PROJECTS,server.EXPORTS):folder.mkdir(mode=0o700)
    with server.LocalServer(('127.0.0.1',0),server.Handler) as app:
        assert 1024<app.server_port<=65535 and app.server_port not in (8768,18768)
        print('PST03_KEYS HTTP ready: '+str(app.server_port),flush=True)
        try:app.serve_forever()
        except KeyboardInterrupt:pass


@contextlib.contextmanager
def endpoint(directory):
    env=dict(os.environ,CUT_STUDIO_DATA=str(directory/'data'))
    with subprocess.Popen([sys.executable,'-I','-S','-B','-c',sys._cut_pst03_bootstrap_code,'serve',str(directory)],cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=sys.stderr) as proc:
        try:
            os.set_blocking(proc.stdout.fileno(),False);line=b'';deadline=time.monotonic()+12
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                while not line.endswith(b'\n'):
                    assert len(line)<128 and time.monotonic()<deadline and sel.select(max(0,deadline-time.monotonic()))
                    b=os.read(proc.stdout.fileno(),128-len(line));assert b;line+=b
            match=re.fullmatch(rb'PST03_KEYS HTTP ready: ([0-9]{1,5})\n',line);assert match
            yield Api(int(match.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2);raise RuntimeError('PST03_KEYS server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):assert type(port)is int and 1024<port<=65535 and port not in (8768,18768);self.port=port
    def call(self,method,route,status,body=None,name=None):
        posts={'/api/preset/check':'check','/api/preset/apply':'apply','/api/assets':'upload','/api/save':'save','/api/render-range':'render'}
        assert (method=='POST' and route in posts) or (method=='GET' and (route=='/api/health' or re.fullmatch(r'/api/(?:project|render)/[0-9a-f]{32}',route)))
        assert status in (200,201,202,400)
        headers={'X-Cut-Studio':'local'}
        if method=='POST':
            if name is None:
                assert route!='/api/assets' and type(body)is dict
                body=json.dumps(body,separators=(',',':'),ensure_ascii=False).encode();headers['Content-Type']='application/json'
            else:
                assert route=='/api/assets' and name==SOURCE_NAME and type(body)is bytes
                headers.update({'Content-Type':'application/octet-stream','X-Filename':name})
            assert 0<len(body)<=CAP
        else:assert body is None and name is None
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=10)) as c:
            c.request(method,route,body=body,headers=headers)
            with c.getresponse() as resp:
                raw=resp.read(CAP+1);assert len(raw)<=CAP
                if resp.status!=status:
                    kind=posts.get(route,'health' if route=='/api/health' else 'poll' if route.startswith('/api/render/') else 'reopen')
                    print('PST03_KEYS HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':resp.status}),flush=True);raise AssertionError('HTTP mismatch')
                assert resp.getheader('Content-Type','').startswith('application/json');return json.loads(raw)
    def post(self,route,body,status=200,name=None):return self.call('POST',route,status,body,name)
    def get(self,route):return self.call('GET',route,200)


def inventory(data):
    out={};size=0
    for p in sorted(data.rglob('*')):
        s=p.lstat();assert s.st_uid==os.geteuid() and not s.st_mode&0o077 and len(out)<48
        key=str(p.relative_to(data))
        if stat.S_ISDIR(s.st_mode):out[key]=('dir',stat.S_IMODE(s.st_mode))
        else:
            assert stat.S_ISREG(s.st_mode) and s.st_nlink==1 and 0<s.st_size<=CAP;size+=s.st_size;assert size<=8*CAP
            out[key]=('file',s.st_size,sha(p.read_bytes()))
    return out


def source_png():
    # Independent fixed opaque synthetic PNG with no borrowed footage.
    import struct,zlib
    def chunk(k,v):return struct.pack('>I',len(v))+k+v+struct.pack('>I',zlib.crc32(k+v))
    raw=(b'\0'+bytes((210,100,40,255))*W)*H
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',W,H,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(raw))+chunk(b'IEND',b'')


def check_preset(raw):
    assert type(raw)is bytes and len(raw)<4096 and sha(raw)==PRESET_PIN
    p=json.loads(raw)
    assert p=={'schema':'cut-studio.visual-preset','version':1,'name':'Operator opacity keys draft',
      'settings':{'x':.5,'y':.5,'endX':None,'endY':None,'rotation':0,'scale':1,'opacity':0,'brightness':0,'contrast':1,'saturation':1,
      'cropLeft':0,'cropRight':0,'cropTop':0,'cropBottom':0,'effects':[],'motionKeys':[],'transformKeys':{'opacity':KEYS}}}
    return p


def authored(asset):
    return {'id':PRIOR,'version':1,'name':'Fixed opacity prior','width':W,'height':H,'fps':FPS,
      'tracks':[{'id':'v1','type':'visual','name':'Fixed image'}],'assets':[{'id':asset}],
      'clips':[{'id':'image-cut','trackId':'v1','kind':'image','assetId':asset,'start':0,'sourceIn':0,'duration':FRAMES/FPS,
       'x':.4,'scale':.8,'opacity':.4,'rotation':5,'cropLeft':.1,'transformKeys':{'rotation':[{'t':0,'v':5,'ease':'linear'},{'t':1,'v':10,'ease':'linear'}]}}]}


def verify_patch(preset,patch):
    # Actual API apply result must equal full native replacement, not an
    # invented opacity-only patch. Preserve asset/timing outside the patch.
    assert patch=={**preset['settings'],'lutId':None,'lutName':None}


def verify_project(project,asset,ident):
    assert project['id']==ident and (project['width'],project['height'],project['fps'])==(W,H,FPS)
    assert len(project['clips'])==len(project['assets'])==len(project['tracks'])==1
    clip=project['clips'][0]
    assert (clip['assetId'],clip['kind'],clip['trackId'],clip['id'],clip['start'],clip['sourceIn'],clip['duration'])==(asset,'image','v1','image-cut',0,0,FRAMES/FPS)
    assert clip['transformKeys']=={'opacity':KEYS} and clip['opacity']==0
    assert (clip['x'],clip['y'],clip['scale'],clip['rotation'],clip['cropLeft'])==(.5,.5,1,0,0)
    assert not clip.get('effects') and not clip.get('motionKeys') and not clip.get('lutId')


def sample_command():
    return [FF,'-v','error','-nostdin','-threads','1','-f','png_pipe','-protocol_whitelist','pipe','-i','pipe:0','-an',
      '-filter_threads','1','-vf','scale=4:4:flags=neighbor,format=rgba','-frames:v','1','-pix_fmt','rgba','-f','rawvideo','pipe:1']


def alpha_expected(frame):
    # Independent triangular relative-time function: 0→100→0 with
    # middle at half the 6-frame clip duration. Every ideal sample integer.
    assert type(frame)is int and 0<=frame<FRAMES
    return 85*min(frame,FRAMES-frame)


def verify_samples(raw,frame):
    assert type(raw)is bytes and len(raw)==4*16
    want=alpha_expected(frame)
    assert all(abs(a-want)<=1 for a in raw[3::4])


def inspect_output(path):
    import io,struct,zipfile
    s=path.lstat();assert stat.S_ISREG(s.st_mode) and s.st_uid==os.geteuid() and s.st_nlink==1 and not s.st_mode&0o077 and 0<s.st_size<=CAP
    with zipfile.ZipFile(io.BytesIO(path.read_bytes())) as archive:
        files=archive.infolist();assert [i.filename for i in files]==[f'frame_{n:08d}.png' for n in range(FRAMES)]
        assert all(i.compress_type==zipfile.ZIP_STORED and 32<=i.file_size<=CAP and i.compress_size==i.file_size and not i.flag_bits&1 and not i.is_dir() for i in files)
        assert sum(i.file_size for i in files)<=CAP
        for n,item in enumerate(files):
            png=archive.read(item);assert png.startswith(b'\x89PNG\r\n\x1a\n\0\0\0\rIHDR')
            assert struct.unpack_from('>IIBBBBB',png,16)==(W,H,8,6,0,0,0)
            raw=subprocess.run(sample_command(),input=png,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=5,check=True).stdout
            verify_samples(raw,n)


def fixture(directory):
    owned('--fixture',directory)
    import copy,socket
    from seatbelt_loopback_child import reserved_denied
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0));listener.listen();listener.settimeout(2);assert listener.getsockname()[1] not in (8768,18768)
        with socket.create_connection(listener.getsockname(),timeout=2) as tx:
            rx,_=listener.accept()
            with rx:tx.sendall(b'qa');assert rx.recv(2)==b'qa'
    reserved_denied();subprocess.run([sys.executable,'-I','-S','-B','-c',sys._cut_pst03_bootstrap_code,'control'],check=True,timeout=4,stdin=subprocess.DEVNULL)
    stage('policy')
    data=directory/'data';data.mkdir(mode=0o700)
    preset_file=ROOT/'qa/pst03_keys_native_preset.json';preset_raw=preset_file.read_bytes();preset=check_preset(preset_raw)
    source=source_png();source_path=directory/SOURCE_NAME
    with source_path.open('xb') as f:f.write(source)
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True;stage('server')
        a=api.post('/api/assets',source,201,SOURCE_NAME)['asset'];asset=a['id'];assert ID.fullmatch(asset) and asset not in (PRIOR,TARGET)
        registered=data/'media'/(asset+'.png')
        assert a['type']=='image' and a['hasAudio'] is False and (a['width'],a['height'])==(W,H) and registered.read_bytes()==source
        prior=api.post('/api/save',authored(asset))['project']
        assert prior['id']==PRIOR and prior['clips'][0]['transformKeys']=={'rotation':[{'t':0,'v':5,'ease':'linear'},{'t':1,'v':10,'ease':'linear'}]}
        before=inventory(data);stage('upload')
        summary=api.post('/api/preset/check',preset)['summary']
        assert summary=={'name':'Operator opacity keys draft','release':None,'effects':0,'motion':0,'transform':3,'lut':False,'lutDigest':None}
        patch=api.post('/api/preset/apply',preset)['patch'];verify_patch(preset,patch);assert inventory(data)==before
        stage('checkApply')
        new=copy.deepcopy(prior);new['id']=TARGET;new['name']='Fixed opacity target';new['clips'][0].update(patch)
        saved=api.post('/api/save',new)['project'];verify_project(saved,asset,TARGET)
        reopened=api.get('/api/project/'+TARGET)['project'];assert reopened==saved;verify_project(reopened,asset,TARGET)
        after=inventory(data);target='projects/'+TARGET+'.cutstudio.json'
        assert set(after)==set(before)|{target} and all(after[k]==v for k,v in before.items())
        stage('saveReopen')
        request={**reopened,'exportFormat':'pngSequence','exportRange':{'in':0,'out':FRAMES/FPS}}
        response=api.post('/api/render-range',request,202);token=response['id'];assert ID.fullmatch(token) and token not in (asset,PRIOR,TARGET)
        deadline=time.monotonic()+36
        while True:
            task=api.get('/api/render/'+token);state=task['state']
            if state=='complete':break
            assert state in ('queued','rendering') and time.monotonic()<deadline;time.sleep(.25)
        name=task['filename'];assert re.fullmatch(r'Fixed opacity target · PNG sequence · range · [0-9]{8}-[0-9]{6}-'+token+r'\.zip',name)
        path=data/'exports'/name;inspect_output(path)
        final=inventory(data);assert set(final)==set(after)|{'exports/'+name} and all(final[k]==v for k,v in after.items())
        stage('render')
        bad=[]
        for item in ('duplicate','ease','position'):
            invalid=copy.deepcopy(preset);ks=invalid['settings']['transformKeys']['opacity']
            if item=='duplicate':ks[1]['t']=0
            elif item=='ease':ks[1]['ease']='AdobeUnsupported'
            else:ks[1]['t']=1.1
            bad.append(invalid)
        for invalid in bad:
            for route in ('/api/preset/check','/api/preset/apply'):api.post(route,invalid,400)
            assert inventory(data)==final
        assert api.get('/api/project/'+PRIOR)['project']==prior and api.get('/api/project/'+TARGET)['project']==saved
        assert inventory(data)==final and source_path.read_bytes()==registered.read_bytes()==source and preset_file.read_bytes()==preset_raw
        stage('refusals')
    assert inventory(data)==final and source_path.read_bytes()==source and preset_file.read_bytes()==preset_raw
    stage('cleanup');stage('accepted')
    proof={'sourceRegistrationExact':True,'nativePresetCheckApply':True,'nativeKeysExact':3,'nativeSaveReopen':True,
          'renderedPngFrames':6,'alphaSamplesVerified':96,'maxAllowedAlphaByteDelta':1,'relativeLinearSamplesVerified':True,
          'priorProjectAndSourceUnchanged':True,'inputPresetUnchanged':True,'invalidPresetsRefused':3,'refusalsUnchanged':True,
          'kernelLoopbackVerified':True,'ownedServerCleanup':True,'syntheticOnly':True,
          'automaticAdobeMappingVerified':False,'adobeHostVerified':False,'browserVerified':False,'mcpVerified':False,'qaCompleted':False}
    print('PST03_KEYS HTTP proof: '+json.dumps(proof,sort_keys=True),flush=True)

if __name__=='__main__':
    assert len(sys.argv)==3
    if sys.argv[1]=='--serve':serve(Path(sys.argv[2]))
    else:assert sys.argv[1]=='--fixture';fixture(Path(sys.argv[2]))
