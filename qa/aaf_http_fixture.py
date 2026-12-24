"""Explicit owned AAF native HTTP fixture; no browser or SDK process."""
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
OPT='CUT_STUDIO_QA_GUARDED_AAF_HTTP'
ID=re.compile(r'[0-9a-f]{32}')
CAP=2*1024*1024
VIDEO='1'*32
AUDIO='2'*32
PRIOR='3'*32
ROWS={'video':(0,2,10),'audio':(0,1,6)}
RELINK='/api/exchange/aaf/'
LOSS_CASES=('default-fade','clip-fade-in','clip-channel','master-channel')


def stage(name):
    print('AAF HTTP stage: '+name,flush=True)


def owned(mode,directory):
    assert mode in ('--fixture','--serve')
    assert ROOT.parent==Path('/private/tmp') and ROOT==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('aaf-http-owned-')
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
    from qa.guarded_aaf_http import configured_worker
    assert configured_worker()==os.environ['CUT_STUDIO_AAF_PYTHON']


def serve(directory):
    owned('--serve',directory)
    from seatbelt_loopback_child import reserved_denied
    reserved_denied()
    import server
    assert server.ROOT==ROOT and server.DATA==directory/'data'
    # Do not call server.seed() or read any demo/user files.
    for p in (server.MEDIA,server.PROJECTS,server.EXPORTS):p.mkdir(mode=0o700)
    stage_metadata(server.MEDIA)
    with server.LocalServer(('127.0.0.1',0),server.Handler) as app:
        assert 1024<app.server_port<=65535 and app.server_port!=8768
        print('AAF HTTP ready: '+str(app.server_port),flush=True)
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
            m=re.fullmatch(rb'AAF HTTP ready: ([0-9]{1,5})\n',line);assert m
            yield Api(int(m.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2)
                    raise RuntimeError('AAF server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):
        assert type(port) is int and 1024<port<=65535 and port!=8768
        self.port=port

    def call(self,method,route,status,body=None,*,selection=None,binary=False):
        headers={'X-Cut-Studio':'local'}
        assert method in ('GET','POST')
        assert route in ('/api/health','/api/save',RELINK+'relink-check',RELINK+'relink-plan',
                         RELINK+'export-offline') or re.fullmatch(r'/api/project/[0-9a-f]{32}',route)
        if method=='POST':
            if route in (RELINK+'relink-check',RELINK+'relink-plan'):
                assert type(body) is bytes and 512<=len(body)<=CAP
                headers['Content-Type']='application/octet-stream'
                if route==RELINK+'relink-plan':
                    assert selection==digest(body)
                    headers.update({'X-AAF-Approve':'1','X-AAF-Revision':selection,
                                    'X-AAF-Video':VIDEO,'X-AAF-Audio':AUDIO,'X-AAF-Size':'1280x720'})
                else:assert selection is None
            else:
                assert selection is None
                body=json.dumps(body,separators=(',',':')).encode()
                headers['Content-Type']='application/json'
        assert binary==(route==RELINK+'export-offline' and status==200)
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=12)) as c:
            c.request(method,route,body=body,headers=headers)
            with c.getresponse() as response:
                data=response.read(CAP+1);assert len(data)<=CAP
                if response.status!=status:
                    kind={RELINK+'relink-check':'check',RELINK+'relink-plan':'plan',
                          RELINK+'export-offline':'export'}.get(route,'other')
                    print('AAF HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':response.status}),flush=True)
                    raise AssertionError('HTTP mismatch')
                if binary:
                    assert response.getheader('Content-Type','')=='application/octet-stream'
                    assert response.getheader('Content-Disposition','')=='attachment; filename="cut-studio-offline-cuts.aaf"'
                    assert data.startswith(b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1')
                    return data
                assert response.getheader('Content-Type','').startswith('application/json')
                return json.loads(data)

    def get(self,route):return self.call('GET',route,200)
    def post(self,route,body,status=200,**kwargs):return self.call('POST',route,status,body,**kwargs)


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


def stage_metadata(media):
    """Fixture-only registered metadata witnesses, NOT media or decoder proof."""
    assert not list(media.iterdir())
    for aid,kind,suffix,witness,extra in (
            (VIDEO,'video','.mp4',b'AAF metadata-only video witness\n',
             {'rgbVideoSource':{'fps':25,'frames':25}}),
            (AUDIO,'audio','.wav',b'AAF metadata-only audio witness\n',
             {'aafPcmSource':{'samples':48000},'aafMonoSource':True})):
        filename=aid+suffix
        asset=dict(id=aid,name='AAF metadata fixture '+kind,type=kind,duration=1,
                   width=160 if kind=='video' else 0,height=90 if kind=='video' else 0,
                   hasAudio=kind=='audio',url='/media/'+aid,filename=filename,**extra)
        (media/filename).write_bytes(witness)
        (media/(aid+'.json')).write_text(json.dumps(asset),encoding='utf-8')


def prior_project():
    return dict(version=1,id=PRIOR,name='AAF private prior',width=1280,height=720,fps=25,
                tracks=[dict(id='v',type='visual'),dict(id='a',type='audio')],
                assets=[dict(id=VIDEO),dict(id=AUDIO)],
                clips=[dict(id=k,kind=k,assetId=aid,trackId=k[0],
                            start=at/25,sourceIn=src/25,duration=span/25)
                       for k,aid in (('video',VIDEO),('audio',AUDIO))
                       for at,src,span in (ROWS[k],)])


def exact_graph(project):
    assert (project['width'],project['height'],project['fps'])==(1280,720,25)
    assert len(project['tracks'])==2 and len(project['clips'])==2
    assert {a['id'] for a in project['assets']}=={VIDEO,AUDIO}
    tracks={t['id']:t['type'] for t in project['tracks']}
    assert sorted(tracks.values())==['audio','visual']
    rows={}
    for c in project['clips']:
        kind=c['kind']
        assert kind in ROWS and kind not in rows
        assert c['assetId']==(VIDEO if kind=='video' else AUDIO)
        assert tracks[c['trackId']]==('visual' if kind=='video' else 'audio')
        fields=tuple(c[k] for k in ('start','sourceIn','duration'))
        frames=tuple(round(t*25) for t in fields)
        assert fields==tuple(n/25 for n in frames)==tuple(n/25 for n in ROWS[kind])
        assert c.get('volume',1)==1
        assert not any(c.get(k) for k in ('fadeIn','fadeOut','audioFadeIn','audioFadeOut','audioCrossfade','audioFromVideo'))
        rows[kind]=frames
    assert rows==ROWS
    return rows


def exact_report(report,raw,*,tail=False):
    assert report['revision']==digest(raw) and report['fps']==25 and report['length']==10
    assert set(report['tracks'])==set(ROWS)
    if tail:assert report['implicitTrailingFillers']=={'audio':7680}
    else:assert 'implicitTrailingFillers' not in report
    result={}
    for kind,(at,src,span) in ROWS.items():
        lane=report['tracks'][kind];unit=1 if kind=='video' else 1920
        fields=('offset','sourceStart','length','editRate','sourceTotal','unit')
        assert (lane['offset'],lane['sourceStart'],lane['length'])==(at*unit,src*unit,span*unit)
        assert lane['editRate']==([25,1] if kind=='video' else [48000,1])
        assert lane['sourceTotal']==(25 if kind=='video' else 48000)
        assert lane['unit']==unit
        result[kind]={k:lane[k] for k in fields}
    return result


def mutate(directory,raw,case):
    # Fixed, already tested app-owned metadata mutations; no external essence.
    from qa.test_aaf_implicit_trailing_filler import APPEND
    from qa.test_aaf_loss_refusal import MUTATE
    assert case in ('tail',*LOSS_CASES)
    path=directory/(case+'.aaf')
    assert not path.exists()
    path.write_bytes(raw)
    code,args=(APPEND,['1','7680','0']) if case=='tail' else (MUTATE,[case])
    from qa.guarded_aaf_http import configured_worker
    subprocess.run([configured_worker(),'-I','-B','-c',code,str(path),*args],cwd=directory,
                   env={'PATH':'/usr/bin:/bin','LC_ALL':'C'},check=True,timeout=5,
                   stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    st=path.stat(follow_symlinks=False)
    assert stat.S_ISREG(st.st_mode) and st.st_nlink==1 and 512<=st.st_size<=CAP
    result=path.read_bytes()
    assert result!=raw
    return path,result


def fixture(directory):
    owned('--fixture',directory)
    from seatbelt_loopback_child import loopback_ok,reserved_denied
    stage('policy')
    loopback_ok();reserved_denied()
    subprocess.run([sys.executable,'-I','-B',str(HERE/'seatbelt_loopback_child.py'),'--child'],
                   check=True,timeout=4,stdin=subprocess.DEVNULL)
    data=directory/'data';data.mkdir(mode=0o700)
    stage('server')
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True
        stage('metadata')
        media_inventory=inventory(data)
        assert set(media_inventory)=={'media','projects','exports','media/'+VIDEO+'.mp4',
            'media/'+AUDIO+'.wav','media/'+VIDEO+'.json','media/'+AUDIO+'.json'}
        prior=api.post('/api/save',prior_project())['project']
        baseline=inventory(data)
        assert set(baseline)==set(media_inventory)|{'projects/'+PRIOR+'.cutstudio.json'}
        assert all(baseline[k]==v for k,v in media_inventory.items())
        assert exact_graph(prior)==exact_graph(api.get('/api/project/'+PRIOR)['project'])
        assert inventory(data)==baseline
        stage('native')
        raw=api.post(RELINK+'export-offline',{'project':prior,'acknowledgeOffline':True},binary=True)
        original=api.post(RELINK+'relink-check',raw)
        clock=exact_report(original,raw)
        assert inventory(data)==baseline
        path,positive=mutate(directory,raw,'tail')
        checked=api.post(RELINK+'relink-check',positive)
        assert exact_report(checked,positive,tail=True)==clock
        native=api.post(RELINK+'relink-plan',positive,selection=checked['revision'])['project']
        assert exact_graph(native)==ROWS and inventory(data)==baseline
        native_id=native['id'];assert ID.fullmatch(native_id) and native_id!=PRIOR
        api.post('/api/save',native)
        saved=inventory(data)
        assert set(saved)==set(baseline)|{'projects/'+native_id+'.cutstudio.json'}
        assert all(saved[k]==v for k,v in baseline.items())
        reopened=api.get('/api/project/'+native_id)['project']
        assert exact_graph(reopened)==ROWS and inventory(data)==saved
        exported=api.post(RELINK+'export-offline',{'project':reopened,'acknowledgeOffline':True},binary=True)
        assert exact_report(api.post(RELINK+'relink-check',exported),exported)==clock
        assert path.read_bytes()==positive and inventory(data)==saved
        stage('refusals')
        for case in LOSS_CASES:
            badpath,bad=mutate(directory,raw,case)
            assert api.post(RELINK+'relink-check',bad,422)=={'reason':'offline'}
            assert inventory(data)==saved
            assert api.post(RELINK+'relink-plan',bad,422,selection=digest(bad))=={'reason':'offline'}
            assert badpath.read_bytes()==bad and inventory(data)==saved
        assert path.read_bytes()==positive
        assert all(saved[k]==v for k,v in baseline.items()) and inventory(data)==saved
    stage('cleanup')
    stage('accepted')
    print('AAF HTTP proof: '+json.dumps({'fixtureSourceMetadataOnly':True,
        'mediaRegistrationVerified':False,'mediaDecodeVerified':False,'nativePreviewReadOnly':True,
        'nativeSaveReopen':True,'nativeReexportExact':True,'exactClips':2,'trailingAudioSamples':7680,
        'lossCasesRefusedOnBothRoutes':4,'refusalsUnchanged':True,'sourceAndPriorProjectUnchanged':True,
        'inputAafUnchanged':True,'kernelLoopbackVerified':True,'ownedServerCleanup':True,
        'renderVerified':False,'adobeHostVerified':False,'mcpVerified':False},sort_keys=True),flush=True)


if __name__=='__main__':
    assert len(sys.argv)==3
    mode,directory=sys.argv[1],Path(sys.argv[2])
    if mode=='--fixture':fixture(directory)
    elif mode=='--serve':serve(directory)
    else:raise SystemExit(1)
