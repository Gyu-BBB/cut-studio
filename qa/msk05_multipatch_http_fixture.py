"""Owned synthetic HTTP acceptance. Fixed paths/routes, no user media or browser."""
import contextlib,hashlib,http.client,json,math,os,random,re,selectors,signal,stat,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];HERE=ROOT/'qa'
OPT='CUT_MSK05_MULTIPATCH_HTTP'
FF='/opt/homebrew/bin/ffmpeg';FP='/opt/homebrew/bin/ffprobe'
W,H=192,144;N=6;FPS=6;AREA=W*H;CX,CY=(W-1)/2,(H-1)/2
MASK_W,MASK_H=.50,.55
CAP=1024*1024
PREFIX='MSK05_MULTIPATCH HTTP stage: '
READY='MSK05_MULTIPATCH HTTP ready: '
PROOF='MSK05_MULTIPATCH HTTP proof: '
MATCH='MSK05_MULTIPATCH HTTP mismatch: '
OBS='MSK05_MULTIPATCH HTTP observation: '
SUMMARY='MSK05_MULTIPATCH HTTP comparison: '
CASES=('translation','partial','complete')
PID='e'*32
TRACK_REASONS=frozenset(('weakSeed','weakMatch','ambiguous','seedResolution','seedBoundary','analysisBudget'))
TRACK_ERRORS={
    '자동 추적은 0.5~8초 영상 구간에서 사용할 수 있어요.':'legacyDuration',
    '추적할 영상 프레임을 읽지 못했어요.':'legacyDecode',
    '영상 가장자리에서는 자동 추적을 시작할 수 없어요.':'legacyBoundary',
    '다중 영역 추적 근거가 부족해 마스크를 변경하지 않았어요.':'multiDecodeOrInput',
    '다중 영역 추적은 0.67~6초의 사각형·타원 영상 마스크에서 사용할 수 있어요.':'multiInvalid',
    '다른 다중 영역 추적이 진행 중이에요. 완료 후 다시 시도하세요.':'multiBusy',
}
def unique(pairs):
    value={}
    for k,v in pairs:
        if k in value:raise ValueError('duplicate')
        value[k]=v
    return value
def track_refusal(raw):
    # Never expose arbitrary HTTP body, error strings, asset IDs or keys.
    # Only exact pinned product response shapes and finite reason categories.
    unknown={'kind':'unclassified','reason':None,'sample':None,'noKeys':False}
    if len(raw)>4096:return unknown
    try:value=json.loads(raw,object_pairs_hook=unique)
    except (ValueError,TypeError):return unknown
    if type(value) is not dict or type(value.get('error')) is not str:return unknown
    if set(value)=={'error'}:
        return {'kind':'errorOnly','reason':TRACK_ERRORS.get(value['error'],'otherError'),'sample':None,'noKeys':True}
    if set(value)!={'error','trackingFailure'} or type(value['trackingFailure']) is not dict:return unknown
    d=value['trackingFailure'];sample=d.get('sample');reason=d.get('reason')
    if type(reason) is not str or reason not in TRACK_REASONS:return unknown
    if sample is None:
        if set(d)!={'phase','reason','sample'} or d['phase']!='preflight' or reason not in ('seedResolution','seedBoundary','analysisBudget'):return unknown
    elif (type(sample) is not int or not 0<=sample<N or set(d)!={'sampleRate','reason','sample'}
          or type(d['sampleRate']) is not int or d['sampleRate']!=FPS or reason not in ('weakSeed','weakMatch','ambiguous','analysisBudget')):return unknown
    return {'kind':'trackingFailure','reason':reason,'sample':sample,'noKeys':True}
def need(v):
    if not v:raise RuntimeError('fixed fixture refused')
def stage(name):print(PREFIX+name,flush=True)
def sha(b):return hashlib.sha256(b).hexdigest()
def owned(mode,directory):
    need(mode in ('--fixture','--compare','--serve') and ROOT.parent==Path('/private/tmp') and ROOT.resolve(strict=True)==ROOT)
    need(sys.platform=='darwin' and os.uname().machine=='arm64')
    need(all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY')))
    need(directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True) and directory.parent==Path('/private/tmp') and directory.name.startswith('msk05-multipatch-http-owned-'))
    st=directory.lstat();need(stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid() and stat.S_IMODE(st.st_mode)==0o700)
    need(all(os.environ.get(k)==str(directory) for k in ('TMPDIR','TMP','TEMP')) and Path(os.environ['HOME'])==directory/'home')
    need(Path(sys.executable).resolve(strict=True)==Path('/opt/homebrew/bin/python3').resolve(strict=True))
    if mode in ('--fixture','--compare'):need(os.getpid()==os.getsid(0)==os.getpgrp() and 'CUT_STUDIO_DATA' not in os.environ)
    else:
        need(os.getpid()!=os.getsid(0) and os.getsid(0)==os.getpgrp())
        data=directory/'data';ds=data.lstat()
        need(Path(os.environ['CUT_STUDIO_DATA'])==data==data.resolve(strict=True) and stat.S_ISDIR(ds.st_mode) and stat.S_IMODE(ds.st_mode)==0o700 and ds.st_uid==os.geteuid() and not list(data.iterdir()))
    sys.path[:0]=[str(ROOT),str(HERE)]
def serve(directory):
    owned('--serve',directory)
    from seatbelt_loopback_child import reserved_denied
    reserved_denied()
    import server
    need(server.ROOT==ROOT and server.DATA==directory/'data' and server.FFMPEG==FF and server.FFPROBE==FP)
    for p in (server.MEDIA,server.PROJECTS,server.EXPORTS):p.mkdir(mode=0o700)
    with server.LocalServer(('127.0.0.1',0),server.Handler) as app:
        need(49152<=app.server_port<=65535 and app.server_port!=8768)
        print(READY+str(app.server_port),flush=True)
        try:app.serve_forever()
        except KeyboardInterrupt:pass
@contextlib.contextmanager
def endpoint(directory):
    env=dict(os.environ,CUT_STUDIO_DATA=str(directory/'data'))
    with subprocess.Popen([sys.executable,'-I','-B',str(__file__),'--serve',str(directory)],cwd=ROOT,env=env,
                          stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=sys.stderr) as proc:
        try:
            os.set_blocking(proc.stdout.fileno(),False);line=b'';deadline=time.monotonic()+12
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                while not line.endswith(b'\n'):
                    need(len(line)<128 and time.monotonic()<deadline and sel.select(max(0,deadline-time.monotonic())))
                    block=os.read(proc.stdout.fileno(),128-len(line));need(block);line+=block
            match=re.fullmatch(re.escape(READY.encode())+rb'([0-9]{1,5})\n',line);need(match);yield Api(int(match.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2);raise RuntimeError('owned server cleanup timeout') from None
            need(proc.returncode==0)
class Api:
    def __init__(self,port):
        need(type(port) is int and 49152<=port<=65535 and port!=8768);self.port=port
    def call(self,method,route,status,body=None,*,case=None,observe=False):
        need(not observe or (method=='POST' and route=='/api/mask-track' and status in (200,400)))
        need(route in ('/api/health','/api/assets','/api/mask-track','/api/save','/api/project/'+PID))
        need(method==('GET' if route in ('/api/health','/api/project/'+PID) else 'POST'))
        headers={'X-Cut-Studio':'local'}
        if route=='/api/assets':
            need(type(body) is bytes and 0<len(body)<=CAP and case in CASES)
            headers.update({'Content-Type':'application/octet-stream','X-Filename':case+'.mp4'})
        elif method=='POST':
            need(type(body) is dict and case is None)
            body=json.dumps(body,separators=(',',':')).encode();need(len(body)<=CAP)
            headers['Content-Type']='application/json'
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=36)) as c:
            c.request(method,route,body=body,headers=headers)
            with c.getresponse() as resp:
                raw=resp.read(CAP+1);need(len(raw)<=CAP)
                if observe:return resp.status,resp.getheader('Content-Type','').startswith('application/json'),raw
                if resp.status!=status:
                    label=route.rsplit('/',1)[-1] if route!='/api/project/'+PID else 'project'
                    evidence={'route':label,'expected':status,'actual':resp.status}
                    if label=='mask-track' and resp.status==400 and resp.getheader('Content-Type','').startswith('application/json'):
                        evidence['refusal']=track_refusal(raw)
                    print(MATCH+json.dumps(evidence),flush=True)
                    raise RuntimeError('HTTP mismatch')
                need(resp.getheader('Content-Type','').startswith('application/json'));return json.loads(raw)
    def get(self,route):return self.call('GET',route,200)
    def post(self,route,body,status=200,*,case=None):return self.call('POST',route,status,body,case=case)
def pose(case,i):
    need(case in CASES and type(i) is int and 0<=i<N)
    if case=='translation':return 2.*i,1.*i,0.,1.
    return 1.25*i,.75*i,1.2*i,1.+.022*i
def author(case):
    # Independent source image (no tracker import or read). A fixed
    # textured ellipse on flat unrelated background. Inverse transform
    # drives known ground-truth pose, then an independent synthetic screen
    # obscures a portion or all of the target at known sample times.
    need(case in CASES)
    rng=random.Random(701 if case=='translation' else 991)
    random_field=[rng.randrange(32,224) for _ in range(AREA)]
    texture=[]
    for y in range(H):
        for x in range(W):
            k=y*W+x
            horiz=random_field[y*W+min(W-1,x+1)];vertical=random_field[min(H-1,y+1)*W+x]
            texture.append(round(.70*random_field[k]+.15*horiz+.15*vertical))
    frames=[]
    for i in range(N):
        dx,dy,angle,scale=pose(case,i);co=math.cos(math.radians(angle));si=math.sin(math.radians(angle));out=bytearray()
        for y in range(H):
            for x in range(W):
                px=x-CX-dx;py=y-CY-dy
                ux=(co*px+si*py)/scale;uy=(-si*px+co*py)/scale
                if (ux/49)**2+(uy/41)**2>=1:value=90
                else:
                    sx=CX+ux;sy=CY+uy;u=int(sx);v=int(sy);f=sx-u;g=sy-v;k=v*W+u
                    value=round((texture[k]*(1-f)+texture[k+1]*f)*(1-g)+(texture[k+W]*(1-f)+texture[k+W+1]*f)*g)
                if case=='partial' and i>=2 and 4<=px<=30 and -26<=py<=-4:value=119
                if case=='complete' and i>=3:value=119
                out.append(value)
        frames.append(bytes(out))
    return frames
def encode(directory,case,frames):
    path=directory/(case+'.mp4')
    # Generate native full-range luma planes and constant chroma, bounded
    # lossless H.264. No external source; each encoded source is independently
    # decoded to confirm six correctly ordered original luma frames.
    chroma=bytes([128])*(AREA//2);raw=b''.join(f+chroma for f in frames);need(len(raw)==N*AREA*3//2 and not path.exists())
    result=subprocess.run([FF,'-v','error','-nostdin','-protocol_whitelist','file,pipe','-f','rawvideo','-pixel_format','yuvj420p','-video_size',f'{W}x{H}','-framerate',str(FPS),'-i','pipe:0','-an','-c:v','libx264','-preset','ultrafast','-qp','0','-threads','1','-pix_fmt','yuvj420p','-color_range','pc','-movflags','+faststart','-n',str(path)],input=raw,capture_output=True,timeout=12)
    need(result.returncode==0 and path.is_file() and 0<path.stat().st_size<=CAP)
    result=subprocess.run([FP,'-v','error','-protocol_whitelist','file','-show_streams','-show_format','-of','json',str(path)],capture_output=True,timeout=8)
    need(result.returncode==0 and len(result.stdout)<=CAP)
    info=json.loads(result.stdout);streams=info['streams'];need(len(streams)==1);s=streams[0]
    need(s['codec_name']=='h264' and (s['width'],s['height'])==(W,H) and s['avg_frame_rate']=='6/1' and int(s['nb_frames'])==N and float(info['format']['duration'])==1.)
    decoded=subprocess.run([FF,'-v','error','-nostdin','-protocol_whitelist','file','-i',str(path),'-an','-pix_fmt','gray','-f','rawvideo','pipe:1'],capture_output=True,timeout=12)
    expected=b''.join(frames)
    need(decoded.returncode==0 and len(decoded.stdout)==len(expected))
    # Full-range conversion may differ by one quantization step. No temporal
    # resampling, crop or material image transformation accepted.
    errors=[abs(a-b) for a,b in zip(decoded.stdout,expected)];need(max(errors)<=2 and sum(errors)<=len(errors))
    return path.read_bytes()
def inventory(data):
    files={};total=0
    for p in sorted(data.rglob('*')):
        s=p.lstat();need(s.st_uid==os.geteuid() and len(files)<48 and not s.st_mode&0o022)
        k=str(p.relative_to(data))
        if stat.S_ISDIR(s.st_mode):files[k]=('dir',stat.S_IMODE(s.st_mode))
        else:
            need(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and 0<s.st_size<=CAP)
            total+=s.st_size;need(total<=8*CAP);files[k]=('file',s.st_size,sha(p.read_bytes()))
    return files
def check_pose(result,case,*,legacy=False):
    need(set(result)==({'keys'} if legacy else {'keys','similarity'}))
    keys=result['keys'];need(type(keys) is list and len(keys)==N)
    sim=result.get('similarity');need(legacy or type(sim) is list and len(sim)==N)
    for i,k in enumerate(keys):
        dx,dy,angle,scale=pose(case,i)
        need(set(k)=={'t','x','y','ease'} and k['ease']=='linear' and abs(k['t']-i/FPS)<=1e-8)
        # Independent ground truth in normalized source-pixel coordinates.
        tolerance=4.0 if legacy else 2.0
        need(abs(k['x']-(CX+.5+dx)/W)<=tolerance/W and abs(k['y']-(CY+.5+dy)/H)<=tolerance/H)
        if not legacy:
            r=sim[i];need(set(r)=={'t','angle','scale'} and r['t']==k['t'] and abs(r['angle']-angle)<=4 and abs(r['scale']-scale)<=.08)
    if not legacy:need(sim[0]=={'t':0,'angle':0,'scale':1})
    return keys,sim
def project(asset):
    clip={'id':'target','trackId':'visual','kind':'video','assetId':asset['id'],'start':0,'duration':1,'sourceIn':0,
          'maskShape':'rectangle','maskX':.5,'maskY':.5,'maskWidth':MASK_W,'maskHeight':MASK_H}
    return {'id':PID,'version':1,'name':'Synthetic multi-region track','width':720,'height':720,'fps':24,
            'tracks':[{'id':'visual','type':'visual','name':'Picture','muted':False}],
            'assets':[asset],'clips':[clip]}
def request(asset,mode=None):
    d={'assetId':asset['id'],'sourceIn':0,'duration':1,'maskShape':'rectangle','maskX':.5,'maskY':.5,'maskWidth':MASK_W,'maskHeight':MASK_H}
    if mode is not None:d['mode']=mode
    return d
def observe_case(api,data,initial,asset,case,*,legacy=False):
    expected=400 if case=='complete' else 200
    status,is_json,raw=api.call('POST','/api/mask-track',expected,request(asset,None if legacy else 'multiPatchSimilarity'),observe=True)
    result={'expected':expected,'actual':status,'outcome':'unexpectedResponse','refusal':None,'inputsUnchanged':True}
    poses=None
    if status==400 and is_json:
        refusal=track_refusal(raw);result['refusal']=refusal
        result['outcome']='refused' if refusal['noKeys'] else 'unexpectedResponse'
        if case=='complete' and refusal=={'kind':'trackingFailure','reason':'weakMatch','sample':3,'noKeys':True}:
            result['outcome']='expectedRefusal'
    elif status==200 and is_json:
        if case=='complete':result['outcome']='unexpectedAcceptance'
        else:
            try:poses=check_pose(json.loads(raw,object_pairs_hook=unique),case,legacy=legacy)
            except (ValueError,TypeError,KeyError,IndexError,RuntimeError,OverflowError):result['outcome']='poseMismatch'
            else:result['outcome']='poseAccepted'
    # Never continue the experiment after a state change or unverified ownership.
    need(inventory(data)==initial)
    print(OBS+json.dumps(result,sort_keys=True),flush=True)
    return result,poses
def compare(api,data,initial,assets):
    stage('trackLegacy')
    observe_case(api,data,initial,assets['translation'],'translation',legacy=True)
    stage('trackClean')
    observe_case(api,data,initial,assets['translation'],'translation')
    stage('trackPartial')
    _,poses=observe_case(api,data,initial,assets['partial'],'partial')
    stage('refusal')
    observe_case(api,data,initial,assets['complete'],'complete')
    stage('save')
    if poses is None:save='skippedPartialNotVerified'
    else:
        keys,sim=poses;p=project(assets['partial']);p['clips'][0].update(maskKeys=keys,maskSimilarity=sim)
        saved=api.post('/api/save',p)['project'];reopened=api.get('/api/project/'+PID)['project']
        need(saved==reopened and saved['clips'][0]['maskKeys']==keys and saved['clips'][0]['maskSimilarity']==sim)
        state=inventory(data);need({k:state[k] for k in initial}==initial)
        save='verified'
    return {'nativeSaveReopen':save,'syntheticSourceClips':3,'independentlyDecodedFrames':18,
            'inputBytesUnchanged':True,'kernelLoopbackVerified':True,'ownedServerCleanup':True,
            'realCameraVerified':False,'browserVerified':False,'renderVerified':False,
            'mcpVerified':False,'qaCompleted':False,'fullAcceptanceProof':False}
def fixture(directory,*,comparison=False):
    owned('--compare' if comparison else '--fixture',directory)
    from seatbelt_loopback_child import loopback_ok,reserved_denied
    stage('policy');loopback_ok();reserved_denied()
    subprocess.run([sys.executable,'-I','-B',str(HERE/'seatbelt_loopback_child.py'),'--child'],stdin=subprocess.DEVNULL,timeout=4,check=True)
    stage('author');sources={case:encode(directory,case,author(case)) for case in CASES}
    data=directory/'data';data.mkdir(mode=0o700)
    stage('server')
    with endpoint(directory) as api:
        api.get('/api/health');stage('imports');assets={}
        for case in CASES:
            response=api.post('/api/assets',sources[case],201,case=case);asset=response['asset']
            need((asset['type'],asset['width'],asset['height'],asset['duration'],asset['hasAudio'])==('video',W,H,1.,False))
            aid=asset['id'];need(re.fullmatch('[0-9a-f]{32}',aid));need((data/'media'/(aid+'.mp4')).read_bytes()==sources[case])
            assets[case]=asset
        if comparison:
            summary=compare(api,data,inventory(data),assets)
        else:
            stage('trackLegacy');initial=inventory(data)
            check_pose(api.post('/api/mask-track',request(assets['translation'])),'translation',legacy=True)
            need(inventory(data)==initial)
            stage('trackClean')
            check_pose(api.post('/api/mask-track',request(assets['translation'],'multiPatchSimilarity')),'translation')
            need(inventory(data)==initial)
            stage('trackPartial')
            tracked=api.post('/api/mask-track',request(assets['partial'],'multiPatchSimilarity'))
            keys,sim=check_pose(tracked,'partial');need(inventory(data)==initial)
            stage('save')
            p=project(assets['partial']);p['clips'][0].update(maskKeys=keys,maskSimilarity=sim)
            saved=api.post('/api/save',p)['project'];reopened=api.get('/api/project/'+PID)['project']
            need(saved==reopened and saved['clips'][0]['maskKeys']==keys and saved['clips'][0]['maskSimilarity']==sim)
            state=inventory(data);need({k:state[k] for k in initial}==initial)
            stage('refusal')
            refused=api.post('/api/mask-track',request(assets['complete'],'multiPatchSimilarity'),400)
            need(set(refused)=={'error','trackingFailure'} and refused['trackingFailure']=={'sample':3,'reason':'weakMatch','sampleRate':FPS})
            need(inventory(data)==state and api.get('/api/project/'+PID)['project']==reopened)
    stage('cleanup');need(all((directory/(case+'.mp4')).read_bytes()==sources[case] for case in CASES))
    if comparison:
        stage('compared');print(SUMMARY+json.dumps(summary,sort_keys=True),flush=True);return
    stage('accepted')
    print(PROOF+json.dumps({'syntheticSourceClips':3,'independentlyDecodedFrames':18,'legacyTranslationSamples':6,'newTranslationSamples':6,'newPartialOcclusionSimilaritySamples':6,'knownPoseWithinTolerance':True,'sampleIntervalsExact':True,'completeOcclusionRefusedAtSample':3,'noPartialKeysOnRefusal':True,'nativeSaveReopenExact':True,'inputAndPriorProjectUnchanged':True,'kernelLoopbackVerified':True,'ownedServerCleanup':True,'realCameraVerified':False,'browserVerified':False,'renderVerified':False,'mcpVerified':False,'qaCompleted':False},sort_keys=True),flush=True)
if __name__=='__main__':
    need(len(sys.argv)==3)
    mode=sys.argv[1];directory=Path(sys.argv[2])
    if mode=='--serve':serve(directory)
    elif mode=='--fixture':fixture(directory)
    elif mode=='--compare':fixture(directory,comparison=True)
    else:raise RuntimeError('invalid fixed fixture mode')
