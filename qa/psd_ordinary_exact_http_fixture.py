"""Explicit owned PSD_ORDINARY_EXACT native HTTP fixture; no browser or SDK process."""
import contextlib
from functools import lru_cache
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import selectors
import struct
import signal
import stat
import subprocess
import sys
import time
import zlib

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
OPT='CUT_STUDIO_QA_GUARDED_PSD_ORDINARY_EXACT_HTTP'
FF='/opt/homebrew/bin/ffmpeg'
ID=re.compile(r'[0-9a-f]{32}')
CAP=2*1024*1024
PSD_CAP=12*1024*1024


def stage(name):
    print('PSD_ORDINARY_EXACT HTTP stage: '+name,flush=True)


def owned(mode,directory):
    assert mode in ('--fixture','--zip-fixture','--hidden-fixture','--serve')
    assert ROOT.parent==Path('/private/tmp') and ROOT==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('psd-ordinary-exact-http-owned-')
    s=directory.stat(follow_symlinks=False)
    assert stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700
    assert all(os.environ.get(k)==str(directory) for k in ('TMPDIR','TMP','TEMP'))
    assert Path(os.environ['HOME'])==directory/'home'
    assert Path(sys.executable).resolve(strict=True)==Path('/opt/homebrew/bin/python3').resolve(strict=True)
    if mode in ('--fixture','--zip-fixture','--hidden-fixture'):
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
        print('PSD_ORDINARY_EXACT HTTP ready: '+str(app.server_port),flush=True)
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
            m=re.fullmatch(rb'PSD_ORDINARY_EXACT HTTP ready: ([0-9]{1,5})\n',line);assert m
            yield Api(int(m.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2)
                    raise RuntimeError('PSD_ORDINARY_EXACT server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):
        assert type(port) is int and 1024<port<=65535 and port!=8768
        self.port=port

    def call(self,method,route,status,body=None,*,digest=None,capacity=4,include_hidden=False):
        headers={'X-Cut-Studio':'local'};filename='cut-studio-ordinary-exact.psd'
        assert type(include_hidden) is bool and (not include_hidden or route=='/api/psd/ordinary-exact' and method=='POST')
        assert route in ('/api/health','/api/save','/api/psd/ordinary-exact','/api/psd/export-ordinary-exact','/api/psd/export-folders') or re.fullmatch(r'/api/project/[0-9a-f]{32}',route)
        assert method in ('GET','POST')
        if method=='POST':
            if route=='/api/psd/ordinary-exact':
                assert type(body)is bytes and 0<len(body)<=PSD_CAP
                assert type(capacity)is int and 1<=capacity<=16
                headers.update({'Content-Type':'application/octet-stream','X-PSD-Max-Layers':str(capacity),
                    'X-PSD-Project-Width':'1280','X-PSD-Project-Height':'720'})
                if include_hidden:headers['X-PSD-Include-Hidden']='1'
                if digest is not None:
                    assert re.fullmatch(r'[0-9a-f]{64}',digest)
                    headers.update({'X-PSD-Confirm-Loss':'1','X-PSD-Ordinary-Exact-Digest':digest})
            elif route in ('/api/psd/export-ordinary-exact','/api/psd/export-folders'):
                if route=='/api/psd/export-folders':assert status==400
                assert type(body)is dict and digest is None
                if body.get('includeHidden') is True:filename='cut-studio-ordinary-exact-includes-hidden.psd'
                body=json.dumps(body,separators=(',',':')).encode()
                headers['Content-Type']='application/json'
            else:
                assert route=='/api/save' and digest is None
                body=json.dumps(body,separators=(',',':')).encode()
                headers['Content-Type']='application/json'
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=12)) as c:
            c.request(method,route,body=body,headers=headers)
            with c.getresponse() as resp:
                binary=route=='/api/psd/export-ordinary-exact' and status==200
                limit=PSD_CAP if binary else CAP
                data=resp.read(limit+1);assert len(data)<=limit
                if resp.status!=status:
                    kind='save' if route=='/api/save' else ('export' if route in ('/api/psd/export-ordinary-exact','/api/psd/export-folders') else ('other' if route!='/api/psd/ordinary-exact' else ('preview' if digest is None else 'import')))
                    print('PSD_ORDINARY_EXACT HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':resp.status}),flush=True)
                    raise AssertionError('HTTP mismatch')
                if binary:
                    assert resp.getheader('Content-Type')=='image/vnd.adobe.photoshop'
                    assert int(resp.getheader('Content-Length','0'))==len(data)
                    assert resp.getheader('Content-Disposition')==f'attachment; filename="{filename}"'
                    return data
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


W,H=1280,720
P=W*H
NAMES=('Subject: 01','L'*80,'.Background','...')
EDIT_NAMES=('Subject: 02','L'*80,'.Background / changed','A/B\\C')
ASSET_NAMES=('Subject_ 01.png','L'*76+'.png','Background.png','Layer.png')
EDIT_ASSET_NAMES=('Subject_ 02.png','L'*76+'.png','Background _ changed.png','A_B_C.png')
OPS=(255,191,223,128)
EDIT=(255,191,155,128)


def bounds(w,h):
    return ((0,0,w,h),(w//8,h//6,w//2,h//2),(w//4,h//4,w//4,h//4),(0,0,w//4,h//4))


def sample(i,x,y,sw,sh):
    if i and (x==0 or x==sw-1 or y==0 or y==sh-1):return (0,0,0,0)
    color=((30,110,195),(221,42,92),(6,236,68),(192,88,10))[i]
    alpha=(255,200,128,255)[i]
    return (*((v+3*(x%4)+7*(y%4))%256 for v in color),alpha)


def tiled(fn,l,r):
    n=r-l
    if not n:return b''
    tile=bytes(k for x in range(l,l+min(4,n)) for k in fn(x))
    return tile*(n//4)+tile[:(n%4)*4] if n>=4 else tile


@lru_cache(maxsize=4)
def pixels(w,h):
    result=[]
    for i,(_,_,sw,sh) in enumerate(bounds(w,h)):
        assert sw>=3 and sh>=3
        def row(y):
            f=lambda x:sample(i,x,y,sw,sh)
            return tiled(f,0,1)+tiled(f,1,sw-1)+tiled(f,sw-1,sw) if i else tiled(f,0,sw)
        # Repeating interior rows are generated once; authored zero-alpha
        # outer border is retained separately, never expanded from visible bbox.
        interior=[row(y) for y in range(1,5)]
        n=sh-2
        result.append(row(0)+b''.join(interior)*(n//4)+b''.join(interior[:n%4])+row(sh-1))
    return tuple(result)


@lru_cache(maxsize=4)
def merged(w,h,op=OPS,hidden=()):
    boxes=bounds(w,h)
    edges=sorted({0,w,*[x for l,t,sw,sh in boxes for x in (l,l+1,l+sw-1,l+sw)]})
    def color(x,y):
        rgb=list(sample(0,x,y,w,h)[:3])
        for i,(l,t,sw,sh) in enumerate(boxes[1:],1):
            if i not in hidden and l<=x<l+sw and t<=y<t+sh:
                f=sample(i,x-l,y-t,sw,sh);a=f[3]/255*op[i]/255
                rgb=[round(b*(1-a)+v*a) for b,v in zip(rgb,f)]
        return (*rgb,255)
    out=[]
    for y in range(h):
        out.append(b''.join(tiled(lambda x:color(x,y),l,r) for l,r in zip(edges,edges[1:])))
    return b''.join(out)


def expanded(w,h,box,raw):
    l,t,sw,sh=box;out=bytearray(w*h*4)
    for y in range(sh):out[4*((t+y)*w+l):4*((t+y)*w+l+sw)]=raw[4*y*sw:4*(y+1)*sw]
    return bytes(out)


def section(data):return struct.pack('>I',len(data))+data


def pack(row):
    # Independent PackBits encoder: use bounded repeats and literals. Every
    # scanline is encoded separately; no product encoder is used.
    out=bytearray();i=0
    while i<len(row):
        run=1
        while i+run<len(row) and row[i+run]==row[i] and run<128:run+=1
        if run>=3:
            out.extend((257-run,row[i]));i+=run
        else:
            start=i;i+=run
            while i<len(row) and i-start<128:
                run=1
                while i+run<len(row) and row[i+run]==row[i] and run<128:run+=1
                if run>=3 or i-start+run>128:break
                i+=run
            out.append(i-start-1);out.extend(row[start:i])
    return bytes(out)


def stream(rows,rle,variant=None):
    if not rle:return bytes(2)+b''.join(rows)
    cache={};packets=[]
    for row in rows:
        if row not in cache:cache[row]=pack(row)
        packets.append(cache[row])
    # Explicit corrupt packets/table cases independently authored.
    if variant=='overflow':packets[0]=bytes((129,9))*((len(rows[0])+127)//128+1)
    if variant=='literalTruncated':packets[0]=bytes((2,9))
    sizes=[len(p) for p in packets]
    if variant=='rowLength':sizes[0]+=1
    if variant=='zero':sizes[0]=0
    data=b'\0\1'+struct.pack(f'>{len(sizes)}H',*sizes)+b''.join(packets)
    if variant=='trailing':data+=b'\0'
    if variant=='zip':data=b'\0\2'+data[2:]
    return data


def zip_stream(rows,code,variant=None):
    # Independent wire author: predict from the original neighboring
    # samples, reset each row, then encode one zlib member. Cache repeated
    # scanlines without accessing or invoking the product decoder.
    assert code in (2,3) and rows and all(len(row)==len(rows[0]) for row in rows)
    if code==3:
        cache={}
        for row in rows:
            if row not in cache:
                cache[row]=bytes([row[0]])+bytes((b-a)%256 for a,b in zip(row,row[1:]))
        payload=b''.join(cache[row] for row in rows)
    else:payload=b''.join(rows)
    if variant=='extra':payload+=b'\0'
    if variant=='short':payload=payload[:-1]
    wire=zlib.compress(payload)
    if variant=='truncated':wire=wire[:-1]
    if variant=='trailing':wire+=b'\0'
    if variant=='concatenated':wire+=zlib.compress(b'')
    if variant=='checksum':wire=wire[:-1]+bytes([wire[-1]^1])
    if variant=='wrongPrediction':code=3 if code==2 else 2
    return struct.pack('>H',code)+wire


ZIP_MODES=('zip','zip-prediction','zip-mixed')
ZIP_CASES={
    'zipLayerExtra':('layer','extra'),
    'zipLayerTruncated':('layer','truncated'),
    'zipLayerTrailing':('layer','trailing'),
    'zipLayerChecksum':('layer','checksum'),
    'zipMergedShort':('merged','short'),
    'zipMergedConcatenated':('merged','concatenated'),
    'zipMergedPrediction':('merged','wrongPrediction'),
    'badMerged':('merged',None),
}


CASES=('rowLength','zero','overflow','literalTruncated','trailing','zip','mergedLength','badMerged')
RGB_CASES=('rgbOnlyUpper','rgbBaseCropped','rgbBaseFractional','badMerged')
RGB_MODES=('raw','rle','mixed')


def build(w=W,h=H,*,mode='mixed',op=OPS,invalid=None,changed=False,rgb_only_base=False,hidden=()):
    import psd_icc
    sources=pixels(w,h);rects=bounds(w,h);rgb=merged(w,h,op,hidden)
    if invalid=='hiddenConcealed':
        sources=tuple(b'\x01'+p[1:] if i==2 else p for i,p in enumerate(sources))
    if invalid=='badMerged':rgb=bytes([rgb[0]^1])+rgb[1:]
    entries=[]
    for i in range(3,-1,-1):
        l,t,sw,sh=rects[i];planes=[]
        authored_width=sw
        if i==0 and invalid=='rgbBaseCropped':sw-=1
        rgb_only=rgb_only_base and i==0 or invalid=='rgbOnlyUpper' and i==2
        keys=(0,1,2) if rgb_only else (0,1,2,-1)
        for j,key in enumerate(keys):
            data=sources[i][j::4]
            rows=[data[y*authored_width:y*authored_width+sw] for y in range(sh)]
            if mode in ZIP_MODES:
                code=2 if mode=='zip' else 3 if mode=='zip-prediction' else (i+j)%4
                bad=ZIP_CASES.get(invalid,(None,None)) if i==2 and j==0 else (None,None)
                if bad[0]=='layer':code=3
                packed=zip_stream(rows,code,bad[1] if bad[0]=='layer' else None) if code in (2,3) else stream(rows,code==1)
            else:
                rle=mode=='rle' or mode=='mixed' and (i+j)%2==0
                bad=invalid if i==2 and j==0 and invalid in CASES[:6] else None
                packed=stream(rows,rle,bad)
            planes.append((key,packed))
        label=('Different base' if changed and i==0 else NAMES[i]).encode('ascii')
        extra=bytes(8)+bytes([len(label)])+label+bytes((-(len(label)+1))%4)
        rec=struct.pack('>iiiiH',t,l,t+sh,l+sw,len(keys))+b''.join(struct.pack('>hI',k,len(p)) for k,p in planes)
        opacity=191 if i==0 and invalid=='rgbBaseFractional' else op[i]
        flags=(3 if invalid=='hiddenFlag' else 2) if i in hidden else 0
        entries.append((rec+b'8BIMnorm'+bytes((opacity,0,flags,0))+section(extra),b''.join(p for _,p in planes)))
    info=struct.pack('>h',4)+b''.join(r for r,_ in entries)+b''.join(p for _,p in entries)
    info+=bytes(len(info)%2)
    profile=psd_icc.srgb();icc=b'8BIM'+struct.pack('>HBBI',1039,0,0,len(profile))+profile+bytes(len(profile)%2)
    scan=[]
    for k in range(3):
        flat=rgb[k::4]
        scan.extend(flat[y*w:(y+1)*w] for y in range(h))
    if mode in ZIP_MODES:
        bad=ZIP_CASES.get(invalid,(None,None))
        comp=zip_stream(scan,2 if mode=='zip' else 3,bad[1] if bad[0]=='merged' else None)
    else:comp=stream(scan,mode!='raw','rowLength' if invalid=='mergedLength' else None)
    return (struct.pack('>4sH6sHIIHH',b'8BPS',1,bytes(6),3,h,w,8,3)+bytes(4)+section(icc)+
        section(section(info)+bytes(4))+comp)


def inspect_input(raw,*,rgb_only_base=False,hidden=()):
    # Independently inspect record order, compression codes & table locations,
    # so acceptance cannot mistakenly exercise only uncompressed input.
    f=memoryview(raw);pos=26
    def take(n):
        nonlocal pos
        assert 0<=n<=len(f)-pos;v=f[pos:pos+n];pos+=n;return v
    def unpack(fmt):return struct.unpack('>'+fmt,take(struct.calcsize('>'+fmt)))
    assert unpack('I')==(0,);take(unpack('I')[0])
    outer=unpack('I')[0];end=pos+outer;length=unpack('I')[0];info_end=pos+length
    assert unpack('h')==(4,);layouts=[];rects=[]
    for index in range(4):
        t,l,b,r,n=unpack('iiiiH');assert n==(3 if rgb_only_base and index==3 else 4);rects.append((l,t,r-l,b-t))
        layout=[unpack('hI') for _ in range(n)]
        assert [k for k,_ in layout]==([0,1,2] if n==3 else [0,1,2,-1])
        layouts.append(layout)
        assert take(12)[10]==(2 if 3-index in hidden else 0);take(unpack('I')[0])
    codes=[]
    for layout in layouts:
        for _,n in layout:
            code=unpack('H')[0];codes.append(code);take(n-2)
    assert 0<=info_end-pos<=1 and not any(take(info_end-pos))
    assert unpack('I')==(0,) and pos==end
    return rects,codes,unpack('H')[0]


def exact_pixels(media,layers,*,op=OPS,hidden=()):
    from qa.test_psb_720_crop import png
    import psd_icc
    ids=[];assert len(layers)==4
    labels=EDIT_NAMES if op==EDIT else NAMES
    titles=EDIT_ASSET_NAMES if op==EDIT else ASSET_NAMES
    for i,(row,name,title,opacity,box,raw) in enumerate(zip(layers,labels,titles,op,bounds(W,H),pixels(W,H),strict=True)):
        assert (row['name'],row['opacity'],row['visible'])==(name,opacity/255,i not in hidden)
        assert row['psdRaster']=={'bounds':list(box),'ordinaryExact':True}
        a=row['asset'];aid=a['id'];assert ID.fullmatch(aid);ids.append(aid)
        assert a['type']=='image' and a['hasAudio'] is False and (a['width'],a['height'])==(W,H)
        assert a['name']==title and a['url']=='/media/'+aid and not ({'previewFilename','previewUrl'}&a.keys())
        meta=json.loads((media/(aid+'.json')).read_text())
        assert meta['filename']==aid+'.png' and meta['id']==aid and meta['type']=='image' and meta['name']==title
        dims,rgba,icc=png(media/(aid+'.png'))
        assert dims==(W,H) and rgba==expanded(W,H,box,raw) and icc==psd_icc.srgb()
    assert len(set(ids))==4
    return ids


def project(pid,layers=None,op=OPS,hidden=()):
    tracks=[dict(id='empty',type='visual',name='Empty',muted=False)];clips=[];assets=[]
    for i,row in enumerate(layers or []):
        aid=row['asset']['id'];assets.append(dict(id=aid));tid=f'layer-{i}'
        tracks.append(dict(id=tid,type='visual',name=(EDIT_NAMES if op==EDIT else NAMES)[i],muted=i in hidden,
            psdRaster={'bounds':list(row['psdRaster']['bounds']),'ordinaryExact':True}))
        clips.append(dict(id=f'clip-{i}',kind='image',trackId=tid,assetId=aid,start=0,sourceIn=0,duration=4,x=.5,y=.5,scale=1,opacity=op[i]/255))
    return dict(version=1,id=pid,name='Owned ordinary exact PSD',width=W,height=H,fps=30,tracks=tracks,assets=assets,clips=clips)


def exact_graph(actual,layers,op=OPS,hidden=()):
    expected=project(actual['id'],layers,op,hidden)
    assert (actual['width'],actual['height'],actual['fps'])==(W,H,30)
    assert len(actual['tracks'])==5 and len(actual['clips'])==4 and len(actual['assets'])==4
    assert [a['id'] for a in actual['assets']]==[a['id'] for a in expected['assets']]
    for got,want in zip(actual['tracks'],expected['tracks'],strict=True):
        assert all(got.get(k)==v for k,v in want.items())
    for got,want in zip(actual['clips'],expected['clips'],strict=True):
        assert all(got.get(k)==v for k,v in want.items())
    return [c['opacity'] for c in actual['clips']]


def exact_export(raw,*,w=W,h=H,op=OPS,hidden=()):
    import psd_icc
    f=memoryview(raw);pos=0
    def take(n):
        nonlocal pos
        assert type(n)is int and 0<=n<=len(f)-pos
        value=f[pos:pos+n];pos+=n;return value
    def unpack(fmt):return struct.unpack('>'+fmt,take(struct.calcsize('>'+fmt)))
    def sized():return bytes(take(unpack('I')[0]))
    assert unpack('4sH6sHIIHH')==(b'8BPS',1,bytes(6),3,h,w,8,3)
    assert unpack('I')==(0,) and sized()==psd_icc.resource_bytes(psd_icc.srgb())
    outer=unpack('I')[0];end=pos+outer;info=unpack('I')[0];info_end=pos+info
    assert unpack('h')==(4,);rects=bounds(w,h);planes=pixels(w,h)
    for i in range(3,-1,-1):
        l,t,sw,sh=rects[i]
        assert unpack('iiiiH')==(t,l,t+sh,l+sw,4)
        assert [unpack('hI') for _ in range(4)]==[(k,sw*sh+2) for k in (0,1,2,-1)]
        assert unpack('4s4sBBBB')==(b'8BIM',b'norm',op[i],0,2 if i in hidden else 0,0)
        extra=memoryview(sized());assert extra[:8]==bytes(8)
        offset=8;size=extra[offset];offset+=1
        name=bytes(extra[offset:offset+size]).decode('mac_roman');offset+=size;offset+=(-(size+1))%4
        if offset<len(extra):
            sig,key,size=struct.unpack_from('>4s4sI',extra,offset);offset+=12
            assert sig==b'8BIM' and key==b'luni'
            value=bytes(extra[offset:offset+size]);offset+=size+size%2
            count=struct.unpack_from('>I',value)[0];assert count*2==len(value)-4
            name=value[4:].decode('utf-16-be')
        assert offset==len(extra) and name==(EDIT_NAMES if op==EDIT else NAMES)[i]
    for i in range(3,-1,-1):
        _,_,sw,sh=rects[i]
        for k in range(4):
            assert unpack('H')==(0,) and bytes(take(sw*sh))==planes[i][k::4]
    assert 0<=info_end-pos<=1 and not any(take(info_end-pos))
    assert unpack('I')==(0,) and pos==end and unpack('H')==(0,)
    expected=merged(w,h,op,hidden)
    assert bytes(take(3*w*h))==b''.join(expected[k::4] for k in range(3)) and pos==len(f)
    return len(raw)


def rgb_preview(api,data,saved,*,w=W,h=H):
    route='/api/psd/ordinary-exact';mixed=None;pins=set()
    for mode in RGB_MODES:
        body=build(w,h,mode=mode,rgb_only_base=True)
        rects,codes,comp=inspect_input(body,rgb_only_base=True)
        assert rects==list(reversed(bounds(w,h))) and len(codes)==15
        assert set(codes)==({'raw':{0},'rle':{1},'mixed':{0,1}}[mode]) and comp==(0 if mode=='raw' else 1)
        pin=digest(body);assert pin not in pins;pins.add(pin)
        report=api.post(route,body,409)
        assert report['report']['issues']==[dict(code='ordinary_exact_ready',level='notice')]
        assert report['digest']==pin and inventory(data)==saved
        if mode=='mixed':mixed=body
    assert len(pins)==3 and mixed is not None
    return mixed


def rgb_refusals(api,data,saved,*,w=W,h=H):
    route='/api/psd/ordinary-exact'
    for case in RGB_CASES:
        malformed=build(w,h,rgb_only_base=True,invalid=case)
        pin=digest(malformed)
        for approval in (None,pin):
            denied=api.post(route,malformed,422,digest=approval)
            assert denied['report']['issues']==[dict(code='ordinary_exact_block',level='block')]
            assert not set(denied)&{'digest','asset','layers'}
            assert inventory(data)==saved and digest(malformed)==pin
    return len(RGB_CASES)


def exact_roundtrip(api,data,saved,body,prior_ids,*,stage_reexport=False):
    route='/api/psd/ordinary-exact';out='/api/psd/export-ordinary-exact';pid='e'*32
    pin=digest(body)
    r=api.post(route,body,201,digest=pin);assert r['mode']=='ordinary-exact'
    layers=r['layers'];ids=exact_pixels(data/'media',layers)
    assert set(ids).isdisjoint(prior_ids)
    registered=inventory(data)
    assert set(registered)==set(saved)|{'media/'+aid+ext for aid in ids for ext in ('.png','.json')}
    assert all(registered[k]==v for k,v in saved.items())
    p=project(pid,layers);api.post('/api/save',p);snap=inventory(data)
    assert set(snap)==set(registered)|{'projects/'+pid+'.cutstudio.json'}
    assert all(snap[k]==v for k,v in registered.items())
    reopened=api.get('/api/project/'+pid)['project']
    assert exact_graph(reopened,layers)==exact_graph(p,layers) and inventory(data)==snap
    if stage_reexport:stage('reexport')
    exported=api.post(out,dict(project=reopened,frame=1))
    # Independent oracle requires explicit 4-channel original source
    # planes, alpha255 base, full merged RGB, and standard RAW output.
    assert exact_export(exported)>0 and inspect_input(exported)[1:]==([0]*16,0) and inventory(data)==snap
    report=api.post(route,exported,409);assert report['digest']==digest(exported) and inventory(data)==snap
    r2=api.post(route,exported,201,digest=digest(exported));assert r2['mode']=='ordinary-exact'
    ids2=exact_pixels(data/'media',r2['layers']);assert set(ids2).isdisjoint(set(ids)|set(prior_ids))
    final=inventory(data)
    assert set(final)==set(snap)|{'media/'+aid+ext for aid in ids2 for ext in ('.png','.json')}
    assert all(final[k]==v for k,v in snap.items()) and digest(body)==pin
    return final


def zip_preview(api,data,saved,*,w=W,h=H):
    route='/api/psd/ordinary-exact';mixed=None;pins=set()
    for mode in ZIP_MODES:
        body=build(w,h,mode=mode)
        rects,codes,comp=inspect_input(body)
        assert rects==list(reversed(bounds(w,h))) and len(codes)==16
        assert set(codes)==({'zip':{2},'zip-prediction':{3},'zip-mixed':{0,1,2,3}}[mode])
        assert comp==(2 if mode=='zip' else 3)
        pin=digest(body);assert pin not in pins;pins.add(pin)
        report=api.post(route,body,409)
        assert report['report']['issues']==[dict(code='ordinary_exact_ready',level='notice')]
        assert report['digest']==pin and inventory(data)==saved
        if mode=='zip-mixed':mixed=body
    assert len(pins)==3 and mixed is not None
    return mixed


def zip_refusals(api,data,saved,*,w=W,h=H):
    route='/api/psd/ordinary-exact'
    for case in ZIP_CASES:
        malformed=build(w,h,mode='zip-mixed',invalid=case)
        pin=digest(malformed)
        for approval in (None,pin):
            denied=api.post(route,malformed,422,digest=approval)
            assert denied['report']['issues']==[dict(code='ordinary_exact_block',level='block')]
            assert not set(denied)&{'digest','asset','layers'}
            assert inventory(data)==saved and digest(malformed)==pin
    return len(ZIP_CASES)


def zip_fixture(directory):
    owned('--zip-fixture',directory)
    from seatbelt_loopback_child import loopback_ok,reserved_denied
    from qa.guarded_psd_ordinary_exact_http import ZIP_EXPECTED
    stage('policy');loopback_ok();reserved_denied()
    subprocess.run([sys.executable,'-I','-B',str(HERE/'seatbelt_loopback_child.py'),'--child'],
                   check=True,timeout=4,stdin=subprocess.DEVNULL)
    # Separate fresh data tree under the exact existing owned root; no
    # previously generated files need deletion, no inventory cap is raised.
    body=build(mode='zip-mixed');pin=digest(body)
    source=directory/'source.psd';source.write_bytes(body)
    data=directory/'data';data.mkdir(mode=0o700)
    stage('server')
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True
        api.post('/api/save',project('a'*32));initial=inventory(data)
        stage('preview')
        assert zip_preview(api,data,initial)==body
        assert api.post('/api/psd/ordinary-exact',body,422,digest='0'*64)['report']['issues'][0]['level']=='block'
        assert inventory(data)==initial
        stage('native')
        # Exact prior generic independent PNG/graph/RAW binary oracle:
        # registration, save/reopen, canonical export and reimport.
        # All four codes occur in this input and merged prediction is 3.
        saved=exact_roundtrip(api,data,initial,body,[],stage_reexport=True)
        assert inventory(data)==saved
        stage('refusals')
        assert zip_refusals(api,data,saved)==ZIP_EXPECTED['zipMalformedRefused']
        assert all(saved[k]==v for k,v in initial.items())
        assert source.read_bytes()==body and digest(source.read_bytes())==pin
        assert inventory(data)==saved
    stage('cleanup');stage('accepted')
    print('PSD_ORDINARY_EXACT HTTP proof: '+json.dumps(ZIP_EXPECTED,sort_keys=True),flush=True)


HIDDEN_CASES=(((),None),((0,),None),((1,2),None),((2,),'badMerged'),
              ((2,),'hiddenConcealed'),((2,),'hiddenFlag'))


def hidden_refusals(api,data,saved,*,w=W,h=H):
    route='/api/psd/ordinary-exact'
    for layers,bad in HIDDEN_CASES:
        malformed=build(w,h,hidden=layers,invalid=bad);pin=digest(malformed)
        for approval in (None,pin):
            denied=api.post(route,malformed,422,digest=approval,include_hidden=True)
            assert denied['report']['issues']==[dict(code='ordinary_exact_block',level='block')]
            assert not set(denied)&{'digest','asset','layers'}
            assert inventory(data)==saved and digest(malformed)==pin
    return len(HIDDEN_CASES)


def hidden_fixture(directory):
    owned('--hidden-fixture',directory)
    from seatbelt_loopback_child import loopback_ok,reserved_denied
    from qa.guarded_psd_ordinary_exact_http import HIDDEN_EXPECTED
    stage('policy');loopback_ok();reserved_denied()
    subprocess.run([sys.executable,'-I','-B',str(HERE/'seatbelt_loopback_child.py'),'--child'],
                   check=True,timeout=4,stdin=subprocess.DEVNULL)
    hidden=(2,);route='/api/psd/ordinary-exact';out='/api/psd/export-ordinary-exact';created='b'*32;shown='c'*32
    body=build(hidden=hidden);pin=digest(body)
    assert inspect_input(body,hidden=hidden)[1:]==([int((i+j)%2==0) for i in range(3,-1,-1) for j in range(4)],1)
    source=directory/'source.psd';source.write_bytes(body)
    data=directory/'data';data.mkdir(mode=0o700)
    stage('server')
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True
        api.post('/api/save',project('a'*32));initial=inventory(data)
        stage('preview')
        for approval in (None,pin):
            assert api.post(route,body,422,digest=approval)['report']['issues'][0]['level']=='block'
            assert inventory(data)==initial
        pre=api.post(route,body,409,include_hidden=True)
        assert pre['digest']==pin and pre['report']['issues']==[dict(code='ordinary_hidden_exact_ready',level='notice')]
        assert inventory(data)==initial
        assert api.post(route,body,422,digest='0'*64,include_hidden=True)['report']['issues'][0]['level']=='block'
        assert inventory(data)==initial
        stage('native')
        r=api.post(route,body,201,digest=pin,include_hidden=True);assert r['mode']=='ordinary-exact'
        layers=r['layers'];ids=exact_pixels(data/'media',layers,hidden=hidden)
        registered=inventory(data)
        assert set(registered)==set(initial)|{'media/'+aid+ext for aid in ids for ext in ('.png','.json')}
        assert all(registered[k]==v for k,v in initial.items())
        p=project(created,layers,hidden=hidden);api.post('/api/save',p);snap=inventory(data)
        assert set(snap)==set(registered)|{'projects/'+created+'.cutstudio.json'}
        assert all(snap[k]==v for k,v in registered.items())
        reopened=api.get('/api/project/'+created)['project']
        assert exact_graph(reopened,layers,hidden=hidden)==exact_graph(p,layers,hidden=hidden) and inventory(data)==snap
        stage('reexport')
        for extra in ({},{'includeHidden':False},{'includeHidden':1}):
            assert api.post(out,dict(project=reopened,frame=1)|extra,400)['error'] and inventory(data)==snap
        exported=api.post(out,dict(project=reopened,frame=1,includeHidden=True))
        assert exact_export(exported,hidden=hidden)>0 and inspect_input(exported,hidden=hidden)[1:]==([0]*16,0)
        assert inventory(data)==snap
        for approval in (None,digest(exported)):
            assert api.post(route,exported,422,digest=approval)['report']['issues'][0]['level']=='block'
            assert inventory(data)==snap
        assert api.post(route,exported,409,include_hidden=True)['digest']==digest(exported)
        assert inventory(data)==snap
        r2=api.post(route,exported,201,digest=digest(exported),include_hidden=True)
        assert r2['mode']=='ordinary-exact';ids2=exact_pixels(data/'media',r2['layers'],hidden=hidden)
        assert set(ids).isdisjoint(ids2)
        next_snap=inventory(data)
        assert set(next_snap)==set(snap)|{'media/'+aid+ext for aid in ids2 for ext in ('.png','.json')}
        assert all(next_snap[k]==v for k,v in snap.items())
        # Open the same registered sources with visibility restored, save
        # under another owned project, and prove the default route returns
        # every source plane plus the different all-visible merged RGB.
        show=project(shown,layers);api.post('/api/save',show);saved=inventory(data)
        assert set(saved)==set(next_snap)|{'projects/'+shown+'.cutstudio.json'}
        assert all(saved[k]==v for k,v in next_snap.items())
        show_reopened=api.get('/api/project/'+shown)['project']
        assert exact_graph(show_reopened,layers)==exact_graph(show,layers) and inventory(data)==saved
        assert api.post(out,dict(project=show_reopened,frame=1,includeHidden=True),400)['error']
        assert inventory(data)==saved
        visible=api.post(out,dict(project=show_reopened,frame=1))
        assert exact_export(visible)>0 and inspect_input(visible)[1:]==([0]*16,0) and visible!=exported
        assert inventory(data)==saved
        stage('refusals')
        assert hidden_refusals(api,data,saved)==HIDDEN_EXPECTED['hiddenMalformedRefused']
        assert all(saved[k]==v for k,v in initial.items())
        assert exact_pixels(data/'media',layers,hidden=hidden)==ids
        assert source.read_bytes()==body and digest(source.read_bytes())==pin and inventory(data)==saved
    stage('cleanup');stage('accepted')
    print('PSD_ORDINARY_EXACT HTTP proof: '+json.dumps(HIDDEN_EXPECTED,sort_keys=True),flush=True)


def fixture(directory):
    owned('--fixture',directory)
    from seatbelt_loopback_child import loopback_ok,reserved_denied
    from qa.guarded_psd_ordinary_exact_http import EXPECTED
    stage('policy');loopback_ok();reserved_denied()
    subprocess.run([sys.executable,'-I','-B',str(HERE/'seatbelt_loopback_child.py'),'--child'],
                   check=True,timeout=4,stdin=subprocess.DEVNULL)
    body=build();changed=build(changed=True)
    assert body!=changed and max(len(body),len(changed))<=PSD_CAP
    rects,codes,comp=inspect_input(body)
    assert rects==list(reversed(bounds(W,H))) and set(codes)=={0,1} and comp==1
    source=directory/'source.psd';source.write_bytes(body);sha=digest(body)
    data=directory/'data';data.mkdir(mode=0o700);route='/api/psd/ordinary-exact';out='/api/psd/export-ordinary-exact'
    prior='a'*32;created='b'*32;edited='c'*32
    stage('server')
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True
        api.post('/api/save',project(prior));initial=inventory(data)
        stage('preview')
        report=api.post(route,body,409)
        assert report['report']['issues']==[dict(code='ordinary_exact_ready',level='notice')]
        assert report['digest']==sha and inventory(data)==initial
        assert api.post(route,changed,422,digest=sha)['report']['issues'][0]['level']=='block' and inventory(data)==initial
        rgb_body=rgb_preview(api,data,initial)
        stage('native')
        r=api.post(route,body,201,digest=sha);assert r['mode']=='ordinary-exact'
        layers=r['layers'];ids=exact_pixels(data/'media',layers);registered=inventory(data)
        assert set(registered)==set(initial)|{'media/'+aid+ext for aid in ids for ext in ('.png','.json')}
        assert all(registered[k]==v for k,v in initial.items())
        for pid,op in ((created,OPS),(edited,EDIT)):
            p=project(pid,layers,op);api.post('/api/save',p);snap=inventory(data)
            assert exact_graph(api.get('/api/project/'+pid)['project'],layers,op)==exact_graph(p,layers,op)
            assert inventory(data)==snap
        assert set(snap)==set(registered)|{'projects/'+pid+'.cutstudio.json' for pid in (created,edited)}
        assert all(snap[k]==v for k,v in registered.items())
        stage('reexport')
        for pid,op in ((created,OPS),(edited,EDIT)):
            p=api.get('/api/project/'+pid)['project'];exported=api.post(out,dict(project=p,frame=1))
            assert exact_export(exported,op=op)>0 and inventory(data)==snap
            report=api.post(route,exported,409);assert report['digest']==digest(exported) and inventory(data)==snap
        r2=api.post(route,exported,201,digest=digest(exported));assert r2['mode']=='ordinary-exact'
        ids2=exact_pixels(data/'media',r2['layers'],op=EDIT);assert set(ids).isdisjoint(ids2)
        saved=inventory(data);assert set(saved)==set(snap)|{'media/'+aid+ext for aid in ids2 for ext in ('.png','.json')}
        assert all(saved[k]==v for k,v in snap.items())
        saved=exact_roundtrip(api,data,saved,rgb_body,[*ids,*ids2])
        stage('refusals')
        assert rgb_refusals(api,data,saved)==EXPECTED['rgbOnlyBaseMalformedRefused']
        for case in CASES:
            denied=api.post(route,build(invalid=case),422)
            assert denied['report']['issues'][0]['level']=='block' and inventory(data)==saved
        for case in ('alias','crop','opacity','rotation','legacy'):
            p=project(created,layers)
            if case=='alias':p['clips'][2]['assetId']=p['clips'][1]['assetId']
            elif case=='crop':p['tracks'][3]['psdRaster']['bounds'][2]-=2
            elif case=='opacity':p['clips'][3]['opacity']=1
            elif case=='rotation':p['clips'][2]['rotation']=3
            denied=api.post('/api/psd/export-folders' if case=='legacy' else out,dict(project=p,frame=1),400)
            assert denied['error'] and inventory(data)==saved
        # Invalid label edits must not be normalized to some other name.
        invalid_label=project(created,layers);invalid_label['tracks'][1]['name']=' leading'
        denied=api.post('/api/save',invalid_label,400)
        assert denied['error'] and inventory(data)==saved
        assert exact_pixels(data/'media',layers)==ids
        assert source.read_bytes()==body and digest(source.read_bytes())==sha and inventory(data)==saved
    stage('cleanup');stage('accepted')
    print('PSD_ORDINARY_EXACT HTTP proof: '+json.dumps(EXPECTED,sort_keys=True),flush=True)


if __name__=='__main__':
    assert len(sys.argv)==3
    mode,directory=sys.argv[1],Path(sys.argv[2])
    if mode=='--fixture':fixture(directory)
    elif mode=='--zip-fixture':zip_fixture(directory)
    elif mode=='--hidden-fixture':hidden_fixture(directory)
    elif mode=='--serve':serve(directory)
    else:raise SystemExit(1)
