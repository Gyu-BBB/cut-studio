"""Held exact source-only local read-only native HTTP fixture; no media."""
import contextlib,hashlib,http.client,json,os,re,selectors,signal,stat,subprocess,sys,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OPT='CUT_STUDIO_QA_GUARDED_RENDER_QUEUE_HTTP'
CAP=2*1024*1024
FF="/opt/homebrew/bin/ffmpeg"
FP="/opt/homebrew/bin/ffprobe"
ID=re.compile(r"[0-9a-f]{32}")
FPS=24;W=H=720;FONT='Arial';NODE='/opt/homebrew/bin/node'
PRIOR='a'*32
QUEUE_PIN='c04690c9b80f9edffb86f0f4c313d5e7448e5b8a171ff561ca7531e86c18e1be'
NODE_PIN='d616640a8230c9fb0ff0d7f0d041dfff84a63e35c4525c22772b243ea7daf7b3'

def stage(name):print('RENDER_QUEUE HTTP stage: '+name,flush=True)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def owned(mode,directory):
    assert mode in ('--fixture','--serve') and ROOT==Path('/private/tmp/cut-render-queue-http-225')==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('render-queue-http-owned-')
    s=directory.lstat();assert stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700
    assert all(os.environ.get(k)==str(directory) for k in ('TMPDIR','TMP','TEMP')) and Path(os.environ['HOME'])==directory/'home'
    assert Path(sys.executable).resolve(strict=True)==Path('/opt/homebrew/bin/python3').resolve(strict=True)
    if mode=='--fixture':assert os.getpid()==os.getsid(0)==os.getpgrp() and 'CUT_STUDIO_DATA' not in os.environ
    else:
        assert os.getpid()!=os.getsid(0) and os.getsid(0)==os.getpgrp()
        data=directory/'data';assert Path(os.environ['CUT_STUDIO_DATA'])==data==data.resolve(strict=True)
        assert stat.S_IMODE(data.lstat().st_mode)==0o700 and data.lstat().st_uid==os.geteuid() and not list(data.iterdir())
    assert callable(getattr(sys,'_cut_render_queue_binding',None));sys._cut_render_queue_binding()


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
        print('RENDER_QUEUE HTTP ready: '+str(app.server_port),flush=True)
        try:app.serve_forever()
        except KeyboardInterrupt:pass


@contextlib.contextmanager
def endpoint(directory):
    env=dict(os.environ,CUT_STUDIO_DATA=str(directory/'data'))
    with subprocess.Popen([sys.executable,'-I','-S','-B','-c',sys._cut_render_queue_bootstrap_code,'serve',str(directory)],cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=sys.stderr) as proc:
        try:
            os.set_blocking(proc.stdout.fileno(),False);line=b'';deadline=time.monotonic()+12
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                while not line.endswith(b'\n'):
                    assert len(line)<128 and time.monotonic()<deadline and sel.select(max(0,deadline-time.monotonic()))
                    b=os.read(proc.stdout.fileno(),128-len(line));assert b;line+=b
            match=re.fullmatch(rb'RENDER_QUEUE HTTP ready: ([0-9]{1,5})\n',line);assert match
            yield Api(int(match.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2);raise RuntimeError('RENDER_QUEUE server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):assert type(port)is int and 1024<port<=65535 and port not in (8768,18768);self.port=port
    def call(self,method,route,expected,body=None):
        allowed={'/api/save':'save','/api/project/'+PRIOR:'reopen','/api/health':'health'}
        assert (method=='POST' and route=='/api/save') or (method=='GET' and route in ('/api/project/'+PRIOR,'/api/health'))
        headers={'X-Cut-Studio':'local'}
        if method=='POST':
            assert type(body)is dict;body=json.dumps(body,separators=(',',':'),ensure_ascii=False).encode();headers['Content-Type']='application/json'
            assert 0<len(body)<=CAP
        else:assert body is None
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=12)) as c:
            c.request(method,route,body=body,headers=headers)
            with c.getresponse() as resp:
                raw=resp.read(CAP+1);assert len(raw)<=CAP
                if resp.status!=expected:
                    print('RENDER_QUEUE HTTP mismatch: '+json.dumps({'route':allowed[route],'expected':expected,'actual':resp.status}),flush=True);raise AssertionError('HTTP mismatch')
                assert resp.getheader('Content-Type','').startswith('application/json');return json.loads(raw)
    def download(self,route):
        assert type(route)is str and route.startswith('/exports/') and not any(c in route for c in ('?','#','\\'))
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=8)) as c:
            c.request('GET',route+'?download=1',headers={'X-Cut-Studio':'local'})
            with c.getresponse() as resp:
                raw=resp.read(CAP+1);assert 0<len(raw)<=CAP
                if resp.status!=200:
                    print('RENDER_QUEUE HTTP mismatch: '+json.dumps({'route':'download','expected':200,'actual':resp.status}),flush=True);raise AssertionError('HTTP mismatch')
                assert resp.getheader('Content-Disposition','')=="attachment; filename*=UTF-8''"+route[len('/exports/'):]
                return raw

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


def project():
    return {'version':1,'id':PRIOR,'name':'Queue A','width':W,'height':H,'fps':FPS,'assets':[],
            'tracks':[{'id':'visual','type':'visual','name':'Synthetic title'}],
            'clips':[{'id':'title','trackId':'visual','kind':'text','start':0,'sourceIn':0,'duration':2,
                      'text':'A7 TITLE','color':'#e03010','fontFamily':FONT,'fontSize':48}]}
def node_queue(api,baseline):
    import base64
    source=sys._cut_render_queue_source('static/render-queue.js')
    harness=sys._cut_render_queue_source('qa/render_queue_http_node.cjs')
    assert sha(source)==QUEUE_PIN and sha(harness)==NODE_PIN
    args={'source':base64.b64encode(source).decode('ascii'),'port':api.port,'project':baseline}
    raw=json.dumps(args,ensure_ascii=False).encode()
    assert 0<len(raw)<=CAP
    run=subprocess.run([NODE,'-e',harness.decode('utf8')],input=raw,stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=ROOT,timeout=42,check=True)
    assert 0<len(run.stdout)<=8192 and not run.stderr
    result=json.loads(run.stdout)
    assert type(result)is dict and set(result)=={'rows','posts','gets','lostGet','resumed'}
    assert result['posts']==2 and type(result['gets'])is int and 3<=result['gets']<=180
    assert result['lostGet'] is True and result['resumed'] is True
    rows=result['rows'];assert type(rows)is list and len(rows)==2
    assert len({r['id'] for r in rows})==2
    return rows
def pixel_oracle(raw,index):
    import struct
    assert type(raw)is bytes and len(raw)==W*H*4 and index in (0,1)
    clear=strong=opaque=0
    for r,g,b,a in struct.iter_unpack('BBBB',raw):
        if not a:clear+=1;continue
        if a>=230:
            opaque+=1
            if (index==0 and r>130 and r>=g+55 and r>=b+55) or (index==1 and b>130 and b>=r+55 and b>=g+55):strong+=1
    assert clear>W*H*.9 and opaque>=30 and strong>=30 and strong>=opaque*.75
    assert all(raw[(y*W+x)*4+3]==0 for x,y in ((0,0),(W-1,0),(0,H-1),(W-1,H-1)))

def verify_output(api,directory,row,index):
    import io,zipfile,struct
    from urllib.parse import quote
    assert type(row)is dict and set(row)=={'id','filename','url','percent'} and row['percent']==100
    token=row['id'];assert type(token)is str and ID.fullmatch(token)
    name=row['filename'];prefix='Queue '+('A' if index==0 else 'B')
    assert type(name)is str and re.fullmatch(prefix+r' · PNG sequence · range · [0-9]{8}-[0-9]{6}-'+token+r'\.zip',name)
    assert row['url']=='/exports/'+quote(name)
    path=directory/'data'/'exports'/name;st=path.lstat()
    assert stat.S_ISREG(st.st_mode) and st.st_uid==os.geteuid() and st.st_nlink==1 and not st.st_mode&0o077 and 0<st.st_size<=CAP
    data=path.read_bytes();assert len(data)==st.st_size and api.download(row['url'])==data
    frame=0 if index==0 else FPS
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        member,=z.infolist();assert member.filename==f'frame_{frame:08d}.png' and member.compress_type==zipfile.ZIP_STORED and 0<member.file_size<=CAP
        png=z.read(member)
    assert png[:8]==b'\x89PNG\r\n\x1a\n' and png[12:16]==b'IHDR' and struct.unpack('>IIBBBBB',png[16:29])==(W,H,8,6,0,0,0)
    candidate=directory/f'frame-{index}.png'
    with candidate.open('xb') as f:f.write(png)
    raw=subprocess.run([FF,'-v','error','-nostdin','-threads','1','-f','image2','-pattern_type','none','-protocol_whitelist','file','-i',str(candidate),
        '-frames:v','1','-pix_fmt','rgba','-threads','1','-f','rawvideo','pipe:1'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL,timeout=6,check=True).stdout
    pixel_oracle(raw,index);return 'exports/'+name

def fixture(directory):
    owned('--fixture',directory)
    import socket
    from seatbelt_loopback_child import reserved_denied
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0));listener.listen();listener.settimeout(2)
        assert listener.getsockname()[1] not in (8768,18768)
        with socket.create_connection(listener.getsockname(),timeout=2) as tx:
            rx,_=listener.accept()
            with rx:tx.sendall(b'qa');assert rx.recv(2)==b'qa'
    reserved_denied();subprocess.run([sys.executable,'-I','-S','-B','-c',sys._cut_render_queue_bootstrap_code,'control'],check=True,timeout=4,stdin=subprocess.DEVNULL)
    stage('policy');data=directory/'data';data.mkdir(mode=0o700)
    with endpoint(directory) as api:
        assert api.call('GET','/api/health',200)['ok'] is True;stage('server')
        baseline=api.call('POST','/api/save',200,project())['project'];initial=inventory(data)
        assert baseline['name']=='Queue A' and len(baseline['clips'])==1;stage('saved')
        rows=node_queue(api,baseline);stage('nodeQueue')
        outputs={verify_output(api,directory,row,i) for i,row in enumerate(rows)};assert len(outputs)==2
        after=inventory(data);assert set(after)==set(initial)|outputs and all(after[k]==v for k,v in initial.items())
        assert api.call('GET','/api/project/'+PRIOR,200)['project']==baseline and not list((data/'media').iterdir())
        stage('outputs')
    assert inventory(data)==after
    stage('cleanup');stage('accepted')
    proof={'nativePostCount':2,'actualOutputCount':2,'capturedSnapshotsExact':True,'distinctAcceptedIds':True,
          'nativePollsVerified':True,'mockLostGetThenActualResume':True,'noPostRetry':True,
          'exactDownloadBasenames':True,'nativeDownloadsMatchFiles':True,'independentPngColorAndTransparency':True,
          'originalSavedProjectUnchanged':True,'noMediaAssets':True,'kernelLoopbackVerified':True,'ownedServerCleanup':True,
          'actualConcurrentWorkersVerified':False,'actualCancelRaceVerified':False,'browserVerified':False,
          'durableReloadVerified':False,'mcpVerified':False,'qaCompleted':False}
    print('RENDER_QUEUE HTTP proof: '+json.dumps(proof,sort_keys=True),flush=True)

if __name__=='__main__':
    assert len(sys.argv)==3
    if sys.argv[1]=='--serve':serve(Path(sys.argv[2]))
    else:assert sys.argv[1]=='--fixture';fixture(Path(sys.argv[2]))
