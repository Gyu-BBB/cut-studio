"""Held synthetic native MSK05 cycle fixture, no user media."""
import contextlib,hashlib,http.client,json,os,re,selectors,signal,stat,subprocess,sys,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OPT='CUT_STUDIO_QA_GUARDED_MSK05_CYCLE_HTTP'
CAP=2*1024*1024
FF="/opt/homebrew/bin/ffmpeg"
FP="/opt/homebrew/bin/ffprobe"
ID=re.compile(r"[0-9a-f]{32}")
FPS=6;W,H=128,96;N=5;AREA=W*H
CX,CY=63.5,47.5;MW,MH=.54,.60;D=.75
POSES=((0,0,0,1),(2,1,0,1),(3,3,1,1.02),(5,4,2,1.04),(6,5,3,1.06))
CASES=('clean','contrast')
PRIOR='a'*32;TARGET='b'*32



def stage(name):print('MSK05_CYCLE HTTP stage: '+name,flush=True)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def owned(mode,directory):
    assert mode in ('--fixture','--serve') and ROOT==Path('/private/tmp/cut-msk05-cycle-http-214')==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('msk05-cycle-http-owned-')
    s=directory.lstat();assert stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700
    assert all(os.environ.get(k)==str(directory) for k in ('TMPDIR','TMP','TEMP')) and Path(os.environ['HOME'])==directory/'home'
    assert Path(sys.executable).resolve(strict=True)==Path('/opt/homebrew/bin/python3').resolve(strict=True)
    if mode=='--fixture':assert os.getpid()==os.getsid(0)==os.getpgrp() and 'CUT_STUDIO_DATA' not in os.environ
    else:
        assert os.getpid()!=os.getsid(0) and os.getsid(0)==os.getpgrp()
        data=directory/'data';assert Path(os.environ['CUT_STUDIO_DATA'])==data==data.resolve(strict=True)
        assert stat.S_IMODE(data.lstat().st_mode)==0o700 and data.lstat().st_uid==os.geteuid() and not list(data.iterdir())
    assert callable(getattr(sys,'_cut_msk05_cycle_binding',None));sys._cut_msk05_cycle_binding()


def serve(directory):
    owned('--serve',directory)
    from seatbelt_loopback_child import reserved_denied
    reserved_denied()
    import server
    assert server.ROOT==ROOT and server.DATA==directory/'data'
    assert server.FFMPEG=='/opt/homebrew/bin/ffmpeg' and server.FFPROBE=='/opt/homebrew/bin/ffprobe'
    for folder in (server.MEDIA,server.PROJECTS,server.EXPORTS):folder.mkdir(mode=0o700)
    with server.LocalServer(('127.0.0.1',0),server.Handler) as app:
        assert 49152<=app.server_port<=65535 and app.server_port not in (8768,18768)
        print('MSK05_CYCLE HTTP ready: '+str(app.server_port),flush=True)
        try:app.serve_forever()
        except KeyboardInterrupt:pass


@contextlib.contextmanager
def endpoint(directory):
    env=dict(os.environ,CUT_STUDIO_DATA=str(directory/'data'))
    with subprocess.Popen([sys.executable,'-I','-S','-B','-c',sys._cut_msk05_cycle_bootstrap_code,'serve',str(directory)],cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=sys.stderr) as proc:
        try:
            os.set_blocking(proc.stdout.fileno(),False);line=b'';deadline=time.monotonic()+12
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                while not line.endswith(b'\n'):
                    assert len(line)<128 and time.monotonic()<deadline and sel.select(max(0,deadline-time.monotonic()))
                    b=os.read(proc.stdout.fileno(),128-len(line));assert b;line+=b
            match=re.fullmatch(rb'MSK05_CYCLE HTTP ready: ([0-9]{1,5})\n',line);assert match
            yield Api(int(match.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2);raise RuntimeError('MSK05_CYCLE server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):assert type(port)is int and 49152<=port<=65535 and port not in (8768,18768);self.port=port
    def call(self,method,route,status,body=None,name=None):
        posts={'/api/assets':'upload','/api/mask-track':'maskTrack','/api/save':'save'}
        assert (method=='POST' and route in posts) or (method=='GET' and (route=='/api/health' or route in ('/api/project/'+PRIOR,'/api/project/'+TARGET)))
        assert status in (200,201,400)
        headers={'X-Cut-Studio':'local'}
        if method=='POST':
            if name is None:
                assert route!='/api/assets' and type(body)is dict
                body=json.dumps(body,separators=(',',':')).encode();headers['Content-Type']='application/json'
            else:
                assert route=='/api/assets' and name in (n+'.mp4' for n in CASES) and type(body)is bytes
                headers.update({'Content-Type':'application/octet-stream','X-Filename':name})
            assert 0<len(body)<=CAP
        else:assert body is None and name is None
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=36)) as c:
            c.request(method,route,body=body,headers=headers)
            with c.getresponse() as resp:
                raw=resp.read(CAP+1);assert len(raw)<=CAP
                if resp.status!=status:
                    kind=posts.get(route,'health' if route=='/api/health' else 'reopen')
                    print('MSK05_CYCLE HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':resp.status}),flush=True);raise AssertionError('HTTP mismatch')
                assert resp.getheader('Content-Type','').startswith('application/json');return json.loads(raw)
    def get(self,route):return self.call('GET',route,200)
    def post(self,route,body,status=200,name=None):return self.call('POST',route,status,body,name)


def inventory(data):
    out={};total=0
    for p in sorted(data.rglob('*')):
        s=p.lstat();assert s.st_uid==os.geteuid() and not s.st_mode&0o077 and len(out)<48
        key=str(p.relative_to(data))
        if stat.S_ISDIR(s.st_mode):out[key]=('dir',stat.S_IMODE(s.st_mode))
        else:
            assert stat.S_ISREG(s.st_mode) and s.st_nlink==1 and 0<s.st_size<=CAP;total+=s.st_size;assert total<=8*CAP
            out[key]=('file',s.st_size,sha(p.read_bytes()))
    return out


def pose(case,i):
    assert case in CASES and type(i)is int and 0<=i<N
    return POSES[i] if case=='clean' else (i,i,0,1)


def author(case):
    # Same predeclared independent pixel trajectories as the approved pure
    # tests; no tracker imports or generated candidate selection.
    import math,random
    assert case in CASES
    rng=random.Random(314);noise=[rng.randrange(256) for _ in range(AREA)]
    texture=bytes(round(.5*noise[y*W+x]+.125*sum(noise[max(0,min(H-1,y+j))*W+max(0,min(W-1,x+k))] for k,j in ((1,0),(-1,0),(0,1),(0,-1)))) for y in range(H) for x in range(W))
    frames=[]
    for i in range(N):
        dx,dy,angle,scale=pose(case,i);c=math.cos(math.radians(angle));s=math.sin(math.radians(angle));out=bytearray()
        for y in range(H):
            for x in range(W):
                u=x-CX-dx;v=y-CY-dy;qx=CX+(c*u+s*v)/scale;qy=CY+(-s*u+c*v)/scale
                if not 0<=qx<W-1 or not 0<=qy<H-1:value=91
                else:
                    a,b=int(qx),int(qy);f,g=qx-a,qy-b;k=b*W+a
                    value=round((texture[k]*(1-f)+texture[k+1]*f)*(1-g)+(texture[k+W]*(1-f)+texture[k+W+1]*f)*g)
                if case=='contrast' and i==2:value=round(128+(value-128)*.22)
                out.append(value)
        frames.append(bytes(out))
    return frames


def encode_command(path,case):
    assert case in CASES and path.is_absolute() and path.name==case+'.mp4'
    return [FF,'-v','error','-nostdin','-protocol_whitelist','file,pipe','-f','rawvideo','-pixel_format','yuvj420p',
      '-video_size','128x96','-framerate','6','-i','pipe:0','-frames:v','5','-an','-c:v','libx264','-preset','ultrafast','-qp','0',
      '-threads','1','-pix_fmt','yuvj420p','-color_range','pc','-bf','0','-g','1','-video_track_timescale','600','-fs',str(CAP),'-n',str(path)]


def verify_decode(decoded,frames):
    expected=b''.join(frames);assert type(decoded)is bytes and len(decoded)==len(expected)==N*AREA
    assert all(abs(a-b)<=1 for a,b in zip(decoded,expected,strict=True))


def encode(directory,case,frames):
    path=directory/(case+'.mp4');assert not path.exists()
    chroma=bytes((128,))*(AREA//2);raw=b''.join(f+chroma for f in frames);assert len(raw)==N*AREA*3//2
    subprocess.run(encode_command(path,case),input=raw,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=12,check=True)
    st=path.lstat();assert stat.S_ISREG(st.st_mode) and st.st_uid==os.geteuid() and st.st_nlink==1 and not st.st_mode&0o077 and 0<st.st_size<=CAP
    prefix=[FP,'-v','error','-f','mov','-protocol_whitelist','file','-enable_drefs','0','-use_absolute_path','0']
    info=subprocess.run([*prefix,'-show_streams','-of','json',str(path)],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL,timeout=5,check=True).stdout
    assert 0<len(info)<=65536;stream,=json.loads(info)['streams']
    assert (stream['codec_type'],stream['codec_name'],stream['width'],stream['height'],stream['avg_frame_rate'],stream['r_frame_rate'],stream['time_base'],stream['start_pts'],stream['duration_ts'],stream['nb_frames'])==('video','h264',W,H,'6/1','6/1','1/600',0,500,'5')
    packets=subprocess.run([*prefix,'-read_intervals','%+#6','-select_streams','v:0','-show_entries','packet=pts,duration','-of','csv=p=0',str(path)],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL,timeout=5,check=True).stdout
    assert len(packets)<=4096 and [tuple(map(int,row.split(b','))) for row in packets.splitlines()]==[(100*i,100) for i in range(N)]
    decoded=subprocess.run([FF,'-v','error','-nostdin','-threads','1','-f','mov','-protocol_whitelist','file','-enable_drefs','0','-use_absolute_path','0','-i',str(path),'-an','-frames:v','6','-pix_fmt','gray','-f','rawvideo','pipe:1'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL,timeout=8,check=True).stdout
    verify_decode(decoded,frames);return path


def request(aid,mode):
    assert ID.fullmatch(aid) and mode in ('multiPatchCycle','multiPatchSimilarity')
    return {'assetId':aid,'sourceIn':0,'duration':D,'maskShape':'ellipse','maskX':.5,'maskY':.5,'maskWidth':MW,'maskHeight':MH,'mode':mode}


def verify_pose(result,case):
    import math
    assert type(result)is dict and result.keys()=={'keys','similarity'} and len(result['keys'])==len(result['similarity'])==N
    for i,(key,row) in enumerate(zip(result['keys'],result['similarity'],strict=True)):
        assert type(key)is dict and key.keys()=={'t','x','y','ease'} and key['ease']=='linear'
        assert type(row)is dict and row.keys()=={'t','angle','scale'}
        assert all(type(v) in (int,float) and math.isfinite(v) for v in (key['t'],key['x'],key['y'],row['t'],row['angle'],row['scale']))
        assert key['t']==row['t']==round(i/(FPS*D),8)
        dx,dy,angle,scale=pose(case,i)
        assert abs(key['x']-(CX+.5+dx)/W)<=1.7/W and abs(key['y']-(CY+.5+dy)/H)<=1.7/H
        assert abs(row['angle']-angle)<=4 and abs(row['scale']-scale)<=.08


def project(aid,ident,keys=None):
    assert ID.fullmatch(aid) and ident in (PRIOR,TARGET)
    c={'id':'video-cut','trackId':'v1','kind':'video','assetId':aid,'start':0,'sourceIn':0,'duration':D,
       'maskShape':'ellipse','maskX':.5,'maskY':.5,'maskWidth':MW,'maskHeight':MH}
    if keys is not None:c.update(maskKeys=keys['keys'],maskSimilarity=keys['similarity'])
    return {'id':ident,'version':1,'name':'Fixed cycle project','width':1280,'height':720,'fps':24,'tracks':[{'id':'v1','type':'visual'}],'assets':[{'id':aid}],'clips':[c]}


def verify_project(p,aid,expected):
    assert p['id']==TARGET and (p['width'],p['height'],p['fps'])==(1280,720,24) and len(p['clips'])==len(p['assets'])==len(p['tracks'])==1
    c=p['clips'][0];assert (c['assetId'],c['start'],c['sourceIn'],c['duration'])==(aid,0,0,D)
    assert c['maskShape']=='ellipse' and (c['maskX'],c['maskY'],c['maskWidth'],c['maskHeight'])==(.5,.5,MW,MH)
    assert c['maskKeys']==expected['keys'] and c['maskSimilarity']==expected['similarity']


def fixture(directory):
    owned('--fixture',directory)
    import socket
    from seatbelt_loopback_child import reserved_denied
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0));listener.listen();listener.settimeout(2)
        assert 49152<=listener.getsockname()[1]<=65535
        with socket.create_connection(listener.getsockname(),timeout=2) as tx:
            rx,_=listener.accept()
            with rx:tx.sendall(b'qa');assert rx.recv(2)==b'qa'
    reserved_denied();subprocess.run([sys.executable,'-I','-S','-B','-c',sys._cut_msk05_cycle_bootstrap_code,'control'],check=True,timeout=4,stdin=subprocess.DEVNULL)
    stage('policy')
    data=directory/'data';data.mkdir(mode=0o700)
    files={case:encode(directory,case,author(case)) for case in CASES};original={case:sha(path.read_bytes()) for case,path in files.items()}
    stage('author')
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True;stage('server')
        assets={case:api.post('/api/assets',path.read_bytes(),201,case+'.mp4')['asset'] for case,path in files.items()}
        ids={case:a['id'] for case,a in assets.items()};assert len(set(ids.values()))==2 and all(ID.fullmatch(aid) and aid not in (PRIOR,TARGET) for aid in ids.values())
        registered={case:data/'media'/(aid+'.mp4') for case,aid in ids.items()}
        for case,a in assets.items():
            assert a['type']=='video' and a['hasAudio'] is False and (a['width'],a['height'])==(W,H) and .75<=a['duration']<=.85
            assert sha(registered[case].read_bytes())==original[case]
        prior=api.post('/api/save',project(ids['clean'],PRIOR))['project'];assert prior['id']==PRIOR
        baseline=inventory(data);stage('imports')
        clean=api.post('/api/mask-track',request(ids['clean'],'multiPatchCycle'));verify_pose(clean,'clean');assert inventory(data)==baseline
        stage('cleanCycle')
        legacy=api.post('/api/mask-track',request(ids['contrast'],'multiPatchSimilarity'));verify_pose(legacy,'contrast');assert inventory(data)==baseline
        stage('contrastLegacy')
        refused=api.post('/api/mask-track',request(ids['contrast'],'multiPatchCycle'),400)
        assert refused=={'error':'앞뒤 프레임의 왕복 추적이 일치하지 않아 마스크를 변경하지 않았어요.','trackingFailure':{'sample':2,'reason':'cycleInconsistent','sampleRate':6}} and inventory(data)==baseline
        stage('contrastCycle')
        for change in ({'duration':4},{'sourceIn':-.01},{'sourceIn':.5,'duration':.67},{'sourceIn':True},{'duration':True}):
            bad=api.post('/api/mask-track',{**request(ids['clean'],'multiPatchCycle'),**change},400)
            assert bad=={'error':'왕복 검증 추적은 0.67~3초의 사각형·타원 영상 마스크에서 사용할 수 있어요.'} and inventory(data)==baseline
        stage('spanRefusals')
        chosen=api.post('/api/save',project(ids['clean'],TARGET,clean))['project'];verify_project(chosen,ids['clean'],clean)
        final=inventory(data);key='projects/'+TARGET+'.cutstudio.json'
        assert set(final)==set(baseline)|{key} and all(final[k]==v for k,v in baseline.items())
        reopened=api.get('/api/project/'+TARGET)['project'];assert reopened==chosen;verify_project(reopened,ids['clean'],clean)
        assert api.get('/api/project/'+PRIOR)['project']==prior and inventory(data)==final
        assert all(sha(registered[c].read_bytes())==sha(files[c].read_bytes())==original[c] for c in CASES)
        stage('saveReopen')
    assert inventory(data)==final and all(sha(files[c].read_bytes())==original[c] for c in CASES)
    stage('cleanup');stage('accepted')
    proof={'syntheticSources':2,'decodedFrames':10,'cleanCycleSamples':5,'contrastLegacySamples':5,
          'cleanAndLegacyPoseWithinTolerance':True,'sampleIntervalsExact':True,'contrastCycleRefusedSample':2,
          'cycleRefusalNoKeys':True,'invalidSpanRefusals':5,'spanRefusalsNoKeys':True,'nativeSaveReopenExact':True,
          'inputAndPriorProjectUnchanged':True,'kernelLoopbackVerified':True,'ownedServerCleanup':True,
          'realCameraVerified':False,'browserVerified':False,'renderVerified':False,'mcpVerified':False,'qaCompleted':False}
    print('MSK05_CYCLE HTTP proof: '+json.dumps(proof,sort_keys=True),flush=True)

if __name__=='__main__':
    assert len(sys.argv)==3
    if sys.argv[1]=='--serve':serve(Path(sys.argv[2]))
    else:assert sys.argv[1]=='--fixture';fixture(Path(sys.argv[2]))
