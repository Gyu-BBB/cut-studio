"""Explicit owned MOGRT_LOCALIZED native HTTP fixture; no browser or SDK process."""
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
OPT='CUT_STUDIO_QA_GUARDED_MOGRT_LOCALIZED_HTTP'
FF='/opt/homebrew/bin/ffmpeg'
ID=re.compile(r'[0-9a-f]{32}')
CAP=2*1024*1024


def stage(name):
    print('MOGRT_LOCALIZED HTTP stage: '+name,flush=True)


def owned(mode,directory):
    assert mode in ('--fixture','--serve')
    assert ROOT.parent==Path('/private/tmp') and ROOT==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('mogrt-localized-http-owned-')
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
        print('MOGRT_LOCALIZED HTTP ready: '+str(app.server_port),flush=True)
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
            m=re.fullmatch(rb'MOGRT_LOCALIZED HTTP ready: ([0-9]{1,5})\n',line);assert m
            yield Api(int(m.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2)
                    raise RuntimeError('MOGRT_LOCALIZED server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):
        assert type(port) is int and 1024<port<=65535 and port!=8768
        self.port=port

    def call(self,method,route,status,body=None,*,content_type=None):
        headers={'X-Cut-Studio':'local'}
        inspect='/api/exchange/mogrt/inspect';localized=inspect+'-localized'
        assert route in ('/api/health','/api/save',inspect,localized) or re.fullmatch(r'/api/project/[0-9a-f]{32}',route)
        assert (method=='GET' and (route=='/api/health' or route.startswith('/api/project/'))) or (method=='POST' and route in ('/api/save',inspect,localized))
        if method=='POST':
            if route in (inspect,localized):
                assert type(body)is bytes and 0<len(body)<=16*1024
                headers['Content-Type']=content_type or 'application/octet-stream'
            else:
                assert content_type is None
                body=json.dumps(body,separators=(',',':')).encode()
                assert len(body)<=CAP
                headers['Content-Type']='application/json'
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=12)) as c:
            c.request(method,route,body=body,headers=headers)
            with c.getresponse() as resp:
                data=resp.read(CAP+1);assert len(data)<=CAP
                if resp.status!=status:
                    kind='inspect' if route in (inspect,localized) else 'save' if route=='/api/save' else 'health' if route=='/api/health' else 'reopen'
                    print('MOGRT_LOCALIZED HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':resp.status}),flush=True)
                    raise AssertionError('HTTP mismatch')
                assert resp.getheader('Content-Type','').startswith('application/json')
                return json.loads(data)

    def get(self,route):return self.call('GET',route,200)
    def post(self,route,body,status=200,**kwargs):return self.call('POST',route,status,body,**kwargs)

def digest(data):return hashlib.sha256(data).hexdigest()


def inventory(data):
    entries={};total=0
    for p in sorted(data.rglob('*')):
        s=p.stat(follow_symlinks=False);assert s.st_uid==os.geteuid()
        assert len(entries)<48 and not s.st_mode&0o022
        key=str(p.relative_to(data))
        if stat.S_ISDIR(s.st_mode):entries[key]=('dir',stat.S_IMODE(s.st_mode))
        else:
            assert stat.S_ISREG(s.st_mode) and s.st_nlink==1 and 0<s.st_size<=CAP
            total+=s.st_size;assert total<=8*CAP
            entries[key]=('file',s.st_size,digest(p.read_bytes()))
    return entries


NODE='/opt/homebrew/bin/node'
TITLE1='한글 첫 줄\n두 번째 줄'
TITLE3='Troisième titre'
FONT='Apple SD Gothic Neo'
SWATCH='#e68033'
ROUTE='/api/exchange/mogrt/inspect-localized'
DEFAULT_ROUTE='/api/exchange/mogrt/inspect'


def manifest():
    # Independent fixed fixture declaration; no held browser harness import.
    def loc(text):return {'strDB':[{'localeString':'en_US','str':text}]}
    def variants(*pairs):return {'strDB':[{'localeString':locale,'str':text} for locale,text in pairs]}
    return {'authorApp':'aefx','apiVersion':'1.7','capsuleName':'Owned synthetic titles',
            'clientControls':[
                {'type':6,'id':'first','uiName':loc('First'),'value':variants(('ko_KR','한글 첫 줄\r\n두 번째 줄'),('en_US','English default'),('ja_JP','日本語'))},
                {'type':10,'id':'unsupported','uiName':loc('Replace Media'),'value':{'private':'never-opened'}},
                {'type':6,'id':'second','uiName':loc('Second'),'value':variants(('en_US','Unselected title'),('ko_KR','선택 안 함'))},
                {'type':4,'id':'color','uiName':loc('Known swatch'),'value':[.9,.5,.2,1]},
                {'type':6,'id':'third','uiName':loc('Third'),'value':variants(('ja_JP','既定'),('fr_FR',TITLE3))}],
            'usedFontsLocalized':{'en_US':['Unavailable synthetic font']},
            'usedEffects':['Unused effect'],'usedFileTypes':['.csv'],'usedCompRenderers':['Unused renderer']}


def archive(*,invalid=False):
    """Corrupt only inert opaque payload's bytes, leave directory and definition valid."""
    import io,zipfile,struct
    buffer=io.BytesIO()
    sentinel=b'owned inert sentinel cannot be decoded as Adobe data'
    doc=manifest()
    if invalid:doc['clientControls'][0]['value']['strDB'].append({'localeString':'ko_KR','str':'conflict'})
    with zipfile.ZipFile(buffer,'w',zipfile.ZIP_STORED) as z:
        z.writestr(zipfile.ZipInfo('definition.json',date_time=(2026,12,24,0,0,0)),json.dumps(doc,ensure_ascii=False).encode())
        z.writestr(zipfile.ZipInfo('project.aegraphic',date_time=(2026,12,24,0,0,0)),sentinel)
    raw=bytearray(buffer.getvalue())
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        info=z.getinfo('project.aegraphic');off=info.header_offset
    assert raw[off:off+4]==b'PK\x03\x04'
    n,x=struct.unpack_from('<HH',raw,off+26);start=off+30+n+x
    assert raw[start:start+len(sentinel)]==sentinel
    raw[start]^=1
    return bytes(raw)


def project(pid,blocked=False,*,portrait=False):
    track={'id':'visual','type':'visual','name':'Existing title rail','muted':False,'locked':False}
    return {'version':1,'id':pid,'name':pid,'width':2160 if portrait else 1280,'height':3840 if portrait else 720,'fps':30,'assets':[],
            'tracks':[track]+([{'id':'lock-'+str(i),'type':'visual','name':'Locked rail '+str(i),
                                'muted':False,'locked':True} for i in range(15)] if blocked else []),
            'clips':[{'id':'existing','trackId':'visual','kind':'text','start':0,'sourceIn':0,
                      'duration':30 if blocked else 2,'text':'Existing native title','color':'#ffffff',
                      'fontFamily':FONT,'fontSize':72}]}


def expected_plan(*,portrait=False):
    font_size=240 if portrait else 72
    return {'trackId':'visual','rows':[{'text':TITLE1,'color':SWATCH,'fontFamily':FONT,'fontSize':font_size,'start':2,'duration':3},
                                     {'text':TITLE3,'color':SWATCH,'fontFamily':FONT,'fontSize':font_size,'start':5,'duration':3}]}


def plan_args(p,controls):
    return {'context':{'id':p['id'],'revision':7,'at':2,'fps':30},'project':p,'revision':7,'at':2,
            'controls':controls,'selections':[[4,'fr_FR'],[0,'ko_KR']],'indices':[4,0],'colorIndex':3,'maxTime':1800,'font':FONT}


def node_plan(args):
    data=json.dumps(args,ensure_ascii=False).encode()
    assert 0<len(data)<=CAP
    run=subprocess.run([NODE,str(HERE/'mogrt_localized_http_plan.cjs')],input=data,
                       stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=ROOT,timeout=5,check=True)
    assert len(run.stdout)<=16384 and run.stderr==b''
    return json.loads(run.stdout)


def append_plan(baseline,plan):
    import copy
    assert plan==expected_plan(portrait=baseline['height']==3840)
    result=copy.deepcopy(baseline)
    for i,row in enumerate(plan['rows']):
        result['clips'].append({'id':'native-title-'+str(i),'trackId':plan['trackId'],
                                'kind':'text','sourceIn':0,**row})
    return result


def exact_graph(actual,baseline):
    for key in ('assets','tracks','id','width','height','fps','name'):
        assert actual[key]==baseline[key]
    assert len(actual['clips'])==3 and actual['clips'][0]==baseline['clips'][0]
    for i,(clip,row) in enumerate(zip(actual['clips'][1:],expected_plan(portrait=baseline['height']==3840)['rows'])):
        assert all(clip.get(k)==v for k,v in row.items())
        assert clip['id']=='native-title-'+str(i) and clip['kind']=='text' and clip['trackId']=='visual'
        assert clip['sourceIn']==0 and clip['fontSize']==(240 if baseline['height']==3840 else 72)


def fixture(directory):
    owned('--fixture',directory)
    from seatbelt_loopback_child import loopback_ok,reserved_denied
    from qa.guarded_mogrt_localized_http import EXPECTED
    stage('policy')
    loopback_ok();reserved_denied()
    subprocess.run([sys.executable,'-I','-B',str(HERE/'seatbelt_loopback_child.py'),'--child'],
                   check=True,timeout=4,stdin=subprocess.DEVNULL)
    body=archive();assert 0<len(body)<16*1024
    input_file=directory/'source.mogrt'
    with input_file.open('xb') as f:f.write(body)
    data=directory/'data';data.mkdir(mode=0o700)
    prior='a'*32;created='b'*32;blocked='c'*32;portrait='d'*32
    stage('server')
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True
        prior_base=api.post('/api/save',project(prior))['project']
        baseline=api.post('/api/save',project(created))['project']
        blocked_base=api.post('/api/save',project(blocked,True))['project']
        portrait_base=api.post('/api/save',project(portrait,portrait=True))['project']
        initial=inventory(data)
        stage('preview')
        report=api.post(ROUTE,body)
        assert report['mode']=='metadata-only'
        controls=report['controls']
        assert [i for i,c in enumerate(controls) if c['kind']=='text']==[0,2,4]
        assert controls[0]['value']=='English default' and controls[0]['defaultLocale']=='en_US'
        assert controls[0]['localizations']==[{'locale':'ko_KR','text':'한글 첫 줄\r\n두 번째 줄'},{'locale':'en_US','text':'English default'},{'locale':'ja_JP','text':'日本語'}]
        assert controls[2]['value']=='Unselected title' and controls[4]['value']=='既定' and controls[4]['defaultLocale']=='ja_JP'
        assert controls[4]['localizations']==[{'locale':'ja_JP','text':'既定'},{'locale':'fr_FR','text':TITLE3}]
        assert controls[1]=={'label':'Replace Media','type':10,'kind':'unsupported'}
        default=api.post(DEFAULT_ROUTE,body)
        assert default=={**report,'controls':[{k:v for k,v in c.items() if k not in ('localizations','defaultLocale')} for c in controls]}
        assert controls[3]['swatch']==SWATCH and controls[3]['rgba']==[.9,.5,.2,1]
        assert inventory(data)==initial
        stage('node-plan')
        args=plan_args(baseline,controls)
        planned=node_plan(args);assert planned==expected_plan()
        portrait_plan=node_plan(plan_args(portrait_base,controls));assert portrait_plan==expected_plan(portrait=True)
        assert inventory(data)==initial
        stage('native')
        saved=api.post('/api/save',append_plan(baseline,planned))['project']
        exact_graph(saved,baseline)
        opened=api.get('/api/project/'+created)['project'];assert opened==saved
        exact_graph(opened,baseline)
        # Portrait 4K is only draft metadata; no image capture or render.
        portrait_saved=api.post('/api/save',append_plan(portrait_base,portrait_plan))['project']
        exact_graph(portrait_saved,portrait_base)
        assert api.get('/api/project/'+portrait)['project']==portrait_saved
        final=inventory(data);targets={'projects/'+pid+'.cutstudio.json' for pid in (created,portrait)}
        assert final.keys()==initial.keys() and all(final[k]!=initial[k] for k in targets)
        assert all(final[k]==v for k,v in initial.items() if k not in targets)
        assert api.get('/api/project/'+prior)['project']==prior_base
        stage('refusals')
        assert node_plan({**args,'at':3}) is None
        assert node_plan(plan_args(blocked_base,controls)) is None
        for choices in ([[4,'fr_FR'],[0,'unknown']],[[4,'fr_FR']],[[4,'fr_FR'],[0,'KO_KR']],[[4,'fr_FR'],[0,'ko_KR'],[1,'en_US']]):
            assert node_plan({**args,'selections':choices}) is None
        assert inventory(data)==final
        api.post(ROUTE,b'not a zip',400)
        api.post(ROUTE,archive(invalid=True),400)
        api.post(ROUTE,body,415,content_type='application/json')
        assert api.get('/api/project/'+blocked)['project']==blocked_base
        assert api.get('/api/project/'+created)['project']==saved
        assert api.get('/api/project/'+portrait)['project']==portrait_saved
        assert inventory(data)==final and input_file.read_bytes()==body
        assert not list((data/'media').iterdir()) and not list((data/'exports').iterdir())
    stage('cleanup')
    stage('accepted')
    print('MOGRT_LOCALIZED HTTP proof: '+json.dumps(EXPECTED,sort_keys=True),flush=True)


if __name__=='__main__':
    assert len(sys.argv)==3
    mode,directory=sys.argv[1],Path(sys.argv[2])
    if mode=='--fixture':fixture(directory)
    elif mode=='--serve':serve(directory)
    else:raise SystemExit(1)
