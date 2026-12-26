"""Held synthetic native inert VST3 envelope HTTP acceptance."""
import contextlib,hashlib,http.client,json,os,re,selectors,signal,stat,subprocess,sys,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OPT='CUT_STUDIO_QA_GUARDED_VST3_ENVELOPE_HTTP'
CAP=2*1024*1024;REQUEST_CAP=12+2*CAP
ROUTE='/api/exchange/vst3-preset-envelope'
PROFILE='vst3-preset-envelope-v1'
CID_A='0123456789ABCDEF'*2;CID_B='B'*32



def stage(name):print('VST3_ENVELOPE HTTP stage: '+name,flush=True)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def owned(mode,directory):
    assert mode in ('--fixture','--serve') and ROOT==Path('/private/tmp/cut-vst3-preset-envelope-http-222')==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('vst3-preset-envelope-http-owned-')
    s=directory.lstat();assert stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700
    assert all(os.environ.get(k)==str(directory) for k in ('TMPDIR','TMP','TEMP')) and Path(os.environ['HOME'])==directory/'home'
    assert Path(sys.executable).resolve(strict=True)==Path('/opt/homebrew/bin/python3').resolve(strict=True)
    if mode=='--fixture':assert os.getpid()==os.getsid(0)==os.getpgrp() and 'CUT_STUDIO_DATA' not in os.environ
    else:
        assert os.getpid()!=os.getsid(0) and os.getsid(0)==os.getpgrp()
        data=directory/'data';assert Path(os.environ['CUT_STUDIO_DATA'])==data==data.resolve(strict=True)
        assert stat.S_IMODE(data.lstat().st_mode)==0o700 and data.lstat().st_uid==os.geteuid() and not list(data.iterdir())
    assert callable(getattr(sys,'_cut_vst3_envelope_binding',None));sys._cut_vst3_envelope_binding()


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
        print('VST3_ENVELOPE HTTP ready: '+str(app.server_port),flush=True)
        try:app.serve_forever()
        except KeyboardInterrupt:pass


@contextlib.contextmanager
def endpoint(directory):
    env=dict(os.environ,CUT_STUDIO_DATA=str(directory/'data'))
    with subprocess.Popen([sys.executable,'-I','-S','-B','-c',sys._cut_vst3_envelope_bootstrap_code,'serve',str(directory)],cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=sys.stderr) as proc:
        try:
            os.set_blocking(proc.stdout.fileno(),False);line=b'';deadline=time.monotonic()+12
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                while not line.endswith(b'\n'):
                    assert len(line)<128 and time.monotonic()<deadline and sel.select(max(0,deadline-time.monotonic()))
                    b=os.read(proc.stdout.fileno(),128-len(line));assert b;line+=b
            match=re.fullmatch(rb'VST3_ENVELOPE HTTP ready: ([0-9]{1,5})\n',line);assert match
            yield Api(int(match.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2);raise RuntimeError('VST3_ENVELOPE server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):assert type(port)is int and 1024<port<=65535 and port not in (8768,18768);self.port=port
    def call(self,body=None,status=200,expected=None,*,content_type='application/octet-stream',range_value=None):
        headers={'X-Cut-Studio':'local'}
        route='/api/health' if body is None else ROUTE
        if body is not None:
            assert type(body)is bytes and 0<len(body)<=REQUEST_CAP
            headers['Content-Type']=content_type
            if expected is not None:headers['X-VST3-Expected-Processor']=expected
            if range_value is not None:headers['Range']=range_value
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=10)) as c:
            c.request('GET' if body is None else 'POST',route,body=body,headers=headers)
            with c.getresponse() as resp:
                raw=resp.read(8193);assert len(raw)<=8192
                if resp.status!=status:
                    kind='health' if body is None else 'refusal' if status!=200 else 'inspect' if body[8:12]==bytes(4) else 'compare'
                    print('VST3_ENVELOPE HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':resp.status}),flush=True);raise AssertionError('HTTP mismatch')
                assert resp.getheader('Content-Type','').startswith('application/json')
                result=json.loads(raw)
                assert b'never-resolve' not in raw and b'opaque-secret' not in raw and b'ENTITY' not in raw
                return result


def inventory(data):
    out={};size=0
    for p in sorted(data.rglob('*')):
        s=p.lstat();assert s.st_uid==os.geteuid() and not s.st_mode&0o077 and len(out)<48
        key=str(p.relative_to(data))
        if stat.S_ISDIR(s.st_mode):out[key]=('dir',stat.S_IMODE(s.st_mode))
        else:
            assert stat.S_ISREG(s.st_mode) and s.st_nlink==1 and 0<s.st_size<=CAP;size+=s.st_size;assert size<=8*CAP
            out[key]=('file',s.st_size,sha(p.read_bytes()))
    assert set(out)=={'media','projects','exports'} and all(v==('dir',0o700) for v in out.values())
    return out


def authored(cid,parts):
    # Independent literal standard VST3 component container (not product codec).
    data=b''.join(b for _,b in parts);start=48;rows=[]
    for kind,part in parts:
        rows.append(kind+start.to_bytes(8,'little',signed=True)+len(part).to_bytes(8,'little',signed=True));start+=len(part)
    return b'VST3'+b'\x01\0\0\0'+cid.encode('ascii')+start.to_bytes(8,'little',signed=True)+data+b'List'+len(rows).to_bytes(4,'little',signed=True)+b''.join(rows)

def framed(a,b=b''):
    return b'V3P1'+len(a).to_bytes(4,'little')+len(b).to_bytes(4,'little')+a+b

def fixtures():
    # All payloads are independent inert nonmusic synthetic bytes, no real
    # vendor component state or third party preset. Info is deliberately
    # XML-looking but must never be interpreted or exposed in a response.
    a=[(b'Comp',b'opaque-secret-a\x00\x01')]
    b=[*a,(b'Cont',b''),(b'Info',b'<!ENTITY demo SYSTEM "file:///never-resolve">')]
    c=[*b[:2],(b'Info',b'different opaque-secret-info')]
    d=[(b'Comp',b'opaque-secret-b\x11\x02'),*b[1:]]
    return (a,b,c,d),tuple(authored(CID_A,p) for p in (a,b,c,d)),authored(CID_B,b)

def expected_row(raw,cid,parts,expected):
    return {'processorClassId':cid,'expectedProcessorMatches':None if expected is None else expected==cid,
            'fileBytes':len(raw),'sha256':sha(raw),'containerVersion':1,
            'chunks':[{'kind':k.decode('ascii'),'bytes':len(v),'sha256':sha(v)} for k,v in parts]}

def closed(a,b=None,cmp=None):
    return {'profile':PROFILE,'a':a,'b':b,'comparison':cmp,'stateDecoded':False,'pluginLoaded':False,
            'hostCompatibilityVerified':False,'processorIdentityVerified':False,'grantsApproval':False,'projectWritten':False}

def compare(same,file_equal,state_match,rows):
    return {'sameProcessorClassDeclaration':same,'sameFileBytes':file_equal,'opaqueStateBytesMatch':state_match,
            'chunks':[{'kind':k,'status':s} for k,s in rows]}

def bad_requests(raw,other):
    offset=int.from_bytes(raw[40:48],'little');entry=offset+8
    def repl(at,b):return raw[:at]+b+raw[at+len(b):]
    return (
        (framed(raw[:-1]),{}),
        (framed(raw+b'x'),{}),
        (framed(repl(entry,b'Prog')),{}),
        (framed(repl(entry,b'Xtra')),{}),
        (framed(repl(entry+20,b'Comp')),{}),
        (framed(repl(entry+4,(49).to_bytes(8,'little'))),{}),
        (framed(repl(entry+12,(-1).to_bytes(8,'little',signed=True))),{}),
        (framed(repl(8,b'Z'*32)),{}),
        (framed(other,raw)[:-1],{}),
        (framed(raw),{'expected':'invalid'}),
        (framed(raw),{'content_type':'application/json'}),
        (framed(raw),{'range_value':'bytes=0-5'}),
    )

def fixture(directory):
    owned('--fixture',directory)
    import socket
    from seatbelt_loopback_child import reserved_denied
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0));listener.listen();listener.settimeout(2);assert listener.getsockname()[1] not in (8768,18768)
        with socket.create_connection(listener.getsockname(),timeout=2) as tx:
            rx,_=listener.accept()
            with rx:tx.sendall(b'qa');assert rx.recv(2)==b'qa'
    reserved_denied();subprocess.run([sys.executable,'-I','-S','-B','-c',sys._cut_vst3_envelope_bootstrap_code,'control'],check=True,timeout=4,stdin=subprocess.DEVNULL)
    stage('policy')
    data=directory/'data';data.mkdir(mode=0o700)
    parts,raws,other=fixtures();pins=tuple(map(sha,(*raws,other)))
    a,b,c,d=raws
    with endpoint(directory) as api:
        assert api.call()['ok'] is True;baseline=inventory(data);stage('server')
        assert api.call(framed(a),expected=CID_A)==closed(expected_row(a,CID_A,parts[0],CID_A))
        assert api.call(framed(b),expected=CID_B)==closed(expected_row(b,CID_A,parts[1],CID_B))
        assert inventory(data)==baseline;stage('inspect')
        rows=[expected_row(raw,CID_A,p,None) for raw,p in zip(raws,parts,strict=True)]
        ident=(('Comp','identical'),('Cont','identical'),('Info','identical'))
        cases=(
          (b,b,rows[1],rows[1],compare(True,True,True,ident)),
          (b,c,rows[1],rows[2],compare(True,False,True,(('Comp','identical'),('Cont','identical'),('Info','different')))),
          (a,d,rows[0],rows[3],compare(True,False,False,(('Comp','different'),('Cont','only-b'),('Info','only-b')))),
          (b,other,rows[1],expected_row(other,CID_B,parts[1],None),compare(False,False,None,tuple((k,'different-processor') for k in ('Comp','Cont','Info')))),
        )
        for left,right,la,rb,cmp in cases:
            assert api.call(framed(left,right))==closed(la,rb,cmp)
            assert inventory(data)==baseline
        stage('compare')
        for bad,kwargs in bad_requests(b,other):
            assert api.call(bad,422,**kwargs)=={'error':'Unsupported VST3 preset envelope.'}
            assert inventory(data)==baseline
        assert tuple(map(sha,(*raws,other)))==pins;stage('refusals')
    assert inventory(data)==baseline and tuple(map(sha,(*raws,other)))==pins
    stage('cleanup');stage('accepted')
    proof={'syntheticInspectCases':2,'syntheticComparisonCases':4,'knownChunkHashesExact':True,
           'expectedProcessorDeclarationTested':True,'sameDifferentClassTested':True,
           'sameFileAndOpaqueStateComparisonExact':True,'metadataOnlyDifferenceTested':True,
           'invalidRefusals':12,'noRegistryOrProjectWrites':True,'noRawStateOrPathsReturned':True,
           'kernelLoopbackVerified':True,'ownedServerCleanup':True,'syntheticOnly':True,
           'pluginLoaded':False,'hostCompatibilityVerified':False,'browserVerified':False,'mcpVerified':False,'qaCompleted':False}
    print('VST3_ENVELOPE HTTP proof: '+json.dumps(proof,sort_keys=True),flush=True)

if __name__=='__main__':
    assert len(sys.argv)==3
    if sys.argv[1]=='--serve':serve(Path(sys.argv[2]))
    else:assert sys.argv[1]=='--fixture';fixture(Path(sys.argv[2]))
