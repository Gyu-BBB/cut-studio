"""Held synthetic declared Premiere native draft acceptance."""
import contextlib,hashlib,http.client,json,os,re,selectors,signal,stat,subprocess,sys,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OPT='CUT_STUDIO_QA_GUARDED_PRPROJ_NATIVE_HTTP'
CAP=2*1024*1024
FF="/opt/homebrew/bin/ffmpeg"
FP="/opt/homebrew/bin/ffprobe"
ID=re.compile(r"[0-9a-f]{32}")
FPS=25;W,H=1280,720
COUNTS=(12,18)
SOURCE_NAMES=('fixed-source-a.mp4','fixed-source-b.mov')
PRIOR='a'*32
STEP=254016000000//FPS
ORIGINS=(9876543*STEP,1234567*STEP+17)
ROWS=((1,0,4,2,6),(2,7,10,11,14),(1,10,14,5,9))
PROFILE='cut-studio-premiere-declared-clock-native-draft-v1'
PLAN='cut-studio-premiere-declared-clock-plan-v1'
PREFIX='/api/exchange/premiere-declared-clock/'



def stage(name):print('PRPROJ_NATIVE HTTP stage: '+name,flush=True)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def owned(mode,directory):
    assert mode in ('--fixture','--serve') and ROOT==Path('/private/tmp/cut-prproj-native-http-215')==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('prproj-native-http-owned-')
    s=directory.lstat();assert stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700
    assert all(os.environ.get(k)==str(directory) for k in ('TMPDIR','TMP','TEMP')) and Path(os.environ['HOME'])==directory/'home'
    assert Path(sys.executable).resolve(strict=True)==Path('/opt/homebrew/bin/python3').resolve(strict=True)
    if mode=='--fixture':assert os.getpid()==os.getsid(0)==os.getpgrp() and 'CUT_STUDIO_DATA' not in os.environ
    else:
        assert os.getpid()!=os.getsid(0) and os.getsid(0)==os.getpgrp()
        data=directory/'data';assert Path(os.environ['CUT_STUDIO_DATA'])==data==data.resolve(strict=True)
        assert stat.S_IMODE(data.lstat().st_mode)==0o700 and data.lstat().st_uid==os.geteuid() and not list(data.iterdir())
    assert callable(getattr(sys,'_cut_prproj_binding',None));sys._cut_prproj_binding()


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
        print('PRPROJ_NATIVE HTTP ready: '+str(app.server_port),flush=True)
        try:app.serve_forever()
        except KeyboardInterrupt:pass


@contextlib.contextmanager
def endpoint(directory):
    env=dict(os.environ,CUT_STUDIO_DATA=str(directory/'data'))
    with subprocess.Popen([sys.executable,'-I','-S','-B','-c',sys._cut_prproj_bootstrap_code,'serve',str(directory)],cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=sys.stderr) as proc:
        try:
            os.set_blocking(proc.stdout.fileno(),False);line=b'';deadline=time.monotonic()+12
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                while not line.endswith(b'\n'):
                    assert len(line)<128 and time.monotonic()<deadline and sel.select(max(0,deadline-time.monotonic()))
                    b=os.read(proc.stdout.fileno(),128-len(line));assert b;line+=b
            match=re.fullmatch(rb'PRPROJ_NATIVE HTTP ready: ([0-9]{1,5})\n',line);assert match
            yield Api(int(match.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2);raise RuntimeError('PRPROJ_NATIVE server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):assert type(port)is int and 1024<port<=65535 and port not in (8768,18768);self.port=port
    def call(self,method,route,status,body=None,name=None):
        posts={PREFIX+'native-draft-describe':'describe',PREFIX+'preview':'plan',PREFIX+'native-draft-preview':'preview',PREFIX+'native-draft-confirm':'confirm','/api/assets':'upload','/api/save':'save'}
        assert (method=='POST' and route in posts) or (method=='GET' and (route=='/api/health' or re.fullmatch(r'/api/project/[0-9a-f]{32}',route)))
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
                    kind=posts.get(route,'health' if route=='/api/health' else 'reopen')
                    print('PRPROJ_NATIVE HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':resp.status}),flush=True);raise AssertionError('HTTP mismatch')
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


def luma(index,n):
    assert index in (0,1) and type(n)is int and 0<=n<COUNTS[index]
    return (25+7*n) if index==0 else (125+6*n)

def authored_gray(index):return b''.join(bytes((luma(index,n),))*256 for n in range(COUNTS[index]))

def encode_command(raw,output,index):
    assert index in (0,1) and raw.name==f'source-{index}.gray' and output.name==SOURCE_NAMES[index] and raw.parent==output.parent
    return [FF,'-v','error','-nostdin','-f','rawvideo','-pixel_format','gray','-video_size','16x16','-framerate','25','-i',str(raw),
            '-vf','scale=1280:720:flags=neighbor,setsar=1','-frames:v',str(COUNTS[index]),'-an','-c:v','libx264','-threads','1','-filter_threads','1','-preset','ultrafast','-pix_fmt','yuv420p','-bf','0','-g','1','-video_track_timescale','25000','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-fs',str(CAP),'-n',str(output)]

def inspect_source(path,index):
    # Independent FFprobe and source decode, not product registration or
    # mlt_elementary_import helper. Explicit MOV demuxer, local file only.
    assert index in (0,1) and path.suffix==Path(SOURCE_NAMES[index]).suffix and path.is_absolute()
    prefix=[FP,'-v','error','-f','mov','-protocol_whitelist','file','-enable_drefs','0','-use_absolute_path','0']
    info=subprocess.run([*prefix,'-show_streams','-of','json',str(path)],timeout=5,check=True,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE).stdout
    assert 0<len(info)<=65536;stream,=json.loads(info)['streams'];count=COUNTS[index]
    assert (stream['codec_type'],stream['codec_name'],stream['width'],stream['height'],stream['avg_frame_rate'],stream['r_frame_rate'],stream['time_base'],stream['start_pts'],stream['duration_ts'],stream['nb_frames'])==('video','h264',W,H,'25/1','25/1','1/25000',0,count*1000,str(count))
    raw=subprocess.run([*prefix,'-read_intervals',f'%+#{count+1}','-select_streams','v:0','-show_entries','packet=pts,duration','-of','csv=p=0',str(path)],timeout=5,check=True,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE).stdout
    assert stream.get('sample_aspect_ratio')=='1:1' and stream.get('field_order')=='progressive'
    assert len(raw)<=4096 and [tuple(map(int,x.split(b','))) for x in raw.splitlines()]==[(n*1000,1000) for n in range(count)]
    decoded=subprocess.run([FF,'-v','error','-nostdin','-threads','1','-f','mov','-protocol_whitelist','file','-enable_drefs','0','-use_absolute_path','0','-i',str(path),'-an','-filter_threads','1','-vf','scale=16:16:flags=neighbor,format=gray','-frames:v',str(count+1),'-fps_mode','passthrough','-pix_fmt','gray','-f','rawvideo','pipe:1'],timeout=8,check=True,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE).stdout
    verify_decoded(decoded,index)

def verify_decoded(decoded,index):
    assert len(decoded)==COUNTS[index]*256
    for n in range(COUNTS[index]):
        frame=decoded[n*256:(n+1)*256];want=luma(index,n)
        assert all(abs(pixel-want)<=3 for pixel in frame)


def make_source(directory,index):
    raw=directory/f'source-{index}.gray';output=directory/SOURCE_NAMES[index]
    with raw.open('xb') as dest:dest.write(authored_gray(index))
    subprocess.run(encode_command(raw,output,index),timeout=12,check=True,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL)
    st=output.lstat();assert stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_uid==os.geteuid() and not st.st_mode&0o077 and 0<st.st_size<=CAP
    inspect_source(output,index);return raw,output


def project_xml(revision,*,unsupported=False):
    """Independent literal synthetic revision 38/45 graph; no original Adobe claim."""
    assert revision in (38,45)
    uid=lambda n:f'00000000-0000-4000-8000-{n:012x}'
    r=['<?xml version="1.0" encoding="UTF-8"?>','<PremiereData Version="3">','<Project ObjectRef="1"/>',
       f'<Project ObjectID="1" ClassID="62ad66dd-0dcd-42da-a660-6d8fbde94876" Version="{revision}"/>',
       f'<Sequence ObjectUID="{uid(1)}"><TrackGroups><TrackGroup Index="0"><Second ObjectRef="2"/></TrackGroup></TrackGroups></Sequence>',
       f'<VideoTrackGroup ObjectID="2"><TrackGroup><FrameRate>{STEP}</FrameRate><Tracks><Track Index="0" ObjectURef="{uid(2)}"/></Tracks></TrackGroup></VideoTrackGroup>',
       f'<VideoClipTrack ObjectUID="{uid(2)}"><ClipTrack><Track><Index>0</Index></Track><ClipItems><TrackItems>'+''.join(f'<TrackItem Index="{i}" ObjectRef="{10+i}"/>' for i in range(len(ROWS)))+'</TrackItems></ClipItems></ClipTrack></VideoClipTrack>']
    for i,(oid,a,b,c,d) in enumerate(ROWS):
        start='' if revision==45 and a==0 else f'<Start>{a*STEP}</Start>'
        r.extend([f'<VideoClipTrackItem ObjectID="{10+i}"><ClipTrackItem Version="8"><TrackItem Version="{4 if revision==45 else 3}">{start}<End>{b*STEP}</End></TrackItem><SubClip ObjectRef="{20+i}"/></ClipTrackItem></VideoClipTrackItem>',
                  f'<SubClip ObjectID="{20+i}"><Clip ObjectRef="{30+i}"/><MasterClip ObjectURef="{uid(10+oid)}"/></SubClip>',
                  f'<VideoClip ObjectID="{30+i}"><Clip Version="18"><Source ObjectRef="{40+oid}"/><InPoint>{ORIGINS[oid-1]+c*STEP}</InPoint><OutPoint>{ORIGINS[oid-1]+d*STEP}</OutPoint><PlaybackSpeed>{2 if unsupported and i==0 else 1}</PlaybackSpeed></Clip><AdjustmentLayer>false</AdjustmentLayer></VideoClip>'])
    for oid in (1,2):
        r.extend([f'<MasterClip ObjectUID="{uid(10+oid)}"><IsAdjustmentLayer>false</IsAdjustmentLayer></MasterClip>',
                  f'<VideoMediaSource ObjectID="{40+oid}"><MediaSource><Media ObjectURef="{uid(20+oid)}"/></MediaSource></VideoMediaSource>',
                  f'<Media ObjectUID="{uid(20+oid)}"><FilePath>/never-resolve/synthetic-unrelated-{oid}.mov</FilePath></Media>'])
    return ''.join(r+['</PremiereData>']).encode()

def envelope(raw,profile=PROFILE):
    import base64
    return {'profile':profile,'projectBase64':base64.b64encode(raw).decode('ascii'),'projectSha256':sha(raw)}

def declarations():
    return [{'mediaObjectOrdinal':i+1,'originTicks':str(o),'frameCount':COUNTS[i],'rateNumerator':FPS,'rateDenominator':1} for i,o in enumerate(ORIGINS)]

def expected_rows():
    return [{'mediaObjectOrdinal':oid,'startFrame':a,'endFrameExclusive':b,'declaredSourceInFrame':c,'declaredSourceOutFrameExclusive':d}
            for oid,a,b,c,d in ROWS]

def inspect_plan(plan,revision):
    assert plan['profile']==PLAN and plan['projectRevision']==revision and plan['fps']==FPS and plan['mediaObjectCount']==2 and plan['cutCount']==3
    assert plan['cuts']==expected_rows() and re.fullmatch('[0-9a-f]{64}',plan['planDigest'])
    assert plan['sourcePathsIgnored'] is True and plan['sourceIdentityVerified'] is False and plan['nativeImportSupported'] is False and plan['projectModified'] is False

def inspect_draft(result,request,expected,*,project=False):
    assert result['profile']==PROFILE and result['planDigest']==request['planDigest'] and re.fullmatch('[0-9a-f]{64}',result['confirmationDigest'])
    assert (result['width'],result['height'],result['fps'])==(W,H,FPS) and result['cuts']==expected_rows() and result['sources']==expected
    assert result['selectedRegistryBytesAndClockVerified'] is True and result['sourceOriginsAndAssociationOperatorDeclared'] is True
    assert result['originalAdobeSourceIdentityVerified'] is False and result['hostVerified'] is False and result['projectSaved'] is False
    assert ('project' in result)==project

def inspect_project(project,ids):
    assert (project['width'],project['height'],project['fps'])==(W,H,FPS) and len(project['tracks'])==1 and project['tracks'][0]['type']=='visual'
    assert {a['id'] for a in project['assets']}==set(ids) and len(project['assets'])==len(ids) and len(project['clips'])==3
    for i,(c,row) in enumerate(zip(project['clips'],ROWS,strict=True),1):
        oid,a,b,src,_=row
        assert (c['id'],c['kind'],c['trackId'],c['assetId'],c['start'],c['sourceIn'],c['duration'],c['volume'])==(f'picture-{i}','video','v1',ids[oid-1],a/FPS,src/FPS,(b-a)/FPS,0)

def fixture(directory):
    owned('--fixture',directory)
    import copy,socket,gzip
    from seatbelt_loopback_child import reserved_denied
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0));listener.listen();listener.settimeout(2);assert listener.getsockname()[1] not in (8768,18768)
        with socket.create_connection(listener.getsockname(),timeout=2) as tx:
            rx,_=listener.accept()
            with rx:tx.sendall(b'qa');assert rx.recv(2)==b'qa'
    reserved_denied();subprocess.run([sys.executable,'-I','-S','-B','-c',sys._cut_prproj_bootstrap_code,'control'],check=True,timeout=4,stdin=subprocess.DEVNULL)
    stage('policy')
    data=directory/'data';data.mkdir(mode=0o700)
    files=[make_source(directory,i) for i in range(2)]
    all_inputs={p:sha(p.read_bytes()) for pair in files for p in pair}
    # Both payloads are fixed independent XML, not borrowed projects. Include gzip.
    raws=[project_xml(38),gzip.compress(project_xml(45),mtime=0)]
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True;stage('server')
        assets=[api.post('/api/assets',p.read_bytes(),201,SOURCE_NAMES[i])['asset'] for i,(_,p) in enumerate(files)]
        ids=tuple(a['id'] for a in assets);assert len(set(ids))==2 and all(ID.fullmatch(aid) and aid!=PRIOR for aid in ids)
        registered=[data/'media'/(aid+Path(SOURCE_NAMES[i]).suffix) for i,aid in enumerate(ids)]
        expected=[]
        for i,asset in enumerate(assets):
            assert asset['type']=='video' and asset['hasAudio'] is False and (asset['width'],asset['height'])==(W,H)
            raw=registered[i].read_bytes();assert raw==files[i][1].read_bytes()
            expected.append({'mediaObjectOrdinal':i+1,'assetId':ids[i],'metadataSha256':sha((data/'media'/(ids[i]+'.json')).read_bytes()),
                             'sourceSha256':sha(raw),'byteCount':len(raw),'frameCount':COUNTS[i]})
        prior={'id':PRIOR,'version':1,'name':'Fixed prior project','width':W,'height':H,'fps':FPS,'tracks':[{'id':'v1','type':'visual'}],
               'assets':[{'id':ids[0]}],'clips':[{'id':'prior-cut','trackId':'v1','kind':'video','assetId':ids[0],'start':0,'sourceIn':0,'duration':1/FPS}]}
        prior_saved=api.post('/api/save',prior)['project'];assert prior_saved['id']==PRIOR
        baseline=inventory(data);stage('upload')
        plans=[]
        for revision,raw in zip((38,45),raws,strict=True):
            description=api.post(PREFIX+'native-draft-describe',envelope(raw))
            assert description['projectSha256']==sha(raw) and description['projectRevision']==revision and description['fps']==FPS and description['mediaObjectCount']==2 and description['cutCount']==3
            assert description['mediaOpened'] is False and description['hostVerified'] is False and description['projectSaved'] is False
            assert description['sources']==[{'mediaObjectOrdinal':oid,'minDeclaredSourceInTicks':str(ORIGINS[oid-1]+min(c for n,_,_,c,_ in ROWS if n==oid)*STEP),
                  'maxDeclaredSourceOutTicks':str(ORIGINS[oid-1]+max(d for n,_,_,_,d in ROWS if n==oid)*STEP)} for oid in (1,2)]
            decl=envelope(raw,PLAN)|{'sourceClocks':declarations()}
            plan=api.post(PREFIX+'preview',decl);inspect_plan(plan,revision)
            request={'profile':PROFILE,'declaredPlan':decl,'planDigest':plan['planDigest'],'width':W,'height':H,'mapping':[{'mediaObjectOrdinal':i+1,'assetId':aid} for i,aid in enumerate(ids)],'acknowledged':True}
            plans.append(request)
        assert inventory(data)==baseline;stage('describePlan')
        results=[]
        for request in plans:
            reply=api.post(PREFIX+'native-draft-preview',request);inspect_draft(reply,request,expected)
            confirmed=api.post(PREFIX+'native-draft-confirm',request|{'confirmationDigest':reply['confirmationDigest']});inspect_draft(confirmed,request,expected,project=True)
            assert confirmed['confirmationDigest']==reply['confirmationDigest'];inspect_project(confirmed['project'],ids)
            assert inventory(data)==baseline
            results.append(confirmed)
        assert results[0]['confirmationDigest']!=results[1]['confirmationDigest']
        first=results[0]['project']['id'];target=results[1]['project']['id'];assert ID.fullmatch(first) and ID.fullmatch(target) and len({first,target,PRIOR,*ids})==5
        stage('previewConfirm')
        saved=api.post('/api/save',results[1]['project'])['project'];assert saved['id']==target;inspect_project(saved,ids)
        reopened=api.get('/api/project/'+target)['project'];inspect_project(reopened,ids);assert reopened==saved
        final=inventory(data);assert set(final)==set(baseline)|{'projects/'+target+'.cutstudio.json'} and all(final[k]==v for k,v in baseline.items())
        stage('saveReopen')
        r=plans[1];digest=results[1]['confirmationDigest'];wrong=copy.deepcopy(r);wrong['mapping'][0]['assetId'],wrong['mapping'][1]['assetId']=ids[1],ids[0]
        modified=copy.deepcopy(r);modified['declaredPlan']['sourceClocks'][0]['originTicks']=str(ORIGINS[0]+STEP)
        newplan=api.post(PREFIX+'preview',modified['declaredPlan'])
        assert newplan['planDigest']!=r['planDigest'];modified['planDigest']=newplan['planDigest']
        overrun=copy.deepcopy(r);overrun['declaredPlan']['sourceClocks'][1]['frameCount']=13
        badgraph=envelope(project_xml(38,unsupported=True))
        invalid=[('native-draft-confirm',r|{'confirmationDigest':'0'*64}),
                 ('native-draft-confirm',r|{'confirmationDigest':results[0]['confirmationDigest']}),
                 ('native-draft-confirm',wrong|{'confirmationDigest':digest}),
                 ('native-draft-confirm',modified|{'confirmationDigest':digest}),
                 ('native-draft-preview',overrun),
                 ('native-draft-describe',badgraph),
                 ('native-draft-preview',r|{'acknowledged':False})]
        for route,body in invalid:
            api.post(PREFIX+route,body,400);assert inventory(data)==final
        assert api.get('/api/project/'+PRIOR)['project']==prior_saved and api.get('/api/project/'+target)['project']==saved
        assert inventory(data)==final and all(sha(p.read_bytes())==h for p,h in all_inputs.items())
        stage('refusals')
    assert inventory(data)==final and all(sha(p.read_bytes())==h for p,h in all_inputs.items())
    stage('cleanup');stage('accepted')
    proof={'sourceRegistrationExact':True,'selectedFdClockVerified':True,'declaredProfiles':2,'nativeCutsExact':3,'nativeDraftUnsaved':True,'nativeSaveReopen':True,
           'inputAndPriorUnchanged':True,'refusals':7,'kernelLoopbackVerified':True,'ownedServerCleanup':True,'syntheticOnly':True,
           'originalAdobeSourceIdentityVerified':False,'adobeHostVerified':False,'browserVerified':False,'mcpVerified':False,'qaCompleted':False}
    print('PRPROJ_NATIVE HTTP proof: '+json.dumps(proof,sort_keys=True),flush=True)

if __name__=='__main__':
    assert len(sys.argv)==3
    if sys.argv[1]=='--serve':serve(Path(sys.argv[2]))
    else:assert sys.argv[1]=='--fixture';fixture(Path(sys.argv[2]))
