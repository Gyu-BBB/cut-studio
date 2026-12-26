"""Held guarded native HTTP + PNG proof for the authored styled-title profile.

No browser, Adobe host or MCP. Never use ordinary app/data or existing ports.
"""
import contextlib,hashlib,http.client,io,json,os,re,selectors,signal,socket,stat,struct,subprocess,sys,time,zipfile,zlib
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
OPT='CUT_STUDIO_QA_GUARDED_PSD_STYLED_TITLE_HTTP'
W,H=1280,720
CAP=2*1024**2
PSD_CAP=8*1024**2
PNG_CAP=8*1024**2
FONT=Path('/System/Library/Fonts/Supplemental/Arial.ttf')
FONT_SHA='525979822591a3447cfc49d943d6f7683508e25543407871c0ed8fed05fd2bd9'
ID=re.compile(r'[0-9a-f]{32}')
BAD=('font','literalMismatch','multiRun','warp','transform','hidden','outside','dpi')
STAGES=('policy','server','preview','refusals','native','renderSource','renderTitle','renderEdited','renderRestored','cleanup','accepted')
EXPECTED={'routePreviewReadOnly':True,'cancelAbandonReadOnly':True,'wrongAndStaleDigestRefused':True,
          'invalidPreviewRefused':len(BAD),'invalidConfirmedRefused':len(BAD),
          'sourcePngPixelsExact':W*H,'nativeSaveReopen':True,'nativeStyleFieldsExact':True,
          'sourceInitiallyVisibleTitleMuted':True,'sourceInitialRgbaExact':W*H,
          'nativeTitleGeometryAndOpaqueColorChecked':True,'editedTitleGeometryAndOpaqueColorChecked':True,
          'editedTextSizeColorPersisted':True,'editedPixelsChanged':True,'restoredRgbaExact':W*H,
          'inputAndSourceBytesUnchanged':True,'priorProjectUnchanged':True,'fourNativePngFrames':4,
          'kernelLoopbackVerified':True,'ownedServerCleanup':True,'syntheticOnly':True,
          'adobeLiteralParityVerified':False,'adobeHostVerified':False,'browserVerified':False,'mcpVerified':False}

def stage(name):
    assert name in STAGES
    print('PSD_STYLED_TITLE HTTP stage: '+name,flush=True)

def digest(data):return hashlib.sha256(data).hexdigest()

def owned(mode,directory):
    assert mode in ('--fixture','--serve')
    assert ROOT==Path('/private/tmp/cut-integrated-psd-http-205')==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('psd-styled-title-http-owned-')
    s=directory.lstat();assert stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700
    assert all(os.environ.get(k)==str(directory) for k in ('TMPDIR','TMP','TEMP'))
    assert Path(os.environ['HOME'])==directory/'home'
    assert Path(sys.executable).resolve(strict=True)==Path('/opt/homebrew/bin/python3').resolve(strict=True)
    if mode=='--fixture':assert os.getpid()==os.getsid(0)==os.getpgrp() and 'CUT_STUDIO_DATA' not in os.environ
    else:
        assert os.getpid()!=os.getsid(0) and os.getsid(0)==os.getpgrp()
        data=directory/'data';assert Path(os.environ['CUT_STUDIO_DATA'])==data==data.resolve(strict=True)
        ds=data.lstat();assert stat.S_ISDIR(ds.st_mode) and ds.st_uid==os.geteuid() and stat.S_IMODE(ds.st_mode)==0o700
        assert not list(data.iterdir())
    assert callable(getattr(sys,'_cut_psd_binding',None));sys._cut_psd_binding()

def serve(directory):
    owned('--serve',directory)
    from seatbelt_loopback_child import reserved_denied
    reserved_denied()
    import server
    assert server.ROOT==ROOT and server.DATA==directory/'data'
    assert server.FFMPEG=='/opt/homebrew/bin/ffmpeg' and server.FFPROBE=='/opt/homebrew/bin/ffprobe'
    for p in (server.MEDIA,server.PROJECTS,server.EXPORTS):p.mkdir(mode=0o700)
    with server.LocalServer(('127.0.0.1',0),server.Handler) as app:
        assert 1024<app.server_port<=65535 and app.server_port not in (8768,18768)
        print('PSD_STYLED_TITLE HTTP ready: '+str(app.server_port),flush=True)
        try:app.serve_forever()
        except KeyboardInterrupt:pass

@contextlib.contextmanager
def endpoint(directory):
    env=dict(os.environ,CUT_STUDIO_DATA=str(directory/'data'))
    with subprocess.Popen([sys.executable,'-I','-S','-B','-c',sys._cut_psd_bootstrap_code,'serve',str(directory)],cwd=ROOT,env=env,
            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=sys.stderr) as proc:
        try:
            os.set_blocking(proc.stdout.fileno(),False);line=b'';deadline=time.monotonic()+12
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                while not line.endswith(b'\n'):
                    assert len(line)<128 and time.monotonic()<deadline and sel.select(max(0,deadline-time.monotonic()))
                    block=os.read(proc.stdout.fileno(),128-len(line));assert block;line+=block
            m=re.fullmatch(rb'PSD_STYLED_TITLE HTTP ready: ([0-9]{1,5})\n',line);assert m
            yield Api(int(m.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2);raise RuntimeError('OWNED_SERVER_CLEANUP_TIMEOUT') from None
            assert proc.returncode==0

class Api:
    def __init__(self,port):
        assert type(port) is int and 1024<port<=65535 and port not in (8768,18768)
        self.port=port
    def call(self,method,route,status,body=None,*,digest=None):
        headers={'X-Cut-Studio':'local'}
        assert (method=='GET' and (route=='/api/health' or re.fullmatch(r'/api/(project|render)/[0-9a-f]{32}',route))
                or method=='POST' and route in ('/api/save','/api/render-range','/api/psd/styled-title-copy'))
        if method=='POST':
            if route=='/api/psd/styled-title-copy':
                assert type(body) is bytes and 0<len(body)<=PSD_CAP
                headers.update({'Content-Type':'application/octet-stream','X-PSD-Max-Layers':'2',
                    'X-PSD-Project-Width':str(W),'X-PSD-Project-Height':str(H)})
                if digest is not None:
                    assert re.fullmatch(r'[0-9a-f]{64}',digest)
                    headers.update({'X-PSD-Confirm-Loss':'1','X-PSD-Styled-Title-Digest':digest})
            else:
                assert type(body) is dict and digest is None
                body=json.dumps(body,separators=(',',':')).encode();headers['Content-Type']='application/json'
        # Only the just-created, verified owned ephemeral loopback port.
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=12)) as c:
            c.request(method,route,body=body,headers=headers)
            with c.getresponse() as resp:
                data=resp.read(CAP+1);assert len(data)<=CAP
                if resp.status!=status:
                    kind='preview' if route=='/api/psd/styled-title-copy' and digest is None else 'import' if route=='/api/psd/styled-title-copy' else 'save' if route=='/api/save' else 'export' if route=='/api/render-range' else 'other'
                    print('PSD_STYLED_TITLE HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':resp.status}),flush=True)
                    raise AssertionError('HTTP mismatch')
                assert resp.getheader('Content-Type','').startswith('application/json')
                return json.loads(data)
    def get(self,route):return self.call('GET',route,200)
    def post(self,route,body,status=200,**kwargs):return self.call('POST',route,status,body,**kwargs)

def read_owned(path,cap):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        before=os.fstat(f.fileno())
        assert stat.S_ISREG(before.st_mode) and before.st_uid==os.geteuid() and before.st_nlink==1 and not before.st_mode&0o077 and 0<before.st_size<=cap
        raw=f.read(cap+1);after=os.fstat(f.fileno());named=path.lstat()
        ident=lambda a:(a.st_dev,a.st_ino,a.st_size,a.st_mtime_ns,a.st_uid,a.st_mode,a.st_nlink)
        assert len(raw)==before.st_size and ident(before)==ident(after)==ident(named)
        return raw

def inventory(data):
    rows={};total=0
    for path in sorted(data.rglob('*')):
        s=path.lstat();assert s.st_uid==os.geteuid() and not s.st_mode&0o022 and len(rows)<48
        key=str(path.relative_to(data))
        if stat.S_ISDIR(s.st_mode):rows[key]=('dir',stat.S_IMODE(s.st_mode))
        else:
            assert stat.S_ISREG(s.st_mode) and s.st_nlink==1 and 0<s.st_size<=PNG_CAP
            total+=s.st_size;assert total<=24*1024**2
            rows[key]=('file',s.st_size,digest(read_owned(path,PNG_CAP)))
    return rows

def png_rgba(raw,w=W,h=H):
    """Independent bounded PNG decoder, standard filters 0–4, no FFmpeg/product parser."""
    assert type(raw) is bytes and 33<=len(raw)<=PNG_CAP and raw[:8]==b'\x89PNG\r\n\x1a\n'
    i=8;first=True;seen_data=False;data_ended=False;pieces=[];chunks=0
    while True:
        assert i+12<=len(raw) and chunks<128;chunks+=1
        n,kind=struct.unpack_from('>I4s',raw,i);i+=8
        assert n<=len(raw)-i-4
        p=raw[i:i+n];i+=n
        crc=struct.unpack_from('>I',raw,i)[0];i+=4
        assert crc==zlib.crc32(p,zlib.crc32(kind))
        if first:
            assert kind==b'IHDR' and p==struct.pack('>IIBBBBB',w,h,8,6,0,0,0);first=False
        elif kind==b'IDAT':
            assert not data_ended;seen_data=True;pieces.append(p)
        elif kind==b'IEND':
            assert not n and seen_data and i==len(raw);break
        else:
            assert kind in (b'iCCP',b'pHYs',b'sRGB',b'gAMA',b'cHRM',b'tEXt',b'iTXt',b'tIME')
            if seen_data:data_ended=True
    stride=w*4;expected=(stride+1)*h
    d=zlib.decompressobj();scan=d.decompress(b''.join(pieces),expected+1)
    assert len(scan)==expected and d.eof and not d.unused_data and not d.unconsumed_tail
    out=bytearray();prev=bytearray(stride)
    for y in range(h):
        start=y*(stride+1);kind=scan[start];assert 0<=kind<=4
        row=bytearray(scan[start+1:start+1+stride])
        if kind:
            for x in range(stride):
                a=row[x-4] if x>=4 else 0;b=prev[x];c=prev[x-4] if x>=4 else 0
                if kind==1:v=a
                elif kind==2:v=b
                elif kind==3:v=(a+b)//2
                else:
                    p=a+b-c;pa,pb,pc=abs(p-a),abs(p-b),abs(p-c)
                    v=a if pa<=pb and pa<=pc else b if pb<=pc else c
                row[x]=(row[x]+v)&255
        out.extend(row);prev=row
    return bytes(out)

def render_frame(api,data,project):
    reply=api.post('/api/render-range',{**project,'exportFormat':'pngSequence','exportRange':{'in':0,'out':1/30}},202)
    token=reply['id'];assert ID.fullmatch(token)
    deadline=time.monotonic()+12
    while True:
        state=api.get('/api/render/'+token)
        assert state['state'] in ('queued','rendering','complete') and time.monotonic()<deadline
        if state['state']=='complete':break
        time.sleep(.15)
    assert state['renderFormat']=='pngSequence' and state['percent']==100
    name=state['filename'];assert type(name) is str and '/' not in name and '\\' not in name and name.endswith('-'+token+'.zip')
    path=data/'exports'/name;s=path.lstat()
    assert stat.S_ISREG(s.st_mode) and s.st_uid==os.geteuid() and s.st_nlink==1 and s.st_size==state['size'] and 0<s.st_size<=PNG_CAP
    with zipfile.ZipFile(io.BytesIO(read_owned(path,PNG_CAP))) as z:
        assert z.namelist()==['frame_00000000.png'] and z.testzip() is None
        info=z.infolist()[0];assert info.compress_type==zipfile.ZIP_STORED and 0<info.file_size<=PNG_CAP
        raw=z.read(info)
    rgba=png_rgba(raw);assert len(rgba)==W*H*4
    return rgba

def font_box(text,size,x,baseline):
    """Independent TrueType cmap/hmtx/glyf metric envelope for fixed Arial ASCII."""
    assert text in ('HIT','EDIT') and size in (50,64)
    raw=FONT.read_bytes();assert 12<len(raw)<=2*1024**2 and hashlib.sha256(raw).hexdigest()==FONT_SHA and raw[:4]==b'\x00\x01\x00\x00'
    tables={};count=struct.unpack_from('>H',raw,4)[0];assert 0<count<=128
    for i in range(count):
        k,_,off,n=struct.unpack_from('>4sIII',raw,12+i*16)
        assert k not in tables and off+n<=len(raw);tables[k]=raw[off:off+n]
    head,hhea,maxp,loca,glyf,hmtx,cmap=(tables[k] for k in (b'head',b'hhea',b'maxp',b'loca',b'glyf',b'hmtx',b'cmap'))
    units=struct.unpack_from('>H',head,18)[0];loc=struct.unpack_from('>h',head,50)[0]
    metrics=struct.unpack_from('>H',hhea,34)[0];glyphs=struct.unpack_from('>H',maxp,4)[0]
    assert units>0 and loc in (0,1) and 0<metrics<=glyphs
    count=struct.unpack_from('>H',cmap,2)[0];chosen=None
    for j in range(count):
        platform,encoding,off=struct.unpack_from('>HHI',cmap,4+8*j)
        if (platform,encoding)==(3,1) and struct.unpack_from('>H',cmap,off)[0]==4:
            n=struct.unpack_from('>H',cmap,off+2)[0];chosen=cmap[off:off+n];break
    assert chosen is not None
    segs=struct.unpack_from('>H',chosen,6)[0]//2;assert 0<segs<4096
    end=14;start=end+2*segs+2;delta=start+2*segs;roff=delta+2*segs
    def u16(off):return struct.unpack_from('>H',chosen,off)[0]
    def glyph(cp):
        for i in range(segs):
            if u16(start+2*i)<=cp<=u16(end+2*i):
                d=u16(delta+2*i);r=u16(roff+2*i)
                if not r:return (cp+d)&65535
                g=u16(roff+2*i+r+2*(cp-u16(start+2*i)))
                return (g+d)&65535 if g else 0
        raise AssertionError('missing glyph')
    cursor=0;boxes=[]
    for c in text:
        gid=glyph(ord(c));assert 0<gid<glyphs
        offset=struct.unpack_from('>I' if loc else '>H',loca,gid*(4 if loc else 2))[0]*(1 if loc else 2)
        contours,l,t,r,b=struct.unpack_from('>hhhhh',glyf,offset)
        assert contours!=0 and l<r and t<b
        boxes.append((cursor+l,t,cursor+r,b))
        cursor+=struct.unpack_from('>H',hmtx,4*min(gid,metrics-1))[0]
    # Independent unhinted glyph bounds; small fixed tolerance allows the
    # native rasterizer's integer hinting/kerning, not arbitrary placement.
    scale=size/units
    return (x+min(q[0] for q in boxes)*scale,baseline-max(q[3] for q in boxes)*scale,
            x+max(q[2] for q in boxes)*scale,baseline-min(q[1] for q in boxes)*scale)

def title_pixels(rgba,*,text,size,color,x,y):
    assert len(rgba)==W*H*4
    expected=font_box(text,size,x*W,y*H+size*.32)
    left=W;top=H;right=bottom=visible=opaque=0
    for i,(r,g,b,a) in enumerate(zip(rgba[::4],rgba[1::4],rgba[2::4],rgba[3::4],strict=True)):
        if not a:continue
        px,py=i%W,i//W;left=min(left,px);right=max(right,px+1);top=min(top,py);bottom=max(bottom,py+1);visible+=1
        if a==255:assert (r,g,b)==color;opaque+=1
    assert visible>100 and opaque>32 and left<right and top<bottom
    assert all(abs(a-b)<=5 for a,b in zip((left,top,right,bottom),expected,strict=True))
    return (left,top,right,bottom)

def project(pid,asset=None,title=None):
    if asset is None:return dict(id=pid,version=1,name='Owned styled title',width=W,height=H,fps=30,assets=[],clips=[],tracks=[dict(id='empty',name='Empty',type='visual')])
    return dict(id=pid,version=1,name='Owned styled title',width=W,height=H,fps=30,assets=[dict(id=asset)],
       tracks=[dict(id='source',name='Source raster',type='visual',muted=False),dict(id='title',name='Declared title',type='visual',muted=True)],
       clips=[dict(id='sourceclip',kind='image',trackId='source',assetId=asset,start=0,duration=4,x=.5,y=.5,opacity=1,scale=1),
              dict(id='titleclip',kind='text',trackId='title',start=0,duration=4,**title,opacity=1,scale=1)])
def exact_title(project,title,mutes):
    assert [t['muted'] for t in project['tracks']]==list(mutes)
    clip=project['clips'][1];assert clip['kind']=='text' and all(clip[k]==v for k,v in title.items())

def fixture(directory):
    owned('--fixture',directory)
    from seatbelt_loopback_child import reserved_denied
    from qa.test_psd_styled_title_copy import fixture as authored
    # Fixed synthetic socket control and inherited non-loopback refusal.
    stage('policy')
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0));listener.listen();listener.settimeout(2)
        assert listener.getsockname()[1] not in (8768,18768)
        with socket.create_connection(listener.getsockname(),timeout=2) as tx:
            rx,_=listener.accept()
            with rx:tx.sendall(b'qa');assert rx.recv(2)==b'qa'
    reserved_denied()
    subprocess.run([sys.executable,'-I','-S','-B','-c',sys._cut_psd_bootstrap_code,'control'],check=True,timeout=4,stdin=subprocess.DEVNULL)
    body,rgba=authored();pin=digest(body);original=directory/'original.psd';original.write_bytes(body)
    changed,_=authored(size=75,tx=480,ty=420);assert digest(changed)!=pin
    data=directory/'data';data.mkdir(mode=0o700)
    route='/api/psd/styled-title-copy';prior='a'*32;pid='b'*32
    expected_title=dict(text='HIT',fontFamily='Arial',fontSize=50,color='#ff3300',textAlign='left',x=.25,y=284/720)
    stage('server')
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True
        api.post('/api/save',project(prior));initial=inventory(data)
        stage('preview')
        report=api.post(route,body,409)
        assert report['digest']==pin and report['report']['issues']==[dict(code='styled_title_ready',level='notice')]
        assert report['report']['styledTitleCandidate']==expected_title and inventory(data)==initial
        # Cancel/abandon preview: no confirmed request and no inventory change.
        report2=api.post(route,body,409);assert report2==report and inventory(data)==initial
        assert api.post(route,body,422,digest='0'*64)['report']['issues'][0]['level']=='block' and inventory(data)==initial
        assert api.post(route,changed,422,digest=pin)['report']['issues'][0]['level']=='block' and inventory(data)==initial
        stage('refusals')
        for variant in BAD:
            bad,_=authored(invalid=variant);sha=digest(bad);assert sha!=pin
            for consent in (None,sha):
                denied=api.post(route,bad,422,digest=consent)
                assert denied['report']['issues']==[dict(code='styled_title_block',level='block')]
                assert not set(denied)&{'digest','asset','layers'} and inventory(data)==initial
        stage('native')
        imported=api.post(route,body,201,digest=pin)
        assert imported['mode']=='styled-title-copy' and len(imported['layers'])==1
        row=imported['layers'][0];title=row['nativeStyledTitle'];asset=row['asset'];aid=asset['id']
        assert title==expected_title and row['visible'] is True and row['opacity']==1 and ID.fullmatch(aid)
        assert (asset['type'],asset['width'],asset['height'],asset['hasAudio'])==('image',W,H,False)
        source=data/'media'/(aid+'.png');source_raw=read_owned(source,PNG_CAP);assert png_rgba(source_raw)==rgba
        prior_state=inventory(data);assert all(prior_state[k]==v for k,v in initial.items())
        api.post('/api/save',project(pid,aid,title));saved=api.get('/api/project/'+pid)['project'];exact_title(saved,title,(False,True))
        stage('renderSource');assert render_frame(api,data,saved)==rgba
        stage('renderTitle')
        saved['tracks'][0]['muted']=True;saved['tracks'][1]['muted']=False
        api.post('/api/save',saved);revealed=api.get('/api/project/'+pid)['project'];exact_title(revealed,title,(True,False))
        native=render_frame(api,data,revealed)
        bounds=title_pixels(native,text='HIT',size=50,color=(255,51,0),x=.25,y=284/720)
        stage('renderEdited')
        edited=dict(title,text='EDIT',fontSize=64,color='#225588')
        revealed['clips'][1].update(edited)
        api.post('/api/save',revealed);saved_edit=api.get('/api/project/'+pid)['project'];exact_title(saved_edit,edited,(True,False))
        after=render_frame(api,data,saved_edit)
        new_bounds=title_pixels(after,text='EDIT',size=64,color=(34,85,136),x=.25,y=284/720)
        assert after!=native and new_bounds!=bounds
        stage('renderRestored')
        saved_edit['tracks'][0]['muted']=False;saved_edit['tracks'][1]['muted']=True
        api.post('/api/save',saved_edit);restored=api.get('/api/project/'+pid)['project'];exact_title(restored,edited,(False,True))
        assert render_frame(api,data,restored)==rgba
        assert read_owned(original,PSD_CAP)==body and read_owned(source,PNG_CAP)==source_raw
        final=inventory(data);assert all(final[k]==v for k,v in initial.items()) and all(final[k]==v for k,v in prior_state.items())
        assert len([k for k in final if k.startswith('exports/')])==4
    stage('cleanup');stage('accepted')
    print('PSD_STYLED_TITLE HTTP proof: '+json.dumps(EXPECTED,sort_keys=True),flush=True)

if __name__=='__main__':
    assert len(sys.argv)==3
    mode,directory=sys.argv[1],Path(sys.argv[2])
    if mode=='--fixture':fixture(directory)
    elif mode=='--serve':serve(directory)
    else:raise SystemExit(1)
