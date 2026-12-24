"""Explicit owned FCP7 NDF native HTTP fixture; metadata sentinels, no media decode, browser or SDK."""
import contextlib
import hashlib
import http.client
import json
import os
from pathlib import Path
import xml.etree.ElementTree as ET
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
NDF_OPT='CUT_STUDIO_QA_GUARDED_FCP7_NDF_HTTP'
FF='/opt/homebrew/bin/ffmpeg'
ID=re.compile(r'[0-9a-f]{32}')
CAP=2*1024*1024
FPS=25
ORIGIN=93082
LABEL='01:02:03:07'
VIDEO='a'*32
AUDIO='b'*32
PRIOR='c'*32
ROWS={'video':((1,2,5),(9,11,4)),'audio':((0,4,3),(14,9,6))}
EXPECTED_END=20


def stage(name):
    print('FCP7 NDF HTTP stage: '+name,flush=True)


def owned(mode,directory):
    assert mode in ('--fixture','--serve')
    assert ROOT.parent==Path('/private/tmp') and ROOT==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,NDF_OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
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
    seed_metadata(server.MEDIA)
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
        assert route in ('/api/health','/api/save','/api/exchange/import','/api/exchange/export','/api/exchange/edl/export') or re.fullmatch(r'/api/project/[0-9a-f]{32}',route)
        if method=='POST':
            assert name is None
            body=json.dumps(body,separators=(',',':')).encode()
            headers['Content-Type']='application/json'
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=12)) as c:
            c.request(method,route,body=body,headers=headers)
            with c.getresponse() as response:
                data=response.read(CAP+1);assert len(data)<=CAP
                if response.status!=status:
                    # Fixed route and numeric status only; raw response is private.
                    kind='import' if route=='/api/exchange/import' else 'other'
                    print('FCP7 NDF HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':response.status}),flush=True)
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


def seed_metadata(media):
    # Intentionally non-playable, small synthetic sentinels. Only the exact
    # native metadata paths are exercised; no upload probe or decoder runs.
    for aid,kind,ext,name,extra in (
        (VIDEO,'video','.mp4','picture.mp4',{'width':1280,'height':720,'hasAudio':False,
            'rgbVideoSource':{'fps':25,'frames':125}}),
        (AUDIO,'audio','.wav','silent.wav',{'width':0,'height':0,'hasAudio':True,
            'aafPcmSource':{'samples':240000},'aafMonoSource':True}),
    ):
        filename=aid+ext
        (media/filename).write_bytes(('owned non-media sentinel '+kind).encode())
        (media/(aid+'.json')).write_text(json.dumps(dict(id=aid,type=kind,name=name,filename=filename,
            duration=5.0,**extra)),encoding='utf-8')


def xml_input():
    # Independent authored FCP7 shape; do not construct via product exporter.
    root=ET.Element('xmeml',version='5')
    seq=ET.SubElement(root,'sequence',id='ndf-fixture')
    def put(parent,tag,value):ET.SubElement(parent,tag).text=str(value)
    def rate(parent):
        node=ET.SubElement(parent,'rate');put(node,'timebase',25);put(node,'ntsc','FALSE')
    put(seq,'name','Owned NDF metadata');put(seq,'duration',EXPECTED_END);rate(seq)
    tc=ET.SubElement(seq,'timecode');rate(tc)
    put(tc,'frame',ORIGIN);put(tc,'string',LABEL);put(tc,'displayformat','NDF')
    media=ET.SubElement(seq,'media')
    for lane,rows in ROWS.items():
        stream=ET.SubElement(media,lane)
        if lane=='video':
            fmt=ET.SubElement(ET.SubElement(stream,'format'),'samplecharacteristics')
            put(fmt,'width',1280);put(fmt,'height',720);rate(fmt)
            put(fmt,'pixelaspectratio','square');put(fmt,'fielddominance','none');put(fmt,'anamorphic','FALSE')
        track=ET.SubElement(stream,'track');put(track,'name',lane);put(track,'enabled','TRUE')
        name='picture.mp4' if lane=='video' else 'silent.wav'
        for i,(start,source,dur) in enumerate(rows):
            cut=ET.SubElement(track,'clipitem',id=lane+str(i))
            put(cut,'name',name);put(cut,'enabled','TRUE');rate(cut)
            for field,v in (('start',start),('end',start+dur),('in',source),('out',source+dur)):
                put(cut,field,v)
            f=ET.SubElement(cut,'file',id='f-'+lane)
            if i==0:
                put(f,'name',name);put(f,'pathurl','file:///never-opened/'+name);rate(f);put(f,'duration',125)
    return ET.tostring(root,encoding='unicode')


def exact_graph(p):
    assert (p['width'],p['height'],p['fps'])==(1280,720,FPS)
    assert p['aafTimecode']=={'fps':FPS,'startFrame':ORIGIN}
    assert len(p['tracks'])==2 and len(p['clips'])==4
    assert {a['id'] for a in p['assets']}=={VIDEO,AUDIO}
    kinds={t['id']:t['type'] for t in p['tracks']};rows=[]
    for c in p['clips']:
        lane=c['kind'];assert lane in ('video','audio')
        assert c['assetId']==(VIDEO if lane=='video' else AUDIO)
        assert kinds[c['trackId']]==('visual' if lane=='video' else 'audio')
        values=tuple(c[k] for k in ('start','sourceIn','duration'))
        frames=tuple(round(n*FPS) for n in values)
        assert values==tuple(n/FPS for n in frames)
        rows.append((lane,*frames))
    assert sorted(rows)==sorted((lane,*r) for lane,items in ROWS.items() for r in items)
    return sorted(rows)


def exact_xml(raw):
    root=ET.fromstring(raw);seq=root.find('sequence')
    assert seq.findtext('duration')==str(EXPECTED_END) and seq.findtext('rate/timebase')=='25'
    tc=seq.find('timecode')
    assert tc.findtext('frame')==str(ORIGIN) and tc.findtext('string')==LABEL
    assert tc.findtext('displayformat')=='NDF' and tc.findtext('rate/timebase')=='25' and tc.findtext('rate/ntsc')=='FALSE'
    rows=[]
    for lane in ROWS:
        matches=seq.findall(f'media/{lane}/track/clipitem')
        assert len(matches)==2
        for node in matches:
            start,end,source,out=(int(node.findtext(k)) for k in ('start','end','in','out'))
            assert out-source==end-start
            assert node.findtext('rate/timebase')=='25'
            assert node.find('file').get('id')=='cs-'+(VIDEO if lane=='video' else AUDIO)
            rows.append((lane,start,source,end-start))
    assert sorted(rows)==sorted((lane,*r) for lane,items in ROWS.items() for r in items)
    return sorted(rows)


def negative_xml(raw):
    mutations=('frame','string','displayformat','rate/timebase','rate/ntsc')
    replacements=(str(ORIGIN+1),'01:02:03:08','DF','30','TRUE')
    for field,value in zip(mutations,replacements):
        root=ET.fromstring(raw);x=root.find('sequence/timecode/'+field)
        assert x.text!=value;x.text=value
        yield ET.tostring(root,encoding='unicode')


def prior_project():
    return dict(id=PRIOR,version=1,name='Owned prior project',width=1280,height=720,fps=25,
        tracks=[dict(id='v',name='Picture',type='visual')],
        assets=[dict(id=VIDEO)],clips=[dict(id='p',trackId='v',kind='video',assetId=VIDEO,
                                         start=0,sourceIn=0,duration=1)])


def fixture(directory):
    owned('--fixture',directory)
    from seatbelt_loopback_child import loopback_ok,reserved_denied
    import exchange
    from qa.guarded_fcp7_ndf_http import EXPECTED
    stage('policy');loopback_ok();reserved_denied()
    subprocess.run([sys.executable,'-I','-B',str(HERE/'seatbelt_loopback_child.py'),'--child'],
                   check=True,timeout=4,stdin=subprocess.DEVNULL)
    data=directory/'data';data.mkdir(mode=0o700)
    stage('server')
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True
        stage('metadata')
        raw=xml_input()
        input_xml=directory/'input.xml';input_xml.write_text(raw,encoding='utf-8')
        native_before=inventory(data)
        api.post('/api/save',prior_project())
        baseline=inventory(data);assert set(baseline)==set(native_before)|{'projects/'+PRIOR+'.cutstudio.json'}
        assert all(baseline[k]==v for k,v in native_before.items())
        request={'xml':raw,'assetIds':[VIDEO,AUDIO]}
        stage('preview')
        native=api.post('/api/exchange/import',request)
        assert native['ignoredFeatures']==0 and native['omittedItems']=={} and inventory(data)==baseline
        p=native['project'];graph=exact_graph(p);pid=p['id']
        assert ID.fullmatch(pid) and pid!=PRIOR
        stage('save-reopen')
        api.post('/api/save',p)
        saved=inventory(data);assert set(saved)==set(baseline)|{'projects/'+pid+'.cutstudio.json'}
        assert all(saved[k]==v for k,v in baseline.items())
        reopened=api.get('/api/project/'+pid)['project']
        assert exact_graph(reopened)==graph and reopened['id']==pid
        assert inventory(data)==saved
        stage('reexport')
        exported=api.post('/api/exchange/export',reopened)
        assert exported['omittedItems']=={} and exact_xml(exported['xml'])==graph
        assert inventory(data)==saved
        roundtrip=api.post('/api/exchange/import',{**request,'xml':exported['xml']})
        assert roundtrip['omittedItems']=={} and exact_graph(roundtrip['project'])==graph
        assert inventory(data)==saved
        stage('refusals')
        for changed in negative_xml(raw):
            denied=api.post('/api/exchange/import',{**request,'xml':changed},400)
            assert denied=={'error':exchange.SEQUENCE_ORIGIN_ERROR} and inventory(data)==saved
        denied=api.post('/api/exchange/edl/export',reopened,400)
        assert denied=={'error':exchange.ORIGIN_EXPORT_OTHER_ERROR} and inventory(data)==saved
        assert input_xml.read_text(encoding='utf-8')==raw
        assert all(saved[k]==v for k,v in baseline.items())
    stage('cleanup');stage('accepted')
    print('FCP7 NDF HTTP proof: '+json.dumps(EXPECTED,sort_keys=True),flush=True)


if __name__=='__main__':
    assert len(sys.argv)==3
    mode,directory=sys.argv[1],Path(sys.argv[2])
    if mode=='--fixture':fixture(directory)
    elif mode=='--serve':serve(directory)
    else:raise SystemExit(1)
