"""Held exact synthetic native PSD source-stack import/re-export."""
import contextlib,hashlib,http.client,json,os,re,selectors,signal,stat,subprocess,sys,time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OPT='CUT_STUDIO_QA_GUARDED_PSD_STACK_VISIBILITY_HTTP'
CAP=2*1024*1024
FF="/opt/homebrew/bin/ffmpeg"
FP="/opt/homebrew/bin/ffprobe"
ID=re.compile(r"[0-9a-f]{32}")
W,H=7,5
CASES=(((255,True),(255,False)),((255,True),(0,False),(128,True)),((255,True),(255,False),(255,True),(255,False),(255,True)),((255,True),(1,False),(254,True),(73,False),(0,True),(255,False),(129,True),(83,False)))
PROFILE='bottom-first-raster-stack-visibility-import-v1'
SOURCE='bottom-first-raster-stack-visibility-v1'
IMPORT='/api/psd/import-bottom-first-raster-stack-visibility'
LEGACY_IMPORT='/api/psd/import-bottom-first-raster-stack'
EXPORT='/api/psd/export-bottom-first-raster-stack-visibility'
PRIOR_NAME='fixed-prior.png'



def stage(name):print('PSD_STACK_VISIBILITY HTTP stage: '+name,flush=True)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def owned(mode,directory):
    assert mode in ('--fixture','--serve') and ROOT==Path('/private/tmp/cut-psd-stack-visibility-http-222')==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('psd-stack-visibility-http-owned-')
    s=directory.lstat();assert stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700
    assert all(os.environ.get(k)==str(directory) for k in ('TMPDIR','TMP','TEMP')) and Path(os.environ['HOME'])==directory/'home'
    assert Path(sys.executable).resolve(strict=True)==Path('/opt/homebrew/bin/python3').resolve(strict=True)
    if mode=='--fixture':assert os.getpid()==os.getsid(0)==os.getpgrp() and 'CUT_STUDIO_DATA' not in os.environ
    else:
        assert os.getpid()!=os.getsid(0) and os.getsid(0)==os.getpgrp()
        data=directory/'data';assert Path(os.environ['CUT_STUDIO_DATA'])==data==data.resolve(strict=True)
        assert stat.S_IMODE(data.lstat().st_mode)==0o700 and data.lstat().st_uid==os.geteuid() and not list(data.iterdir())
    assert callable(getattr(sys,'_cut_stack_visibility_binding',None));sys._cut_stack_visibility_binding()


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
        print('PSD_STACK_VISIBILITY HTTP ready: '+str(app.server_port),flush=True)
        try:app.serve_forever()
        except KeyboardInterrupt:pass


@contextlib.contextmanager
def endpoint(directory):
    env=dict(os.environ,CUT_STUDIO_DATA=str(directory/'data'))
    with subprocess.Popen([sys.executable,'-I','-S','-B','-c',sys._cut_stack_visibility_bootstrap_code,'serve',str(directory)],cwd=ROOT,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=sys.stderr) as proc:
        try:
            os.set_blocking(proc.stdout.fileno(),False);line=b'';deadline=time.monotonic()+12
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout,selectors.EVENT_READ)
                while not line.endswith(b'\n'):
                    assert len(line)<128 and time.monotonic()<deadline and sel.select(max(0,deadline-time.monotonic()))
                    b=os.read(proc.stdout.fileno(),128-len(line));assert b;line+=b
            match=re.fullmatch(rb'PSD_STACK_VISIBILITY HTTP ready: ([0-9]{1,5})\n',line);assert match
            yield Api(int(match.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2);raise RuntimeError('PSD_STACK_VISIBILITY server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):
        assert type(port)is int and 1024<port<=65535 and port not in (8768,18768);self.port=port
    def call(self,route,status,body=None,*,digest=None,capacity=8,profile=PROFILE,orphan_digest=False):
        headers={'X-Cut-Studio':'local'}
        assert route in ('/api/health','/api/assets',IMPORT,LEGACY_IMPORT,EXPORT)
        incoming=route in (IMPORT,LEGACY_IMPORT);export=route==EXPORT
        if incoming:
            assert type(body)is bytes and 0<len(body)<=CAP
            headers.update({'Content-Type':'application/octet-stream','X-PSD-Stack-Import-Profile':profile,'X-PSD-Max-Layers':str(capacity)})
            if digest is not None:
                assert re.fullmatch('[0-9a-f]{64}',digest);headers['X-PSD-Stack-Import-Digest']=digest
                if not orphan_digest:headers['X-PSD-Confirm-Loss']='1'
        elif export:
            assert type(body)is dict and digest is None and not orphan_digest
            headers['Content-Type']='application/json';body=json.dumps(body,separators=(',',':')).encode();assert 0<len(body)<=4096
        elif route=='/api/assets':
            assert type(body)is bytes and 0<len(body)<=CAP and digest is None
            headers.update({'Content-Type':'application/octet-stream','X-Filename':PRIOR_NAME})
        else:assert body is None and digest is None
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=10)) as c:
            c.request('GET' if route=='/api/health' else 'POST',route,body=body,headers=headers)
            with c.getresponse() as resp:
                raw=resp.read(CAP+1);assert len(raw)<=CAP
                if resp.status!=status:
                    kind=('export' if status==200 else 'exportPreview') if export else ('import' if digest is not None else 'preview') if incoming else 'upload' if route=='/api/assets' else 'health'
                    print('PSD_STACK_VISIBILITY HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':resp.status}),flush=True);raise AssertionError('HTTP mismatch')
                if export and status==200:
                    filename='cut-studio-bottom-first-raster-stack-visibility.psd'
                    assert resp.getheader('Content-Type')=='image/vnd.adobe.photoshop' and int(resp.getheader('Content-Length','0'))==len(raw) and resp.getheader('Content-Disposition')=='attachment; filename="'+filename+'"'
                    return raw
                assert resp.getheader('Content-Type','').startswith('application/json');return json.loads(raw)

def inventory(data):
    out={};size=0
    for p in sorted(data.rglob('*')):
        s=p.lstat();assert s.st_uid==os.geteuid() and not s.st_mode&0o077 and len(out)<56
        key=str(p.relative_to(data))
        if stat.S_ISDIR(s.st_mode):out[key]=('dir',stat.S_IMODE(s.st_mode))
        else:
            assert stat.S_ISREG(s.st_mode) and s.st_nlink==1 and 0<s.st_size<=CAP;size+=s.st_size;assert size<=8*CAP
            out[key]=('file',s.st_size,sha(p.read_bytes()))
    assert not list((data/'projects').iterdir()) and not list((data/'exports').iterdir())
    return out

def authored_layers(spec):
    # Independent tiny contrasting color planes and deterministic binary alpha.
    return [('Layer '+str(i) if i!=1 else '한글 layer',
             bytes(v for p in range(W*H) for v in ((0,0,0,0) if i and (p+i)%3==0 else ((25+19*i+p)%256,(200-17*i+2*p)%256,(4+31*i+3*p)%256,255))),op,visible)
            for i,(op,visible) in enumerate(spec)]

def merged(layers):
    from fractions import Fraction
    out=bytearray()
    for i in range(W*H):
        remaining=Fraction(1);channels=[Fraction(0)]*3
        for _,raw,op,visible in reversed(layers):
            effective=Fraction(op*raw[4*i+3],65025) if visible else Fraction(0);weight=remaining*effective;remaining*=1-effective
            for k in range(3):channels[k]+=weight*raw[4*i+k]
        assert remaining==0;out.extend(round(v) for v in channels);out.append(255)
    return bytes(out)

def profile_bytes():
    # Runtime pin verified by bootstrap; independently read exact system ICC,
    # not the product writer/ICC parser. No color transform is performed.
    p=Path('/System/Library/ColorSync/Profiles/sRGB Profile.icc').read_bytes()
    assert len(p)<=512*1024 and sha(p)=='2b3aa1645779a9e634744faf9b01e9102b0c9b88fd6deced7934df86b949af7e';return p

def authored_wire(layers,icc):
    import struct
    def field(b):return struct.pack('>I',len(b))+b
    records=[];planes=[]
    for name,raw,op,visible in layers:
        legacy=name.encode('mac_roman','replace');pascal=bytes((len(legacy),))+legacy+bytes((-1-len(legacy))%4)
        uni=name.encode('utf-16-be');extra=bytes(8)+pascal+b'8BIMluni'+field(struct.pack('>I',len(uni)//2)+uni)
        records.append(struct.pack('>iiiiH',0,0,H,W,4)+b''.join(struct.pack('>hI',k,W*H+2) for k in (0,1,2,-1))+b'8BIMnorm'+bytes((op,0,0 if visible else 2,0))+field(extra))
        planes.extend(bytes(2)+raw[k::4] for k in range(4))
    info=struct.pack('>h',len(layers))+b''.join(records+planes);info+=bytes(len(info)%2)
    resources=b'8BIM'+struct.pack('>HBBI',1039,0,0,len(icc))+icc+bytes(len(icc)%2)
    rgba=merged(layers)
    return struct.pack('>4sH6sHIIHH',b'8BPS',1,bytes(6),3,H,W,8,3)+bytes(4)+field(resources)+field(field(info)+bytes(4))+bytes(2)+b''.join(rgba[k::4] for k in range(3))

def inspect_wire(data,layers):
    # Independent wire parser verifies layer order/opacity and each channel,
    # including merged planes, rather than only comparing product hashes.
    import struct
    assert struct.unpack_from('>4sH6sHIIHH',data)==(b'8BPS',1,bytes(6),3,H,W,8,3)
    pos=26
    for _ in range(2):pos+=4+struct.unpack_from('>I',data,pos)[0]
    lm=struct.unpack_from('>I',data,pos)[0];end_layer=pos+4+lm;pos+=4
    size,count=struct.unpack_from('>Ih',data,pos);end=pos+4+size;pos+=6;assert count==len(layers)
    for name,_,op,visible in layers:
        assert struct.unpack_from('>iiiiH',data,pos)==(0,0,H,W,4);pos+=18
        for k in (0,1,2,-1):
            assert struct.unpack_from('>hI',data,pos)==(k,W*H+2);pos+=6
        assert data[pos:pos+12]==b'8BIMnorm'+bytes((op,0,0 if visible else 2,0));pos+=12
        extra=struct.unpack_from('>I',data,pos)[0];pos+=4;end_extra=pos+extra
        assert data[pos:pos+8]==bytes(8);pos+=8;n=data[pos];assert data[pos+1:pos+1+n]==name.encode('mac_roman','replace');pos+=1+n+(-(1+n))%4
        assert data[pos:pos+8]==b'8BIMluni';pos+=8;size=struct.unpack_from('>I',data,pos)[0];pos+=4
        chars=struct.unpack_from('>I',data,pos)[0];pos+=4;assert size==4+2*chars and data[pos:pos+2*chars].decode('utf-16-be')==name;pos+=2*chars
        assert pos==end_extra
    for _,raw,_,_ in layers:
        for k in range(4):
            assert data[pos:pos+2]==bytes(2);pos+=2;assert data[pos:pos+W*H]==raw[k::4];pos+=W*H
    assert end-pos in (0,1) and not any(data[pos:end]) and data[end:end_layer]==bytes(4)
    expected=merged(layers);assert data[end_layer:end_layer+2]==bytes(2) and data[end_layer+2:]==b''.join(expected[k::4] for k in range(3))

def independent_png(icc,raw):
    import struct,zlib
    def chunk(tag,data):return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data))
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',W,H,8,6,0,0,0))+chunk(b'iCCP',b'sRGB IEC61966-2.1\0\0'+zlib.compress(icc,3))+chunk(b'IDAT',zlib.compress(b''.join(b'\0'+raw[y*4*W:(y+1)*4*W] for y in range(H))))+chunk(b'IEND',b'')

def inspect_png(raw,icc):
    import struct,zlib
    assert raw[:8]==b'\x89PNG\r\n\x1a\n';pos=8;compressed=[];tags=[]
    while pos<len(raw):
        size,tag=struct.unpack_from('>I4s',raw,pos);body=raw[pos+8:pos+8+size]
        assert zlib.crc32(tag+body)==struct.unpack_from('>I',raw,pos+8+size)[0];pos+=12+size;tags.append(tag)
        if tag==b'IHDR':assert struct.unpack('>IIBBBBB',body)==(W,H,8,6,0,0,0)
        if tag==b'iCCP':assert body==b'sRGB IEC61966-2.1\0\0'+zlib.compress(icc,3)
        if tag==b'IDAT':compressed.append(body)
        if tag==b'IEND':assert not body
    assert tags==[b'IHDR',b'iCCP',b'IDAT',b'IEND']
    pixels=zlib.decompress(b''.join(compressed));assert len(pixels)==H*(1+4*W) and all(pixels[y*(1+4*W)]==0 for y in range(H))
    return b''.join(pixels[y*(1+4*W)+1:(y+1)*(1+4*W)] for y in range(H))

def export_report(layers):
    return {'profile':SOURCE,'width':W,'height':H,'layerCount':len(layers),'wireOrder':'bottom-to-top',
            'opacityBytes':[o for _,_,o,_ in layers],'visibilities':[visible for _,_,_,visible in layers],
            'normalBlend':True,'binaryAlphaOnly':True,'previewRounding':'exact-rational-nearest-byte'}

def report(layers):
    return {**export_report(layers),'profile':PROFILE,'sourceProfile':SOURCE,'names':[n for n,_,_,_ in layers]}

def export_request(rows,layers):
    return {'profile':SOURCE,'layers':[dict(assetId=r['asset']['id'],name=n,opacityByte=o,visible=visible)
             for r,(n,_,o,visible) in zip(rows,layers,strict=True)]}

def hidden_exclusion(layers,icc):
    # The independent hidden-source mutation changes channels on disk
    # while keeping exact merged bytes, not merely equal color hashes.
    changed=[(n,raw if visible else bytes((77,91,133,255))*(W*H),o,visible)
             for n,raw,o,visible in layers]
    assert changed!=layers and merged(changed)==merged(layers)
    assert authored_wire(changed,icc)!=authored_wire(layers,icc)
    inspect_wire(authored_wire(changed,icc),changed)

def invalid_wires(layers,icc):
    raw=authored_wire(layers,icc)
    base=b'8BIMnorm'+bytes((255,0,0,0))
    hidden=next(o for _,_,o,visible in layers if not visible)
    tag=b'8BIMnorm'+bytes((hidden,0,2,0))
    assert base in raw and tag in raw
    return (raw.replace(base,base[:10]+bytes((2,))+base[11:],1),
            raw.replace(tag,tag[:10]+bytes((4,))+tag[11:],1),
            authored_wire([(n,p,o,True) for n,p,o,_ in layers],icc))

def fixture(directory):
    owned('--fixture',directory)
    import socket,copy
    from seatbelt_loopback_child import reserved_denied
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0));listener.listen();listener.settimeout(2);assert listener.getsockname()[1] not in (8768,18768)
        with socket.create_connection(listener.getsockname(),timeout=2) as tx:
            rx,_=listener.accept()
            with rx:tx.sendall(b'qa');assert rx.recv(2)==b'qa'
    reserved_denied();subprocess.run([sys.executable,'-I','-S','-B','-c',sys._cut_stack_visibility_bootstrap_code,'control'],check=True,timeout=4,stdin=subprocess.DEVNULL)
    stage('policy')
    data=directory/'data';data.mkdir(mode=0o700);icc=profile_bytes()
    sets=[authored_layers(ops) for ops in CASES];inputs=[authored_wire(layers,icc) for layers in sets];pins=[sha(raw) for raw in inputs]
    prior_png=independent_png(icc,bytes((55,66,77,255))*(W*H))
    with endpoint(directory) as api:
        assert api.call('/api/health',200)['ok'] is True;stage('server')
        prior=api.call('/api/assets',201,prior_png)['asset'];pid=prior['id'];assert ID.fullmatch(pid)
        assert (data/'media'/(pid+'.png')).read_bytes()==prior_png
        baseline=inventory(data);stage('prior')
        for raw,layers,pin in zip(inputs,sets,pins,strict=True):
            result=api.call(IMPORT,409,raw);assert result=={'digest':pin,'report':report(layers)} and inventory(data)==baseline
        stage('importPreview')
        all_rows=[];expected_new=set();rgba_count=hidden_count=hidden_bytes=0
        for raw,layers,pin in zip(inputs,sets,pins,strict=True):
            before=inventory(data);out=api.call(IMPORT,201,raw,digest=pin)
            assert set(out)=={'mode','report','digest','layers'} and out['mode']==PROFILE and out['report']==report(layers) and out['digest']==pin
            rows=out['layers'];assert len(rows)==len(layers)
            for i,(row,(name,rgba,op,visible)) in enumerate(zip(rows,layers,strict=True)):
                assert set(row)=={'originalLayerIndex','name','opacityByte','asset','visible','sourceSha256'}
                assert (row['originalLayerIndex'],row['name'],row['opacityByte'],row['visible'])==(i,name,op,visible)
                a=row['asset'];aid=a['id'];assert ID.fullmatch(aid) and aid!=pid and 'media/'+aid+'.png' not in expected_new
                assert a=={'id':aid,'name':f'PSD layer {i+1:02d}.png','type':'image','duration':5.,'width':W,'height':H,'hasAudio':False,'url':'/media/'+aid}
                png=(data/'media'/(aid+'.png')).read_bytes();assert sha(png)==row['sourceSha256'] and inspect_png(png,icc)==rgba
                meta=json.loads((data/'media'/(aid+'.json')).read_bytes());assert meta=={**a,'filename':aid+'.png'}
                expected_new.update(('media/'+aid+'.png','media/'+aid+'.json'));rgba_count+=len(rgba)
                if not visible:hidden_count+=1;hidden_bytes+=len(rgba)
            after=inventory(data);assert set(after)==set(baseline)|expected_new and all(after[k]==v for k,v in before.items())
            all_rows.append(rows)
        assert rgba_count==2520 and len(expected_new)==36 and hidden_count==8 and hidden_bytes==1120;final=inventory(data);stage('native')
        requests=[];merged_count=0
        for raw,layers,rows in zip(inputs,sets,all_rows,strict=True):
            req=export_request(rows,layers)
            bindings=[]
            for row in req['layers']:
                aid=row['assetId'];bindings.append({**row,'sha256':sha((data/'media'/(aid+'.png')).read_bytes()),'metadataSha256':sha((data/'media'/(aid+'.json')).read_bytes())})
            digest=sha(json.dumps({'profile':SOURCE,'width':W,'height':H,'layers':bindings},ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
            p=api.call(EXPORT,409,req);assert p=={'digest':digest,'report':export_report(layers)}
            exported=api.call(EXPORT,200,req|{'confirmationDigest':digest});assert exported==raw;inspect_wire(exported,layers)
            hidden_exclusion(layers,icc)
            merged_count+=W*H*3;assert inventory(data)==final
            requests.append((EXPORT,req,p['digest']))
        assert merged_count==420;stage('reexport')
        r=inputs[1];pin=pins[1]
        invalid=[(IMPORT,422,r[:-1],{}),(IMPORT,422,r[:-1]+bytes((r[-1]^1,)),{}),(IMPORT,422,r,{'capacity':2}),
                 (IMPORT,422,r,{'profile':'wrong'}),(IMPORT,422,r,{'digest':'0'*64}),(IMPORT,422,r,{'digest':pin,'orphan_digest':True}),
                 (IMPORT,422,r,{'digest':pins[0]}),(requests[0][0],400,requests[0][1]|{'confirmationDigest':'0'*64},{})]
        invalid.extend((IMPORT,422,bad,{}) for bad in invalid_wires(sets[1],icc))
        invalid.append((LEGACY_IMPORT,422,r,{'profile':'bottom-first-raster-stack-import-v1'}))
        assert len(invalid)==12
        for route,status,body,kwargs in invalid:
            api.call(route,status,body,**kwargs);assert inventory(data)==final
        assert [sha(raw) for raw in inputs]==pins and (data/'media'/(pid+'.png')).read_bytes()==prior_png and all(final[k]==v for k,v in baseline.items())
        stage('refusals')
    assert inventory(data)==final and [sha(raw) for raw in inputs]==pins
    stage('cleanup');stage('accepted')
    proof={'sourceStackCases':4,'maximumLayers':8,'registeredLayers':18,'registeredRgbaBytesExact':2520,'mergedRgbBytesExact':420,
          'nativePreviewReadOnly':True,'nativeImportConfirmed':True,'nativeReexportByteExactCases':4,'sourceNamesOrderOpacityExact':True,'visibilityFlagsExact':True,'hiddenLayers':8,'hiddenRgbaBytesExact':1120,'hiddenExcludedFromCacheExact':True,
          'invalidRefusals':12,'inputAndPriorRegistryUnchanged':True,'nativeProjectUnchanged':True,'kernelLoopbackVerified':True,'ownedServerCleanup':True,
          'syntheticOnly':True,'browserVerified':False,'renderVerified':False,'adobeHostVerified':False,'mcpVerified':False,'qaCompleted':False}
    print('PSD_STACK_VISIBILITY HTTP proof: '+json.dumps(proof,sort_keys=True),flush=True)

if __name__=='__main__':
    assert len(sys.argv)==3
    if sys.argv[1]=='--serve':serve(Path(sys.argv[2]))
    else:assert sys.argv[1]=='--fixture';fixture(Path(sys.argv[2]))
