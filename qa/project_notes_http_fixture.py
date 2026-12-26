"""Explicit owned project notes native HTTP fixture; no browser, media or SDK process."""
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
OPT='CUT_STUDIO_QA_GUARDED_PROJECT_NOTES_HTTP'
FF='/opt/homebrew/bin/ffmpeg'
ID=re.compile(r'[0-9a-f]{32}')
CAP=2*1024*1024


def stage(name):
    print('PROJECT_NOTES HTTP stage: '+name,flush=True)


def owned(mode,directory):
    assert mode in ('--fixture','--serve')
    assert ROOT==Path('/private/tmp/cut-kdl-project-notes-227')==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('project-notes-http-owned-')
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
    assert callable(getattr(sys,'_cut_project_notes_binding',None));sys._cut_project_notes_binding()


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
        print('PROJECT_NOTES HTTP ready: '+str(app.server_port),flush=True)
        try:app.serve_forever()
        except KeyboardInterrupt:pass


@contextlib.contextmanager
def endpoint(directory):
    env=dict(os.environ,CUT_STUDIO_DATA=str(directory/'data'))
    with subprocess.Popen([sys.executable,'-I','-S','-B','-c',sys._cut_project_notes_bootstrap_code,'serve',str(directory)],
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
            m=re.fullmatch(rb'PROJECT_NOTES HTTP ready: ([0-9]{1,5})\n',line);assert m
            yield Api(int(m.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2)
                    raise RuntimeError('PROJECT_NOTES server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):
        assert type(port) is int and 1024<port<=65535 and port not in (8768,18768)
        self.port=port

    def call(self,method,route,status=200,body=None,*,content_type='application/json',authority=True):
        ids=('a'*32,'b'*32,'c'*32)
        gets={'/api/health','/project-notes.js','/','/locale.js'}|{'/api/project/'+i for i in ids}
        assert (method=='GET' and route in gets) or (method=='POST' and route in ('/api/save','/api/project-notes/plan'))
        headers={'X-Cut-Studio':'local'} if authority else {}
        if method=='POST':
            assert body is not None
            if type(body) is not bytes:body=json.dumps(body,separators=(',',':'),ensure_ascii=False).encode('utf8')
            assert 0<len(body)<=131073
            headers['Content-Type']=content_type
        else:assert body is None
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=12)) as conn:
            conn.request(method,route,body=body,headers=headers)
            with conn.getresponse() as resp:
                data=resp.read(CAP+1);assert len(data)<=CAP
                if resp.status!=status:
                    kind='plan' if route=='/api/project-notes/plan' else 'save' if route=='/api/save' else 'health' if route=='/api/health' else 'reopen' if route.startswith('/api/project/') else 'static'
                    print('PROJECT_NOTES HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':resp.status}),flush=True)
                    raise AssertionError('HTTP mismatch')
                content=resp.getheader('Content-Type','')
                if route in ('/project-notes.js','/locale.js','/'):
                    assert content.startswith('text/javascript' if route.endswith('.js') else 'text/html')
                    return data
                assert content.startswith('application/json')
                return json.loads(data)

    def get(self,route):return self.call('GET',route)
    def post(self,route,body,status=200,**kwargs):return self.call('POST',route,status,body,**kwargs)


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


PLAN='/api/project-notes/plan';SAVE='/api/save'
PRIOR='a'*32;NOTES='b'*32;MARKED='c'*32
ROWS=[{'id':'one','frame':75,'text':'첫 장면\nTake 1'},
      {'id':'two','frame':149,'text':'Cut here'},
      {'id':'three','frame':250,'text':'마지막 확인'}]
MARKER={'id':'new-marker','name':'Take 1','time':3.0}
PRIOR_MARKER={'id':'prior-marker','name':'Existing','time':1.0}


def base(pid):
    return {'version':1,'id':pid,'name':'Owned project notes','width':1280,'height':720,'fps':25,
            'tracks':[{'id':'empty','type':'visual','name':'Empty','muted':False}],
            'clips':[],'assets':[],'markers':[PRIOR_MARKER]}


def request(rows,edit,ids=('prior-marker',)):
    return {'fps':25,'notes':rows,'markerIds':list(ids),'edit':edit}


def fixture(directory):
    owned('--fixture',directory)
    from seatbelt_loopback_child import loopback_ok,reserved_denied
    stage('policy');loopback_ok();reserved_denied()
    subprocess.run([sys.executable,'-I','-S','-B','-c',sys._cut_project_notes_bootstrap_code,'control'],check=True,timeout=4,stdin=subprocess.DEVNULL)
    data=directory/'data';data.mkdir(mode=0o700)
    stage('server')
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True
        js=api.get('/project-notes.js')
        assert hashlib.sha256(js).hexdigest()=='3cbd7e067b3a7301d942e9869dcd0ed45fcaba9fb9847ec57175dbc9c7138a5e'
        assert '프로젝트 노트'.encode() in js and b'Project notes' in js
        assert b'/project-notes.js' in api.get('/') and b'Project notes' in api.get('/locale.js')
        assert inventory(data,())=={}
        stage('legacy')
        prior=api.post(SAVE,base(PRIOR))['project']
        assert 'projectNotes' not in prior and prior==api.get('/api/project/'+PRIOR)['project']
        assert prior['assets']==prior['clips']==[] and prior['markers']==[PRIOR_MARKER]
        sealed_prior=inventory(data,(PRIOR,))
        stage('plans')
        rows=[]
        for row in ROWS:
            plan=api.post(PLAN,request(rows,{'action':'add','note':row}))
            rows=rows+[row];assert plan=={'changed':True,'notes':rows}
        updated=[rows[0],dict(rows[1],text='Cut here precisely'),rows[2]]
        assert api.post(PLAN,request(rows,{'action':'update','note':updated[1]}))=={'changed':True,'notes':updated}
        assert api.post(PLAN,request(updated,{'action':'remove','noteId':'two'}))=={'changed':True,'notes':[rows[0],rows[2]]}
        assert inventory(data,(PRIOR,))==sealed_prior
        stage('save-reopen')
        expected=dict(prior,id=NOTES,projectNotes=updated)
        saved=api.post(SAVE,expected)['project']
        assert saved==expected==api.get('/api/project/'+NOTES)['project']
        sealed=inventory(data,(PRIOR,NOTES))
        assert all(sealed[k]==v for k,v in sealed_prior.items())
        stage('marker-copy')
        edit={'action':'marker','noteId':'one','markerId':'new-marker','label':'Take 1'}
        assert api.post(PLAN,request(updated,edit))=={'changed':True,'notes':updated,'marker':MARKER}
        assert inventory(data,(PRIOR,NOTES))==sealed
        expected=dict(saved,id=MARKED,markers=[PRIOR_MARKER,MARKER])
        marked=api.post(SAVE,expected)['project']
        assert marked==expected==api.get('/api/project/'+MARKED)['project']
        before=inventory(data,(PRIOR,NOTES,MARKED));assert all(before[k]==v for k,v in sealed.items())
        stage('refusals')
        invalid=[request(updated,edit,('prior-marker','new-marker')),
                 request(updated,dict(edit,noteId='missing')),
                 request(updated,{'action':'add','note':dict(ROWS[0],id='oversized',text='X'*501)}),
                 b'{',b'{"fps":25,"fps":25}',b' '*131073]
        for bad in invalid:api.post(PLAN,bad,400)
        valid=request(updated,edit)
        api.post(PLAN,valid,400,content_type='text/plain')
        api.post(PLAN,valid,403,authority=False)
        api.post(SAVE,dict(marked,projectNotes=updated+[updated[0]]),400)
        assert inventory(data,(PRIOR,NOTES,MARKED))==before
        assert api.get('/api/project/'+PRIOR)['project']==prior
        assert api.get('/api/project/'+NOTES)['project']==saved
        assert api.get('/api/project/'+MARKED)['project']==marked
    stage('cleanup');assert inventory(data,(PRIOR,NOTES,MARKED))==before
    stage('accepted')
    proof={'legacyAbsent':True,'threeExactNotesSavedReopened':True,'updatedNoteExact':True,'removedNotePlanExact':True,
           'markerPlanExact':True,'markedCopySavedReopened':True,'readOnlyPlansUnchanged':True,'priorProjectsUnchanged':True,
           'invalidRequestsRefused':8,'invalidSaveRefused':True,'staticAssetBytesExact':True,'noMediaFiles':True,
           'kernelLoopbackVerified':True,'ownedServerCleanup':True,'browserVerified':False,'uiUndoRedoVerified':False,
           'staleUiRevisionRuntimeVerified':False,'mcpVerified':False}
    print('PROJECT_NOTES HTTP proof: '+json.dumps(proof,sort_keys=True),flush=True)


if __name__=='__main__':
    if len(sys.argv)!=3:raise SystemExit('Explicit private guarded fixture mode required.')
    mode,directory=sys.argv[1],Path(sys.argv[2])
    if mode=='--serve':serve(directory)
    elif mode=='--fixture':fixture(directory)
    else:raise SystemExit('Unknown guarded fixture mode.')
