"""Held exact source-only local read-only native HTTP fixture; no media."""
import contextlib,hashlib,http.client,json,os,re,selectors,signal,stat,subprocess,sys,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OPT='CUT_STUDIO_QA_GUARDED_MOGRT_DRAFT_HTTP'
CAP=2*1024*1024
FF="/opt/homebrew/bin/ffmpeg"
FP="/opt/homebrew/bin/ffprobe"
ID=re.compile(r"[0-9a-f]{32}")
FPS=24;W=H=720;FONT='Arial';NODE='/opt/homebrew/bin/node'
PRIOR='a'*32;TARGET='b'*32;BLOCKED='c'*32
INSPECT='/api/exchange/mogrt/inspect';RENDER='/api/render-range'
PLANNER_PIN='1a38ee396bc035e18d2573810d277e9e94a3e3f86c967917233fa49eab1593e5'
ROWS=({'text':'A7 TITLE','color':'#e03010','fontFamily':FONT,'fontSize':48,'start':0,'duration':1},
      {'text':'B9','color':'#1040e0','fontFamily':FONT,'fontSize':72,'start':1,'duration':2})


def stage(name):print('MOGRT_DRAFT HTTP stage: '+name,flush=True)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def owned(mode,directory):
    assert mode in ('--fixture','--serve') and ROOT==Path('/private/tmp/cut-mogrt-native-draft-http-215')==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('mogrt-draft-http-owned-')
    s=directory.lstat();assert stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700
    assert all(os.environ.get(k)==str(directory) for k in ('TMPDIR','TMP','TEMP')) and Path(os.environ['HOME'])==directory/'home'
    assert Path(sys.executable).resolve(strict=True)==Path('/opt/homebrew/bin/python3').resolve(strict=True)
    if mode=='--fixture':assert os.getpid()==os.getsid(0)==os.getpgrp() and 'CUT_STUDIO_DATA' not in os.environ
    else:
        assert os.getpid()!=os.getsid(0) and os.getsid(0)==os.getpgrp()
        data=directory/'data';assert Path(os.environ['CUT_STUDIO_DATA'])==data==data.resolve(strict=True)
        assert stat.S_IMODE(data.lstat().st_mode)==0o700 and data.lstat().st_uid==os.geteuid() and not list(data.iterdir())
    assert callable(getattr(sys,'_cut_mogrt_draft_binding',None));sys._cut_mogrt_draft_binding()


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
        print('MOGRT_DRAFT HTTP ready: '+str(app.server_port),flush=True)
        try:app.serve_forever()
        except KeyboardInterrupt:pass


@contextlib.contextmanager
def endpoint(directory):
    env=dict(os.environ,CUT_STUDIO_DATA=str(directory/'data'))
    with subprocess.Popen([sys.executable,'-I','-S','-B','-c',sys._cut_mogrt_draft_bootstrap_code,'serve',str(directory)],cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=sys.stderr) as proc:
        try:
            os.set_blocking(proc.stdout.fileno(),False);line=b'';deadline=time.monotonic()+12
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                while not line.endswith(b'\n'):
                    assert len(line)<128 and time.monotonic()<deadline and sel.select(max(0,deadline-time.monotonic()))
                    b=os.read(proc.stdout.fileno(),128-len(line));assert b;line+=b
            match=re.fullmatch(rb'MOGRT_DRAFT HTTP ready: ([0-9]{1,5})\n',line);assert match
            yield Api(int(match.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2);raise RuntimeError('MOGRT_DRAFT server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):assert type(port)is int and 1024<port<=65535 and port not in (8768,18768);self.port=port;self.tokens=set()
    def call(self,method,route,status,body=None,content_type=None):
        posts={INSPECT:'inspect',RENDER:'render','/api/save':'save'}
        assert (method=='POST' and route in posts) or (method=='GET' and (route=='/api/health' or route in ('/api/project/'+PRIOR,'/api/project/'+TARGET,'/api/project/'+BLOCKED) or route in {'/api/render/'+t for t in self.tokens}))
        assert status in (200,202,400,415)
        headers={'X-Cut-Studio':'local'}
        if method=='POST':
            if route==INSPECT:
                assert type(body)is bytes and 0<len(body)<=16384;headers['Content-Type']=content_type or 'application/octet-stream'
            else:
                assert content_type is None and type(body)is dict
                body=json.dumps(body,separators=(',',':'),ensure_ascii=False).encode();headers['Content-Type']='application/json'
            assert 0<len(body)<=CAP
        else:assert body is None and content_type is None
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=12)) as c:
            c.request(method,route,body=body,headers=headers)
            with c.getresponse() as resp:
                raw=resp.read(CAP+1);assert len(raw)<=CAP
                if resp.status!=status:
                    kind=posts.get(route,'health' if route=='/api/health' else 'renderStatus' if route.startswith('/api/render/') else 'reopen')
                    print('MOGRT_DRAFT HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':resp.status}),flush=True);raise AssertionError('HTTP mismatch')
                assert resp.getheader('Content-Type','').startswith('application/json');return json.loads(raw)
    def post(self,route,body,status=200,**kwargs):return self.call('POST',route,status,body,**kwargs)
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


def manifest():
    def loc(text):return {'strDB':[{'localeString':'en_US','str':text}]}
    return {'authorApp':'aefx','apiVersion':'1.7','capsuleName':'Independent synthetic declarations','clientControls':[
        {'type':6,'id':'one','uiName':loc('First'),'value':loc('Original A')},
        {'type':4,'id':'unused','uiName':loc('Inert color'),'value':[.2,.2,.2,1]},
        {'type':6,'id':'two','uiName':loc('Second'),'value':loc('Original B')} ],'usedFontsLocalized':{},'usedEffects':[],'usedFileTypes':[],'usedCompRenderers':[]}
def declaration_archive():
    import io,zipfile
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w',zipfile.ZIP_STORED) as z:
        z.writestr(zipfile.ZipInfo('definition.json',date_time=(2026,12,24,0,0,0)),json.dumps(manifest(),ensure_ascii=True).encode())
        z.writestr(zipfile.ZipInfo('project.aegraphic',date_time=(2026,12,24,0,0,0)),b'fixed inert synthetic placeholder not a project')
    return b.getvalue()
def project(pid,blocked=False):
    assert pid in (PRIOR,TARGET,BLOCKED)
    return {'version':1,'id':pid,'name':'Fixed synthetic titles','width':W,'height':H,'fps':FPS,'assets':[],
            'tracks':[{'id':'visual','type':'visual','name':'Fixed native title rail'}]+([{'id':'lock-'+str(i),'type':'visual','name':'Locked rail','locked':True} for i in range(15)] if blocked else []),
            'clips':[{'id':'existing','trackId':'visual','kind':'text','start':0 if blocked else 4,'sourceIn':0,
                      'duration':30 if blocked else 1,'text':'Existing native title','color':'#ffffff','fontFamily':FONT,'fontSize':24}]}
def expected_plan():return {'trackId':'visual','rows':[dict(row) for row in ROWS]}
def plan_args(p,controls):
    return {'context':{'id':p['id'],'revision':9,'at':0,'fps':FPS},'project':p,'revision':9,'at':0,'controls':controls,
            'drafts':[{'index':2,'text':ROWS[1]['text'],'color':ROWS[1]['color'],'fontSize':ROWS[1]['fontSize'],'duration':ROWS[1]['duration']},
                      {'index':0,'text':ROWS[0]['text'],'color':ROWS[0]['color'],'fontSize':ROWS[0]['fontSize'],'duration':ROWS[0]['duration']}],
            'confirmed':True,'maxTime':1800,'font':FONT}
# Pass exact captured product JS bytes to Node; no product script filesystem require.
NODE_CODE="""'use strict'; const fs=require('node:fs'), vm=require('node:vm'), crypto=require('node:crypto'), assert=require('node:assert/strict');
const raw=fs.readFileSync(0);assert(raw.length>0&&raw.length<=2097152);const req=JSON.parse(raw.toString('utf8'));
assert.deepEqual(Object.keys(req).sort(),['arguments','source']);const src=Buffer.from(req.source,'base64');
assert(crypto.createHash('sha256').update(src).digest('hex')==='1a38ee396bc035e18d2573810d277e9e94a3e3f86c967917233fa49eab1593e5');
assert(Array.isArray(req.arguments)&&req.arguments.length>=1&&req.arguments.length<=12);
const sandbox=vm.createContext({module:{exports:{}},args:req.arguments});vm.runInContext(src.toString('utf8'),sandbox,{timeout:1500});
const result=vm.runInContext('args.map(a=>module.exports.draftPlan(a))',sandbox,{timeout:1500});process.stdout.write(JSON.stringify(result));"""
def node_plans(arguments):
    import base64
    assert type(arguments)is list and 1<=len(arguments)<=12
    source=(ROOT/'static/mogrt-inspect.js').read_bytes();assert sha(source)==PLANNER_PIN
    raw=json.dumps({'arguments':arguments,'source':base64.b64encode(source).decode('ascii')},ensure_ascii=False).encode()
    assert 0<len(raw)<=CAP
    run=subprocess.run([NODE,'-e',NODE_CODE],input=raw,stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=ROOT,timeout=5,check=True)
    assert len(run.stdout)<=16384 and run.stderr==b'';return json.loads(run.stdout)
def append_plan(baseline,plan):
    import copy
    assert plan==expected_plan();result=copy.deepcopy(baseline)
    for i,row in enumerate(plan['rows']):
        result['clips'].append({'id':'native-draft-'+str(i),'trackId':plan['trackId'],'kind':'text','sourceIn':0,**row})
    return result
def exact_graph(actual,baseline):
    for key in ('assets','tracks','id','width','height','fps','name'):assert actual[key]==baseline[key]
    assert actual['id']==TARGET and len(actual['clips'])==3 and actual['clips'][0]==baseline['clips'][0]
    for i,(c,row) in enumerate(zip(actual['clips'][1:],ROWS,strict=True)):
        assert all(c.get(k)==v for k,v in row.items()) and c['id']=='native-draft-'+str(i) and c['kind']=='text' and c['trackId']=='visual' and c['sourceIn']==0
        assert c['x']==c['y']==.5 and c['scale']==c['opacity']==1 and c['rotation']==0 and c['textAlign']=='center'
def bad_plans(args,blocked):
    import copy
    def changed(i,key,value):
        p=copy.deepcopy(args);p['drafts'][i][key]=value;return p
    return [args|{'at':1},args|{'revision':10},args|{'confirmed':False},plan_args(blocked,args['controls']),
            changed(0,'index',1),changed(0,'index',0),changed(0,'fontSize',241),changed(0,'duration',31),
            changed(0,'color','#FF0000'),changed(0,'text','   ')]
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
def render_one(api,directory,project,index):
    import io,zipfile,struct
    frame=0 if index==0 else FPS
    req={**project,'exportRange':{'in':frame/FPS,'out':(frame+1)/FPS},'exportFormat':'pngSequence'}
    result=api.post(RENDER,req,202);token=result['id'];assert ID.fullmatch(token) and token not in api.tokens;api.tokens.add(token)
    deadline=time.monotonic()+16
    while True:
        status=api.get('/api/render/'+token)
        if status['state']=='complete':break
        assert status['state'] in ('queued','rendering') and time.monotonic()<deadline
        time.sleep(.15)
    name=status['filename'];assert type(name)is str and re.fullmatch(r'Fixed synthetic titles · PNG sequence · range · [0-9]{8}-[0-9]{6}-'+token+r'\.zip',name)
    path=directory/'data'/'exports'/name;st=path.lstat();assert stat.S_ISREG(st.st_mode) and st.st_uid==os.geteuid() and st.st_nlink==1 and not st.st_mode&0o077 and 0<st.st_size<=CAP
    data=path.read_bytes();assert len(data)==st.st_size==status['size']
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
    reserved_denied();subprocess.run([sys.executable,'-I','-S','-B','-c',sys._cut_mogrt_draft_bootstrap_code,'control'],check=True,timeout=4,stdin=subprocess.DEVNULL)
    stage('policy');body=declaration_archive();assert 0<len(body)<16384;input_file=directory/'declaration.zip'
    with input_file.open('xb') as f:f.write(body)
    data=directory/'data';data.mkdir(mode=0o700)
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True;stage('server')
        prior=api.post('/api/save',project(PRIOR))['project'];blocked=api.post('/api/save',project(BLOCKED,True))['project']
        baseline=api.post('/api/save',project(TARGET))['project'];initial=inventory(data)
        report=api.post(INSPECT,body);assert report['mode']=='metadata-only'
        controls=report['controls'];assert len(controls)==3 and [(i,c['value']) for i,c in enumerate(controls) if c['kind']=='text']==[(0,'Original A'),(2,'Original B')]
        assert inventory(data)==initial;stage('preview')
        args=plan_args(baseline,controls);plan,*refusals=node_plans([args,*bad_plans(args,blocked)])
        assert plan==expected_plan() and refusals==[None]*10 and inventory(data)==initial
        stage('nodePlan')
        saved=api.post('/api/save',append_plan(baseline,plan))['project'];exact_graph(saved,baseline)
        reopened=api.get('/api/project/'+TARGET)['project'];assert reopened==saved;exact_graph(reopened,baseline)
        final=inventory(data);key='projects/'+TARGET+'.cutstudio.json';assert set(final)==set(initial) and final[key]!=initial[key] and all(final[k]==v for k,v in initial.items() if k!=key)
        stage('native')
        api.post(INSPECT,b'not a zip',400);api.post(INSPECT,body,415,content_type='application/json');assert inventory(data)==final
        assert api.get('/api/project/'+PRIOR)['project']==prior and api.get('/api/project/'+BLOCKED)['project']==blocked and input_file.read_bytes()==body
        stage('refusals')
        outputs={render_one(api,directory,reopened,i) for i in range(2)};assert len(outputs)==2
        after=inventory(data);assert set(after)==set(final)|outputs and all(after[k]==v for k,v in final.items())
        assert not list((data/'media').iterdir()) and input_file.read_bytes()==body
        stage('render')
    assert inventory(data)==after and input_file.read_bytes()==body
    stage('cleanup');stage('accepted')
    proof={'nativeInspectReadOnly':True,'exactNodeDraftPlan':True,'declaredTextControls':2,'explicitDrafts':2,'declarationOrderExact':True,
        'textColorSizeDurationExact':True,'nativeDefaultPositionExact':True,'nativeSaveReopen':True,'existingAndPriorProjectsUnchanged':True,
        'invalidOrStaleDraftRefusals':10,'invalidInspectRefusals':2,'refusalsUnchanged':True,'syntheticDeclarationUnchanged':True,
        'nativeOneFramePngOutputs':2,'nativePngColorsAndTransparencyVerified':True,'noMediaAssets':True,'kernelLoopbackVerified':True,'ownedServerCleanup':True,
        'browserVerified':False,'uiApplyUndoRedoVerified':False,'glyphShapeParityVerified':False,'adobeHostVerified':False,'originalMogrtRenderVerified':False,'mcpVerified':False,'qaCompleted':False}
    print('MOGRT_DRAFT HTTP proof: '+json.dumps(proof,sort_keys=True),flush=True)

if __name__=='__main__':
    assert len(sys.argv)==3
    if sys.argv[1]=='--serve':serve(Path(sys.argv[2]))
    else:assert sys.argv[1]=='--fixture';fixture(Path(sys.argv[2]))
