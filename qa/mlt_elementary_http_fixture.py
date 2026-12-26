"""Held exact source-only local read-only native HTTP fixture; no media."""
import contextlib,hashlib,http.client,json,os,re,selectors,signal,stat,subprocess,sys,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OPT='CUT_STUDIO_QA_GUARDED_MLT_PROFILES_HTTP'
CAP=2*1024*1024
FF="/opt/homebrew/bin/ffmpeg"
FP="/opt/homebrew/bin/ffprobe"
ID=re.compile(r"[0-9a-f]{32}")
CASES=((720,1280,50,9,16),(720,720,60,1,1));COUNTS=(4,4)
ROWS=((1,2,1,2),(3,4,3,4))
FORM="cut-studio-mlt-elementary-native-profiles-v2";OLD="cut-studio-mlt-elementary-v1"
SOURCE_NAMES=("source-a.mp4","source-b.mov")
LABELS=("handoff-a.mp4","handoff-b.mov")
EXPORT="/api/exchange/mlt-elementary/export"
ROUTE='/api/exchange/mlt-elementary/preview'


def stage(name):print('MLT_ELEMENTARY HTTP stage: '+name,flush=True)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def owned(mode,directory):
    assert mode in ('--fixture','--serve') and ROOT==Path('/private/tmp/cut-mlt-profiles-http-206')==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('mlt-profiles-http-owned-')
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
    w,h,fps,_,_=CASES[index]
    return [FF,'-v','error','-nostdin','-f','rawvideo','-pixel_format','gray','-video_size','16x16','-framerate',str(fps),'-i',str(raw),
            '-vf',f'scale={w}:{h}:flags=neighbor,setsar=1','-frames:v',str(COUNTS[index]),'-an','-c:v','libx264','-threads','1','-filter_threads','1','-preset','ultrafast','-pix_fmt','yuv420p','-bf','0','-g','1','-video_track_timescale','60000','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-fs',str(CAP),'-n',str(output)]

def inspect_source(path,index):
    # Independent FFprobe and source decode, not product registration or
    # mlt_elementary_import helper. Explicit MOV demuxer, local file only.
    assert index in (0,1) and path.suffix==Path(SOURCE_NAMES[index]).suffix and path.is_absolute()
    prefix=[FP,'-v','error','-f','mov','-protocol_whitelist','file','-enable_drefs','0','-use_absolute_path','0']
    info=subprocess.run([*prefix,'-show_streams','-of','json',str(path)],timeout=5,check=True,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE).stdout
    assert 0<len(info)<=65536;stream,=json.loads(info)['streams'];count=COUNTS[index];w,h,fps,_,_=CASES[index];step=60000//fps
    assert (stream['codec_type'],stream['codec_name'],stream['width'],stream['height'],stream['avg_frame_rate'],stream['r_frame_rate'],stream['time_base'],stream['start_pts'],stream['duration_ts'],stream['nb_frames'],stream['sample_aspect_ratio'],stream['field_order'])==('video','h264',w,h,f'{fps}/1',f'{fps}/1','1/60000',0,count*step,str(count),'1:1','progressive')
    raw=subprocess.run([*prefix,'-read_intervals',f'%+#{count+1}','-select_streams','v:0','-show_entries','packet=pts,duration','-of','csv=p=0',str(path)],timeout=5,check=True,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE).stdout
    assert len(raw)<=4096 and [tuple(map(int,x.split(b','))) for x in raw.splitlines()]==[(n*step,step) for n in range(count)]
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


def authored_xml(index):
    # Independent literal wire input, no product parser, one distinct source.
    w,h,fps,dn,dd=CASES[index]
    return (f'<mlt><profile width="{w}" height="{h}" progressive="1" sample_aspect_num="1" sample_aspect_den="1" display_aspect_num="{dn}" display_aspect_den="{dd}" frame_rate_num="{fps}" frame_rate_den="1" colorspace="709"/>'
            '<producer id="input"><property name="resource">independent.mp4</property><property name="mlt_service">avformat</property><property name="length">4</property><property name="audio_index">-1</property><property name="video_index">0</property></producer>'
            '<playlist id="original"><blank length="1"/><entry producer="input" in="1" out="1"/><blank length="1"/><entry producer="input" in="3" out="3"/></playlist></mlt>').encode()

def inspect_export(reply,aid,index):
    import xml.etree.ElementTree as ET
    raw=reply['xml'].encode('utf-8');w,h,fps,dn,dd=CASES[index]
    assert reply=={'profile':FORM,'xml':raw.decode(),'projectSha256':sha(raw),'cuts':2,'gapCount':2,'frames':4,
                  'sourceCount':1,'selectedSourceClockVerified':True,'sourceLabelsOperatorDeclared':True,'originalPathsUsed':False,
                  'projectSaved':False,'hostVerified':False,'renderParityVerified':False}
    assert 0<len(raw)<=16384 and not any(x.encode() in raw for x in (aid,*SOURCE_NAMES,'private','http:','https:','/Users/','independent.mp4'))
    root=ET.fromstring(raw);assert root.tag=='mlt' and not root.attrib and [c.tag for c in root]==['profile','producer','playlist']
    assert root[0].attrib=={'width':str(w),'height':str(h),'progressive':'1','sample_aspect_num':'1','sample_aspect_den':'1',
                          'display_aspect_num':str(dn),'display_aspect_den':str(dd),'frame_rate_num':str(fps),'frame_rate_den':'1','colorspace':'709'}
    producer=root[1];assert producer.attrib=={'id':'source1'} and len(producer)==5 and all(p.tag=='property' and set(p.attrib)=={'name'} and not len(p) for p in producer)
    assert {p.attrib['name']:p.text for p in producer}=={'resource':LABELS[index],'mlt_service':'avformat','length':'4','audio_index':'-1','video_index':'0'}
    assert root[-1].attrib=={'id':'timeline'} and [(n.tag,n.attrib) for n in root[-1]]==[
        ('blank',{'length':'1'}),('entry',{'producer':'source1','in':'1','out':'1'}),('blank',{'length':'1'}),('entry',{'producer':'source1','in':'3','out':'3'})]
    assert all(not len(n) and not (n.text or '').strip() for n in root[-1]);return raw

def exact_project(project,aid,index):
    w,h,fps,_,_=CASES[index]
    assert (project['width'],project['height'],project['fps'])==(w,h,fps) and len(project['tracks'])==1 and project['tracks'][0]['type']=='visual' and len(project['clips'])==2
    assert len(project['assets'])==1 and project['assets'][0]['id']==aid
    actual=[]
    for c in project['clips']:
        assert c['kind']=='video' and c['trackId']==project['tracks'][0]['id'] and c['assetId']==aid
        a,b,d=(round(c[k]*fps) for k in ('start','sourceIn','duration'));assert tuple(c[k] for k in ('start','sourceIn','duration'))==(a/fps,b/fps,d/fps)
        actual.append((a,a+d,b,b+d))
    assert tuple(actual)==ROWS;return tuple(actual)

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
    def envelope(raw,form=FORM):return {'profile':form,'projectBase64':base64.b64encode(raw).decode('ascii'),'projectSha256':sha(raw)}
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True;stage('server')
        assets=[api.post('/api/assets',p.read_bytes(),201,SOURCE_NAMES[i])['asset'] for i,(_,p) in enumerate(files)]
        ids=tuple(a['id'] for a in assets);assert len(set(ids))==2 and all(ID.fullmatch(aid) for aid in ids)
        registered=[data/'media'/(aid+Path(SOURCE_NAMES[i]).suffix) for i,aid in enumerate(ids)]
        for i,asset in enumerate(assets):
            assert asset['type']=='video' and asset['hasAudio'] is False and (asset['width'],asset['height'])==CASES[i][:2]
            assert registered[i].read_bytes()==files[i][1].read_bytes()
        baseline=inventory(data);stage('upload')
        initial=[];requests=[];imports=[];bad=[]
        for i,aid in enumerate(ids):
            raw=authored_xml(i)
            request={**envelope(raw),'mapping':[{'sourceOrdinal':1,'assetId':aid}],'assetIds':[aid],'acknowledged':True}
            reply=api.post(ROUTE,request);assert reply['profile']==FORM and reply['projectSha256']==sha(raw) and reply['selectedSourceClockVerified'] is True and reply['projectSaved'] is False and inventory(data)==baseline
            p=reply['project'];assert ID.fullmatch(p['id']) and p['id'] not in ids;exact_project(p,aid,i)
            initial.append(p);imports.append(request)
        assert len({p['id'] for p in initial})==2;stage('import')
        exported=[]
        for i,aid in enumerate(ids):
            request={'profile':FORM,'project':initial[i],'mapping':[{'assetId':aid,'resource':LABELS[i]}],'acknowledged':True}
            reply=api.post(EXPORT,request);raw=inspect_export(reply,aid,i);assert inventory(data)==baseline
            exported.append(raw);requests.append(request)
        stage('export')
        reopened=[]
        for i,aid in enumerate(ids):
            raw=exported[i];req={**imports[i],**envelope(raw)}
            reply=api.post(ROUTE,req);assert reply['profile']==FORM and reply['projectSha256']==sha(raw) and reply['selectedSourceClockVerified'] is True and reply['projectSaved'] is False and inventory(data)==baseline
            p=reply['project'];assert ID.fullmatch(p['id']) and p['id'] not in (*ids,*(q['id'] for q in initial));exact_project(p,aid,i);reopened.append(p)
        assert len({p['id'] for p in reopened})==2;stage('preview')
        import copy
        for i,aid in enumerate(ids):
            for p in (initial[i],reopened[i]):
                saved=api.post('/api/save',p)['project'];assert saved['id']==p['id'];exact_project(saved,aid,i)
        final=inventory(data);keys={'projects/'+p['id']+'.cutstudio.json' for p in (*initial,*reopened)}
        assert len(keys)==4 and set(final)==set(baseline)|keys and all(final[k]==v for k,v in baseline.items())
        for i,aid in enumerate(ids):
            for p in (initial[i],reopened[i]):exact_project(api.get('/api/project/'+p['id'])['project'],aid,i)
        assert inventory(data)==final;stage('save')
        for i,aid in enumerate(ids):
            raw=authored_xml(i);r=imports[i];req=requests[i];w,h,fps,dn,dd=CASES[i]
            # Explicit legacy and wrong selected source clock/dimensions refusal,
            # plus wrong DAR. Native export refuses wrong clock and old profile.
            wrong_clock=raw.replace(f'frame_rate_num="{fps}"'.encode(),b'frame_rate_num="30"')
            wrong_aspect=raw.replace(f'display_aspect_num="{dn}"'.encode(),b'display_aspect_num="7"')
            for b in (r|{'profile':OLD},{**r,**envelope(wrong_clock)},{**r,**envelope(wrong_aspect)}):
                assert api.post(ROUTE,b,400)=={'error':'Unsupported elementary MLT playlist or selected source.'};assert inventory(data)==final
            wrong=copy.deepcopy(req);wrong['project']['fps']=30
            # Ensure wrong-clock case has integral 30fps positions, rather
            # than failing earlier on fractional cut time. Source clock then refuses.
            for c,row in zip(wrong['project']['clips'],ROWS,strict=True):c.update(start=row[0]/30,sourceIn=row[2]/30,duration=1/30)
            for b in (req|{'profile':OLD},wrong):
                assert api.post(EXPORT,b,400)=={'error':'Unsupported elementary MLT export or selected source.'};assert inventory(data)==final
        assert all(sha(path.read_bytes())==pin for path,pin in all_inputs.items())
        for i,path in enumerate(registered):assert path.read_bytes()==files[i][1].read_bytes()
        stage('refusals')
    assert inventory(data)==final and all(sha(path.read_bytes())==pin for path,pin in all_inputs.items())
    stage('cleanup');stage('accepted')
    proof={'physicalSourcesVerified':2,'decodedSourceFrameCountExact':8,'sourceLumaScheduleWithin3':True,'actualRegisteredSources':2,
           'nativeProfilesVerified':2,'vertical720p50Verified':True,'square720p60Verified':True,'exactSquareProgressiveAndDar':True,
           'nativeEditableCutsExact':4,'nativeTimelineFramesTotal':8,'nativeGapFramesTotal':4,'nativeInitialImportReadOnly':True,
           'nativeExportReadOnly':True,'independentXmlExact':True,'explicitBasenamesOnly':True,'nativePreviewReadOnly':True,'nativeSaveReopen':True,
           'separateSavedProjects':4,'invalidRequestsRefused':10,'refusalsUnchanged':True,'inputAndRegisteredSourcesUnchanged':True,
           'kernelLoopbackVerified':True,'ownedServerCleanup':True,'syntheticOnly':True,'originalResourcePathsUsed':False,'sourceIdentityVerified':False,
           'richKdenliveSupported':False,'applicationRenderVerified':False,'hostVerified':False,'browserVerified':False,'mcpVerified':False,'physical4KVerified':False}
    print('MLT_ELEMENTARY HTTP proof: '+json.dumps(proof,sort_keys=True),flush=True)

if __name__=='__main__':
    assert len(sys.argv)==3
    if sys.argv[1]=='--serve':serve(Path(sys.argv[2]))
    else:assert sys.argv[1]=='--fixture';fixture(Path(sys.argv[2]))
