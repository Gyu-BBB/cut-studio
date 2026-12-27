"""Held synthetic ordinary PNG timeline-used package acceptance."""
import contextlib,hashlib,http.client,json,os,re,selectors,signal,stat,subprocess,sys,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OPT='CUT_STUDIO_QA_GUARDED_COMBINED_SMOKE_HTTP'
CAP=2*1024*1024
FF="/opt/homebrew/bin/ffmpeg"
FP="/opt/homebrew/bin/ffprobe"
ID=re.compile(r"[0-9a-f]{32}")
FPS=30;W=H=720
SOURCE_NAMES=('fixed-vignette.png','fixed-blue.png')
PRIOR='a'*32;TARGETS=('b'*32,)
NODE='/opt/homebrew/bin/node'
MODULES={'/clip-groups.js': '12e532a6ca1125a7f6bd858001b489477929a0bc6f87191afc88dca80f6c0fb8', '/region-lift.js': 'd0e9a61c6c53be5d5fa2d89b05e1a5540dba676d7808cc0f16087535d7718a3e', '/region-extract.js': '8ef9e4c9ea8c04733325ddbb1a111a374867476c5eba28e143472e928e58a3f4'}
RENDER='/api/render-range'
SCOPE='비네팅은 검증된 단일 SDR RGB8/RGBA8 PNG 정지 클립에서만 지원해요.'
SOURCE_ERROR='비네팅은 검증된 단일 SDR RGB8/RGBA8 PNG 원본만 지원해요.'

def stage(name):print('COMBINED_SMOKE HTTP stage: '+name,flush=True)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def owned(mode,directory):
    assert mode in ('--fixture','--serve') and ROOT==Path('/private/tmp/cut-combined-group-vignette-smoke-268')==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('combined-smoke-http-owned-')
    s=directory.lstat();assert stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700
    assert all(os.environ.get(k)==str(directory) for k in ('TMPDIR','TMP','TEMP')) and Path(os.environ['HOME'])==directory/'home'
    assert Path(sys.executable).resolve(strict=True)==Path('/opt/homebrew/bin/python3').resolve(strict=True)
    if mode=='--fixture':assert os.getpid()==os.getsid(0)==os.getpgrp() and 'CUT_STUDIO_DATA' not in os.environ
    else:
        assert os.getpid()!=os.getsid(0) and os.getsid(0)==os.getpgrp()
        data=directory/'data';assert Path(os.environ['CUT_STUDIO_DATA'])==data==data.resolve(strict=True)
        assert stat.S_IMODE(data.lstat().st_mode)==0o700 and data.lstat().st_uid==os.geteuid() and not list(data.iterdir())
    assert callable(getattr(sys,'_cut_combined_smoke_binding',None));sys._cut_combined_smoke_binding()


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
        print('COMBINED_SMOKE HTTP ready: '+str(app.server_port),flush=True)
        try:app.serve_forever()
        except KeyboardInterrupt:pass


@contextlib.contextmanager
def endpoint(directory):
    env=dict(os.environ,CUT_STUDIO_DATA=str(directory/'data'))
    with subprocess.Popen([sys.executable,'-I','-S','-B','-c',sys._cut_combined_smoke_bootstrap_code,'serve',str(directory)],cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=sys.stderr) as proc:
        try:
            os.set_blocking(proc.stdout.fileno(),False);line=b'';deadline=time.monotonic()+12
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                while not line.endswith(b'\n'):
                    assert len(line)<128 and time.monotonic()<deadline and sel.select(max(0,deadline-time.monotonic()))
                    b=os.read(proc.stdout.fileno(),128-len(line));assert b;line+=b
            match=re.fullmatch(rb'COMBINED_SMOKE HTTP ready: ([0-9]{1,5})\n',line);assert match
            yield Api(int(match.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2);raise RuntimeError('COMBINED_SMOKE server cleanup timeout') from None
            assert proc.returncode==0


def inventory(data):
    out={};size=0
    for p in sorted(data.rglob('*')):
        s=p.lstat();assert s.st_uid==os.geteuid() and not s.st_mode&0o077 and len(out)<48
        key=str(p.relative_to(data))
        if stat.S_ISDIR(s.st_mode):out[key]=('dir',stat.S_IMODE(s.st_mode))
        else:
            assert stat.S_ISREG(s.st_mode) and s.st_nlink==1 and 0<s.st_size<=CAP;size+=s.st_size;assert size<=8*CAP
            out[key]=('file',s.st_size,sha(owned_read(p)))
    return out


def owned_read(path):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    try:
        before=os.fstat(fd);stamp=lambda s:(s.st_dev,s.st_ino,s.st_uid,s.st_mode,s.st_nlink,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
        assert stat.S_ISREG(before.st_mode) and before.st_uid==os.geteuid() and before.st_nlink==1 and not before.st_mode&0o077 and 0<before.st_size<=CAP
        with os.fdopen(fd,'rb',closefd=False) as f:raw=f.read(before.st_size+1)
        assert len(raw)==before.st_size and stamp(before)==stamp(os.fstat(fd))==stamp(path.lstat())
        return raw
    finally:os.close(fd)


import copy,io,struct,zlib,zipfile

class Api:
    def __init__(self,port):
        assert type(port)is int and 1024<port<=65535 and port not in (8768,18768)
        self.port=port;self.tokens=set();self.projects={PRIOR,*TARGETS}
    def call(self,method,route,status,body=None,name=None,revision=None):
        posts={'/api/assets':'upload',RENDER:'render','/api/save':'save','/api/clip-groups/ordinary-copy':'copy','/api/marker-range/plan':'marker','/api/package/export':'package','/api/package/used-preview':'packageUsed'}
        assert method=='POST' and route in posts or method=='GET' and (route=='/api/health' or route in {'/api/project/'+i for i in self.projects} or route in MODULES or route in {'/api/render/'+i for i in self.tokens})
        headers={'X-Cut-Studio':'local'}
        if revision is not None:
            assert route=='/api/save' and re.fullmatch('[0-9a-f]{64}',revision);headers['X-Cut-Group-Revision']=revision
        if method=='POST':
            if route=='/api/assets':
                assert name in SOURCE_NAMES and type(body)is bytes
                headers.update({'Content-Type':'application/octet-stream','X-Filename':name})
            else:
                assert name is None and type(body)is dict
                body=json.dumps(body,separators=(',',':')).encode();headers['Content-Type']='application/json'
            assert 0<len(body)<=CAP
        else:assert body is None and name is None
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=15)) as c:
            c.request(method,route,body=body,headers=headers)
            with c.getresponse() as resp:
                raw=resp.read(CAP+1);assert len(raw)<=CAP
                if resp.status!=status:
                    kind=posts.get(route,'module' if route in MODULES else 'health' if route=='/api/health' else 'renderStatus' if route.startswith('/api/render/') else 'reopen')
                    print('COMBINED_SMOKE HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':resp.status}),flush=True);raise AssertionError('HTTP mismatch')
                if route in MODULES:
                    assert resp.getheader('Content-Type','').startswith('text/javascript') and 0<len(raw)<=65536 and sha(raw)==MODULES[route];return raw
                assert resp.getheader('Content-Type','').startswith('application/json')
                return json.loads(raw)
    def post(self,route,body,status=200,name=None,revision=None):return self.call('POST',route,status,body,name,revision)
    def get(self,route):return self.call('GET',route,200)

def chunk(k,b):return struct.pack('>I',len(b))+k+b+struct.pack('>I',zlib.crc32(k+b)&0xffffffff)
def authored_pixel(x,y):
    # Three horizontal strips: opaque, semi-transparent and fully transparent.
    # Fixed RGB avoids interpolation or chroma ambiguity.
    if y>=480:return (0,0,0,0)
    return (200,100,50,255 if y<240 else 128)

def authored_png(w=W,h=H,extra=b''):
    rows=b''.join(b'\0'+bytes(authored_pixel(0,y))*w for y in range(h))
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,6,0,0,0))+extra+chunk(b'IDAT',zlib.compress(rows))+chunk(b'IEND',b'')
def authored_sources():
    rows=(b'\0'+bytes((50,100,200,255))*W)*H
    blue=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',W,H,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(rows))+chunk(b'IEND',b'')
    return authored_png(),blue
def project(pid,asset,fx=None):
    c={'id':'picture','kind':asset['type'],'trackId':'v','assetId':asset['id'],'start':0,'duration':1/FPS,'sourceIn':0}
    if fx is not None:c['effects']=[fx]
    return {'id':pid,'version':1,'name':'Fixed vignette proof','width':W,'height':H,'fps':FPS,'tracks':[{'id':'v','name':'Visual','type':'visual'}],'assets':[{'id':asset['id']}],'clips':[c]}
def effect(strength,enabled=True):return {'type':'centeredVignette','enabled':enabled,'vignetteStrength':strength}

def render_request(p):return {**p,'exportFormat':'pngSequence'}
def wait_render(api,p,failed=False):
    result=api.post(RENDER,render_request(p),202);token=result['id'];assert ID.fullmatch(token) and token not in api.tokens;api.tokens.add(token)
    deadline=time.monotonic()+14
    while True:
        status=api.get('/api/render/'+token)
        if status['state'] in ('complete','failed'):break
        assert status['state'] in ('queued','rendering') and time.monotonic()<deadline;time.sleep(.15)
    if failed:
        assert status['state']=='failed' and status['error']==SOURCE_ERROR and not status.get('filename') and not status.get('url')
    else:assert status['state']=='complete'
    return token,status
def render_one(api,directory,p,index,expected_frame):
    assert (index,expected_frame) in ((0,0),(1,0),(2,1))
    token,status=wait_render(api,p)
    name=status['filename'];assert type(name)is str and re.fullmatch(r'Fixed vignette proof · PNG sequence · range · [0-9]{8}-[0-9]{6}-'+token+r'\.zip',name)
    archive=owned_read(directory/'data'/'exports'/name)
    assert len(archive)==status['size']
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        member,=z.infolist();assert member.filename==f'frame_{expected_frame:08d}.png' and member.compress_type==zipfile.ZIP_STORED and 0<member.file_size<=CAP
        image=z.read(member)
    assert image[:8]==b'\x89PNG\r\n\x1a\n' and image[12:16]==b'IHDR' and struct.unpack('>IIBBBBB',image[16:29])==(W,H,8,6,0,0,0)
    candidate=directory/f'vignette-output-{index}.png'
    with candidate.open('xb') as f:f.write(image)
    raw=subprocess.run([FF,'-v','error','-nostdin','-threads','1','-f','image2','-pattern_type','none','-protocol_whitelist','file','-i',str(candidate),
        '-frames:v','1','-filter_threads','1','-pix_fmt','rgba','-threads','1','-f','rawvideo','pipe:1'],
        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL,timeout=6,check=True).stdout
    assert len(raw)==W*H*4
    return 'exports/'+name,raw
def oracle(raw,strength):
    # Independent integer rational round-half-up: no product evaluator.
    # Full native composited RGB may differ by one code for FFmpeg rounding;
    # alpha must match exactly on every authored sample.
    den=200*W*W*H*H
    for y in range(H):
        r,g,b,a=authored_pixel(0,y)
        dy=(2*y+1-H)**2*W*W
        for x in range(W):
            num=den-strength*((2*x+1-W)**2*H*H+dy)
            i=4*(y*W+x);out=raw[i:i+4];assert out[3]==a
            for val,actual in zip((r,g,b),out[:3],strict=True):
                expected=(2*val*num+den)//(2*den)
                assert abs(actual-expected)<=1


GROUP_CODE="'use strict';const fs=require('node:fs'),vm=require('node:vm'),crypto=require('node:crypto'),assert=require('node:assert/strict');\nconst raw=fs.readFileSync(0);assert(raw.length>0&&raw.length<=2097152);const req=JSON.parse(raw.toString('utf8'));\nassert.deepEqual(Object.keys(req).sort(),['mode','project','source']);const src=Buffer.from(req.source,'base64');assert(crypto.createHash('sha256').update(src).digest('hex')==='12e532a6ca1125a7f6bd858001b489477929a0bc6f87191afc88dca80f6c0fb8');assert(['create','dissolve'].includes(req.mode));\nconst sandbox=vm.createContext({module:{exports:{}},p:req.project,mode:req.mode});vm.runInContext(src.toString('utf8'),sandbox,{timeout:1500});\nconst result=vm.runInContext(`(()=>{const g=module.exports;const plan=mode==='create'?g.create(p,['red','blue'],'fixed-group'):g.dissolve(p,'fixed-group');if(!plan.error)g.applyMetadata(p,plan);return {plan,project:p,valid:g.valid(p)};})()`,sandbox,{timeout:1500});process.stdout.write(JSON.stringify(result));"
REGION_CODE="'use strict';const fs=require('node:fs'),vm=require('node:vm'),crypto=require('node:crypto'),assert=require('node:assert/strict');\nconst raw=fs.readFileSync(0);assert(raw.length>0&&raw.length<=2097152);const req=JSON.parse(raw.toString('utf8'));\nassert.deepEqual(Object.keys(req).sort(),['active','empty','extract','lift','ordinary']);\nfunction load(key,pin){const b=Buffer.from(req[key],'base64');assert(crypto.createHash('sha256').update(b).digest('hex')===pin);const box=vm.createContext({module:{exports:{}}});vm.runInContext(b.toString('utf8'),box,{timeout:1500});return box.module.exports;}\nconst l=load('lift','d0e9a61c6c53be5d5fa2d89b05e1a5540dba676d7808cc0f16087535d7718a3e');\nconst e=load('extract','8ef9e4c9ea8c04733325ddbb1a111a374867476c5eba28e143472e928e58a3f4');\nconst before=JSON.stringify([req.active,req.empty,req.ordinary]),range={in:0,out:1/30};\nfunction lift(p){return l.plan({...p,exportRange:range},'visual','region-lift-new');}\nfunction extract(p){return e.plan({...p,exportRange:range},['visual'],{visual:'region-extract-new'});}\nconst bad=[req.active].flatMap(p=>[lift(p),extract(p)]);\nconst result={bad,unchanged:before===JSON.stringify([req.active,req.empty,req.ordinary])};\nprocess.stdout.write(JSON.stringify(result));"

def canonical(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def revision(v):return sha(canonical(v))

def node(code,request):
    assert code in (GROUP_CODE,REGION_CODE)
    raw=json.dumps(request,ensure_ascii=False,allow_nan=False).encode();assert 0<len(raw)<=CAP
    run=subprocess.run([NODE,'-e',code],input=raw,stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=ROOT,timeout=5,check=True)
    assert 0<len(run.stdout)<=65536 and run.stderr==b'';return json.loads(run.stdout)

def group_op(src,mode,p):
    import base64
    assert sha(src)==MODULES['/clip-groups.js'] and mode in ('create','dissolve')
    return node(GROUP_CODE,{'mode':mode,'project':p,'source':base64.b64encode(src).decode('ascii')})

def record(aids):
    first,second=aids
    return [{'id':'fixed-group','members':[{'clipId':'blue','trackId':'visual','kind':'image','assetId':second,'offsetFrames':1,'durationFrames':1,'sourceInFrame':0,'avPeerId':None},
                    {'clipId':'red','trackId':'visual','kind':'image','assetId':first,'offsetFrames':0,'durationFrames':1,'sourceInFrame':0,'avPeerId':None}]}]

def predict_group(base,aids,empty=False):
    out=copy.deepcopy(base);out['version']=2;out['clipGroups']=[] if empty else record(aids)
    for c in out['clips']:
        for k,v in {'scale':1,'rotation':0,'volume':1,'brightness':0,'contrast':1,'saturation':1}.items():
            assert type(c[k])is int and c[k]==v;c[k]=float(v)
    return out

def verify_group(api,data,reply,want):
    token=revision(want)
    assert set(reply)=={'project','groupRevision'} and canonical(reply['project'])==canonical(want) and reply['groupRevision']==token
    assert canonical(api.get('/api/project/'+want['id']))==canonical(reply)
    stored=json.loads(owned_read(data/'projects'/(want['id']+'.cutstudio.json')))
    assert canonical(stored)==canonical(want) and revision(stored)==token
    return token

def graph(aids):
    return {'id':TARGETS[0],'version':1,'name':'Fixed vignette proof','width':W,'height':H,'fps':FPS,
      'tracks':[{'id':'visual','name':'Visual','type':'visual'}],'assets':[{'id':i} for i in aids],
      'clips':[{'id':'red','kind':'image','trackId':'visual','assetId':aids[0],'start':0,'duration':1/FPS,'sourceIn':0,'effects':[effect(60)]},
               {'id':'blue','kind':'image','trackId':'visual','assetId':aids[1],'start':1/FPS,'duration':1/FPS,'sourceIn':0}],
      'markers':[{'id':'marker-one','name':'First','time':1/FPS},{'id':'marker-two','name':'End','time':2/FPS}],
      'exportRange':{'in':0,'out':1/FPS}}

def marker_request(p):
    return {'projectId':p['id'],'version':p['version'],'fps':p['fps'],'markers':[{'id':m['id'],'time':m['time']} for m in p['markers']],
       'clips':[{'id':c['id'],'trackId':c['trackId'],'start':c['start'],'duration':c['duration'],'matteTrack':None} for c in p['clips']],
       'range':p['exportRange'],'startId':'marker-one','endId':'marker-two'}

def changed(before,after,key):
    assert set(before)==set(after) and before[key]!=after[key] and all(after[k]==v for k,v in before.items() if k!=key)

def added(before,after,keys):
    assert set(after)==set(before)|keys and all(after[k]==v for k,v in before.items())

def fixture(directory):
    owned('--fixture',directory)
    from seatbelt_loopback_child import loopback_ok,reserved_denied
    loopback_ok();reserved_denied();subprocess.run([sys.executable,'-I','-S','-B','-c',sys._cut_combined_smoke_bootstrap_code,'control'],check=True,timeout=4,stdin=subprocess.DEVNULL)
    stage('policy');data=directory/'data';data.mkdir(mode=0o700)
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True;stage('server')
        served={r:api.get(r) for r in MODULES};stage('modules')
        raws=authored_sources();assets=[api.post('/api/assets',b,201,n)['asset'] for b,n in zip(raws,SOURCE_NAMES,strict=True)]
        aids=[a['id'] for a in assets];assert len(set(aids))==2 and all(ID.fullmatch(i) and i not in api.projects for i in aids)
        assert all(a['type']=='image' and not a['hasAudio'] and (a['width'],a['height'])==(W,H) for a in assets)
        paths=[data/'media'/(i+'.png') for i in aids];assert all(owned_read(p)==b for p,b in zip(paths,raws,strict=True));stage('upload')
        prior=api.post('/api/save',project(PRIOR,assets[0]))['project']
        base=api.post('/api/save',graph(aids))['project'];assert api.get('/api/project/'+base['id'])['project']==base
        assert base['clips'][0]['effects']==[effect(60)] and [round(c['start']*FPS) for c in base['clips']]==[0,1]
        baseline=inventory(data);key='projects/'+TARGETS[0]+'.cutstudio.json';stage('saved')
        res=group_op(served['/clip-groups.js'],'create',base);active=predict_group(base,aids)
        assert res=={'plan':{'groups':record(aids),'version':2,'memberIds':['blue','red']},'project':active,'valid':True}
        token=verify_group(api,data,api.post('/api/save',res['project']),active)
        current=inventory(data);changed(baseline,current,key);stage('groupCreated')
        path,pixels=render_one(api,directory,active,0,0);oracle(pixels,60)
        after=inventory(data);added(current,after,{path});current=after;stage('groupRender')
        assert api.post('/api/marker-range/plan',marker_request(active),400)['error']
        import base64
        req={'active':active,'empty':active,'ordinary':base,'lift':base64.b64encode(served['/region-lift.js']).decode(),'extract':base64.b64encode(served['/region-extract.js']).decode()}
        assert node(REGION_CODE,req)=={'bad':[{'error':'special'}]*2,'unchanged':True}
        unsupported='그룹 네이티브 프로젝트는 이 작업에서 지원하지 않아요. 모든 그룹을 해제한 뒤 일반 프로젝트 사본을 만드세요.'
        assert api.post('/api/package/export',active,400)=={'error':unsupported}
        assert api.post('/api/package/used-preview',active,400)=={'error':unsupported}
        assert api.post(RENDER,{**active,'exportFormat':'flacPcm24'},400)=={'error':unsupported}
        assert inventory(data)==current;stage('groupRefusals')
        res=group_op(served['/clip-groups.js'],'dissolve',active);empty=predict_group(base,aids,True)
        assert res=={'plan':{'groups':[],'version':2,'memberIds':['blue','red']},'project':empty,'valid':True}
        assert verify_group(api,data,api.post('/api/save',res['project'],revision=token),empty)!=token
        after=inventory(data);changed(current,after,key);current=after;stage('groupDissolved')
        reply=api.post('/api/clip-groups/ordinary-copy',{'project':empty,'acknowledged':True},201)
        assert set(reply)=={'project'};ordinary=reply['project'];pid=ordinary['id'];assert ID.fullmatch(pid) and pid not in api.projects and pid not in aids
        want={**empty,'id':pid,'version':1};del want['clipGroups'];assert canonical(ordinary)==canonical(want)
        api.projects.add(pid);assert canonical(api.get('/api/project/'+pid))==canonical(reply)
        copykey='projects/'+pid+'.cutstudio.json';after=inventory(data);added(current,after,{copykey});current=after;stage('ordinaryCopy')
        path,ordinary_pixels=render_one(api,directory,ordinary,1,0);oracle(ordinary_pixels,60);assert ordinary_pixels==pixels
        after=inventory(data);added(current,after,{path});current=after;stage('ordinaryRender')
        plan=api.post('/api/marker-range/plan',marker_request(ordinary))
        assert plan=={'projectId':pid,'fps':FPS,'startId':'marker-one','endId':'marker-two','startFrame':1,'endFrameExclusive':2,'timelineEndFrame':2,'changed':True};stage('markerPlanExact')
        edited={**ordinary,'exportRange':{'in':1/FPS,'out':2/FPS}}
        saved=api.post('/api/save',edited)['project'];assert canonical(saved)==canonical(edited) and canonical(api.get('/api/project/'+pid)['project'])==canonical(edited)
        after=inventory(data);changed(current,after,copykey);current=after;stage('markerSaveExact')
        path,blue=render_one(api,directory,edited,2,1);stage('markerThirdDecoded')
        assert all(abs(v-(50,100,200)[i%4])<=1 if i%4!=3 else v==255 for i,v in enumerate(blue))
        after=inventory(data);added(current,after,{path});current=after;stage('markerRange')
        assert api.get('/api/project/'+PRIOR)['project']==prior
        assert canonical(api.get('/api/project/'+TARGETS[0])['project'])==canonical(empty)
        assert all(owned_read(p)==b for p,b in zip(paths,raws,strict=True))
        assert all(current[k]==v for k,v in baseline.items() if k!=key)
    assert inventory(data)==current;stage('cleanup');stage('accepted')
    print('COMBINED_SMOKE HTTP proof: '+json.dumps(PROOF,sort_keys=True),flush=True)

PROOF={'nativeRegisteredSources': 2, 'actualServedModules': 3, 'nativeGroupSaveReopen': True, 'nativeOrdinaryCopySaveReopen': True, 'actualNodeGroupCreateDissolve': True, 'actualOneFramePngOutputs': 3, 'actualGroupedVignetteRender': True, 'fullFrameAlphaExact': True, 'groupOrdinaryVignettePixelsExact': True, 'independentRgbWithinOneLsb': True, 'fullFramePixelSamples': 1555200, 'markerRangeNativePlan': True, 'groupMarkerRangeRefusal': True, 'groupRegionRefusals': 2, 'groupPackageRefusals': 2, 'groupFlacRefusal': True, 'refusalInventoryUnchanged': True, 'priorSourceRegistryUnchanged': True, 'kernelLoopbackVerified': True, 'ownedServerCleanup': True, 'syntheticOnly': True, 'browserVerified': False, 'uiUndoRedoVerified': False, 'mcpVerified': False, 'externalHostVerified': False, 'qaCompleted': False}

if __name__=='__main__':
    assert len(sys.argv)==3 and sys.argv[1] in ('--fixture','--serve')
    (fixture if sys.argv[1]=='--fixture' else serve)(Path(sys.argv[2]))
