"""Held exact source-only local read-only native HTTP fixture; no media."""
import contextlib,hashlib,http.client,json,os,re,selectors,signal,stat,subprocess,sys,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OPT='CUT_STUDIO_QA_GUARDED_PROJECT_METADATA_HTTP'
CAP=2*1024*1024
FF="/opt/homebrew/bin/ffmpeg"
FP="/opt/homebrew/bin/ffprobe"
ID=re.compile(r"[0-9a-f]{32}")
FPS=24;W=H=720;FONT='Arial'
OPT_IN='a'*32;OPT_OUT='b'*32;LEGACY='c'*32
TAGS={'author':'합성 Author = -i /fixture','description':'Synthetic first line\n두 번째 = ; "literal"','copyright':'© Fictional 2026'}
VALUES={**TAGS,'includeInExport':True}
SCOPE_ERROR='작성자 메타데이터를 포함하려면 일반 MP4 또는 MOV 합성 출력을 선택하세요.'
BAD_ERROR='프로젝트 메타데이터 형식이나 길이가 올바르지 않아요.'

def stage(name):print('PROJECT_METADATA HTTP stage: '+name,flush=True)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def owned(mode,directory):
    assert mode in ('--fixture','--serve') and ROOT==Path('/private/tmp/cut-project-authored-metadata-http-226')==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('project-metadata-http-owned-')
    s=directory.lstat();assert stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700
    assert all(os.environ.get(k)==str(directory) for k in ('TMPDIR','TMP','TEMP')) and Path(os.environ['HOME'])==directory/'home'
    assert Path(sys.executable).resolve(strict=True)==Path('/opt/homebrew/bin/python3').resolve(strict=True)
    if mode=='--fixture':assert os.getpid()==os.getsid(0)==os.getpgrp() and 'CUT_STUDIO_DATA' not in os.environ
    else:
        assert os.getpid()!=os.getsid(0) and os.getsid(0)==os.getpgrp()
        data=directory/'data';assert Path(os.environ['CUT_STUDIO_DATA'])==data==data.resolve(strict=True)
        assert stat.S_IMODE(data.lstat().st_mode)==0o700 and data.lstat().st_uid==os.geteuid() and not list(data.iterdir())
    assert callable(getattr(sys,'_cut_project_metadata_binding',None));sys._cut_project_metadata_binding()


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
        print('PROJECT_METADATA HTTP ready: '+str(app.server_port),flush=True)
        try:app.serve_forever()
        except KeyboardInterrupt:pass


@contextlib.contextmanager
def endpoint(directory):
    env=dict(os.environ,CUT_STUDIO_DATA=str(directory/'data'))
    with subprocess.Popen([sys.executable,'-I','-S','-B','-c',sys._cut_project_metadata_bootstrap_code,'serve',str(directory)],cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=sys.stderr) as proc:
        try:
            os.set_blocking(proc.stdout.fileno(),False);line=b'';deadline=time.monotonic()+12
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                while not line.endswith(b'\n'):
                    assert len(line)<128 and time.monotonic()<deadline and sel.select(max(0,deadline-time.monotonic()))
                    b=os.read(proc.stdout.fileno(),128-len(line));assert b;line+=b
            match=re.fullmatch(rb'PROJECT_METADATA HTTP ready: ([0-9]{1,5})\n',line);assert match
            yield Api(int(match.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2);raise RuntimeError('PROJECT_METADATA server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):
        assert type(port)is int and 1024<port<=65535 and port not in (8768,18768);self.port=port;self.tokens=set()
    def call(self,method,route,expected,body=None):
        posts={'/api/save':'save','/api/render-range':'render','/api/render':'render'}
        known_projects={'/api/project/'+pid for pid in (OPT_IN,OPT_OUT,LEGACY)}
        known_jobs={'/api/render/'+token for token in self.tokens}
        assert (method=='POST' and route in posts) or (method=='GET' and (route=='/api/health' or route in known_projects or route in known_jobs))
        headers={'X-Cut-Studio':'local'}
        if method=='POST':
            assert type(body)is dict
            body=json.dumps(body,separators=(',',':'),ensure_ascii=False).encode();headers['Content-Type']='application/json'
            assert 0<len(body)<=CAP
        else:assert body is None
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=10)) as c:
            c.request(method,route,body=body,headers=headers)
            with c.getresponse() as resp:
                raw=resp.read(CAP+1);assert len(raw)<=CAP
                if resp.status!=expected:
                    kind=posts.get(route,'health' if route=='/api/health' else 'reopen' if route in known_projects else 'renderStatus')
                    print('PROJECT_METADATA HTTP mismatch: '+json.dumps({'route':kind,'expected':expected,'actual':resp.status}),flush=True);raise AssertionError('HTTP mismatch')
                assert resp.getheader('Content-Type','').startswith('application/json');return json.loads(raw)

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


def project(pid):
    assert pid in (OPT_IN,OPT_OUT,LEGACY)
    names={OPT_IN:'Metadata opted in',OPT_OUT:'Metadata opted out',LEGACY:'Metadata legacy'}
    q={'version':1,'id':pid,'name':names[pid],'width':W,'height':H,'fps':FPS,'assets':[],
       'tracks':[{'id':'visual','type':'visual','name':'Synthetic title'}],
       'clips':[{'id':'title','trackId':'visual','kind':'text','start':0,'sourceIn':0,'duration':1,
                 'text':'METADATA','color':'#e03010','fontFamily':FONT,'fontSize':48}]}
    if pid!=LEGACY:q['projectMetadata']={**TAGS,'includeInExport':pid==OPT_IN}
    return q

def verify_project(actual,pid):
    original=project(pid)
    assert actual['id']==pid and actual['name']==original['name'] and actual['assets']==[]
    assert all(actual[k]==original[k] for k in ('width','height','fps'))
    assert len(actual['clips'])==1 and all(actual['clips'][0][k]==v for k,v in original['clips'][0].items())
    if pid==LEGACY:assert 'projectMetadata' not in actual
    else:assert actual['projectMetadata']==original['projectMetadata']

def independent_tags_and_streams(raw,format_,enabled):
    assert type(raw)is bytes and 0<len(raw)<=65536
    data=json.loads(raw)
    tags=data['format'].get('tags',{})
    assert type(tags)is dict
    actual={k:tags[k] for k in TAGS if k in tags}
    assert actual==(TAGS if enabled else {})
    streams=data['streams'];assert type(streams)is list and len(streams)==2
    v,= [x for x in streams if x.get('codec_type')=='video']
    a,= [x for x in streams if x.get('codec_type')=='audio']
    expected_codecs=('h264','aac') if format_=='mp4' else ('prores','pcm_s24le')
    assert (v['codec_name'],a['codec_name'])==expected_codecs
    assert (v['width'],v['height'],v['avg_frame_rate'],v['nb_read_frames'])==(W,H,'24/1','2')
    assert a['sample_rate']=='48000' and a['channels']==2

def color_oracle(raw):
    import struct
    assert type(raw)is bytes and len(raw)==W*H*3
    black=red=0
    for r,g,b in struct.iter_unpack('BBB',raw):
        if max(r,g,b)<=8:black+=1
        if r>=130 and r>=g+55 and r>=b+55:red+=1
    assert black>W*H*.85 and red>=30
    assert all(max(raw[(y*W+x)*3:(y*W+x)*3+3])<=8 for x,y in ((0,0),(W-1,0),(0,H-1),(W-1,H-1)))

def verify_file(directory,status,token,project,format_,enabled):
    from urllib.parse import quote
    name=status['filename'];ext='mp4' if format_=='mp4' else 'mov'
    assert type(name)is str and re.fullmatch(re.escape(project['name'])+r' · range · [0-9]{8}-[0-9]{6}-'+token[:6]+r'\.'+ext,name)
    assert status['url']=='/exports/'+quote(name)
    path=directory/'data'/'exports'/name
    before=path.lstat()
    stamp=lambda st:(st.st_dev,st.st_ino,st.st_uid,st.st_mode,st.st_nlink,st.st_size,st.st_mtime_ns,st.st_ctime_ns)
    assert stat.S_ISREG(before.st_mode) and before.st_uid==os.geteuid() and before.st_nlink==1 and not before.st_mode&0o077 and 1000<=before.st_size<=CAP
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    try:
        assert stamp(before)==stamp(os.fstat(fd)) and before.st_size==status['size']
        source=f'/dev/fd/{fd}';options=['-f','mov','-protocol_whitelist','file','-enable_drefs','0','-use_absolute_path','0']
        probe=subprocess.run([FP,'-v','error',*options,'-count_frames','-show_streams','-show_format','-of','json',source],
                             stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,pass_fds=(fd,),timeout=5,check=True)
        assert not probe.stderr;independent_tags_and_streams(probe.stdout,format_,enabled)
        os.lseek(fd,0,os.SEEK_SET)
        decode=subprocess.run([FF,'-v','error','-nostdin','-threads','1',*options,'-i',source,'-map','0:v:0','-frames:v','1',
                               '-pix_fmt','rgb24','-threads','1','-f','rawvideo','pipe:1'],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE,pass_fds=(fd,),timeout=5,check=True)
        assert not decode.stderr;color_oracle(decode.stdout)
        assert stamp(before)==stamp(os.fstat(fd))==stamp(path.lstat())
    finally:os.close(fd)
    return 'exports/'+name

def render_one(api,directory,p,format_,enabled):
    payload={**p,'exportFormat':format_,'exportRange':{'in':0,'out':2/FPS},'encodeAcceleration':'auto'}
    reply=api.call('POST','/api/render-range',202,payload);token=reply['id']
    assert type(token)is str and ID.fullmatch(token) and token not in api.tokens;api.tokens.add(token)
    deadline=time.monotonic()+12
    while True:
        status=api.call('GET','/api/render/'+token,200)
        if status['state']=='complete':break
        assert status['state'] in ('queued','rendering') and time.monotonic()<deadline
        time.sleep(.15)
    assert status['percent']==100
    return verify_file(directory,status,token,p,format_,enabled)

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
    reserved_denied();subprocess.run([sys.executable,'-I','-S','-B','-c',sys._cut_project_metadata_bootstrap_code,'control'],check=True,timeout=4,stdin=subprocess.DEVNULL)
    stage('policy');data=directory/'data';data.mkdir(mode=0o700)
    with endpoint(directory) as api:
        assert api.call('GET','/api/health',200)['ok'] is True;stage('server')
        saved={}
        for pid in (OPT_IN,OPT_OUT,LEGACY):
            p=api.call('POST','/api/save',200,project(pid))['project']
            reopened=api.call('GET','/api/project/'+pid,200)['project'];assert reopened==p
            verify_project(reopened,pid);saved[pid]=p
        initial=inventory(data);stage('saved')
        for bad in ({**VALUES,'customTag':'forbidden'},{**VALUES,'author':'bad\x00value'},{**VALUES,'includeInExport':1}):
            result=api.call('POST','/api/save',400,{**saved[OPT_IN],'projectMetadata':bad})
            assert result=={'error':BAD_ERROR} and inventory(data)==initial
        refusal=api.call('POST','/api/render',400,{**saved[OPT_IN],'exportFormat':'rec709Copy'})
        assert refusal=={'error':SCOPE_ERROR} and inventory(data)==initial
        stage('refusals')
        outputs=set()
        for format_,pid,enabled,label in (('mp4',OPT_IN,True,'mp4'),('prores422',OPT_IN,True,'mov'),('mp4',OPT_OUT,False,'optOut')):
            outputs.add(render_one(api,directory,saved[pid],format_,enabled));stage(label)
        assert len(outputs)==3 and len(api.tokens)==3
        after=inventory(data);assert set(after)==set(initial)|outputs and all(after[k]==v for k,v in initial.items())
        assert all(api.call('GET','/api/project/'+pid,200)['project']==p for pid,p in saved.items())
        assert not list((data/'media').iterdir())
    assert inventory(data)==after;stage('cleanup');stage('accepted')
    proof={'exactAuthoredFieldsSavedReopened':True,'optOutFieldsSavedReopened':True,'legacyMetadataAbsent':True,
          'nativeMp4TagsExact':True,'nativeMovTagsExact':True,'nativeOptOutAuthoredTagsAbsent':True,
          'actualTinyVideoOutputs':3,'independentStreamFrameGeometry':True,'independentColorSamples':True,
          'invalidSaveRefusals':3,'sourcePreservingOptInRefusals':1,'refusalsUnchanged':True,
          'originalProjectsUnchangedByRender':True,'noMediaAssets':True,'kernelLoopbackVerified':True,'ownedServerCleanup':True,
          'audioSampleClockVerified':False,'loudnessRemuxVerified':False,'legacySourceTagSanitizationVerified':False,
          'browserVerified':False,'uiUndoRedoVerified':False,'mcpVerified':False,'externalHostVerified':False,'qaCompleted':False}
    print('PROJECT_METADATA HTTP proof: '+json.dumps(proof,sort_keys=True),flush=True)

if __name__=='__main__':
    assert len(sys.argv)==3
    if sys.argv[1]=='--serve':serve(Path(sys.argv[2]))
    else:assert sys.argv[1]=='--fixture';fixture(Path(sys.argv[2]))
