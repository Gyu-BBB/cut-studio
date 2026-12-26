"""Held exact source-only local read-only native HTTP fixture; no media."""
import contextlib,hashlib,http.client,json,os,re,selectors,signal,stat,subprocess,sys,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OPT='CUT_STUDIO_QA_GUARDED_MLT_EXPORT_HTTP'
CAP=2*1024*1024
FF="/opt/homebrew/bin/ffmpeg"
FP="/opt/homebrew/bin/ffprobe"
ID=re.compile(r"[0-9a-f]{32}")
FPS=30;W=1280;H=720;COUNTS=(12,18)
ROWS=((1,3,7,2,6),(2,10,13,1,4),(1,13,15,7,9))
SOURCE_NAMES=("source-a.mp4","source-b.mov")
LABELS=("handoff-a.mp4","handoff-b.mov")
EXPORT="/api/exchange/mlt-elementary/export"
ROUTE='/api/exchange/mlt-elementary/preview'


def stage(name):print('MLT_ELEMENTARY HTTP stage: '+name,flush=True)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def owned(mode,directory):
    assert mode in ('--fixture','--serve') and ROOT==Path('/private/tmp/cut-mlt-export-http-206')==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('mlt-export-http-owned-')
    s=directory.lstat();assert stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700
    assert all(os.environ.get(k)==str(directory) for k in ('TMPDIR','TMP','TEMP')) and Path(os.environ['HOME'])==directory/'home'
    assert Path(sys.executable).resolve(strict=True)==Path('/opt/homebrew/bin/python3').resolve(strict=True)
    if mode=='--fixture':assert os.getpid()==os.getsid(0)==os.getpgrp() and 'CUT_STUDIO_DATA' not in os.environ
    else:
        assert os.getpid()!=os.getsid(0) and os.getsid(0)==os.getpgrp()
        data=directory/'data';assert Path(os.environ['CUT_STUDIO_DATA'])==data==data.resolve(strict=True)
        assert stat.S_IMODE(data.lstat().st_mode)==0o700 and data.lstat().st_uid==os.geteuid() and not list(data.iterdir())
    assert callable(getattr(sys,'_cut_mlt_binding',None));sys._cut_mlt_binding()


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
        print('MLT_ELEMENTARY HTTP ready: '+str(app.server_port),flush=True)
        try:app.serve_forever()
        except KeyboardInterrupt:pass


@contextlib.contextmanager
def endpoint(directory):
    env=dict(os.environ,CUT_STUDIO_DATA=str(directory/'data'))
    with subprocess.Popen([sys.executable,'-I','-S','-B','-c',sys._cut_mlt_bootstrap_code,'serve',str(directory)],cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=sys.stderr) as proc:
        try:
            os.set_blocking(proc.stdout.fileno(),False);line=b'';deadline=time.monotonic()+12
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                while not line.endswith(b'\n'):
                    assert len(line)<128 and time.monotonic()<deadline and sel.select(max(0,deadline-time.monotonic()))
                    b=os.read(proc.stdout.fileno(),128-len(line));assert b;line+=b
            match=re.fullmatch(rb'MLT_ELEMENTARY HTTP ready: ([0-9]{1,5})\n',line);assert match
            yield Api(int(match.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2);raise RuntimeError('MLT_ELEMENTARY server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):assert type(port)is int and 1024<port<=65535 and port not in (8768,18768);self.port=port
    def call(self,method,route,status,body=None,name=None):
        assert (method=='POST' and route in (ROUTE,EXPORT,'/api/assets','/api/save')) or (method=='GET' and (route=='/api/health' or re.fullmatch(r'/api/project/[0-9a-f]{32}',route)))
        assert status in (200,201,400)
        headers={'X-Cut-Studio':'local'}
        if method=='POST':
            if name is None:
                assert route in (ROUTE,EXPORT,'/api/save') and type(body)is dict
                body=json.dumps(body,separators=(',',':'),ensure_ascii=False).encode();headers['Content-Type']='application/json'
            else:
                assert route=='/api/assets' and name in SOURCE_NAMES and type(body)is bytes
                headers.update({'Content-Type':'application/octet-stream','X-Filename':name})
            assert 0<len(body)<=CAP
        else:assert body is None and name is None
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=15)) as c:
            c.request(method,route,body=body,headers=headers)
            with c.getresponse() as resp:
                raw=resp.read(CAP+1);assert len(raw)<=CAP
                if resp.status!=status:
                    kind={ROUTE:'preview',EXPORT:'export','/api/assets':'upload','/api/save':'save','/api/health':'health'}.get(route,'reopen')
                    print('MLT_ELEMENTARY HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':resp.status}),flush=True);raise AssertionError('HTTP mismatch')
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
    return [FF,'-v','error','-nostdin','-f','rawvideo','-pixel_format','gray','-video_size','16x16','-framerate','30','-i',str(raw),
            '-vf','scale=1280:720:flags=neighbor','-frames:v',str(COUNTS[index]),'-an','-c:v','libx264','-threads','1','-filter_threads','1','-preset','ultrafast','-pix_fmt','yuv420p','-bf','0','-g','1','-video_track_timescale','30000','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-fs',str(CAP),'-n',str(output)]

def inspect_source(path,index):
    # Independent FFprobe and source decode, not product registration or
    # mlt_elementary_import helper. Explicit MOV demuxer, local file only.
    assert index in (0,1) and path.suffix==Path(SOURCE_NAMES[index]).suffix and path.is_absolute()
    prefix=[FP,'-v','error','-f','mov','-protocol_whitelist','file','-enable_drefs','0','-use_absolute_path','0']
    info=subprocess.run([*prefix,'-show_streams','-of','json',str(path)],timeout=5,check=True,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE).stdout
    assert 0<len(info)<=65536;stream,=json.loads(info)['streams'];count=COUNTS[index]
    assert (stream['codec_type'],stream['codec_name'],stream['width'],stream['height'],stream['avg_frame_rate'],stream['r_frame_rate'],stream['time_base'],stream['start_pts'],stream['duration_ts'],stream['nb_frames'])==('video','h264',W,H,'30/1','30/1','1/30000',0,count*1000,str(count))
    raw=subprocess.run([*prefix,'-read_intervals',f'%+#{count+1}','-select_streams','v:0','-show_entries','packet=pts,duration','-of','csv=p=0',str(path)],timeout=5,check=True,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE).stdout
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


def inspect_export(reply,ids):
    # Independent literal XML wire expectations, not product writer/parser.
    import xml.etree.ElementTree as ET
    raw=reply['xml'].encode('utf-8')
    assert reply=={'profile':'cut-studio-mlt-elementary-v1','xml':raw.decode(),'projectSha256':sha(raw),'cuts':3,'gapCount':2,'frames':15,
                  'sourceCount':2,'selectedSourceClockVerified':True,'sourceLabelsOperatorDeclared':True,'originalPathsUsed':False,
                  'projectSaved':False,'hostVerified':False,'renderParityVerified':False}
    assert 0<len(raw)<=16384 and not any(x.encode() in raw for x in (*ids,*SOURCE_NAMES,'private','http:','https:','/Users/','Fixed authored project','Fixed prior project','a'*32,'b'*32))
    root=ET.fromstring(raw);assert root.tag=='mlt' and not root.attrib and [c.tag for c in root]==['profile','producer','producer','playlist']
    assert root[0].attrib=={'width':'1280','height':'720','progressive':'1','sample_aspect_num':'1','sample_aspect_den':'1',
                          'display_aspect_num':'16','display_aspect_den':'9','frame_rate_num':'30','frame_rate_den':'1','colorspace':'709'}
    for i,node in enumerate(root[1:-1]):
        assert node.attrib=={'id':f'source{i+1}'} and [p.tag for p in node]==['property']*5
        assert len(node)==5 and all(set(prop.attrib)=={'name'} and not len(prop) for prop in node)
        assert {prop.attrib['name']:prop.text for prop in node}=={'resource':LABELS[i],'mlt_service':'avformat','length':str(COUNTS[i]),'audio_index':'-1','video_index':'0'}
    assert root[-1].attrib=={'id':'timeline'}
    assert [(node.tag,node.attrib) for node in root[-1]]==[
        ('blank',{'length':'3'}),('entry',{'producer':'source1','in':'2','out':'5'}),('blank',{'length':'3'}),
        ('entry',{'producer':'source2','in':'1','out':'3'}),('entry',{'producer':'source1','in':'7','out':'8'})]
    assert all(not len(node) and not (node.text or '').strip() for node in root[-1])
    return raw

def authored_project(ids):
    return {'id':'b'*32,'version':1,'name':'Fixed authored project','width':W,'height':H,'fps':FPS,
            'tracks':[{'id':'v1','name':'Fixed independent track','type':'visual'}],
            'assets':[{'id':aid} for aid in ids],
            'clips':[{'id':f'cut{i+1}','trackId':'v1','kind':'video','assetId':ids[row[0]-1],'start':row[1]/FPS,'sourceIn':row[3]/FPS,'duration':(row[2]-row[1])/FPS} for i,row in enumerate(ROWS)]}

def exact_project(project,ids,rows=ROWS):
    assert (project['width'],project['height'],project['fps'])==(W,H,FPS) and len(project['tracks'])==1 and project['tracks'][0]['type']=='visual' and len(project['clips'])==3
    assert {a['id'] for a in project['assets']}==set(ids) and len(project['assets'])==2
    observed=[]
    for cut in project['clips']:
        assert cut['kind']=='video' and cut['trackId']==project['tracks'][0]['id'] and cut['assetId'] in ids
        record,source,span=(round(cut[k]*FPS) for k in ('start','sourceIn','duration'))
        assert tuple(cut[k] for k in ('start','sourceIn','duration'))==(record/FPS,source/FPS,span/FPS)
        observed.append((ids.index(cut['assetId'])+1,record,record+span,source,source+span))
    assert tuple(observed)==rows;return tuple(observed)


def fixture(directory):
    owned('--fixture',directory)
    import base64,socket
    from seatbelt_loopback_child import reserved_denied
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0));listener.listen();listener.settimeout(2)
        assert listener.getsockname()[1] not in (8768,18768)
        with socket.create_connection(listener.getsockname(),timeout=2) as tx:
            rx,_=listener.accept()
            with rx:tx.sendall(b'qa');assert rx.recv(2)==b'qa'
    reserved_denied();subprocess.run([sys.executable,'-I','-S','-B','-c',sys._cut_mlt_bootstrap_code,'control'],check=True,timeout=4,stdin=subprocess.DEVNULL)
    stage('policy')
    data=directory/'data';data.mkdir(mode=0o700)
    files=[make_source(directory,i) for i in range(2)]
    all_inputs={p:sha(p.read_bytes()) for pair in files for p in pair}
    def envelope(raw):return {'profile':'cut-studio-mlt-elementary-v1','projectBase64':base64.b64encode(raw).decode('ascii'),'projectSha256':sha(raw)}
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True;stage('server')
        assets=[api.post('/api/assets',p.read_bytes(),201,SOURCE_NAMES[i])['asset'] for i,(_,p) in enumerate(files)]
        ids=tuple(a['id'] for a in assets);assert len(set(ids))==2 and all(ID.fullmatch(aid) for aid in ids)
        registered=[data/'media'/(aid+Path(SOURCE_NAMES[i]).suffix) for i,aid in enumerate(ids)]
        for i,asset in enumerate(assets):
            assert asset['type']=='video' and asset['hasAudio'] is False and (asset['width'],asset['height'])==(W,H)
            assert registered[i].read_bytes()==files[i][1].read_bytes()
        prior={'id':'a'*32,'version':1,'name':'Fixed prior project','width':W,'height':H,'fps':FPS,'tracks':[{'id':'v1','type':'visual'}],
               'assets':[{'id':ids[0]}],'clips':[{'id':'prior-cut','trackId':'v1','kind':'video','assetId':ids[0],'start':0,'sourceIn':0,'duration':1/FPS}]}
        assert not set(ids)&{'a'*32,'b'*32}
        prior_saved=api.post('/api/save',prior)['project'];assert prior_saved['id']=='a'*32
        authored=api.post('/api/save',authored_project(ids))['project'];assert authored['id']=='b'*32
        exact_project(authored,ids)
        baseline=inventory(data);stage('upload')
        selection=[{'assetId':aid,'resource':LABELS[i]} for i,aid in enumerate(ids)]
        request={'profile':'cut-studio-mlt-elementary-v1','project':authored,'mapping':selection,'acknowledged':True}
        reply=api.post(EXPORT,request);raw=inspect_export(reply,ids);assert inventory(data)==baseline
        stage('export')
        mapping=[{'sourceOrdinal':2,'assetId':ids[1]},{'sourceOrdinal':1,'assetId':ids[0]}]
        imported=api.post(ROUTE,{**envelope(raw),'mapping':mapping,'assetIds':list(ids),'acknowledged':True})
        assert imported['projectSha256']==sha(raw) and imported['selectedSourceClockVerified'] is True and imported['projectSaved'] is False and inventory(data)==baseline
        project=imported['project'];ident=project['id'];assert ID.fullmatch(ident) and ident not in (*ids,'a'*32,'b'*32);exact_project(project,ids)
        stage('preview')
        saved=api.post('/api/save',project)['project'];exact_project(saved,ids)
        key='projects/'+ident+'.cutstudio.json';final=inventory(data);assert set(final)==set(baseline)|{key} and all(final[k]==v for k,v in baseline.items())
        exact_project(api.get('/api/project/'+ident)['project'],ids);assert inventory(data)==final
        stage('save')
        import copy
        def changed(target,key,value):
            p=copy.deepcopy(authored);obj=p
            if target=='track':obj=p['tracks'][0]
            if target=='clip':obj=p['clips'][0]
            obj[key]=value
            return request|{'project':p}
        bad=[request|{'acknowledged':False},request|{'mapping':selection[:1]},
             request|{'mapping':[selection[0]|{'resource':'../private.mp4'},selection[1]]},
             request|{'mapping':[selection[0]|{'resource':'https://private.mp4'},selection[1]]},
             request|{'mapping':[selection[0]|{'resource':'other.mov'},selection[1]]},
             changed('track','locked',True),changed('clip','opacity',.5),changed('clip','kind','audio'),
             changed('project','markers',[{'id':'m','time':0}]),changed('project','exportRange',{'in':0}),
             changed('clip','sourceIn',11/FPS),changed('project','fps',25)]
        assert len(bad)==12
        for invalid in bad:
            assert api.post(EXPORT,invalid,400)=={'error':'Unsupported elementary MLT export or selected source.'};assert inventory(data)==final
        assert api.get('/api/project/'+'a'*32)['project']==prior_saved and api.get('/api/project/'+'b'*32)['project']==authored and inventory(data)==final
        assert all(sha(path.read_bytes())==pin for path,pin in all_inputs.items())
        for i,path in enumerate(registered):assert path.read_bytes()==files[i][1].read_bytes()
        stage('refusals')
    assert inventory(data)==final and all(sha(path.read_bytes())==pin for path,pin in all_inputs.items())
    stage('cleanup');stage('accepted')
    proof={'physicalSourcesVerified':2,'decodedSourceFrameCountExact':30,'sourceLumaScheduleWithin3':True,'actualRegisteredSources':2,'nativeEditableCutsExact':3,'nativeTimelineFrames':15,'nativeGapFrames':6,
           'nativeExportReadOnly':True,'independentXmlExact':True,'explicitBasenamesOnly':True,'nativePreviewReadOnly':True,'nativeSaveReopen':True,'invalidRequestsRefused':12,'refusalsUnchanged':True,'inputSourcesAndPriorProjectUnchanged':True,'authoredProjectUnchanged':True,
           'kernelLoopbackVerified':True,'ownedServerCleanup':True,'syntheticOnly':True,'originalResourcePathsUsed':False,'sourceIdentityVerified':False,'richKdenliveSupported':False,'applicationRenderVerified':False,'hostVerified':False,'browserVerified':False,'mcpVerified':False}
    print('MLT_ELEMENTARY HTTP proof: '+json.dumps(proof,sort_keys=True),flush=True)

if __name__=='__main__':
    assert len(sys.argv)==3
    if sys.argv[1]=='--serve':serve(Path(sys.argv[2]))
    else:assert sys.argv[1]=='--fixture';fixture(Path(sys.argv[2]))
