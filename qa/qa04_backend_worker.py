"""Hosted QA04 API proof, not a browser/GUI proof. Synthetic input only."""
import contextlib, hashlib, http.client, io, json, math, os, pathlib, re, selectors, signal, socket, stat, struct, subprocess, sys, tempfile, threading, time, urllib.parse, zipfile

P=pathlib.Path
W,H=1280,720
RGBA=bytes((32,144,224,128))
PORTS={'edit':(23160,), 'psd':(23161,), 'exchange':(23162,23163)}
CAP=16*1024*1024
class Refuse(RuntimeError):pass
def need(ok,msg):
    if not ok:raise Refuse(msg)
def digest(body):return hashlib.sha256(body).hexdigest()
def jbytes(value):return json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
def unique(pairs):
    d=dict(pairs);need(len(d)==len(pairs),'duplicate JSON key');return d
def read_json(body):return json.loads(body,object_pairs_hook=unique)
def identifier(x):return isinstance(x,str) and re.fullmatch('[A-Za-z0-9_-]{1,64}',x) is not None

def netprobe():
    import errno
    with socket.socket() as sock:
        sock.settimeout(.4);need(sock.connect_ex(('192.0.2.1',80)) in (errno.EPERM,errno.EACCES),'network denial missing')

class Capture:
    """Bound memory for private startup logs; never print child output."""
    def __init__(self,stream):
        self.data=bytearray();self.overflow=False;self.stream=stream
        self.thread=threading.Thread(target=self.drain,daemon=True);self.thread.start()
    def drain(self):
        while block:=self.stream.read1(4096):
            if len(self.data)+len(block)>65536:self.overflow=True
            else:self.data.extend(block)
    def close(self):
        self.thread.join(2);need(not self.thread.is_alive(),'owned log pipe remains')
        self.stream.close();need(not self.overflow,'owned log cap')

class Session:
    def __init__(self,port,proc,store,out,err):
        self.port=port;self.proc=proc;self.store=store;self.out=out;self.err=err
    def request(self,route,body=None,*,ctype='application/json',name=None,expected=200,cap=CAP,headers=None):
        need(self.proc.poll() is None and not self.out.overflow and not self.err.overflow,'owned server unavailable')
        need(isinstance(route,str) and route.startswith('/') and not route.startswith('//') and '\\' not in route and '\r' not in route and '\n' not in route,'local route')
        fixed={'/api/health','/api/projects','/api/assets','/api/save','/api/preset/apply','/api/render','/api/render-range','/api/psd/export-layers','/api/psd/layers','/api/package/export','/api/package/import'}
        need(route in fixed or re.fullmatch(r'/(?:api/project|api/render|media)/[A-Za-z0-9_-]{1,64}',route) is not None or (route.startswith('/exports/') and re.fullmatch(r'[A-Za-z0-9_.%~-]+',route[9:]) is not None and '/' not in urllib.parse.unquote(route[9:])), 'unknown fixed route')
        need(type(cap) is int and 1<=cap<=CAP,'HTTP cap')
        h={'X-Cut-Studio':'local','Content-Type':ctype}
        if name is not None:
            need(name in ('tone-gray.mp4','tone-blue.mp4','synthetic-layer.png','portable-source.mp4'),'fixed fixture name');h['X-Filename']=name
        if headers:raise Refuse('unsupported extra header')
        if body is not None:need(isinstance(body,bytes) and 0<len(body)<=CAP,'request bytes')
        c=http.client.HTTPConnection('127.0.0.1',self.port,timeout=25)
        try:
            c.request('GET' if body is None else 'POST',route,body=body,headers=h)
            r=c.getresponse();need(r.status==expected,'HTTP status differs')
            length=r.getheader('Content-Length');need(length is not None and length.isdecimal() and 0<=int(length)<=cap,'HTTP size')
            raw=r.read(cap+1);need(len(raw)==int(length) and len(raw)<=cap,'HTTP body size')
            need(not self.out.overflow and not self.err.overflow,'owned log cap')
            return raw
        finally:c.close()
    def get(self,route):return read_json(self.request(route,cap=2*1024*1024))
    def post(self,route,value,expected=200):return read_json(self.request(route,jbytes(value),expected=expected,cap=2*1024*1024))
    def upload(self,path):
        b=path.read_bytes();a=read_json(self.request('/api/assets',b,ctype='application/octet-stream',name=path.name,expected=201))['asset']
        need(identifier(a['id']) and self.request('/media/'+a['id'])==b,'source media integrity')
        return {'id':a['id']}
    def save_reopen(self,project):
        d=self.post('/api/save',project)['project']
        need(d['id']==project['id'],'save identity')
        opened=self.get('/api/project/'+d['id'])['project'];need(opened==d,'save reopen differs')
        return opened
    def render(self,project,*,png=False):
        d=dict(project)
        if png:d.update(exportFormat='pngSequence',exportRange={'in':0,'out':1/30})
        else:d.update(exportFormat='mp4')
        reply=self.post('/api/render-range' if png else '/api/render',d,expected=202)
        ident=reply['id'];need(identifier(ident),'render identity')
        end=time.monotonic()+45
        while time.monotonic()<end:
            r=self.get('/api/render/'+ident)
            if r['state']=='complete':
                f=r['filename'];need(isinstance(f,str) and f==P(f).name and f.endswith('.zip' if png else '.mp4'),'render filename')
                # Use fixed owned exported file rather than any server-provided URL.
                file=self.store/'exports'/f
                need(file.is_file() and not file.is_symlink() and 0<file.stat().st_size<=CAP,'render output boundary')
                need(r['url']=='/exports/'+urllib.parse.quote(f) and self.request(r['url'])==file.read_bytes(),'HTTP export integrity')
                return file
            need(r['state'] in ('queued','rendering'),'render failed');time.sleep(.1)
        raise Refuse('render timeout')

def owned_store(s):
    p=P(s);st=p.lstat()
    need(p.parent==P('/tmp').resolve(strict=True) and re.fullmatch('cut-studio-parallel-[A-Za-z0-9_]+',p.name) is not None and p.resolve(strict=True)==p and stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid() and stat.S_IMODE(st.st_mode)==0o700,'store identity')
    return p

@contextlib.contextmanager
def start_server(app,stage,media,port):
    need(port in sum(PORTS.values(),()),'fixed port');netprobe()
    home=P(tempfile.mkdtemp(prefix='backend-home-',dir=stage));home.chmod(0o700)
    env={'PATH':'/usr/bin:/bin','HOME':str(home),'CFFIXED_USER_HOME':str(home),'TMPDIR':str(stage),'LANG':'C','LC_ALL':'C','CUT_STUDIO_QA_LOOPBACK_ONLY':'1','PYTHONDONTWRITEBYTECODE':'1'}
    p=subprocess.Popen([str(app/'컷 스튜디오 열기.command'),'--offline-workspace',str(port),sys.executable,str(media)],cwd=app,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    out=err=None
    try:
        out=Capture(p.stdout);err=Capture(p.stderr);end=time.monotonic()+25
        expected=f'컷 스튜디오 격리 테스트 준비 완료: http://127.0.0.1:{port}/'.encode()
        while time.monotonic()<end:
            need(p.poll() is None and not out.overflow and not err.overflow,'own launcher refused')
            text=bytes(out.data)
            if expected+b'\n' in text:break
            time.sleep(.05)
        else:raise Refuse('own launcher timeout')
        prefix='테스트 워크스페이스: '.encode()
        stores=[x[len(prefix):].decode() for x in text.splitlines() if x.startswith(prefix)]
        need(len(stores)==1 and text.splitlines().count(expected)==1 and all(('[확인] '+n+': '+str(media/n)).encode() in text for n in ('ffmpeg','ffprobe')),'own launcher identity')
        store=owned_store(stores[0]);s=Session(port,p,store,out,err)
        # No request before positive exclusive-bind readiness.
        need(s.get('/api/health')['version']==(app/'VERSION').read_text().strip(),'server version')
        need(s.get('/api/projects')=={'projects':[]},'fresh store')
        yield s
    finally:
        # Only direct child; never search/kill by name or port. Outer runner
        # verifies all descendants and refuses unverified cleanup.
        try:
            if p.poll() is None:p.send_signal(signal.SIGINT)
            need(p.wait(timeout=8)==0,'owned server exit')
        finally:
            for capture in (out,err):
                if capture is not None:capture.close()

def bounded_media_output(child,input,cap,seconds=30):
    """Stream both pipes and optional synthetic stdin within hard caps."""
    need(type(cap) is int and 0<cap<=CAP and (input is None or isinstance(input,bytes) and len(input)<=CAP),'media input/output cap')
    buffers={child.stdout:bytearray(),child.stderr:bytearray()};limits={child.stdout:cap,child.stderr:65536}
    sent=0;deadline=time.monotonic()+seconds
    with selectors.DefaultSelector() as sel:
        for stream in buffers:
            os.set_blocking(stream.fileno(),False);sel.register(stream,selectors.EVENT_READ)
        if input is not None:
            os.set_blocking(child.stdin.fileno(),False);sel.register(child.stdin,selectors.EVENT_WRITE)
        while sel.get_map() or child.poll() is None:
            need(time.monotonic()<deadline,'media command timeout')
            for key,_ in sel.select(.1):
                stream=key.fileobj
                if stream is child.stdin:
                    if sent==len(input):
                        sel.unregister(stream);stream.close();continue
                    try:sent+=os.write(key.fd,input[sent:sent+4096])
                    except BlockingIOError:continue
                    except BrokenPipeError:raise Refuse('media input interrupted') from None
                else:
                    b=buffers[stream];limit=limits[stream]
                    try:data=os.read(key.fd,min(8192,limit+1-len(b)))
                    except BlockingIOError:continue
                    if not data:sel.unregister(stream);continue
                    need(len(b)+len(data)<=limit,'media output cap');b.extend(data)
        need(input is None or sent==len(input),'media input interrupted')
    need(child.wait(timeout=2)==0,'media command failed')
    return bytes(buffers[child.stdout])

def tool(binary,args,*,input=None,cap=CAP):
    # Every command inherits the proof's sandbox/process group. Only this
    # direct Popen child is signalled on failure; outer ownership still
    # checks all descendants independently, including escaped identities.
    need(type(cap) is int and 0<cap<=CAP and (input is None or isinstance(input,bytes) and len(input)<=CAP),'media input/output cap')
    child=subprocess.Popen([str(binary),'-v','error',*map(str,args)],stdin=subprocess.DEVNULL if input is None else subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:return bounded_media_output(child,input,cap)
    finally:
        try:
            if child.poll() is None:
                child.terminate()
                try:child.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    child.kill();child.wait(timeout=2)
            need(child.poll() is not None,'media child cleanup unverified')
        finally:
            for stream in (child.stdin,child.stdout,child.stderr):
                if stream is not None and not stream.closed:stream.close()

def fixture(ff,stage,name,color,hz,*,size='1280x720'):
    f=stage/name;need(not f.exists(),'fixture collision')
    if name=='portable-source.mp4':
        args=['-f','lavfi','-i',f'color=red:s=320x180:r=30:d=1','-f','lavfi','-i','sine=frequency=719:sample_rate=48000:duration=1','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',f]
    else:
        args=['-f','lavfi','-i',f'color=c={color}:s={size}:r=30','-f','lavfi','-i',f'sine=frequency={hz}:sample_rate=48000','-t','1','-c:v','libx264','-threads','2','-preset','ultrafast','-pix_fmt','yuv420p','-c:a','aac','-movflags','+faststart',f]
    tool(ff,args);need(f.is_file() and 0<f.stat().st_size<=CAP,'fixture output');return f

def project(ident,name,assets,clips):
    return {'version':1,'id':ident,'name':name,'width':W,'height':H,'fps':30,'tracks':[{'id':'v','type':'visual','name':'Visual'}],'assets':assets,'clips':clips}
def clip(ident,asset,kind,start,duration,source=0,**fields):
    return {'id':ident,'assetId':asset['id'],'trackId':'v','kind':kind,'start':start,'duration':duration,'sourceIn':source,**fields}
def streams(fp,file):
    xs=read_json(tool(fp,['-count_frames','-show_streams','-of','json',file]))['streams']
    need(len(xs)==2,'stream count')
    return next(x for x in xs if x['codec_type']=='video'),next(x for x in xs if x['codec_type']=='audio')
def amplitude(raw,hz,begin,end):
    need(len(raw)>=4*end,'PCM samples')
    a=b=0.
    for i in range(begin,end):
        x=struct.unpack_from('<f',raw,4*i)[0];theta=2*math.pi*hz*i/8000;a+=x*math.sin(theta);b+=x*math.cos(theta)
    return math.hypot(a,b)*2/(end-begin)
def edit_output(ff,fp,file):
    v,a=streams(fp,file);need([v['codec_name'],v['width'],v['height'],v['avg_frame_rate'],v['nb_read_frames'],a['codec_name']]==['h264',W,H,'30/1','60','aac'],'edit stream criteria')
    rgb=tool(ff,['-i',file,'-an','-vf','crop=2:2:640:360,format=rgb24','-f','rawvideo','-']);need(len(rgb)==60*12,'edit frame count')
    samples=[tuple(rgb[i*12:i*12+3]) for i in range(60)]
    need(all(86<=r<=105 and abs(r-g)+abs(r-b)<9 for r,g,b in samples[:15]) and all(111<=r<=132 and abs(r-g)+abs(r-b)<9 for r,g,b in samples[15:30]) and all(b>220 and r<20 and g<20 for r,g,b in samples[30:]),'edit RGB criteria')
    pcm=tool(ff,['-i',file,'-vn','-ac','1','-ar','8000','-f','f32le','-'])
    need(amplitude(pcm,421,800,6800)>.035 and amplitude(pcm,733,8800,14800)>.035 and amplitude(pcm,733,800,6800)<.005 and amplitude(pcm,421,8800,14800)<.005,'edit tone criteria')

def edit(s,stage,ff,fp):
    a=s.upload(fixture(ff,stage,'tone-gray.mp4','0x606060',421));b=s.upload(fixture(ff,stage,'tone-blue.mp4','blue',733))
    preset={'schema':'cut-studio.visual-preset','version':1,'name':'Offline brightness','settings':{'brightness':.25}}
    patch=s.post('/api/preset/apply',preset)['patch'];need(patch['brightness']==.25,'preset brightness')
    # Client constructs cut representation; no claim about UI split behavior.
    d=project('qa-edit','Offline edit',[a,b],[clip('left',a,'video',0,.5),clip('right',a,'video',.5,.5,.5,**patch),clip('blue',b,'video',1,1)])
    d=s.save_reopen(d);need([[c[k] for k in ('start','duration','sourceIn','brightness')] for c in sorted(d['clips'],key=lambda x:x['start'])]==[[0,.5,0,0],[.5,.5,.5,.25],[1,1,0,0]],'saved cut criteria')
    edit_output(ff,fp,s.render(d))

def alpha_fixture():
    raw=bytearray(W*H*4);row=RGBA*160
    for y in range(300,420):
        start=(y*W+560)*4;raw[start:start+len(row)]=row
    return bytes(raw)
def rgba_check(raw):
    need(len(raw)==W*H*4,'RGBA length')
    for x,y in ((560,300),(640,360),(719,419)):
        p=raw[(x+y*W)*4:(x+y*W)*4+4]
        need(p[3]==128 and all(abs(v-n)<=1 for v,n in zip(p[:3],RGBA[:3])),'RGBA sample criteria')
    for x,y in ((559,300),(720,420),(1,1)):need(raw[(x+y*W)*4+3]==0,'RGBA transparent sample')
def decode_png(ff,b):
    return tool(ff,['-f','png_pipe','-i','pipe:0','-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],input=b)
def render_png(s,ff,d):
    with zipfile.ZipFile(s.render(d,png=True)) as z:
        need(z.namelist()==['frame_00000000.png'],'one PNG frame')
        info=z.infolist()[0];need(0<info.file_size<=W*H*5+65536,'PNG member size')
        rgba=decode_png(ff,z.read(info))
    rgba_check(rgba);return rgba
def psd_snapshot(raw):
    meta=jbytes({'width':W,'height':H,'names':['synthetic-layer']})
    return struct.pack('>I',len(meta))+meta+raw+raw
def psd_check(body):
    # Independent reader of this exact ordinary RAW PSD layer shape, not
    # application rasterizer. Other PSD layouts refuse, never interpreted.
    need(len(body)>=26 and struct.unpack_from('>4sH6sHIIHH',body)==(b'8BPS',1,b'\0'*6,3,H,W,8,3),'PSD header')
    at=26
    for _ in range(2):
        n=struct.unpack_from('>I',body,at)[0];at+=4+n;need(at<=len(body),'PSD section')
    outer,inner,count=struct.unpack_from('>IIh',body,at);layer_start=at+8;at+=10
    need(outer==inner+8 and count==1 and layer_start+inner+6+W*H*3==len(body),'PSD layer count')
    top,left,bottom,right,n=struct.unpack_from('>iiiiH',body,at);at+=18
    need((top,left,bottom,right,n)==(300,560,420,720,4),'PSD layer bounds')
    channels=[struct.unpack_from('>hI',body,at+i*6) for i in range(n)];at+=n*6
    need(channels==[(0,19202),(1,19202),(2,19202),(-1,19202)] and body[at:at+12]==b'8BIMnorm\xff\0\0\0','PSD channels')
    at+=12;extra=struct.unpack_from('>I',body,at)[0];at+=4+extra
    for i,(_,length) in enumerate(channels):
        plane=body[at:at+length];at+=length
        need(len(plane)==length and plane[:2]==b'\0\0' and all(abs(v-RGBA[i])<=(0 if i==3 else 1) for v in plane[2:]),'PSD layer pixel criteria')
    end=layer_start+inner;need(0<=end-at<=1 and body[at:end+6]==bytes(end-at+6),'PSD layer section boundary')

def transparency(s,stage,ff):
    raw=alpha_fixture();f=stage/'synthetic-layer.png'
    tool(ff,['-f','rawvideo','-pixel_format','rgba','-video_size','1280x720','-i','-','-frames:v','1','-threads','1',f],input=raw)
    a=s.upload(f);d=s.save_reopen(project('qa-alpha','Offline transparency',[a],[clip('alpha',a,'image',0,1)]))
    rendered=render_png(s,ff,d)
    # Backend PSD consumes explicitly supplied RGBA from actual backend
    # PNG output, not verified browser Canvas/preview pixels.
    psd=s.request('/api/psd/export-layers',psd_snapshot(rendered),ctype='application/octet-stream');psd_check(psd)
    imported=read_json(s.request('/api/psd/layers',psd,ctype='application/octet-stream',expected=201))
    need(imported['mode']=='pixel-layers' and len(imported['layers'])==1,'PSD layer import')
    layer=imported['layers'][0];need(layer['visible'] is True and layer['name']=='synthetic-layer','PSD layer identity')
    b={'id':layer['asset']['id']};need(identifier(b['id']) and b['id']!=a['id'],'PSD new source identity')
    rgba_check(decode_png(ff,s.request('/media/'+b['id'])))
    reopened=s.save_reopen(project('qa-alpha-reimport','Offline PSD reopen',[b],[clip('imported',b,'image',0,1)]))
    render_png(s,ff,reopened)

def flat_inventory(s):
    out={}
    for sub in ('media','projects','exports'):
        folder=s.store/sub
        for p in sorted(folder.iterdir()):
            need(p.is_file() and not p.is_symlink() and p.stat().st_size<=CAP,'store inventory')
            out[sub+'/'+p.name]=digest(p.read_bytes())
    return out

def bounded_package(z,source):
    # Verify the exact stored archive structure and all uncompressed bounds
    # before decompression/read. No extraction, compression or extra entries.
    infos=z.infolist();need([i.filename for i in infos]==['manifest.json','media/000.mp4'],'package members')
    for info,limit,exact_size in ((infos[0],2*1024*1024,None),(infos[1],CAP,len(source))):
        mode=stat.S_IFMT(info.external_attr>>16)
        need(not info.is_dir() and mode in (0,stat.S_IFREG) and info.compress_type==zipfile.ZIP_STORED and not (info.flag_bits&1) and info.compress_size==info.file_size and 0<info.file_size<=limit and (exact_size is None or info.file_size==exact_size),'package member boundary')
    records={}
    for info in infos:
        with z.open(info) as stream:body=stream.read(info.file_size+1)
        need(len(body)==info.file_size,'package member length');records[info.filename]=body
    need(records['media/000.mp4']==source,'package exact source')
    return records

def exchange(a,b,stage,ff,fp):
    f=fixture(ff,stage,'portable-source.mp4','red',719,size='320x180');source=f.read_bytes()
    x=a.upload(f);d=a.save_reopen(project('qa-portable','Portable fixture',[x],[clip('clip',x,'video',0,1)]))
    bundle=a.request('/api/package/export',jbytes(d))
    with zipfile.ZipFile(io.BytesIO(bundle)) as z:
        records=bounded_package(z,source)
        data=read_json(records['manifest.json']);need(data['project']['assets']==[x] and str(a.store).encode() not in bundle,'package exact source')
        dirty=io.BytesIO()
        with zipfile.ZipFile(dirty,'w') as corrupt:
            for n,body in records.items():corrupt.writestr(n,body)
            corrupt.writestr('../forbidden.txt',b'bad')
    before=flat_inventory(b);need(not before,'second empty store')
    b.request('/api/package/import',dirty.getvalue(),ctype='application/zip',expected=400)
    need(flat_inventory(b)==before and not (b.store/'forbidden.txt').exists(),'malformed import mutated store')
    imported=read_json(b.request('/api/package/import',bundle,ctype='application/zip',expected=201))['project']
    y=imported['assets'][0]['id'];need(imported['id']!=d['id'] and identifier(imported['id']) and identifier(y) and y!=x['id'] and imported['clips'][0]['assetId']==y,'package new IDs')
    need(b.request('/media/'+y)==source,'restored source bytes')
    opened=b.get('/api/project/'+imported['id'])['project'];need(opened==imported,'restored reopen')
    file=b.render(opened);v,audio=streams(fp,file)
    need([v['codec_name'],v['width'],v['height'],v['avg_frame_rate'],v['nb_read_frames'],audio['codec_name']]==['h264',W,H,'30/1','30','aac'],'portable stream criteria')
    pix=tool(ff,['-i',file,'-vf','crop=2:2:640:360,format=rgb24','-frames:v','1','-f','rawvideo','-']);need(len(pix)==12 and pix[0]>220 and pix[1]<20 and pix[2]<20,'portable RGB criteria')
    pcm=tool(ff,['-i',file,'-vn','-t','0.2','-f','s16le','-']);need(any(pcm),'portable audio')
    pcm=tool(ff,['-i',file,'-vn','-ac','1','-ar','8000','-f','f32le','-']);need(amplitude(pcm,719,800,6800)>.035,'portable tone')

def main():
    need(len(sys.argv)==5 and sys.argv[1] in PORTS and os.environ.get('QA04_BACKEND_WORKER')=='1','worker invocation')
    kind=sys.argv[1];app,stage,media=map(P,sys.argv[2:]);need(app==stage/'Cut Studio Offline' and app==P.cwd() and (app/'OFFLINE_SOURCE_MANIFEST.json').is_file() and not (app/'data').exists() and not app.is_symlink(),'installed app identity')
    ff,fp=media/'ffmpeg',media/'ffprobe'
    with contextlib.ExitStack() as sessions:
        ss=[sessions.enter_context(start_server(app,stage,media,p)) for p in PORTS[kind]]
        need(len({x.store for x in ss})==len(ss),'independent stores')
        if kind=='edit':edit(ss[0],stage,ff,fp)
        elif kind=='psd':transparency(ss[0],stage,ff)
        else:exchange(*ss,stage,ff,fp)
    need(not (app/'data').exists(),'ordinary data created')
    print('QA04_BACKEND_PASS '+kind,flush=True)

if __name__=='__main__':
    try:main()
    except (Refuse,OSError,RuntimeError,ValueError,TypeError,KeyError,IndexError,StopIteration,struct.error,subprocess.SubprocessError,zipfile.BadZipFile,http.client.HTTPException) as e:
        print('QA04 backend worker refused: '+(str(e) if isinstance(e,Refuse) else type(e).__name__),file=sys.stderr);sys.exit(1)
