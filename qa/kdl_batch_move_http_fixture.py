"""Held exact native batch movement HTTP fixture; fixed synthetic media only."""
import contextlib,hashlib,http.client,json,os,re,selectors,signal,stat,subprocess,sys,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OPT='CUT_STUDIO_QA_GUARDED_KDL_BATCH_MOVE_HTTP'
CAP=2*1024*1024
FF="/opt/homebrew/bin/ffmpeg"
FP="/opt/homebrew/bin/ffprobe"
ID=re.compile(r"[0-9a-f]{32}")
FPS=30;W=H=720;NODE='/opt/homebrew/bin/node'
PRIOR='a'*32;TARGET='b'*32
RENDER='/api/render-range'
PLANNER_PIN='9194989335e5d5b5ba0fb758c58519bc7fcec8a370a84f280bb6d4a6d3c81888'
SOURCE_NAMES=('fixed-batch-video.mp4','fixed-batch-green.png','fixed-batch-blue.png')


def stage(name):print('KDL_BATCH_MOVE HTTP stage: '+name,flush=True)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def owned(mode,directory):
    assert mode in ('--fixture','--serve') and ROOT==Path('/private/tmp/cut-kdl-batch-move-native-proof-226')==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('kdl-batch-move-http-owned-')
    s=directory.lstat();assert stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700
    assert all(os.environ.get(k)==str(directory) for k in ('TMPDIR','TMP','TEMP')) and Path(os.environ['HOME'])==directory/'home'
    assert Path(sys.executable).resolve(strict=True)==Path('/opt/homebrew/bin/python3').resolve(strict=True)
    if mode=='--fixture':assert os.getpid()==os.getsid(0)==os.getpgrp() and 'CUT_STUDIO_DATA' not in os.environ
    else:
        assert os.getpid()!=os.getsid(0) and os.getsid(0)==os.getpgrp()
        data=directory/'data';assert Path(os.environ['CUT_STUDIO_DATA'])==data==data.resolve(strict=True)
        assert stat.S_IMODE(data.lstat().st_mode)==0o700 and data.lstat().st_uid==os.geteuid() and not list(data.iterdir())
    assert callable(getattr(sys,'_cut_kdl_batch_move_binding',None));sys._cut_kdl_batch_move_binding()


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
        print('KDL_BATCH_MOVE HTTP ready: '+str(app.server_port),flush=True)
        try:app.serve_forever()
        except KeyboardInterrupt:pass


@contextlib.contextmanager
def endpoint(directory):
    env=dict(os.environ,CUT_STUDIO_DATA=str(directory/'data'))
    with subprocess.Popen([sys.executable,'-I','-S','-B','-c',sys._cut_kdl_batch_move_bootstrap_code,'serve',str(directory)],cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=sys.stderr) as proc:
        try:
            os.set_blocking(proc.stdout.fileno(),False);line=b'';deadline=time.monotonic()+12
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                while not line.endswith(b'\n'):
                    assert len(line)<128 and time.monotonic()<deadline and sel.select(max(0,deadline-time.monotonic()))
                    b=os.read(proc.stdout.fileno(),128-len(line));assert b;line+=b
            match=re.fullmatch(rb'KDL_BATCH_MOVE HTTP ready: ([0-9]{1,5})\n',line);assert match
            yield Api(int(match.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2);raise RuntimeError('KDL_BATCH_MOVE server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):assert type(port)is int and 1024<port<=65535 and port not in (8768,18768);self.port=port;self.tokens=set()
    def call(self,method,route,status,body=None,name=None):
        posts={'/api/assets':'upload',RENDER:'render','/api/save':'save'}
        assert (method=='POST' and route in posts) or (method=='GET' and (route=='/api/health' or route in ('/api/project/'+PRIOR,'/api/project/'+TARGET) or route in {'/api/render/'+t for t in self.tokens}))
        assert status in (200,201,202)
        headers={'X-Cut-Studio':'local'}
        if method=='POST':
            if name is not None:
                assert route=='/api/assets' and name in SOURCE_NAMES and type(body)is bytes
                headers.update({'Content-Type':'application/octet-stream','X-Filename':name})
            else:
                assert route!='/api/assets' and type(body)is dict
                body=json.dumps(body,separators=(',',':'),ensure_ascii=False).encode();headers['Content-Type']='application/json'
            assert 0<len(body)<=CAP
        else:assert body is None and name is None
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=12)) as c:
            c.request(method,route,body=body,headers=headers)
            with c.getresponse() as resp:
                raw=resp.read(CAP+1);assert len(raw)<=CAP
                if resp.status!=status:
                    kind=posts.get(route,'health' if route=='/api/health' else 'renderStatus' if route.startswith('/api/render/') else 'reopen')
                    print('KDL_BATCH_MOVE HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':resp.status}),flush=True);raise AssertionError('HTTP mismatch')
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


def project(pid,asset_ids):
    assert pid in (PRIOR,TARGET) and len(asset_ids)==3 and len(set(asset_ids))==3
    v,green,blue=asset_ids
    def clip(id,kind,track,asset,start,duration,source=0,**extra):
        return {'id':id,'kind':kind,'trackId':track,'assetId':asset,'start':start/FPS,'duration':duration/FPS,'sourceIn':source/FPS,**extra}
    return {'version':1,'id':pid,'name':'Fixed batch move','width':W,'height':H,'fps':FPS,
            'assets':[{'id':aid} for aid in asset_ids],
            'tracks':[{'id':'sound','type':'audio','name':'Audio'},{'id':'picture','type':'visual','name':'Picture'}],
            'clips':[clip('linked-video','video','picture',v,2,4,3,audioDetached=True,avPeerId='linked-audio'),
                     clip('linked-audio','audio','sound',v,2,4,3,audioFromVideo=True,avOriginId='linked-video',avPeerId='linked-video'),
                     clip('green-still','image','picture',green,10,4),
                     clip('unmoved-blue','image','picture',blue,24,4)],
            'markers':[{'id':'keep-marker','name':'Fixed marker','time':5/FPS}],
            'exportRange':{'in':0,'out':28/FPS}}


def args_for(p,delta=6,ids=None):
    return {'clips':p['clips'],'tracks':p['tracks'],'ids':['linked-video','green-still'] if ids is None else ids,
            'delta':delta,'fps':FPS,'maxFrame':1800*FPS}


# Exact authoritative JS planner: no DOM, dynamic require, product module
# execution outside the bounded CommonJS VM, or duplicate planning algorithm.
NODE_CODE="""'use strict'; const fs=require('node:fs'), vm=require('node:vm'), crypto=require('node:crypto'), assert=require('node:assert/strict');
const raw=fs.readFileSync(0);assert(raw.length>0&&raw.length<=2097152);const req=JSON.parse(raw.toString('utf8'));
assert.deepEqual(Object.keys(req).sort(),['arguments','source']);const src=Buffer.from(req.source,'base64');
assert(crypto.createHash('sha256').update(src).digest('hex')==='9194989335e5d5b5ba0fb758c58519bc7fcec8a370a84f280bb6d4a6d3c81888');
assert(Array.isArray(req.arguments)&&req.arguments.length>=1&&req.arguments.length<=16);
const sandbox=vm.createContext({module:{exports:{}},args:req.arguments});vm.runInContext(src.toString('utf8'),sandbox,{timeout:1500});
const result=vm.runInContext('args.map(a=>module.exports.plan(a))',sandbox,{timeout:1500});process.stdout.write(JSON.stringify(result));"""
def node_plans(arguments):
    import base64
    assert type(arguments)is list and 1<=len(arguments)<=16
    source=(ROOT/'static/clip-batch-move.js').read_bytes();assert sha(source)==PLANNER_PIN
    raw=json.dumps({'arguments':arguments,'source':base64.b64encode(source).decode('ascii')},ensure_ascii=False,allow_nan=False).encode()
    assert 0<len(raw)<=CAP
    run=subprocess.run([NODE,'-e',NODE_CODE],input=raw,stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=ROOT,timeout=5,check=True)
    assert len(run.stdout)<=16384 and run.stderr==b'';return json.loads(run.stdout)


def expected_plan():
    return {'changes':[
      {'id':'linked-video','trackId':'picture','beforeFrame':2,'afterFrame':8,'start':8/FPS,'linkedAdded':False},
      {'id':'linked-audio','trackId':'sound','beforeFrame':2,'afterFrame':8,'start':8/FPS,'linkedAdded':True},
      {'id':'green-still','trackId':'picture','beforeFrame':10,'afterFrame':16,'start':16/FPS,'linkedAdded':False}]}


def apply_plan(baseline,plan):
    import copy
    assert plan==expected_plan();result=copy.deepcopy(baseline)
    patches={c['id']:c for c in plan['changes']}
    for c in result['clips']:
        if c['id'] in patches:
            row=patches.pop(c['id'])
            assert c['trackId']==row['trackId'] and round(c['start']*FPS)==row['beforeFrame']
            c['start']=row['start']
    assert not patches
    return result


def verify_graph(actual,baseline,moved):
    # Independent exact geometry/metadata comparison, not the JS planner.
    import copy
    want=copy.deepcopy(baseline)
    assert [c['id'] for c in want['clips']]==['linked-video','linked-audio','green-still','unmoved-blue']
    if moved:
        for c,n in zip(want['clips'],(8,8,16,24),strict=True):c['start']=n/FPS
    assert actual==want
    v,a,g,b=actual['clips']
    assert (v['avPeerId'],a['avPeerId'],a['avOriginId'],v['audioDetached'],a['audioFromVideo'])==(a['id'],v['id'],v['id'],True,True)
    assert [v[k] for k in ('start','sourceIn','duration','assetId')]==[a[k] for k in ('start','sourceIn','duration','assetId')]
    assert [round(c['start']*FPS) for c in actual['clips']]==([8,8,16,24] if moved else [2,2,10,24])
    assert [round(c['sourceIn']*FPS) for c in actual['clips']]==[3,3,0,0]
    assert [round(c['duration']*FPS) for c in actual['clips']]==[4]*4
    assert (actual['fps'],actual['width'],actual['height'])==(FPS,W,H)
    assert [(t['id'],t['type']) for t in actual['tracks']]==[('sound','audio'),('picture','visual')]
    assert actual['markers']==baseline['markers']==[{'id':'keep-marker','name':'Fixed marker','time':5/FPS}]
    assert actual['exportRange']==baseline['exportRange']=={'in':0,'out':28/FPS}


def bad_plans(baseline):
    import copy
    def edit(fn):
        p=copy.deepcopy(baseline);fn(p);return args_for(p)
    return [
      (args_for(baseline,0),'offset'),(args_for(baseline,1.5),'offset'),
      (args_for(baseline,-3),'geometry'),(args_for(baseline,15),'overlap'),
      (args_for(baseline,6,['linked-video','linked-video']),'selection'),
      (args_for(baseline,6,['linked-video','missing']),'selection'),
      (edit(lambda p:p['tracks'][0].update(locked=True)),'locked'),
      (edit(lambda p:p['clips'][1].update(avPeerId='wrong')),'link'),
      (edit(lambda p:p['clips'][1].update(sourceIn=4/FPS)),'link'),
      (edit(lambda p:p['clips'][3].update(transition={'fromId':'green-still'})),'transition'),
      (edit(lambda p:p['tracks'][1].update(role='caption')),'special'),
      (edit(lambda p:p['clips'][3].update(start=3/FPS)),'overlap')]


def pixel_oracle(raw,index):
    assert type(raw)is bytes and len(raw)==4*4*4 and index in (0,1,2)
    # 16 center samples per frame: alpha clear in old window, red video in
    # new window, green still in new window. Bounded threshold, not parity.
    for r,g,b,a in zip(*[iter(raw)]*4,strict=True):
        if index==0:assert a==0
        elif index==1:assert a>=250 and r>=180 and r>=g+100 and r>=b+100
        else:assert a>=250 and g>=180 and g>=r+100 and g>=b+100


def render_one(api,directory,p,index):
    import io,zipfile,struct
    frame=(3,9,17)[index]
    req={**p,'exportRange':{'in':frame/FPS,'out':(frame+1)/FPS},'exportFormat':'pngSequence'}
    result=api.post(RENDER,req,202);token=result['id'];assert ID.fullmatch(token) and token not in api.tokens;api.tokens.add(token)
    deadline=time.monotonic()+16
    while True:
        status=api.get('/api/render/'+token)
        if status['state']=='complete':break
        assert status['state'] in ('queued','rendering') and time.monotonic()<deadline
        time.sleep(.15)
    name=status['filename'];assert type(name)is str and re.fullmatch(r'Fixed batch move · PNG sequence · range · [0-9]{8}-[0-9]{6}-'+token+r'\.zip',name)
    path=directory/'data'/'exports'/name;st=path.lstat()
    assert stat.S_ISREG(st.st_mode) and st.st_uid==os.geteuid() and st.st_nlink==1 and not st.st_mode&0o077 and 0<st.st_size<=CAP
    data=path.read_bytes();assert len(data)==st.st_size==status['size']
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        member,=z.infolist();assert member.filename==f'frame_{frame:08d}.png' and member.compress_type==zipfile.ZIP_STORED and 0<member.file_size<=CAP
        png=z.read(member)
    assert png[:8]==b'\x89PNG\r\n\x1a\n' and png[12:16]==b'IHDR' and struct.unpack('>IIBBBBB',png[16:29])==(W,H,8,6,0,0,0)
    candidate=directory/f'frame-{index}.png'
    with candidate.open('xb') as f:f.write(png)
    raw=subprocess.run([FF,'-v','error','-nostdin','-threads','1','-f','image2','-pattern_type','none','-protocol_whitelist','file','-i',str(candidate),
        '-frames:v','1','-filter_threads','1','-vf','crop=4:4:358:358,format=rgba','-pix_fmt','rgba','-threads','1','-f','rawvideo','pipe:1'],
        stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL,timeout=6,check=True).stdout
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
    reserved_denied();subprocess.run([sys.executable,'-I','-S','-B','-c',sys._cut_kdl_batch_move_bootstrap_code,'control'],check=True,timeout=4,stdin=subprocess.DEVNULL)
    stage('policy')
    data=directory/'data';data.mkdir(mode=0o700)
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True;stage('server')
        sources=fixed_sources(directory)
        assets=[api.post('/api/assets',sources[name],201,name=name)['asset'] for name in SOURCE_NAMES]
        ids=[a['id'] for a in assets]
        assert len(set(ids))==3 and all(ID.fullmatch(x) for x in ids)
        assert [a['type'] for a in assets]==['video','image','image'] and assets[0]['hasAudio'] is True
        for aid,name in zip(ids,SOURCE_NAMES,strict=True):
            registered=data/'media'/(aid+Path(name).suffix)
            assert registered.is_file() and registered.read_bytes()==sources[name]
        stage('upload')
        prior=api.post('/api/save',project(PRIOR,ids))['project']
        baseline=api.post('/api/save',project(TARGET,ids))['project']
        assert api.get('/api/project/'+TARGET)['project']==baseline
        verify_graph(baseline,baseline,False);original=inventory(data)
        stage('nativeBaseline')
        bad=bad_plans(baseline);plan,*refused=node_plans([args_for(baseline),*(p for p,_ in bad)])
        assert plan==expected_plan() and refused==[{'error':why} for _,why in bad] and inventory(data)==original
        stage('exactPlan')
        saved=api.post('/api/save',apply_plan(baseline,plan))['project'];verify_graph(saved,baseline,True)
        reopened=api.get('/api/project/'+TARGET)['project'];assert reopened==saved
        changed=inventory(data);key='projects/'+TARGET+'.cutstudio.json'
        assert set(changed)==set(original) and changed[key]!=original[key] and all(changed[k]==v for k,v in original.items() if k!=key)
        stage('saveReopen')
        restored=api.post('/api/save',baseline)['project'];verify_graph(restored,baseline,False)
        assert api.get('/api/project/'+TARGET)['project']==restored
        replay,=node_plans([args_for(restored)]);assert replay==plan
        reopened=api.post('/api/save',apply_plan(restored,replay))['project'];verify_graph(reopened,baseline,True)
        assert api.get('/api/project/'+TARGET)['project']==saved==reopened
        final=inventory(data);assert set(final)==set(original) and all(final[k]==v for k,v in original.items() if k!=key)
        stage('restoreReplay')
        # Reuse the exact same refusal plans without writing them to native
        # storage: the product JS caller must not apply an error result.
        assert refused==[{'error':why} for _,why in bad] and api.get('/api/project/'+PRIOR)['project']==prior
        assert inventory(data)==final and all((directory/name).read_bytes()==raw for name,raw in sources.items())
        stage('refusals')
        outputs={render_one(api,directory,reopened,i) for i in range(3)};assert len(outputs)==3
        after=inventory(data);assert set(after)==set(final)|outputs and all(after[k]==v for k,v in final.items())
        assert all((directory/name).read_bytes()==raw for name,raw in sources.items())
        stage('render')
    assert inventory(data)==after
    stage('cleanup');stage('accepted')
    proof={'actualNodePlanner':True,'nativeRegisteredSources':3,'selectedClips':2,'movedClips':3,'autoLinkedPeers':1,
          'movedFrames':6,'ordinaryFps':30,'nativeSaveReopen':True,'nativeRestoreReplay':True,
          'linkedSourceWindowsExact':True,'unchangedOtherClipsAndProjectFields':True,'invalidPlanRefusals':12,
          'unchangedRefusalInventory':True,'priorProjectAndSourceBytesUnchanged':True,
          'nativeOneFramePngOutputs':3,'independentCenterRgbaSamples':48,'kernelLoopbackVerified':True,
          'ownedServerCleanup':True,'browserVerified':False,'uiApplyUndoRedoVerified':False,'keyboardLocaleVerified':False,
          'audioOutputVerified':False,'fullFrameParityVerified':False,'kdenliveHostVerified':False,'mcpVerified':False,'qaCompleted':False}
    print('KDL_BATCH_MOVE HTTP proof: '+json.dumps(proof,sort_keys=True),flush=True)


if __name__=='__main__':
    assert len(sys.argv)==3
    if sys.argv[1]=='--serve':serve(Path(sys.argv[2]))
    else:assert sys.argv[1]=='--fixture';fixture(Path(sys.argv[2]))
