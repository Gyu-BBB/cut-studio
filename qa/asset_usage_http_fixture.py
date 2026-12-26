"""Held asset usage HTTP and pinned Node VM fixture; fixed synthetic media only."""
import contextlib,hashlib,http.client,json,os,re,selectors,signal,stat,subprocess,sys,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OPT='CUT_STUDIO_QA_GUARDED_ASSET_USAGE_HTTP'
CAP=2*1024*1024
FF="/opt/homebrew/bin/ffmpeg"
FP="/opt/homebrew/bin/ffprobe"
ID=re.compile(r"[0-9a-f]{32}")
FPS=30;W=H=720;NODE='/opt/homebrew/bin/node'
PRIOR='a'*32;TARGET='b'*32
USAGE_PIN='a50b56c8fd49fad09763a232299b460ed9b509cad8d1132fc3aa6ce81d1452c6'
RETIME_PIN='c73f02963a3aef19e4b15b782d2f9cbb551ec0d64270b4127b41b2026e761485'
SOURCE_NAMES=('fixed-usage-video.mp4','fixed-usage-green.png','fixed-usage-blue.png')


def stage(name):print('ASSET_USAGE HTTP stage: '+name,flush=True)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def owned(mode,directory):
    assert mode in ('--fixture','--serve') and ROOT==Path('/private/tmp/cut-kdl-asset-usage-228')==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('asset-usage-http-owned-')
    s=directory.lstat();assert stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700
    assert all(os.environ.get(k)==str(directory) for k in ('TMPDIR','TMP','TEMP')) and Path(os.environ['HOME'])==directory/'home'
    assert Path(sys.executable).resolve(strict=True)==Path('/opt/homebrew/bin/python3').resolve(strict=True)
    if mode=='--fixture':assert os.getpid()==os.getsid(0)==os.getpgrp() and 'CUT_STUDIO_DATA' not in os.environ
    else:
        assert os.getpid()!=os.getsid(0) and os.getsid(0)==os.getpgrp()
        data=directory/'data';assert Path(os.environ['CUT_STUDIO_DATA'])==data==data.resolve(strict=True)
        assert stat.S_IMODE(data.lstat().st_mode)==0o700 and data.lstat().st_uid==os.geteuid() and not list(data.iterdir())
    assert callable(getattr(sys,'_cut_asset_usage_binding',None));sys._cut_asset_usage_binding()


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
        print('ASSET_USAGE HTTP ready: '+str(app.server_port),flush=True)
        try:app.serve_forever()
        except KeyboardInterrupt:pass


@contextlib.contextmanager
def endpoint(directory):
    env=dict(os.environ,CUT_STUDIO_DATA=str(directory/'data'))
    with subprocess.Popen([sys.executable,'-I','-S','-B','-c',sys._cut_asset_usage_bootstrap_code,'serve',str(directory)],cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=sys.stderr) as proc:
        try:
            os.set_blocking(proc.stdout.fileno(),False);line=b'';deadline=time.monotonic()+12
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                while not line.endswith(b'\n'):
                    assert len(line)<128 and time.monotonic()<deadline and sel.select(max(0,deadline-time.monotonic()))
                    b=os.read(proc.stdout.fileno(),128-len(line));assert b;line+=b
            match=re.fullmatch(rb'ASSET_USAGE HTTP ready: ([0-9]{1,5})\n',line);assert match
            yield Api(int(match.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2);raise RuntimeError('ASSET_USAGE server cleanup timeout') from None
            assert proc.returncode==0


def png_body(rgb):
    # Independent small opaque uniform PNG, no application writer.
    import zlib,struct
    assert rgb in ((0,220,0),(0,0,220))
    def chunk(kind,body):
        return struct.pack('>I',len(body))+kind+body+struct.pack('>I',zlib.crc32(kind+body)&0xffffffff)
    raw=(b'\0'+bytes((*rgb,255))*16)*16
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',16,16,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(raw))+chunk(b'IEND',b'')


def video_command(output):
    assert output.name==SOURCE_NAMES[0] and output.is_absolute()
    # Synthetic red video with silent AAC. No music or external input.
    return [FF,'-v','error','-nostdin','-f','lavfi','-i','color=c=red:s=320x180:r=30:d=0.8',
            '-f','lavfi','-i','anullsrc=r=48000:cl=stereo','-t','0.8','-map','0:v:0','-map','1:a:0',
            '-c:v','libx264','-threads','1','-preset','ultrafast','-pix_fmt','yuv420p','-bf','0','-g','1',
            '-c:a','aac','-profile:a','aac_low','-b:a','64k','-movflags','+faststart','-fs',str(CAP),'-n',str(output)]


def fixed_sources(directory):
    video=directory/SOURCE_NAMES[0]
    subprocess.run(video_command(video),timeout=10,check=True,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL)
    info=subprocess.run([FP,'-v','error','-f','mov','-protocol_whitelist','file','-enable_drefs','0','-use_absolute_path','0',
                        '-show_streams','-of','json',str(video)],timeout=5,check=True,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE).stdout
    assert 0<len(info)<=65536
    v,a=json.loads(info)['streams']
    assert (v['codec_type'],v['codec_name'],v['width'],v['height'],v['nb_frames'],v['avg_frame_rate'])==('video','h264',320,180,'24','30/1')
    assert (a['codec_type'],a['codec_name'],a['sample_rate'],a['channels'])==('audio','aac','48000',2)
    for name,rgb in zip(SOURCE_NAMES[1:],((0,220,0),(0,0,220)),strict=True):
        with (directory/name).open('xb') as f:f.write(png_body(rgb))
    result={}
    for name in SOURCE_NAMES:
        p=directory/name;s=p.lstat()
        assert stat.S_ISREG(s.st_mode) and s.st_uid==os.geteuid() and s.st_nlink==1 and not s.st_mode&0o077 and 0<s.st_size<=CAP
        raw=p.read_bytes();assert len(raw)==s.st_size;result[name]=raw
    return result



class Api:
    def __init__(self,port):assert type(port)is int and 1024<port<=65535 and port not in (8768,18768);self.port=port
    def call(self,method,route,status,body=None,name=None):
        posts={'/api/assets':'upload','/api/save':'save'}
        gets={'/api/health','/api/project/'+PRIOR,'/api/project/'+TARGET,'/asset-usage.js','/clip-retime.js','/'}
        assert (method=='POST' and route in posts) or (method=='GET' and route in gets)
        assert status in (200,201)
        headers={'X-Cut-Studio':'local'}
        if method=='POST':
            if name is not None:
                assert route=='/api/assets' and name in SOURCE_NAMES and type(body)is bytes
                headers.update({'Content-Type':'application/octet-stream','X-Filename':name})
            else:
                assert route=='/api/save' and type(body)is dict
                body=json.dumps(body,separators=(',',':'),ensure_ascii=False).encode();headers['Content-Type']='application/json'
            assert 0<len(body)<=CAP
        else:assert body is None and name is None
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=12)) as c:
            c.request(method,route,body=body,headers=headers)
            with c.getresponse() as resp:
                raw=resp.read(CAP+1);assert len(raw)<=CAP
                if resp.status!=status:
                    kind=posts.get(route,'health' if route=='/api/health' else 'reopen' if route.startswith('/api/project/') else 'static')
                    print('ASSET_USAGE HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':resp.status}),flush=True);raise AssertionError('HTTP mismatch')
                content=resp.getheader('Content-Type','')
                if route in ('/asset-usage.js','/clip-retime.js','/'):
                    assert content.startswith('text/html' if route=='/' else 'text/javascript');return raw
                assert content.startswith('application/json');return json.loads(raw)
    def post(self,route,body,status=200,**kwargs):return self.call('POST',route,status,body,**kwargs)
    def get(self,route):return self.call('GET',route,200)


def inventory(data,ids):
    """Only registered synthetic files and fixed project IDs; stable FD hashes."""
    assert len(ids)==3 and len(set(ids))==3 and all(ID.fullmatch(x) for x in ids)
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
    fd=os.open(data,flags)
    try:
        root=os.fstat(fd);assert root.st_uid==os.geteuid() and stat.S_IMODE(root.st_mode)==0o700
        assert set(os.listdir(fd))=={'media','projects','exports'}
        out={}
        for name in ('media','projects','exports'):
            child=os.open(name,flags,dir_fd=fd)
            try:
                ds=os.fstat(child);assert ds.st_dev==root.st_dev and ds.st_uid==root.st_uid and stat.S_IMODE(ds.st_mode)==0o700
                allowed=({i+Path(n).suffix for i,n in zip(ids,SOURCE_NAMES,strict=True)}|{i+'.json' for i in ids}) if name=='media' else {PRIOR+'.cutstudio.json',TARGET+'.cutstudio.json'} if name=='projects' else set()
                assert set(os.listdir(child))==allowed
                for file in sorted(allowed):
                    r=os.open(file,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=child)
                    try:
                        s=os.fstat(r);assert stat.S_ISREG(s.st_mode) and s.st_uid==root.st_uid and s.st_dev==root.st_dev
                        assert s.st_nlink==1 and not stat.S_IMODE(s.st_mode)&0o077 and 0<s.st_size<=CAP
                        with os.fdopen(os.dup(r),'rb') as f:raw=f.read(CAP+1)
                        after=os.fstat(r)
                        assert len(raw)==s.st_size and (s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)==(after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns)
                        out[name+'/'+file]=sha(raw)
                    finally:os.close(r)
            finally:os.close(child)
        return out
    finally:os.close(fd)


def project(pid,ids):
    assert pid in (PRIOR,TARGET) and len(ids)==3 and len(set(ids))==3
    v=ids[0]
    def clip(id,track,start,length,source):
        return {'id':id,'kind':'video','trackId':track,'assetId':v,'start':start/FPS,'duration':length/FPS,'sourceIn':source/FPS}
    return {'version':1,'id':pid,'name':'Fixed source usage','width':W,'height':H,'fps':FPS,
            'assets':[{'id':a} for a in ids],'tracks':[{'id':'v1','type':'visual','name':'Track one'},{'id':'v2','type':'visual','name':'Track two'}],
            'clips':[clip('third','v2',15,6,14),clip('first','v1',2,5,3),clip('second','v2',2,4,8)]}


def expected_rows(v):
    # Independent literal integer-frame oracle; does not reuse native planner.
    def row(cid,track,order,trackname,start,end,src,srcend):
        return {'assetId':v,'clipId':cid,'trackId':track,'trackName':trackname,'trackOrder':order,'kind':'video',
                'start':start,'end':end,'sourceMode':'range','sourceStart':src,'sourceEnd':srcend}
    return [row('first','v1',0,'Track one',2,7,3,8),row('second','v2',1,'Track two',2,6,8,12),row('third','v2',1,'Track two',15,21,14,20)]


NODE_CODE=r'''const fs=require('node:fs'),vm=require('node:vm'),crypto=require('node:crypto');
const s=fs.readFileSync(0,'utf8');if(s.length>262144)throw Error('bounds');const x=JSON.parse(s);
const sha=v=>crypto.createHash('sha256').update(v,'utf8').digest('hex');
if(sha(x.usage)!=='a50b56c8fd49fad09763a232299b460ed9b509cad8d1132fc3aa6ce81d1452c6'||sha(x.retime)!=='c73f02963a3aef19e4b15b782d2f9cbb551ec0d64270b4127b41b2026e761485')throw Error('source pin');
const scope=vm.createContext(Object.create(null),{codeGeneration:{strings:false,wasm:false}});
const run=t=>vm.runInContext(t,scope,{timeout:1500});
run('var module={exports:{}};');run(x.retime);run('var retime=module.exports;module={exports:{}};');run(x.usage);
scope.payload=JSON.stringify({project:x.project,oldRow:x.oldRow,currentRow:x.currentRow,asset:x.asset});
const out=run(`const input=JSON.parse(payload),api=module.exports,p=input.project,before=JSON.stringify(p),g=api.build(p,retime);
  if(!g)throw Error('invalid saved graph');
  const rows=Array.from(g.rows,([id,r])=>[id,r]);
  const timecodes=rows.find(x=>x[0]===input.asset)[1].map(r=>[api.timecode(r.start,g.fps),api.timecode(r.end,g.fps),api.timecode(r.sourceStart,g.fps),api.timecode(r.sourceEnd,g.fps)]);
  const current=api.resolve(g,p.id,input.asset,input.currentRow);
  const removed=api.resolve(g,p.id,input.asset,input.oldRow);
  const moved=api.resolve(g,p.id,input.asset,{...input.currentRow,start:input.currentRow.start+1});
  const foreign=api.resolve(g,'foreign-project',input.asset,input.currentRow);
  JSON.stringify({rows,timecodes,current,removed,moved,foreign,unchanged:before===JSON.stringify(p)})`);
process.stdout.write(out);'''


def node_projection(usage,retime,p,old,current,asset):
    assert sha(usage)==USAGE_PIN and sha(retime)==RETIME_PIN
    payload=json.dumps({'usage':usage.decode(),'retime':retime.decode(),'project':p,'oldRow':old,'currentRow':current,'asset':asset},ensure_ascii=False,separators=(',',':')).encode()
    assert 0<len(payload)<=262144
    raw=subprocess.run([NODE,'--max-old-space-size=64','-e',NODE_CODE],input=payload,stdout=subprocess.PIPE,check=True,timeout=6).stdout
    assert 0<len(raw)<=32768;return json.loads(raw)


def oracle(ids,rows,removed=False):
    if removed:
        times=[['00:00:02','00:00:06','00:00:08','00:00:12'],['00:00:15','00:00:21','00:00:14','00:00:20']]
        shown=rows[1:];old=None
    else:
        times=[['00:00:02','00:00:07','00:00:03','00:00:08'],['00:00:02','00:00:06','00:00:08','00:00:12'],['00:00:15','00:00:21','00:00:14','00:00:20']]
        shown=rows;old=rows[0]
    return {'rows':[[ids[0],shown],[ids[1],[]],[ids[2],[]]],'timecodes':times,'current':rows[1],'removed':old,'moved':None,'foreign':None,'unchanged':True}


def fixture(directory):
    owned('--fixture',directory)
    from seatbelt_loopback_child import loopback_ok,reserved_denied
    loopback_ok();reserved_denied();subprocess.run([sys.executable,'-I','-S','-B','-c',sys._cut_asset_usage_bootstrap_code,'control'],check=True,timeout=4,stdin=subprocess.DEVNULL)
    stage('policy');data=directory/'data';data.mkdir(mode=0o700)
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True;stage('server')
        usage,retime=api.get('/asset-usage.js'),api.get('/clip-retime.js')
        assert sha(usage)==USAGE_PIN and sha(retime)==RETIME_PIN and b'/asset-usage.js' in api.get('/')
        sources=fixed_sources(directory);source_sha={n:sha(b) for n,b in sources.items()}
        assets=[api.post('/api/assets',sources[n],201,name=n)['asset'] for n in SOURCE_NAMES];ids=[a['id'] for a in assets]
        assert len(set(ids))==3 and all(ID.fullmatch(x) for x in ids)
        assert [a['type'] for a in assets]==['video','image','image'] and assets[0]['hasAudio'] is True
        stage('upload')
        prior=api.post('/api/save',project(PRIOR,ids))['project']
        base=api.post('/api/save',project(TARGET,ids))['project']
        assert base==api.get('/api/project/'+TARGET)['project'] and prior==api.get('/api/project/'+PRIOR)['project']
        assert dict(prior,id=TARGET)==base and [a['id'] for a in base['assets']]==ids
        original=inventory(data,ids)
        for aid,n in zip(ids,SOURCE_NAMES,strict=True):assert original['media/'+aid+Path(n).suffix]==source_sha[n]
        stage('baseline');rows=expected_rows(ids[0]);result=node_projection(usage,retime,base,rows[0],rows[1],ids[0])
        assert result==oracle(ids,rows) and inventory(data,ids)==original;stage('node')
        # Explicit fixture edit via existing native save only; not attributed to UI undo.
        expected=dict(base,clips=[c for c in base['clips'] if c['id']!='first'])
        saved=api.post('/api/save',expected)['project'];reopened=api.get('/api/project/'+TARGET)['project']
        assert saved==expected==reopened;after=inventory(data,ids);key='projects/'+TARGET+'.cutstudio.json'
        assert set(after)==set(original) and after[key]!=original[key] and all(after[k]==v for k,v in original.items() if k!=key)
        stage('removal')
        after_projection=node_projection(usage,retime,reopened,rows[0],rows[1],ids[0]);assert after_projection==oracle(ids,rows,True)
        assert inventory(data,ids)==after and api.get('/api/project/'+PRIOR)['project']==prior
        stage('stale')
    assert inventory(data,ids)==after
    for n,pin in source_sha.items():
        f=directory/n;st=f.lstat();assert stat.S_ISREG(st.st_mode) and st.st_uid==os.geteuid() and st.st_nlink==1
        fd=os.open(f,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        try:
            assert os.fstat(fd).st_ino==st.st_ino
            with os.fdopen(os.dup(fd),'rb') as source:assert sha(source.read(CAP+1))==pin
        finally:os.close(fd)
    stage('cleanup');stage('accepted')
    proof={'actualNodeVm':True,'nativeRegisteredSources':3,'initialUses':3,'usedTracks':2,'zeroUseAssets':2,
          'exactTimelineAndSourceRanges':True,'exactSequenceTimecodes':True,'nativeSaveReopen':True,
          'removedUseCount':2,'staleRemovedRefused':True,'mismatchedGeometryRefused':True,'foreignProjectRefused':True,
          'readOnlyProjectionUnchanged':True,'priorProjectAndSourceBytesUnchanged':True,
          'exactStaticAssetBytes':True,'kernelLoopbackVerified':True,'ownedServerCleanup':True,
          'browserVerified':False,'keyboardFocusVerified':False,'uiUndoRedoVerified':False,
          'nativeRenderVerified':False,'mcpVerified':False,'qaCompleted':False}
    print('ASSET_USAGE HTTP proof: '+json.dumps(proof,sort_keys=True),flush=True)


if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('Explicit private guarded fixture mode required.')
    mode,directory=sys.argv[1],Path(sys.argv[2])
    if mode=='--serve':serve(directory)
    elif mode=='--fixture':fixture(directory)
    else:raise SystemExit('Unknown guarded fixture mode.')
