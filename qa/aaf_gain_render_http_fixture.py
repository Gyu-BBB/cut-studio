"""Held synthetic native AAF gain graph audio render acceptance."""
import contextlib,hashlib,http.client,json,os,re,selectors,signal,stat,subprocess,sys,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OPT='CUT_STUDIO_QA_GUARDED_AAF_GAIN_RENDER_HTTP'
CAP=2*1024*1024
FF="/opt/homebrew/bin/ffmpeg"
FP="/opt/homebrew/bin/ffprobe"
ID=re.compile(r"[0-9a-f]{32}")
FPS=25;W,H=1280,720
COUNTS=(86400,53760)
SOURCE_NAMES=('fixed-source-a.wav','fixed-source-b.wav')
PRIOR='a'*32
STEP=1920;RATE=48000;ORIGIN=513
ROWS=((2,7,4,0),(8,5,5,1),(15,27,5,0),(22,17,4,1))
EDITED=((2,7,4,0),(9,6,4,1),(15,28,4,0),(22,18,4,1))
GAINS=(0,500000,2000000,None);EDITED_GAINS=(0,750000,1250000,None)
TARGETS=('b'*32,'c'*32)
TOTAL=49920



def stage(name):print('AAF_GAIN_RENDER HTTP stage: '+name,flush=True)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def owned(mode,directory):
    assert mode in ('--fixture','--serve') and ROOT==Path('/private/tmp/cut-aaf-gain-native-render-218')==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('aaf-gain-render-http-owned-')
    s=directory.lstat();assert stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700
    assert all(os.environ.get(k)==str(directory) for k in ('TMPDIR','TMP','TEMP')) and Path(os.environ['HOME'])==directory/'home'
    assert Path(sys.executable).resolve(strict=True)==Path('/opt/homebrew/bin/python3').resolve(strict=True)
    if mode=='--fixture':assert os.getpid()==os.getsid(0)==os.getpgrp() and 'CUT_STUDIO_DATA' not in os.environ
    else:
        assert os.getpid()!=os.getsid(0) and os.getsid(0)==os.getpgrp()
        data=directory/'data';assert Path(os.environ['CUT_STUDIO_DATA'])==data==data.resolve(strict=True)
        assert stat.S_IMODE(data.lstat().st_mode)==0o700 and data.lstat().st_uid==os.geteuid() and not list(data.iterdir())
    assert callable(getattr(sys,'_cut_aaf_gain_render_binding',None));sys._cut_aaf_gain_render_binding()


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
        print('AAF_GAIN_RENDER HTTP ready: '+str(app.server_port),flush=True)
        try:app.serve_forever()
        except KeyboardInterrupt:pass


@contextlib.contextmanager
def endpoint(directory):
    env=dict(os.environ,CUT_STUDIO_DATA=str(directory/'data'))
    with subprocess.Popen([sys.executable,'-I','-S','-B','-c',sys._cut_aaf_gain_render_bootstrap_code,'serve',str(directory)],cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=sys.stderr) as proc:
        try:
            os.set_blocking(proc.stdout.fileno(),False);line=b'';deadline=time.monotonic()+12
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                while not line.endswith(b'\n'):
                    assert len(line)<128 and time.monotonic()<deadline and sel.select(max(0,deadline-time.monotonic()))
                    b=os.read(proc.stdout.fileno(),128-len(line));assert b;line+=b
            match=re.fullmatch(rb'AAF_GAIN_RENDER HTTP ready: ([0-9]{1,5})\n',line);assert match
            yield Api(int(match.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2);raise RuntimeError('AAF_GAIN_RENDER server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):assert type(port)is int and 1024<port<=65535 and port not in (8768,18768);self.port=port;self.tokens=set()
    def call(self,method,route,status,body=None,name=None):
        posts={'/api/assets':'upload','/api/save':'save','/api/render':'render','/api/render-range':'renderRange','/api/exchange/preflight':'preflight'}
        assert (method=='POST' and route in posts) or (method=='GET' and (route=='/api/health' or route in {'/api/project/'+x for x in (PRIOR,*TARGETS)} or route in {'/api/render/'+t for t in self.tokens}))
        assert status in (200,201,202,400)
        headers={'X-Cut-Studio':'local'}
        if method=='POST':
            if name is None:
                assert route!='/api/assets' and type(body)is dict
                body=json.dumps(body,separators=(',',':'),ensure_ascii=False).encode();headers['Content-Type']='application/json'
            else:
                assert route=='/api/assets' and name in SOURCE_NAMES and type(body)is bytes
                headers.update({'Content-Type':'application/octet-stream','X-Filename':name})
            assert 0<len(body)<=CAP
        else:assert body is None and name is None
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=10)) as c:
            c.request(method,route,body=body,headers=headers)
            with c.getresponse() as resp:
                raw=resp.read(CAP+1);assert len(raw)<=CAP
                if resp.status!=status:
                    kind=posts.get(route,'health' if route=='/api/health' else 'renderStatus' if route.startswith('/api/render/') else 'reopen')
                    print('AAF_GAIN_RENDER HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':resp.status}),flush=True);raise AssertionError('HTTP mismatch')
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


def source_sample(i,n):
    # Exact previously independently authored synthetic nonmusical source.
    assert i in (0,1) and 0<=n<COUNTS[i]
    return (((n*(139+62*i)+4289+11213*i)%8191)-4095)*4

def source_bytes(i):
    import io,struct,wave
    stream=io.BytesIO()
    with wave.open(stream,'wb') as w:
        w.setparams((1,2,RATE,COUNTS[i],'NONE','not compressed'))
        w.writeframes(struct.pack('<'+'h'*COUNTS[i],*(source_sample(i,n) for n in range(COUNTS[i]))))
    return stream.getvalue()

def project(index,ids):
    rows,gains=(ROWS,GAINS) if index==0 else (EDITED,EDITED_GAINS)
    return {'version':1,'id':TARGETS[index],'name':('Fixed gain original','Fixed gain edited')[index],
      'width':W,'height':H,'fps':FPS,'tracks':[{'id':'aaf-audio','type':'audio'}],
      'assets':[{'id':aid} for aid in ids],'aafTimecode':{'fps':FPS,'startFrame':ORIGIN},
      'clips':[{'id':f'audio-{j+1}','kind':'audio','trackId':'aaf-audio','assetId':ids[i],
                'start':at/FPS,'sourceIn':src/FPS,'duration':span/FPS,'volume':(1000000 if g is None else g)/1000000}
               for j,((at,src,span,i),g) in enumerate(zip(rows,gains,strict=True))]}

def inspect_project(doc,index,ids):
    want=project(index,ids)
    for key in ('id','name','width','height','fps','aafTimecode'):assert doc[key]==want[key]
    assert len(doc['tracks'])==1 and doc['tracks'][0]['id']=='aaf-audio' and doc['tracks'][0]['type']=='audio'
    assert len(doc['assets'])==2 and {x['id'] for x in doc['assets']}==set(ids)
    assert len(doc['clips'])==4
    for c,expected in zip(doc['clips'],want['clips'],strict=True):
        assert all(c[k]==v for k,v in expected.items())
        assert not any(c.get(k) for k in ('audioFadeIn','audioFadeOut','audioCrossfade','audioFromVideo','audioFX'))

def oracle(index):
    import math
    rows,gains=(ROWS,GAINS) if index==0 else (EDITED,EDITED_GAINS)
    values=[0.0]*TOTAL
    # Independent source/timeline arithmetic, no app graph or media decoder.
    # Existing native program mono→stereo coefficient sqrt(.5), and limiter
    # automatic 1/.97 makeup, documented by prior native WAV and AAF tests.
    for (at,src,span,i),g in zip(rows,gains,strict=True):
        ppm=1000000 if g is None else g
        for j in range(span*STEP):
            n=src*STEP+j;v=(((n*(139+62*i)+4289+11213*i)%8191)-4095)*4
            out=v*ppm
            assert out%1000000==0 and abs(out//1000000)<=32767
            values[at*STEP+j]=(out//1000000)*256*math.sqrt(.5)/.97
    assert len(values)==TOTAL and max(map(abs,values))<(1<<23)
    return values

def pcm_oracle(raw,index):
    assert len(raw)==TOTAL*6
    values=oracle(index);worst=0.0
    for n,v in enumerate(values):
        a=int.from_bytes(raw[n*6:n*6+3],'little',signed=True)
        b=int.from_bytes(raw[n*6+3:n*6+6],'little',signed=True)
        assert a==b
        if v==0:assert a==0
        worst=max(worst,abs(a-v))
    assert worst<=3

def render(api,directory,doc,index):
    import io,wave
    r=api.post('/api/render',{**doc,'exportFormat':'wavPcm24'},202)
    token=r['id'];assert ID.fullmatch(token) and token not in api.tokens and r['encodingRoute'] is None;api.tokens.add(token)
    deadline=time.monotonic()+16
    while True:
        status=api.get('/api/render/'+token)
        if status['state']=='complete':break
        assert status['state'] in ('queued','rendering') and time.monotonic()<deadline
        time.sleep(.15)
    name=status['filename'];assert re.fullmatch(re.escape(doc['name'])+r' · [0-9]{8}-[0-9]{6}-'+token[:6]+r'\.wav',name)
    assert status['encoderCodec']=='pcm_s24le' and status['encoderPath']=='software'
    path=directory/'data'/'exports'/name;st=path.lstat()
    assert stat.S_ISREG(st.st_mode) and st.st_uid==os.geteuid() and st.st_nlink==1 and not st.st_mode&0o077 and 0<st.st_size<=CAP
    raw=path.read_bytes();assert len(raw)==st.st_size==status['size']
    with wave.open(io.BytesIO(raw),'rb') as w:
        assert (w.getnchannels(),w.getsampwidth(),w.getframerate(),w.getnframes(),w.getcomptype())==(2,3,RATE,TOTAL,'NONE')
        pcm=w.readframes(TOTAL);assert not w.readframes(1)
    pcm_oracle(pcm,index)
    return 'exports/'+name,sha(pcm)

def fixture(directory):
    owned('--fixture',directory)
    import socket,copy
    from seatbelt_loopback_child import reserved_denied
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0));listener.listen();listener.settimeout(2);assert listener.getsockname()[1] not in (8768,18768)
        with socket.create_connection(listener.getsockname(),timeout=2) as tx:
            rx,_=listener.accept()
            with rx:tx.sendall(b'qa');assert rx.recv(2)==b'qa'
    reserved_denied();subprocess.run([sys.executable,'-I','-S','-B','-c',sys._cut_aaf_gain_render_bootstrap_code,'control'],check=True,timeout=4,stdin=subprocess.DEVNULL)
    stage('policy')
    data=directory/'data';data.mkdir(mode=0o700)
    sources=[source_bytes(i) for i in range(2)]
    paths=[directory/name for name in SOURCE_NAMES]
    for p,raw in zip(paths,sources,strict=True):
        with p.open('xb') as f:f.write(raw)
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True;stage('server')
        assets=[api.post('/api/assets',raw,201,SOURCE_NAMES[i])['asset'] for i,raw in enumerate(sources)]
        ids=tuple(a['id'] for a in assets);assert len(set(ids))==2 and all(ID.fullmatch(a) and a not in (PRIOR,*TARGETS) for a in ids)
        for i,(asset,raw) in enumerate(zip(assets,sources,strict=True)):
            assert asset['type']=='audio' and asset['hasAudio'] is True and asset['aafMonoSource'] is True
            assert asset['aafPcmSource']=={'samples':COUNTS[i]} and asset['nativeWavSamples']==COUNTS[i]
            assert (data/'media'/(ids[i]+'.wav')).read_bytes()==raw
        prior={'id':PRIOR,'version':1,'name':'Fixed prior','width':W,'height':H,'fps':FPS,
               'tracks':[{'id':'a','type':'audio'}],'assets':[{'id':ids[0]}],
               'clips':[{'id':'prior-cut','kind':'audio','trackId':'a','assetId':ids[0],'start':0,'sourceIn':0,'duration':1/FPS}]}
        prior=api.post('/api/save',prior)['project'];assert prior['id']==PRIOR
        baseline=inventory(data);stage('upload')
        projects=[]
        for i in range(2):
            saved=api.post('/api/save',project(i,ids))['project'];inspect_project(saved,i,ids)
            reopened=api.get('/api/project/'+TARGETS[i])['project'];assert reopened==saved;inspect_project(reopened,i,ids)
            projects.append(reopened)
        after=inventory(data);assert set(after)==set(baseline)|{'projects/'+x+'.cutstudio.json' for x in TARGETS}
        assert all(after[k]==v for k,v in baseline.items());stage('saveReopen')
        a,ha=render(api,directory,projects[0],0);stage('renderOriginal')
        b,hb=render(api,directory,projects[1],1);assert a!=b and ha!=hb;stage('renderEdited')
        final=inventory(data);assert set(final)==set(after)|{a,b} and all(final[k]==v for k,v in after.items())
        # Legacy AAF preflight must reject gains (no typed parser or worker).
        for i in range(2):
            p=api.post('/api/exchange/preflight',{'format':'aaf-audio-only','project':project(i,ids)})
            assert p['status']=='blocked' and p['reason']=='unsupported';assert inventory(data)==final
        api.post('/api/render-range',{**projects[0],'exportFormat':'wavPcm24'},400);assert inventory(data)==final
        assert api.get('/api/project/'+PRIOR)['project']==prior
        for i,doc in enumerate(projects):assert api.get('/api/project/'+TARGETS[i])['project']==doc
        assert all(p.read_bytes()==raw for p,raw in zip(paths,sources,strict=True));stage('refusals')
    assert inventory(data)==final and all(p.read_bytes()==raw for p,raw in zip(paths,sources,strict=True))
    stage('cleanup');stage('accepted')
    proof={'registeredMonoSources':2,'nativeProjectSaveReopen':True,'nativeGainValuesExact':True,
           'renderedPcm24SamplesPerChannel':49920,'renderedProjects':2,'oracleMaxLsbBound':3,
           'gapsAndMuteExact':True,'inputAndPriorUnchanged':True,'refusals':3,
           'kernelLoopbackVerified':True,'ownedServerCleanup':True,'syntheticOnly':True,
           'typedAafExecutedInThisWitness':False,'adobeHostVerified':False,'browserVerified':False,'mcpVerified':False,'qaCompleted':False}
    print('AAF_GAIN_RENDER HTTP proof: '+json.dumps(proof,sort_keys=True),flush=True)

if __name__=='__main__':
    assert len(sys.argv)==3
    if sys.argv[1]=='--serve':serve(Path(sys.argv[2]))
    else:assert sys.argv[1]=='--fixture';fixture(Path(sys.argv[2]))
