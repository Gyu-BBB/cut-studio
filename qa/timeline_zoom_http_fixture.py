"""Explicit owned timeline zoom native graph and pinned Node VM fixture; no browser, media or SDK process."""
import contextlib
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import selectors
import signal
import stat
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
OPT='CUT_STUDIO_QA_GUARDED_TIMELINE_ZOOM_HTTP'
FF='/opt/homebrew/bin/ffmpeg'
NODE='/opt/homebrew/bin/node'
ZOOM_PIN='f055ebfa017453a7d68bf05fc2117f1eec0b7470f415e02a3fa0ce0b4f102273'
ID=re.compile(r'[0-9a-f]{32}')
CAP=2*1024*1024


def stage(name):
    print('TIMELINE_ZOOM HTTP stage: '+name,flush=True)


def owned(mode,directory):
    assert mode in ('--fixture','--serve')
    assert ROOT==Path('/private/tmp/cut-kux11-timeline-zoom-229')==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('timeline-zoom-http-owned-')
    s=directory.stat(follow_symlinks=False)
    assert stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700
    assert all(os.environ.get(k)==str(directory) for k in ('TMPDIR','TMP','TEMP'))
    assert Path(os.environ['HOME'])==directory/'home'
    assert Path(sys.executable).resolve(strict=True)==Path('/opt/homebrew/bin/python3').resolve(strict=True)
    if mode=='--fixture':
        assert os.getpid()==os.getsid(0)==os.getpgrp() and 'CUT_STUDIO_DATA' not in os.environ
    else:
        assert os.getpid()!=os.getsid(0) and os.getsid(0)==os.getpgrp()
        data=directory/'data'
        assert Path(os.environ['CUT_STUDIO_DATA'])==data==data.resolve(strict=True)
        ds=data.stat(follow_symlinks=False)
        assert stat.S_ISDIR(ds.st_mode) and stat.S_IMODE(ds.st_mode)==0o700 and ds.st_uid==os.geteuid()
        # Only a new private application root, no pre-existing children.
        assert not list(data.iterdir())
    assert callable(getattr(sys,'_cut_timeline_zoom_binding',None));sys._cut_timeline_zoom_binding()


def serve(directory):
    owned('--serve',directory)
    from seatbelt_loopback_child import reserved_denied
    reserved_denied()
    import server
    assert server.ROOT==ROOT and server.DATA==directory/'data'
    assert server.FFMPEG==FF and server.FFPROBE=='/opt/homebrew/bin/ffprobe'
    # Do not call server.seed() or read any demo/user files.
    for p in (server.MEDIA,server.PROJECTS,server.EXPORTS):p.mkdir(mode=0o700)
    with server.LocalServer(('127.0.0.1',0),server.Handler) as app:
        assert 1024<app.server_port<=65535 and app.server_port not in (8768,18768)
        print('TIMELINE_ZOOM HTTP ready: '+str(app.server_port),flush=True)
        try:app.serve_forever()
        except KeyboardInterrupt:pass


@contextlib.contextmanager
def endpoint(directory):
    env=dict(os.environ,CUT_STUDIO_DATA=str(directory/'data'))
    with subprocess.Popen([sys.executable,'-I','-S','-B','-c',sys._cut_timeline_zoom_bootstrap_code,'serve',str(directory)],
            cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=sys.stderr) as proc:
        try:
            os.set_blocking(proc.stdout.fileno(),False)
            line=b'';deadline=time.monotonic()+12
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                while not line.endswith(b'\n'):
                    assert len(line)<128 and time.monotonic()<deadline
                    assert sel.select(max(0,deadline-time.monotonic()))
                    block=os.read(proc.stdout.fileno(),128-len(line));assert block
                    line+=block
            m=re.fullmatch(rb'TIMELINE_ZOOM HTTP ready: ([0-9]{1,5})\n',line);assert m
            yield Api(int(m.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2)
                    raise RuntimeError('TIMELINE_ZOOM server cleanup timeout') from None
            assert proc.returncode==0


def inventory(data,ids):
    """Fixed namespace and no-follow stable file bytes; no media read possible."""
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
                allowed={i+'.cutstudio.json' for i in ids} if name=='projects' else set()
                assert set(os.listdir(child))==allowed
                for file in sorted(allowed):
                    r=os.open(file,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=child)
                    try:
                        s=os.fstat(r);assert stat.S_ISREG(s.st_mode) and s.st_uid==root.st_uid and s.st_dev==root.st_dev
                        assert s.st_nlink==1 and not stat.S_IMODE(s.st_mode)&0o077 and 0<s.st_size<=65536
                        with os.fdopen(os.dup(r),'rb') as f:raw=f.read(65537)
                        after=os.fstat(r)
                        assert len(raw)==s.st_size and (s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)==(after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns)
                        out[file]=hashlib.sha256(raw).hexdigest()
                    finally:os.close(r)
            finally:os.close(child)
        return out
    finally:os.close(fd)


RATES=(24,30,60);IDS=('a'*32,'b'*32,'c'*32)


class Api:
    def __init__(self,port):
        assert type(port) is int and 1024<port<=65535 and port not in (8768,18768)
        self.port=port

    def call(self,method,route,status=200,body=None):
        gets={'/api/health','/timeline-view-zoom.js','/'}|{'/api/project/'+i for i in IDS}
        assert (method=='GET' and route in gets) or (method=='POST' and route=='/api/save')
        headers={'X-Cut-Studio':'local'}
        if method=='POST':
            assert type(body) is dict and body.get('id') in IDS
            body=json.dumps(body,separators=(',',':'),ensure_ascii=False).encode();assert len(body)<=65536
            headers['Content-Type']='application/json'
        else:assert body is None
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=12)) as conn:
            conn.request(method,route,body=body,headers=headers)
            with conn.getresponse() as resp:
                raw=resp.read(CAP+1);assert len(raw)<=CAP
                if resp.status!=status:
                    kind='save' if route=='/api/save' else 'health' if route=='/api/health' else 'reopen' if route.startswith('/api/project/') else 'static'
                    print('TIMELINE_ZOOM HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':resp.status}),flush=True)
                    raise AssertionError('HTTP mismatch')
                content=resp.getheader('Content-Type','')
                if route in ('/timeline-view-zoom.js','/'):
                    assert content.startswith('text/javascript' if route.endswith('.js') else 'text/html');return raw
                assert content.startswith('application/json');return json.loads(raw)

    def get(self,route):return self.call('GET',route)
    def save(self,p):return self.call('POST','/api/save',body=p)['project']


def project(pid,fps):
    assert (pid,fps) in tuple(zip(IDS,RATES,strict=True))
    def title(id,track,start,length):
        return {'id':id,'kind':'text','trackId':track,'start':start/fps,'duration':length/fps,'text':'Fixed synthetic title','fontFamily':'Arial','fontSize':48,'color':'#ffffff'}
    # Independent frame layouts with three different actual project end drivers.
    # 24fps marker end, 30fps export-range end, 60fps clip end.
    tail=(599*fps if fps!=60 else 600*fps-fps//2)
    return {'version':1,'id':pid,'name':'Owned timeline zoom','width':1280,'height':720,'fps':fps,'assets':[],
            'tracks':[{'id':'v1','type':'visual','name':'Track one'},{'id':'v2','type':'visual','name':'Track two'}],
            'clips':[title('short','v1',60*fps,1),title('threshold','v2',65*fps,24),title('selection','v1',100*fps,100*fps),title('tail','v2',tail,fps//2)],
            'markers':[{'id':'end-marker','name':'Owned marker','time':600 if fps==24 else 598}],
            'exportRange':{'in':590,'out':600 if fps==30 else 599}}


def exact_native_graph(actual,expected):
    assert actual['id']==expected['id'] and actual['fps']==expected['fps'] and actual['assets']==[]
    assert [t['id'] for t in actual['tracks']]==['v1','v2']
    assert actual['markers']==expected['markers'] and actual['exportRange']==expected['exportRange']
    assert len(actual['clips'])==4
    for got,want in zip(actual['clips'],expected['clips'],strict=True):
        assert all(got.get(k)==want[k] for k in ('id','kind','trackId','text','fontFamily','fontSize','color'))
        assert round(got['start']*actual['fps'])==round(want['start']*actual['fps'])
        assert round(got['duration']*actual['fps'])==round(want['duration']*actual['fps'])


NODE_CODE=r'''const fs=require('node:fs'),vm=require('node:vm'),crypto=require('node:crypto');
const raw=fs.readFileSync(0,'utf8');if(raw.length>262144)throw Error('bounds');const x=JSON.parse(raw);
if(crypto.createHash('sha256').update(x.source,'utf8').digest('hex')!=='f055ebfa017453a7d68bf05fc2117f1eec0b7470f415e02a3fa0ce0b4f102273')throw Error('source pin');
const scope=vm.createContext(Object.create(null),{codeGeneration:{strings:false,wasm:false}});
const run=t=>vm.runInContext(t,scope,{timeout:1500});run('var module={exports:{}};');run(x.source);
scope.payload=JSON.stringify(x.project);
const result=run(`const p=JSON.parse(payload),before=JSON.stringify(p),z=module.exports;
  const short=p.clips.find(c=>c.id==='short'),threshold=p.clips.find(c=>c.id==='threshold'),sel=p.clips.find(c=>c.id==='selection'),v={width:800,header:136,scroll:0};
  const end=z.projectEnd(p),full=z.fit(v,0,end),selection=z.fit(v,sel.start,sel.start+sel.duration);
  const low=[z.interaction(full.zoom,p.fps,short.duration),z.interaction(full.zoom,p.fps,sel.duration)];
  const detail=[z.interaction(p.fps,p.fps,short.duration),z.interaction(p.fps,p.fps,threshold.duration),z.interaction(72,p.fps,short.duration)];
  const steps=[];let current=72,view={...v,scroll:4056};
  for(let i=0;i<20;i++){const a=z.anchor(view,current,i%2?72:144,{pointer:400});steps.push([a.zoom,a.time,a.scroll]);current=a.zoom;view.scroll=a.scroll;}
  const visible=z.anchor({...v,scroll:7000},72,130,{playhead:sel.start}),off=z.anchor({...v,scroll:7000},72,130,{playhead:end});
  const edge=z.fit({width:160,header:136,scroll:0},0,1800),extent=z.extent(1800,z.MIN,2000,136);
  JSON.stringify({fps:p.fps,end,full,selection,low,detail,steps,visible:[visible.x,visible.time,visible.scroll],off:[off.x,off.time,off.scroll],
    overview:z.overview(full.zoom,p.fps),edge:edge.fits,extent,ticks:z.tickSpacing(z.MIN),clamps:[z.clampScroll(-1,1500,800),z.clampScroll(1000,1500,800)],unchanged:before===JSON.stringify(p)})`);
process.stdout.write(result);'''


def node_projection(source,p):
    assert hashlib.sha256(source).hexdigest()==ZOOM_PIN
    payload=json.dumps({'source':source.decode('utf8'),'project':p},ensure_ascii=False,separators=(',',':')).encode()
    assert 0<len(payload)<=262144
    raw=subprocess.run([NODE,'--max-old-space-size=64','-e',NODE_CODE],input=payload,stdout=subprocess.PIPE,check=True,timeout=6).stdout
    assert 0<len(raw)<=32768;return json.loads(raw)


def oracle(got,fps):
    # Literal expected values derived from fixed native title geometry,
    # not imported or inferred from product functions.
    assert set(got)=={'fps','end','full','selection','low','detail','steps','visible','off','overview','edge','extent','ticks','clamps','unchanged'}
    assert got['fps']==fps and got['end']==600 and got['overview'] is True and got['unchanged'] is True
    near=lambda a,b: abs(a-b)<=1e-7
    assert got['full']['zoom']==1.08 and got['full']['scroll']==-6 and got['full']['fits'] is True
    assert got['selection']['zoom']==6.52 and near(got['selection']['scroll'],646) and got['selection']['fits'] is True
    for row,width in zip(got['low'],(1.08/fps,108),strict=True):
        assert near(row['width'],width) and row['pointer'] is False and row['keyboard'] is False
    for row,width,pointer in zip(got['detail'],(1,24,72/fps),(False,True,False),strict=True):
        assert near(row['width'],width) and row['pointer'] is pointer and row['keyboard'] is True
    assert len(got['steps'])==20
    for i,(zoom,t,scroll) in enumerate(got['steps']):
        assert zoom==(72 if i%2 else 144) and near(t,60) and near(scroll,4056 if i%2 else 8376)
    assert got['visible']==[336,100,12800]
    assert got['off']==[468,600,77668]
    assert got['edge'] is False and got['extent']==1805 and got['ticks']==1200 and got['clamps']==[0,700]


def fixture(directory):
    owned('--fixture',directory)
    from seatbelt_loopback_child import loopback_ok,reserved_denied
    stage('policy');loopback_ok();reserved_denied()
    subprocess.run([sys.executable,'-I','-S','-B','-c',sys._cut_timeline_zoom_bootstrap_code,'control'],check=True,timeout=4,stdin=subprocess.DEVNULL)
    data=directory/'data';data.mkdir(mode=0o700)
    stage('server')
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True
        source=api.get('/timeline-view-zoom.js');assert hashlib.sha256(source).hexdigest()==ZOOM_PIN
        html=api.get('/');assert b'/timeline-view-zoom.js' in html and b'id="timeline-zoom-mode"' in html
        assert inventory(data,())=={}
        saved=[]
        for pid,fps in zip(IDS,RATES,strict=True):
            expected=project(pid,fps);p=api.save(expected);exact_native_graph(p,expected)
            assert p==api.get('/api/project/'+pid)['project'];saved.append(p)
        stage('save-reopen');baseline=inventory(data,IDS)
        for p,fps in zip(saved,RATES,strict=True):oracle(node_projection(source,p),fps)
        stage('node');assert inventory(data,IDS)==baseline
        for p in saved:assert api.get('/api/project/'+p['id'])['project']==p
        stage('unchanged')
    assert inventory(data,IDS)==baseline;stage('cleanup');stage('accepted')
    proof={'actualNodeVm':True,'nativeProjectsSavedReopened':3,'nativeTitleClips':12,'testedFps':3,
          'logicalAnchorSteps':60,'nativeProjectEndsExact':True,'fitProjectAndSelection':True,
          'overviewAndNarrowThresholds':True,'offscreenPlayheadAnchor':True,'clampsAndRulerBounded':True,
          'exactStaticAssetBytes':True,'nativeProjectBytesUnchanged':True,'noMediaFiles':True,
          'kernelLoopbackVerified':True,'ownedServerCleanup':True,'browserVerified':False,
          'physicalAnchorVerified':False,'pointerKeyboardImeVerified':False,'accessibilityVerified':False,
          'nativeRenderVerified':False,'mcpVerified':False,'qaCompleted':False}
    print('TIMELINE_ZOOM HTTP proof: '+json.dumps(proof,sort_keys=True),flush=True)


if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('Explicit private guarded fixture mode required.')
    mode,directory=sys.argv[1],Path(sys.argv[2])
    if mode=='--serve':serve(directory)
    elif mode=='--fixture':fixture(directory)
    else:raise SystemExit('Unknown guarded fixture mode.')
