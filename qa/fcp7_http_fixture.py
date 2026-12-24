"""Explicit owned FCP7 native HTTP fixture; no browser or SDK process."""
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
OPT='CUT_STUDIO_QA_GUARDED_FCP7_HTTP'
FF='/opt/homebrew/bin/ffmpeg'
ID=re.compile(r'[0-9a-f]{32}')
CAP=2*1024*1024
ROWS=((0,2,4),(4,7,4))


def stage(name):
    print('FCP7 HTTP stage: '+name,flush=True)


def owned(mode,directory):
    assert mode in ('--fixture','--serve')
    assert ROOT.parent==Path('/private/tmp') and ROOT==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('fcp7-http-owned-')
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
    sys.path[:0]=[str(ROOT),str(HERE)]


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
        assert 1024<app.server_port<=65535 and app.server_port!=8768
        print('FCP7 HTTP ready: '+str(app.server_port),flush=True)
        try:app.serve_forever()
        except KeyboardInterrupt:pass


@contextlib.contextmanager
def endpoint(directory):
    env=dict(os.environ,CUT_STUDIO_DATA=str(directory/'data'))
    with subprocess.Popen([sys.executable,'-I','-B',str(__file__),'--serve',str(directory)],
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
            m=re.fullmatch(rb'FCP7 HTTP ready: ([0-9]{1,5})\n',line);assert m
            yield Api(int(m.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2)
                    raise RuntimeError('FCP7 server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):
        assert type(port) is int and 1024<port<=65535 and port!=8768
        self.port=port

    def call(self,method,route,status,body=None,name=None):
        headers={'X-Cut-Studio':'local'}
        assert method in ('GET','POST')
        assert route in ('/api/health','/api/assets','/api/save','/api/exchange/import') or re.fullmatch(r'/api/project/[0-9a-f]{32}',route)
        if method=='POST':
            if name is None:
                body=json.dumps(body,separators=(',',':')).encode()
                headers['Content-Type']='application/json'
            else:
                assert route=='/api/assets' and name in ('source.mp4','alternate.mp4') and type(body) is bytes and len(body)<=CAP
                headers.update({'Content-Type':'application/octet-stream','X-Filename':name})
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=12)) as c:
            c.request(method,route,body=body,headers=headers)
            with c.getresponse() as response:
                data=response.read(CAP+1);assert len(data)<=CAP
                if response.status!=status:
                    # Fixed route and numeric status only; raw response is private.
                    kind='import' if route=='/api/exchange/import' else ('upload' if route=='/api/assets' else 'other')
                    print('FCP7 HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':response.status}),flush=True)
                    raise AssertionError('HTTP mismatch')
                assert response.getheader('Content-Type','').startswith('application/json')
                return json.loads(data)

    def get(self,route):return self.call('GET',route,200)
    def post(self,route,body,status=200,name=None):return self.call('POST',route,status,body,name)


def digest(data):return hashlib.sha256(data).hexdigest()


def inventory(data):
    """Only the bounded, privately created fixture files. Refuse links."""
    entries={};size=0
    for p in sorted(data.rglob('*')):
        s=p.stat(follow_symlinks=False)
        assert s.st_uid==os.geteuid()
        key=str(p.relative_to(data))
        assert len(entries)<48 and not s.st_mode&0o022
        if stat.S_ISDIR(s.st_mode):
            entries[key]=('dir',stat.S_IMODE(s.st_mode))
        else:
            assert stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_size<=CAP
            size+=s.st_size;assert size<=8*CAP
            entries[key]=('file',s.st_size,digest(p.read_bytes()))
    return entries


def synthetic(directory,variant):
    # Two independent generated visual fixtures, exactly 12 frames, silence
    # only. No protected or original musical audio is generated or fetched.
    assert variant in ('source','alternate')
    visual='testsrc2=s=1280x720:r=30:d=0.4' if variant=='source' else 'color=c=red:s=1280x720:r=30:d=0.4'
    file=directory/(variant+'.mp4')
    subprocess.run([FF,'-v','error','-nostdin','-f','lavfi','-i',visual,'-f','lavfi','-i',
                    'anullsrc=r=48000:cl=stereo:d=0.4','-t','0.4','-c:v','libx264','-threads','1',
                    '-preset','ultrafast','-pix_fmt','yuv420p','-c:a','aac','-ac','2','-fs',str(CAP),'-n',str(file)],
                   timeout=12,check=True,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL)
    st=file.stat(follow_symlinks=False);assert stat.S_ISREG(st.st_mode) and st.st_nlink==1 and 0<st.st_size<=CAP
    return file.read_bytes()


def exact_graph(project,aid):
    assert (project['width'],project['height'],project['fps'])==(1280,720,30)
    assert len(project['tracks'])==2 and len(project['clips'])==4
    clips={c['id']:c for c in project['clips']};assert len(clips)==4
    rows=[]
    for c in clips.values():
        peer=clips[c['avPeerId']]
        assert c['assetId']==aid and peer['assetId']==aid
        assert c['kind'] in ('video','audio') and peer['kind']!=c['kind']
        assert peer['avPeerId']==c['id']
        if c['kind']=='video':
            assert c['audioDetached'] is True and peer['audioFromVideo'] is True and peer['avOriginId']==c['id']
        fields=tuple(c[k] for k in ('start','sourceIn','duration'))
        frames=tuple(round(t*30) for t in fields)
        assert fields==tuple(n/30 for n in frames) and fields==tuple(peer[k] for k in ('start','sourceIn','duration'))
        assert c['volume']==1
        rows.append((c['kind'],*frames))
    expected=sorted((kind,*r) for kind in ('video','audio') for r in ROWS)
    assert sorted(rows)==expected
    return sorted(rows)


def negative_xml(raw):
    assert raw.count(b'<out>6</out>')==2 and raw.count(b'file:///Cut-Studio-Relink/source.mp4')==1
    return (raw.replace(b'<out>6</out>',b'<out>5</out>',1),
            raw.replace(b'file:///Cut-Studio-Relink/source.mp4',b'file:///never-opened/alternate.mp4',1))


def fixture(directory):
    owned('--fixture',directory)
    from seatbelt_loopback_child import loopback_ok,reserved_denied
    from mcp_approved_fcp7 import render_relink_xml
    import exchange
    stage('policy')
    loopback_ok();reserved_denied()
    subprocess.run([sys.executable,'-I','-B',str(HERE/'seatbelt_loopback_child.py'),'--child'],
                   check=True,timeout=4,stdin=subprocess.DEVNULL)
    data=directory/'data';data.mkdir(mode=0o700)
    stage('server')
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True
        stage('upload')
        first,second=(synthetic(directory,v) for v in ('source','alternate'))
        assert first!=second
        source=api.post('/api/assets',first,201,'source.mp4')['asset']
        another=api.post('/api/assets',second,201,'alternate.mp4')['asset']
        aid,other=source['id'],another['id'];assert ID.fullmatch(aid) and ID.fullmatch(other) and aid!=other
        for a in (source,another):
            assert a['type']=='video' and a['width']==1280 and a['height']==720 and a['hasAudio'] is True
        registered=data/'media'/(aid+'.mp4')
        assert registered.read_bytes()==first
        stage('native')
        projected=dict(width=1280,height=720,fps=30,name='Cut Studio relink',
            tracks=[dict(id='v1',type='visual',name='Video')],
            clips=[dict(id=f'clip-{i}',kind='video',trackId='v1',assetId='source',start=s/30,
                        sourceIn=src/30,duration=d/30) for i,(s,src,d) in enumerate(ROWS,1)])
        raw=render_relink_xml(projected,dict(type='video',hasAudio=True,width=1280,height=720),12)
        request={'xml':raw.decode(),'assetIds':[aid],'preserveLinkedAudio':True}
        baseline=inventory(data)
        native=api.post('/api/exchange/import',request)
        assert native['ignoredFeatures']==0 and inventory(data)==baseline
        graph=exact_graph(native['project'],aid)
        native_id=native['project']['id'];assert ID.fullmatch(native_id)
        api.post('/api/save',native['project'])
        saved=inventory(data)
        assert set(saved)==set(baseline)|{'projects/'+native_id+'.cutstudio.json'}
        assert all(saved[k]==v for k,v in baseline.items())
        assert exact_graph(api.get('/api/project/'+native_id)['project'],aid)==graph
        assert inventory(data)==saved
        stage('refusals')
        baseline=saved
        bad_out,bad_alias=negative_xml(raw)
        for split,error in ((False,exchange.SOURCE_SPAN_ERROR),(True,exchange.LINKED_AUDIO_ERROR)):
            denied=api.post('/api/exchange/import',{**request,'xml':bad_out.decode(),'preserveLinkedAudio':split},400)
            assert denied=={'error':error}
            assert inventory(data)==baseline
        denied=api.post('/api/exchange/import',{**request,'xml':bad_alias.decode(),'assetIds':[aid,other]},400)
        assert denied=={'error':exchange.RELINK_CONFLICT} and inventory(data)==baseline
        assert registered.read_bytes()==first and inventory(data)==saved
    stage('cleanup')
    stage('accepted')
    print('FCP7 HTTP proof: '+json.dumps({'nativeMcpGraphExact':False,'nativePreviewReadOnly':True,
        'nativeSaveReopen':True,'sdkSaveReopen':False,'cutsPerLane':2,'exactClips':4,
        'mismatchedOutRefused':2,'opposedAliasesRefused':1,'refusalsUnchanged':True,
        'sourceAndPriorProjectUnchanged':True,'kernelLoopbackVerified':True,
        'ownedServerCleanup':True,'silentSyntheticOnly':True,'renderVerified':False,'adobeHostVerified':False},
        sort_keys=True),flush=True)


if __name__=='__main__':
    assert len(sys.argv)==3
    mode,directory=sys.argv[1],Path(sys.argv[2])
    if mode=='--fixture':fixture(directory)
    elif mode=='--serve':serve(directory)
    else:raise SystemExit(1)
