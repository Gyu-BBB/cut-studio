"""Held asset tags HTTP and pinned Node VM fixture; fixed synthetic stills only."""
import contextlib,hashlib,http.client,json,os,re,selectors,signal,stat,subprocess,sys,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OPT='CUT_STUDIO_QA_GUARDED_ASSET_TAGS_HTTP'
CAP=2*1024*1024
FF="/opt/homebrew/bin/ffmpeg"
FP="/opt/homebrew/bin/ffprobe"
ID=re.compile(r"[0-9a-f]{32}")
FPS=30;W=H=720;NODE='/opt/homebrew/bin/node'
PRIOR='a'*32;TARGET='b'*32
TAG_PIN='5b85c55139f190cfa401f1f3c1c7f08ae97df668029537e2e0bf0b121dc16bc5'
SOURCE_NAMES=tuple('fixed-tag-'+str(i)+'.png' for i in range(6))


def stage(name):print('ASSET_TAGS HTTP stage: '+name,flush=True)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def owned(mode,directory):
    assert mode in ('--fixture','--serve') and ROOT==Path('/private/tmp/cut-kdl-media-tags-230')==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('asset-tags-http-owned-')
    s=directory.lstat();assert stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700
    assert all(os.environ.get(k)==str(directory) for k in ('TMPDIR','TMP','TEMP')) and Path(os.environ['HOME'])==directory/'home'
    assert Path(sys.executable).resolve(strict=True)==Path('/opt/homebrew/bin/python3').resolve(strict=True)
    if mode=='--fixture':assert os.getpid()==os.getsid(0)==os.getpgrp() and 'CUT_STUDIO_DATA' not in os.environ
    else:
        assert os.getpid()!=os.getsid(0) and os.getsid(0)==os.getpgrp()
        data=directory/'data';assert Path(os.environ['CUT_STUDIO_DATA'])==data==data.resolve(strict=True)
        assert stat.S_IMODE(data.lstat().st_mode)==0o700 and data.lstat().st_uid==os.geteuid() and not list(data.iterdir())
    assert callable(getattr(sys,'_cut_asset_tags_binding',None));sys._cut_asset_tags_binding()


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
        print('ASSET_TAGS HTTP ready: '+str(app.server_port),flush=True)
        try:app.serve_forever()
        except KeyboardInterrupt:pass


@contextlib.contextmanager
def endpoint(directory):
    env=dict(os.environ,CUT_STUDIO_DATA=str(directory/'data'))
    with subprocess.Popen([sys.executable,'-I','-S','-B','-c',sys._cut_asset_tags_bootstrap_code,'serve',str(directory)],cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=sys.stderr) as proc:
        try:
            os.set_blocking(proc.stdout.fileno(),False);line=b'';deadline=time.monotonic()+12
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                while not line.endswith(b'\n'):
                    assert len(line)<128 and time.monotonic()<deadline and sel.select(max(0,deadline-time.monotonic()))
                    b=os.read(proc.stdout.fileno(),128-len(line));assert b;line+=b
            match=re.fullmatch(rb'ASSET_TAGS HTTP ready: ([0-9]{1,5})\n',line);assert match
            yield Api(int(match.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2);raise RuntimeError('ASSET_TAGS server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):
        assert type(port)is int and 1024<port<=65535 and port not in (8768,18768);self.port=port;self.projects={PRIOR,TARGET}
    def call(self,method,route,status=200,body=None,*,name=None,content_type='application/json',authority=True):
        posts={'/api/assets':'upload','/api/save':'save','/api/asset-tags/plan':'plan','/api/package/export':'package','/api/package/import':'package','/api/exchange/export':'exchange'}
        gets={'/api/health','/asset-tags.js','/'}|{'/api/project/'+i for i in self.projects}
        assert (method=='POST' and route in posts) or (method=='GET' and route in gets)
        assert status in (200,201,400,403)
        headers={'X-Cut-Studio':'local'} if authority else {}
        if method=='POST':
            if name is not None:
                assert route=='/api/assets' and name in SOURCE_NAMES and type(body)is bytes
                headers['X-Filename']=name;content_type='application/octet-stream'
            if type(body)is not bytes:body=json.dumps(body,separators=(',',':'),ensure_ascii=False).encode()
            assert 0<len(body)<=CAP;headers['Content-Type']=content_type
        else:assert body is None
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=12)) as c:
            c.request(method,route,body=body,headers=headers)
            with c.getresponse() as resp:
                raw=resp.read(CAP+1);assert len(raw)<=CAP
                if resp.status!=status:
                    kind=posts.get(route,'health' if route=='/api/health' else 'reopen' if route.startswith('/api/project/') else 'static')
                    print('ASSET_TAGS HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':resp.status}),flush=True);raise AssertionError('HTTP mismatch')
                content=resp.getheader('Content-Type','')
                if route in ('/asset-tags.js','/','/api/package/export') and status==200:
                    assert content.startswith('text/javascript' if route.endswith('.js') else 'text/html' if route=='/' else 'application/zip');return raw
                assert content.startswith('application/json');return json.loads(raw)
    def post(self,route,body,status=200,**kwargs):return self.call('POST',route,status,body,**kwargs)
    def get(self,route):return self.call('GET',route)


def png_body(rgb):
    import zlib,struct
    def chunk(kind,body):return struct.pack('>I',len(body))+kind+body+struct.pack('>I',zlib.crc32(kind+body)&0xffffffff)
    raw=(b'\0'+bytes((*rgb,255))*16)*16
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',16,16,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(raw))+chunk(b'IEND',b'')


def inventory(data,assets,projects):
    """Private fixed PNG/id namespace, stable no-follow descriptor hashes only."""
    assert len(set(assets))==len(assets) and len(assets) in (6,12) and all(ID.fullmatch(i) for i in assets)
    assert len(projects) in (1,2,3) and all(ID.fullmatch(i) for i in projects)
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW;fd=os.open(data,flags)
    try:
        root=os.fstat(fd);assert root.st_uid==os.geteuid() and stat.S_IMODE(root.st_mode)==0o700
        assert set(os.listdir(fd))=={'media','projects','exports'}
        out={}
        for name in ('media','projects','exports'):
            child=os.open(name,flags,dir_fd=fd)
            try:
                ds=os.fstat(child);assert ds.st_dev==root.st_dev and ds.st_uid==root.st_uid and stat.S_IMODE(ds.st_mode)==0o700
                allowed={i+ext for i in assets for ext in ('.png','.json')} if name=='media' else {i+'.cutstudio.json' for i in projects} if name=='projects' else set()
                assert set(os.listdir(child))==allowed
                for file in sorted(allowed):
                    r=os.open(file,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=child)
                    try:
                        s=os.fstat(r);assert stat.S_ISREG(s.st_mode) and s.st_uid==root.st_uid and s.st_dev==root.st_dev and s.st_nlink==1 and not stat.S_IMODE(s.st_mode)&0o077 and 0<s.st_size<=65536
                        with os.fdopen(os.dup(r),'rb') as f:raw=f.read(65537)
                        after=os.fstat(r);assert len(raw)==s.st_size and (s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)==(after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns)
                        out[name+'/'+file]=sha(raw)
                    finally:os.close(r)
            finally:os.close(child)
        return out
    finally:os.close(fd)

TAGS=[{'id':'x','name':'Alpha','color':'red'},{'id':'y','name':'Beta','color':'blue'},{'id':'z','name':'Gamma','color':'green'}]
PLAN='/api/asset-tags/plan';SAVE='/api/save'


def project(pid,ids):
    assert pid in (PRIOR,TARGET) and len(ids)==6
    return {'version':1,'id':pid,'name':'Owned tagged project','width':1280,'height':720,'fps':30,'assets':[{'id':i} for i in ids],
            'tracks':[{'id':'visual','type':'visual','name':'Visual'}],'clips':[]}


def expected(ids):
    return {'tags':TAGS,'assignments':dict(zip(ids,[['x'],['x'],['x','y'],['y'],['z'],['z']],strict=True))}


def req(d,ids,edit):return {'metadata':d,'assetIds':ids,'edit':edit}


NODE_CODE=r'''const fs=require('node:fs'),vm=require('node:vm'),crypto=require('node:crypto');
const raw=fs.readFileSync(0,'utf8');if(raw.length>262144)throw Error('bounds');const x=JSON.parse(raw);
if(crypto.createHash('sha256').update(x.source,'utf8').digest('hex')!=='5b85c55139f190cfa401f1f3c1c7f08ae97df668029537e2e0bf0b121dc16bc5')throw Error('pin');
const scope=vm.createContext(Object.create(null),{codeGeneration:{strings:false,wasm:false}}),run=s=>vm.runInContext(s,scope,{timeout:1500});
run('var module={exports:{}};');run(x.source);scope.payload=JSON.stringify(x.project);
process.stdout.write(run(`const p=JSON.parse(payload),before=JSON.stringify(p),a=module.exports,d=p.assetTags,ids=p.assets.map(x=>x.id);
  JSON.stringify({and:ids.filter(i=>a.matches(d,i,['x','y'],'and')),or:ids.filter(i=>a.matches(d,i,['x','y'],'or')),clear:ids.filter(i=>a.matches(d,i,[],'and')),unchanged:before===JSON.stringify(p)})`));'''


def filter_projection(source,p,ids):
    assert sha(source)==TAG_PIN
    payload=json.dumps({'source':source.decode('utf8'),'project':p},separators=(',',':')).encode();assert len(payload)<=262144
    raw=subprocess.run([NODE,'--max-old-space-size=64','-e',NODE_CODE],input=payload,stdout=subprocess.PIPE,check=True,timeout=6).stdout
    assert 0<len(raw)<=8192
    assert json.loads(raw)=={'and':[ids[2]],'or':ids[:4],'clear':ids,'unchanged':True}


def fixture(directory):
    owned('--fixture',directory)
    from seatbelt_loopback_child import loopback_ok,reserved_denied
    loopback_ok();reserved_denied();subprocess.run([sys.executable,'-I','-S','-B','-c',sys._cut_asset_tags_bootstrap_code,'control'],check=True,timeout=4,stdin=subprocess.DEVNULL)
    stage('policy');data=directory/'data';data.mkdir(mode=0o700)
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True;stage('server')
        source=api.get('/asset-tags.js');assert sha(source)==TAG_PIN and b'/asset-tags.js' in api.get('/')
        pngs=[png_body(rgb) for rgb in ((255,0,0),(0,255,0),(0,0,255),(255,255,0),(0,255,255),(255,0,255))]
        assets=[api.post('/api/assets',body,201,name=n)['asset'] for n,body in zip(SOURCE_NAMES,pngs,strict=True)]
        ids=[a['id'] for a in assets];assert len(set(ids))==6 and all(ID.fullmatch(i) for i in ids) and all(a['type']=='image' for a in assets);stage('upload')
        prior=api.post(SAVE,project(PRIOR,ids))['project'];assert 'assetTags' not in prior and api.get('/api/project/'+PRIOR)['project']==prior
        initial=inventory(data,ids,(PRIOR,));stage('legacy')
        d={'tags':[],'assignments':{}}
        for tag in TAGS:
            result=api.post(PLAN,req(d,ids,{'action':'create','tag':tag}));d={'tags':d['tags']+[tag],'assignments':{}};assert result=={'metadata':d,'changed':True}
        for tag,picks in (('x',ids[:3]),('y',ids[2:4]),('z',ids[4:])):
            result=api.post(PLAN,req(d,ids,{'action':'add','tagId':tag,'assetIds':picks}));assign={**d['assignments']};
            for i in picks:assign[i]=assign.get(i,[])+[tag]
            d={'tags':TAGS,'assignments':assign};assert result=={'metadata':d,'changed':True}
        assert d==expected(ids) and inventory(data,ids,(PRIOR,))==initial;stage('plan')
        saved=api.post(SAVE,dict(prior,id=TARGET,assetTags=d))['project'];assert saved==dict(prior,id=TARGET,assetTags=d)==api.get('/api/project/'+TARGET)['project']
        before=inventory(data,ids,(PRIOR,TARGET));assert all(before[k]==v for k,v in initial.items());stage('save-reopen')
        filter_projection(source,saved,ids);assert inventory(data,ids,(PRIOR,TARGET))==before;stage('filter')
        bad=[b'{',b'{"metadata":{},"metadata":{}}',req(d,ids,{'action':'create','tag':{'id':'new','name':'New','color':'bad'}}),req(d,ids,{'action':'add','tagId':'x','assetIds':['foreign']})]
        for v in bad:api.post(PLAN,v,400)
        valid=req(d,ids,{'action':'remove','tagId':'x','assetIds':[ids[0]]})
        api.post(PLAN,valid,400,content_type='text/plain');api.post(PLAN,valid,403,authority=False)
        removed=api.post(PLAN,req(d,ids,{'action':'delete','tagId':'y'}))['metadata'];assert removed=={'tags':[TAGS[0],TAGS[2]],'assignments':{ids[0]:['x'],ids[1]:['x'],ids[2]:['x'],ids[4]:['z'],ids[5]:['z']}}
        api.post(PLAN,req(removed,ids,{'action':'add','tagId':'y','assetIds':[ids[0]]}),400)
        api.post(SAVE,dict(saved,assetTags={'tags':TAGS,'assignments':{'foreign':['x']}}),400);api.post('/api/exchange/export',saved,400)
        assert inventory(data,ids,(PRIOR,TARGET))==before;stage('refusals')
        package=api.post('/api/package/export',saved);assert package[:4]==b'PK\x03\x04'
        imported=api.post('/api/package/import',package,201,content_type='application/zip')['project'];pid=imported['id'];new=[a['id'] for a in imported['assets']]
        assert ID.fullmatch(pid) and pid not in (PRIOR,TARGET) and len(set(new))==6 and not set(new)&set(ids) and all(ID.fullmatch(i) for i in new)
        api.projects.add(pid);assert imported==api.get('/api/project/'+pid)['project'] and imported['assetTags']==expected(new)
        assert [a['name'] for a in imported['assets']]==list(SOURCE_NAMES)
        filter_projection(source,imported,new);after=inventory(data,ids+new,(PRIOR,TARGET,pid));assert all(after[k]==v for k,v in before.items())
        for i,src,n in zip(ids,pngs,new,strict=True):assert after['media/'+i+'.png']==sha(src)==after['media/'+n+'.png']
        assert api.get('/api/project/'+PRIOR)['project']==prior and api.get('/api/project/'+TARGET)['project']==saved;stage('package')
    assert inventory(data,ids+new,(PRIOR,TARGET,pid))==after;stage('cleanup');stage('accepted')
    proof={'actualNodeVm':True,'nativeRegisteredSources':6,'createdTags':3,'taggedAssets':6,'exactAndMatches':1,'exactOrMatches':4,'exactNativeSaveReopen':True,'legacyAbsent':True,'readOnlyPlansUnchanged':True,'invalidRequestsRefused':6,'invalidSaveRefused':True,'deletedTagPlanStaleRefused':True,'unsupportedExchangeRefused':True,'packageRemappedAssets':6,'packageTagsExact':True,'priorProjectsAndSourceBytesUnchanged':True,'exactStaticAssetBytes':True,'kernelLoopbackVerified':True,'ownedServerCleanup':True,'browserVerified':False,'uiUndoRedoVerified':False,'staleUiRevisionVerified':False,'nativeRelinkVerified':False,'mcpVerified':False,'qaCompleted':False}
    print('ASSET_TAGS HTTP proof: '+json.dumps(proof,sort_keys=True),flush=True)


if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('Explicit private guarded fixture mode required.')
    mode,directory=sys.argv[1],Path(sys.argv[2])
    if mode=='--serve':serve(directory)
    elif mode=='--fixture':fixture(directory)
    else:raise SystemExit('Unknown guarded fixture mode.')
