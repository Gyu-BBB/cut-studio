"""Held synthetic native FCPXML constant opacity roundtrip acceptance."""
import contextlib,hashlib,http.client,json,os,re,selectors,signal,stat,subprocess,sys,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OPT='CUT_STUDIO_QA_GUARDED_FCPXML_OPACITY_HTTP'
CAP=2*1024*1024
FF="/opt/homebrew/bin/ffmpeg"
FP="/opt/homebrew/bin/ffprobe"
ID=re.compile(r"[0-9a-f]{32}")
FPS=25;W,H=1280,720
COUNTS=(12,18)
SOURCE_NAMES=('fixed-source-a.mp4','fixed-source-b.mov')
PRIOR='a'*32
ORIGIN=91357
ROWS=((1,0,4,2,6,0),(2,7,10,11,14,.375),(1,10,14,5,9,1))
PROFILE='fcpxml-static-normal-opacity-v1'
IMPORT='/api/exchange/fcpxml/import-static-opacity'
EXPORT='/api/exchange/fcpxml/export-static-opacity'



def stage(name):print('FCPXML_OPACITY HTTP stage: '+name,flush=True)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def owned(mode,directory):
    assert mode in ('--fixture','--serve') and ROOT==Path('/private/tmp/cut-fcpxml-opacity-http-215')==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('fcpxml-opacity-http-owned-')
    s=directory.lstat();assert stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700
    assert all(os.environ.get(k)==str(directory) for k in ('TMPDIR','TMP','TEMP')) and Path(os.environ['HOME'])==directory/'home'
    assert Path(sys.executable).resolve(strict=True)==Path('/opt/homebrew/bin/python3').resolve(strict=True)
    if mode=='--fixture':assert os.getpid()==os.getsid(0)==os.getpgrp() and 'CUT_STUDIO_DATA' not in os.environ
    else:
        assert os.getpid()!=os.getsid(0) and os.getsid(0)==os.getpgrp()
        data=directory/'data';assert Path(os.environ['CUT_STUDIO_DATA'])==data==data.resolve(strict=True)
        assert stat.S_IMODE(data.lstat().st_mode)==0o700 and data.lstat().st_uid==os.geteuid() and not list(data.iterdir())
    assert callable(getattr(sys,'_cut_fcp_opacity_binding',None));sys._cut_fcp_opacity_binding()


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
        print('FCPXML_OPACITY HTTP ready: '+str(app.server_port),flush=True)
        try:app.serve_forever()
        except KeyboardInterrupt:pass


@contextlib.contextmanager
def endpoint(directory):
    env=dict(os.environ,CUT_STUDIO_DATA=str(directory/'data'))
    with subprocess.Popen([sys.executable,'-I','-S','-B','-c',sys._cut_fcp_opacity_bootstrap_code,'serve',str(directory)],cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=sys.stderr) as proc:
        try:
            os.set_blocking(proc.stdout.fileno(),False);line=b'';deadline=time.monotonic()+12
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                while not line.endswith(b'\n'):
                    assert len(line)<128 and time.monotonic()<deadline and sel.select(max(0,deadline-time.monotonic()))
                    b=os.read(proc.stdout.fileno(),128-len(line));assert b;line+=b
            match=re.fullmatch(rb'FCPXML_OPACITY HTTP ready: ([0-9]{1,5})\n',line);assert match
            yield Api(int(match.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2);raise RuntimeError('FCPXML_OPACITY server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):assert type(port)is int and 1024<port<=65535 and port not in (8768,18768);self.port=port
    def call(self,method,route,status,body=None,name=None):
        posts={IMPORT:'import',EXPORT:'export','/api/assets':'upload','/api/save':'save'}
        assert (method=='POST' and route in posts) or (method=='GET' and (route=='/api/health' or re.fullmatch(r'/api/project/[0-9a-f]{32}',route)))
        assert status in (200,201,202,400)
        headers={'X-Cut-Studio':'local'}
        if method=='POST':
            if name is None:
                assert route!='/api/assets' and type(body)is dict
                body=json.dumps(body,separators=(',',':'),ensure_ascii=False).encode();headers['Content-Type']='application/json'
            else:
                assert route=='/api/assets' and name in SOURCE_NAMES and type(body)is bytes
                headers.update({'Content-Type':'application/octet-stream','X-Filename':name})
            assert 0<len(body)<=CAP
        else:assert body is None and name is None
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=10)) as c:
            c.request(method,route,body=body,headers=headers)
            with c.getresponse() as resp:
                raw=resp.read(CAP+1);assert len(raw)<=CAP
                if resp.status!=status:
                    kind=posts.get(route,'health' if route=='/api/health' else 'reopen')
                    print('FCPXML_OPACITY HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':resp.status}),flush=True);raise AssertionError('HTTP mismatch')
                assert resp.getheader('Content-Type','').startswith('application/json');return json.loads(raw)
    def post(self,route,body,status=200,name=None):return self.call('POST',route,status,body,name)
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


def luma(index,n):
    assert index in (0,1) and type(n)is int and 0<=n<COUNTS[index]
    return (25+7*n) if index==0 else (125+6*n)

def authored_gray(index):return b''.join(bytes((luma(index,n),))*256 for n in range(COUNTS[index]))

def encode_command(raw,output,index):
    assert index in (0,1) and raw.name==f'source-{index}.gray' and output.name==SOURCE_NAMES[index] and raw.parent==output.parent
    return [FF,'-v','error','-nostdin','-f','rawvideo','-pixel_format','gray','-video_size','16x16','-framerate','25','-i',str(raw),
            '-vf','scale=1280:720:flags=neighbor,setsar=1','-frames:v',str(COUNTS[index]),'-an','-c:v','libx264','-threads','1','-filter_threads','1','-preset','ultrafast','-pix_fmt','yuv420p','-bf','0','-g','1','-video_track_timescale','25000','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-fs',str(CAP),'-n',str(output)]

def inspect_source(path,index):
    # Independent FFprobe and source decode, not product registration or
    # mlt_elementary_import helper. Explicit MOV demuxer, local file only.
    assert index in (0,1) and path.suffix==Path(SOURCE_NAMES[index]).suffix and path.is_absolute()
    prefix=[FP,'-v','error','-f','mov','-protocol_whitelist','file','-enable_drefs','0','-use_absolute_path','0']
    info=subprocess.run([*prefix,'-show_streams','-show_format','-of','json',str(path)],timeout=5,check=True,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE).stdout
    assert 0<len(info)<=65536;descriptor=json.loads(info);stream,=descriptor['streams'];count=COUNTS[index]
    from fractions import Fraction
    assert Fraction(descriptor['format']['start_time'])==Fraction(stream['start_time'])==0
    assert all(k.lower()!='timecode' or v in ('','00:00:00:00') for d in (descriptor['format'],stream) for k,v in d.get('tags',{}).items())
    assert (stream['codec_type'],stream['codec_name'],stream['width'],stream['height'],stream['avg_frame_rate'],stream['r_frame_rate'],stream['time_base'],stream['start_pts'],stream['duration_ts'],stream['nb_frames'])==('video','h264',W,H,'25/1','25/1','1/25000',0,count*1000,str(count))
    raw=subprocess.run([*prefix,'-read_intervals',f'%+#{count+1}','-select_streams','v:0','-show_entries','packet=pts,duration','-of','csv=p=0',str(path)],timeout=5,check=True,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE).stdout
    assert stream.get('sample_aspect_ratio')=='1:1' and stream.get('field_order')=='progressive'
    assert len(raw)<=4096 and [tuple(map(int,x.split(b','))) for x in raw.splitlines()]==[(n*1000,1000) for n in range(count)]
    decoded=subprocess.run([FF,'-v','error','-nostdin','-threads','1','-f','mov','-protocol_whitelist','file','-enable_drefs','0','-use_absolute_path','0','-i',str(path),'-an','-filter_threads','1','-vf','scale=16:16:flags=neighbor,format=gray','-frames:v',str(count+1),'-fps_mode','passthrough','-pix_fmt','gray','-f','rawvideo','pipe:1'],timeout=8,check=True,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE).stdout
    verify_decoded(decoded,index)

def verify_decoded(decoded,index):
    assert len(decoded)==COUNTS[index]*256
    for n in range(COUNTS[index]):
        frame=decoded[n*256:(n+1)*256];want=luma(index,n)
        assert all(abs(pixel-want)<=3 for pixel in frame)


def make_source(directory,index):
    raw=directory/f'source-{index}.gray';output=directory/SOURCE_NAMES[index]
    with raw.open('xb') as dest:dest.write(authored_gray(index))
    subprocess.run(encode_command(raw,output,index),timeout=12,check=True,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL)
    st=output.lstat();assert stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_uid==os.geteuid() and not st.st_mode&0o077 and 0<st.st_size<=CAP
    inspect_source(output,index);return raw,output


def authored_xml():
    """Independent fixed documented wire; two unavailable names are only labels."""
    return '''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE fcpxml>
<fcpxml version="1.14"><resources>
<format id="r1" frameDuration="1/25s" width="1280" height="720"/>
<asset id="r2" name="fixed-source-a.mp4" start="0s" duration="12/25s" hasVideo="1" hasAudio="0" format="r1"><media-rep kind="original-media" src="file:///never-resolve/fixed-source-a.mp4"/></asset>
<asset id="r3" name="fixed-source-b.mov" start="0s" duration="18/25s" hasVideo="1" hasAudio="0" format="r1"><media-rep kind="original-media" src="file:///never-resolve/fixed-source-b.mov"/></asset>
</resources><library><event name="Cut Studio"><project name="Opacity cuts"><sequence format="r1" duration="14/25s" tcStart="91357/25s" tcFormat="NDF"><spine name="V1">
<asset-clip ref="r2" name="fixed-source-a.mp4" offset="91357/25s" start="2/25s" duration="4/25s" srcEnable="video"><adjust-blend amount="0" mode="0"/></asset-clip>
<gap name="Gap" offset="91361/25s" start="0s" duration="3/25s"/>
<asset-clip ref="r3" name="fixed-source-b.mov" offset="91364/25s" start="11/25s" duration="3/25s" srcEnable="video"><adjust-blend amount="0.375" mode="0 (Normal)"/></asset-clip>
<asset-clip ref="r2" name="fixed-source-a.mp4" offset="91367/25s" start="5/25s" duration="4/25s" srcEnable="video"/>
</spine></sequence></project></event></library></fcpxml>'''

def verify_project(p,ids):
    assert p['name']=='Opacity cuts' and p['aafTimecode']=={'fps':FPS,'startFrame':ORIGIN}
    assert (p['width'],p['height'],p['fps'])==(W,H,FPS) and len(p['tracks'])==1 and p['tracks'][0]['type']=='visual' and p['tracks'][0]['name']=='V1'
    assert len(p['assets'])==2 and {a['id'] for a in p['assets']}==set(ids) and len(p['clips'])==3 and not p['markers'] and not p['exportRange']
    for c,(n,a,b,si,_,opacity) in zip(p['clips'],ROWS,strict=True):
        assert (c['trackId'],c['kind'],c['assetId'],c['start'],c['duration'],c['sourceIn'],c['opacity'],c['volume'])==(p['tracks'][0]['id'],'video',ids[n-1],a/FPS,(b-a)/FPS,si/FPS,opacity,1)

def verify_result(result,*,importing):
    assert result['profile']==PROFILE and result['version']=='1.14' and result['cuts']==3 and result['opacityCuts']==2 and result['audioCuts']==0
    assert result['selectedRegistryClockVerified'] is True and result['originalSourceIdentityVerified'] is False and result['hostVerified'] is False
    if importing:
        assert result['projectSaved'] is False and result['warnings']=={'mutedAudio':0,'omittedRoles':0,'omittedMetadata':0,'explicitGaps':1}
    else:
        assert all(not result[k] for k in ('omittedClips','omittedEffects','omittedMarkers','omittedAudioCuts','ignoredRange','omittedAudioEdits'))

def verify_wire(xml,registered,*,authored=False):
    """Independent XML parser and integer/decimal oracle, no product import."""
    from fractions import Fraction
    import xml.etree.ElementTree as ET
    root=ET.fromstring(xml);assert root.tag=='fcpxml' and root.get('version')=='1.14'
    assert [n.tag for n in root]==['resources','library']
    resources=root[0];fmt,=resources.findall('format');assert (fmt.get('width'),fmt.get('height'),Fraction(fmt.get('frameDuration')[:-1]))==(str(W),str(H),Fraction(1,FPS))
    assets=resources.findall('asset');assert len(assets)==2
    by_ref={}
    for i,a in enumerate(assets):
        assert a.get('name')==SOURCE_NAMES[i] and a.get('format')==fmt.get('id') and a.get('start')=='0s'
        assert (a.get('hasVideo'),a.get('hasAudio'),Fraction(a.get('duration')[:-1]))==('1','0',Fraction(COUNTS[i],FPS))
        media,=list(a);assert media.tag=='media-rep' and media.get('kind')=='original-media'
        expected='file:///never-resolve/'+SOURCE_NAMES[i] if authored else registered[i].as_uri()
        assert media.get('src')==expected;by_ref[a.get('id')]=i+1
    project=root.find('./library/event/project');assert project.get('name')=='Opacity cuts'
    seq=project.find('sequence');assert seq.get('tcFormat')=='NDF' and Fraction(seq.get('tcStart')[:-1])*FPS==ORIGIN
    assert Fraction(seq.get('duration')[:-1])*FPS==14
    spine=seq.find('spine');assert spine.get('name')=='V1'
    assert [n.tag for n in spine]==['asset-clip','gap','asset-clip','asset-clip']
    gap=spine[1];assert Fraction(gap.get('offset')[:-1])*FPS==ORIGIN+4 and Fraction(gap.get('duration')[:-1])*FPS==3 and gap.get('start')=='0s'
    for c,(n,a,b,si,_,opacity) in zip(spine.findall('asset-clip'),ROWS,strict=True):
        assert by_ref[c.get('ref')]==n and c.get('srcEnable')=='video'
        assert Fraction(c.get('offset')[:-1])*FPS==ORIGIN+a and Fraction(c.get('start')[:-1])*FPS==si and Fraction(c.get('duration')[:-1])*FPS==b-a
        if opacity==1:assert not len(c)
        else:
            adjustment,=list(c);assert adjustment.tag=='adjust-blend' and not len(adjustment)
            assert adjustment.get('mode') in (('0','0 (Normal)') if authored else ('0',))
            assert Fraction(adjustment.get('amount'))==Fraction(str(opacity))

def fixture(directory):
    owned('--fixture',directory)
    import copy,socket
    from seatbelt_loopback_child import reserved_denied
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0));listener.listen();listener.settimeout(2);assert listener.getsockname()[1] not in (8768,18768)
        with socket.create_connection(listener.getsockname(),timeout=2) as tx:
            rx,_=listener.accept()
            with rx:tx.sendall(b'qa');assert rx.recv(2)==b'qa'
    reserved_denied();subprocess.run([sys.executable,'-I','-S','-B','-c',sys._cut_fcp_opacity_bootstrap_code,'control'],check=True,timeout=4,stdin=subprocess.DEVNULL)
    stage('policy')
    data=directory/'data';data.mkdir(mode=0o700)
    files=[make_source(directory,i) for i in range(2)];all_inputs={p:sha(p.read_bytes()) for pair in files for p in pair}
    xml=authored_xml();xml_pin=sha(xml.encode());verify_wire(xml,None,authored=True)
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True;stage('server')
        assets=[api.post('/api/assets',p.read_bytes(),201,SOURCE_NAMES[i])['asset'] for i,(_,p) in enumerate(files)]
        ids=tuple(a['id'] for a in assets);assert len(set(ids))==2 and all(ID.fullmatch(aid) and aid!=PRIOR for aid in ids)
        registered=[data/'media'/(aid+Path(SOURCE_NAMES[i]).suffix) for i,aid in enumerate(ids)]
        for i,a in enumerate(assets):
            assert a['type']=='video' and a['hasAudio'] is False and (a['width'],a['height'])==(W,H) and a['name']==SOURCE_NAMES[i]
            assert registered[i].read_bytes()==files[i][1].read_bytes()
        prior={'id':PRIOR,'version':1,'name':'Fixed prior project','width':W,'height':H,'fps':FPS,'tracks':[{'id':'v1','type':'visual'}],
               'assets':[{'id':ids[0]}],'clips':[{'id':'prior-cut','trackId':'v1','kind':'video','assetId':ids[0],'start':0,'sourceIn':0,'duration':1/FPS}]}
        prior_saved=api.post('/api/save',prior)['project'];assert prior_saved['id']==PRIOR
        baseline=inventory(data);stage('upload')
        request={'profile':PROFILE,'xml':xml,'assetIds':list(ids)}
        imported=api.post(IMPORT,request);verify_result(imported,importing=True);p=imported['project'];target=p['id']
        assert ID.fullmatch(target) and target not in (*ids,PRIOR);verify_project(p,ids);assert inventory(data)==baseline
        stage('import')
        saved=api.post('/api/save',p)['project'];assert saved['id']==target;verify_project(saved,ids)
        reopened=api.get('/api/project/'+target)['project'];verify_project(reopened,ids);assert reopened==saved
        final=inventory(data);assert set(final)==set(baseline)|{'projects/'+target+'.cutstudio.json'} and all(final[k]==v for k,v in baseline.items())
        stage('saveReopen')
        exported=api.post(EXPORT,{'profile':PROFILE,'project':reopened});verify_result(exported,importing=False);verify_wire(exported['xml'],registered)
        reimport=api.post(IMPORT,request|{'xml':exported['xml']});verify_result(reimport,importing=True);verify_project(reimport['project'],ids)
        assert reimport['project']['id'] not in (*ids,PRIOR,target) and inventory(data)==final
        stage('exportReimport')
        invalid_xml=[xml.replace('mode="0"','mode="4"',1),xml.replace('amount="0.375"','amount="0.3751"'),
          xml.replace('hasAudio="0"','hasAudio="1"',1),xml.replace('duration="18/25s"','duration="17/25s"'),
          xml.replace('<adjust-blend amount="0" mode="0"/>','<adjust-blend amount="0" mode="0"><param name="amount"/></adjust-blend>')]
        for bad in invalid_xml:
            api.post(IMPORT,request|{'xml':bad},400);assert inventory(data)==final
        for change in ({'opacity':.0009},{'volume':0},{'rotation':10}):
            bad=copy.deepcopy(reopened);bad['clips'][0].update(change)
            api.post(EXPORT,{'profile':PROFILE,'project':bad},400);assert inventory(data)==final
        assert api.get('/api/project/'+PRIOR)['project']==prior_saved and api.get('/api/project/'+target)['project']==saved
        assert sha(xml.encode())==xml_pin and all(sha(p.read_bytes())==h for p,h in all_inputs.items()) and inventory(data)==final
        stage('refusals')
    assert inventory(data)==final and all(sha(p.read_bytes())==h for p,h in all_inputs.items())
    stage('cleanup');stage('accepted')
    proof={'sourceRegistrationExact':True,'selectedFdClockVerifiedBothDirections':True,'syntheticSources':2,'decodedFrames':30,
          'nativeCutsExact':3,'opacityValuesExact':True,'ndfOriginExact':91357,'nativeDraftUnsaved':True,
          'nativeSaveReopen':True,'independentXmlRoundtripExact':True,'invalidRefusals':8,'inputAndPriorUnchanged':True,
          'kernelLoopbackVerified':True,'ownedServerCleanup':True,'syntheticOnly':True,
          'originalSourceIdentityVerified':False,'adobeHostVerified':False,'browserVerified':False,'renderVerified':False,'mcpVerified':False,'qaCompleted':False}
    print('FCPXML_OPACITY HTTP proof: '+json.dumps(proof,sort_keys=True),flush=True)

if __name__=='__main__':
    assert len(sys.argv)==3
    if sys.argv[1]=='--serve':serve(Path(sys.argv[2]))
    else:assert sys.argv[1]=='--fixture';fixture(Path(sys.argv[2]))
