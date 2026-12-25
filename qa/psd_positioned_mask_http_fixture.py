"""Explicit owned PSD_POSITIONED_MASK native HTTP fixture; no browser or SDK process."""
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

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
OPT='CUT_STUDIO_QA_GUARDED_PSD_POSITIONED_MASK_HTTP'
FF='/opt/homebrew/bin/ffmpeg'
ID=re.compile(r'[0-9a-f]{32}')
CAP=2*1024*1024
PSD_CAP=12*1024*1024


def stage(name):
    print('PSD_POSITIONED_MASK HTTP stage: '+name,flush=True)


def owned(mode,directory):
    assert mode in ('--fixture','--compressed-fixture','--serve')
    assert ROOT.parent==Path('/private/tmp') and ROOT==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('psd-positioned-mask-http-owned-')
    s=directory.stat(follow_symlinks=False)
    assert stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700
    assert all(os.environ.get(k)==str(directory) for k in ('TMPDIR','TMP','TEMP'))
    assert Path(os.environ['HOME'])==directory/'home'
    assert Path(sys.executable).resolve(strict=True)==Path('/opt/homebrew/bin/python3').resolve(strict=True)
    if mode in ('--fixture','--compressed-fixture'):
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
        print('PSD_POSITIONED_MASK HTTP ready: '+str(app.server_port),flush=True)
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
            m=re.fullmatch(rb'PSD_POSITIONED_MASK HTTP ready: ([0-9]{1,5})\n',line);assert m
            yield Api(int(m.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2)
                    raise RuntimeError('PSD_POSITIONED_MASK server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):
        assert type(port) is int and 1024<port<=65535 and port!=8768
        self.port=port

    def call(self,method,route,status,body=None,*,digest=None,capacity=2):
        headers={'X-Cut-Studio':'local'}
        assert route in ('/api/health','/api/save','/api/psd/positioned-mask','/api/psd/export-positioned-mask','/api/psd/export-raster-mask') or re.fullmatch(r'/api/project/[0-9a-f]{32}',route)
        assert method in ('GET','POST')
        if method=='POST':
            if route=='/api/psd/positioned-mask':
                assert type(body)is bytes and 0<len(body)<=PSD_CAP
                assert type(capacity)is int and 1<=capacity<=16
                headers.update({'Content-Type':'application/octet-stream','X-PSD-Max-Layers':str(capacity),
                    'X-PSD-Project-Width':'1280','X-PSD-Project-Height':'720'})
                if digest is not None:
                    assert re.fullmatch(r'[0-9a-f]{64}',digest)
                    headers.update({'X-PSD-Confirm-Loss':'1','X-PSD-Positioned-Mask-Digest':digest})
            elif route in ('/api/psd/export-positioned-mask','/api/psd/export-raster-mask'):
                if route=='/api/psd/export-raster-mask':assert status==400
                assert type(body)is dict and digest is None
                body=json.dumps(body,separators=(',',':')).encode()
                headers['Content-Type']='application/json'
            else:
                assert route=='/api/save' and digest is None
                body=json.dumps(body,separators=(',',':')).encode()
                headers['Content-Type']='application/json'
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=12)) as c:
            c.request(method,route,body=body,headers=headers)
            with c.getresponse() as resp:
                binary=route=='/api/psd/export-positioned-mask' and status==200
                limit=PSD_CAP if binary else CAP
                data=resp.read(limit+1);assert len(data)<=limit
                if resp.status!=status:
                    kind='save' if route=='/api/save' else ('export' if route in ('/api/psd/export-positioned-mask','/api/psd/export-raster-mask') else ('other' if route!='/api/psd/positioned-mask' else ('preview' if digest is None else 'import')))
                    print('PSD_POSITIONED_MASK HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':resp.status}),flush=True)
                    raise AssertionError('HTTP mismatch')
                if binary:
                    assert resp.getheader('Content-Type')=='image/vnd.adobe.photoshop'
                    assert int(resp.getheader('Content-Length','0'))==len(data)
                    assert resp.getheader('Content-Disposition')=='attachment; filename="cut-studio-positioned-mask.psd"'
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
OP=191
EDIT=155
NAME='Mask target'
LABELS=('.Background','Subject: 01','...')
EDIT_NAME='Mask / target.'
CASES=('wrongMerged','hiddenRgb','concealedAlpha','maskTrunc','default','flag','contradictory','negative','hidden')


def rect(w=W,h=H):return w//4,h//4,w//2,h//2


def tiled(fn,l,r):
    n=r-l
    if not n:return b''
    a=bytes(v for x in range(l,l+min(n,4)) for v in fn(x))
    return a*(n//4)+a[:(n%4)*len(fn(l))] if n>=4 else a


def samples(w,h,x,y,default,changed):
    l,t,sw,sh=rect(w,h)
    m=(0,87 if changed else 53,161,239)[(x+y)%4] if l<=x<l+sw and t<=y<t+sh else default
    base=(31+3*(x%4),129+7*(y%4),215-(x+y)%4,192 if x%2 else 255) if m else (0,0,0,0)
    return base,m


@lru_cache(maxsize=8)
def pixels(w,h,default,changed=False):
    l,t,sw,sh=rect(w,h);color=[];coverage=[];mask=[]
    for y in range(h):
        def b(x):return samples(w,h,x,y,default,changed)[0]
        def m(x):return (samples(w,h,x,y,default,changed)[1],)
        for a,z in ((0,l),(l,l+sw),(l+sw,w)):
            color.append(tiled(b,a,z));coverage.append(tiled(m,a,z))
        if t<=y<t+sh:mask.append(tiled(m,l,l+sw))
    return b''.join(color),b''.join(mask),b''.join(coverage)


@lru_cache(maxsize=8)
def merged(w,h,default,op=OP,changed=False):
    # Independent two-stage integer rounding expressed as floating ratios.
    l,t,sw,sh=rect(w,h);result=[]
    for y in range(h):
        def rgb(x):
            color,m=samples(w,h,x,y,default,changed)
            a=round(color[3]*m*op/65025)
            return tuple(round(v*a/255) for v in color[:3])
        result.append(b''.join(tiled(rgb,a,z) for a,z in ((0,l),(l,l+sw),(l+sw,w))))
    # Convert interleaved RGB rows to PSD planar order independently.
    packed=b''.join(result)
    return b''.join(packed[i::3] for i in range(3))


def section(data):return struct.pack('>I',len(data))+data


def build(w=W,h=H,*,default=255,op=OP,changed=False,invalid=None,label=NAME,compression=((0,0,0,0,0),0)):
    import psd_icc
    from qa.positioned_psd_wire import channels
    l,t,sw,sh=rect(w,h);base,mask,coverage=pixels(w,h,default,changed);rgb=merged(w,h,default,op,changed)
    if invalid=='wrongMerged':rgb=bytes([rgb[0]^1])+rgb[1:]
    if invalid=='hiddenRgb':
        i=coverage.index(0);base=base[:4*i]+b'\x01'+base[4*i+1:]
    if invalid=='concealedAlpha':
        i=coverage.index(0);base=base[:4*i+3]+b'\xff'+base[4*i+4:]
    planes,merged_wire=channels(base,mask,rgb,w,h,sw,sh,compression,invalid)
    if invalid=='maskTrunc':planes[-1]=planes[-1][:-1]
    mask_info=struct.pack('>iiiiBBH',t,l,t+sh,l+sw,128 if invalid=='default' else default,2 if invalid=='flag' else 0,0)
    name=label.encode('ascii');extra=section(mask_info)+bytes(4)+bytes([len(name)])+name+bytes((-(len(name)+1))%4)
    if invalid=='contradictory':
        label='Different';uni=label.encode('utf-16-be')
        extra+=b'8BIMluni'+section(struct.pack('>I',len(label))+uni)
    info=(struct.pack('>hiiiiH',-1 if invalid=='negative' else 1,0,0,h,w,5)+
        b''.join(struct.pack('>hI',k,len(p)) for k,p in zip((0,1,2,-1,-2),planes))+
        b'8BIMnorm'+bytes((op,0,2 if invalid=='hidden' else 0,0))+section(extra)+b''.join(planes))
    info+=bytes(len(info)%2)
    profile=psd_icc.srgb();icc=b'8BIM'+struct.pack('>HBBI',1039,0,0,len(profile))+profile+bytes(len(profile)%2)
    return (struct.pack('>4sH6sHIIHH',b'8BPS',1,bytes(6),3,h,w,8,3)+bytes(4)+section(icc)+
        section(section(info)+bytes(4))+merged_wire)


def input_codes(raw,w,h):
    # An independent framing check proves the accepted source really used
    # each declared compression mode, not a generator silently writing RAW.
    f=memoryview(raw);pos=0
    def take(n):
        nonlocal pos
        assert type(n)is int and 0<=n<=len(f)-pos
        value=f[pos:pos+n];pos+=n;return value
    def unpack(fmt):return struct.unpack('>'+fmt,take(struct.calcsize('>'+fmt)))
    assert unpack('4sH6sHIIHH')==(b'8BPS',1,bytes(6),3,h,w,8,3)
    assert unpack('I')==(0,);take(unpack('I')[0])
    outer=unpack('I')[0];end=pos+outer;length=unpack('I')[0];info_end=pos+length
    assert unpack('hiiiiH')==(1,0,0,h,w,5)
    layout=[unpack('hI') for _ in range(5)]
    assert [k for k,_ in layout]==[0,1,2,-1,-2] and all(n>=2 for _,n in layout)
    take(12);take(unpack('I')[0])
    codes=[]
    for _,n in layout:
        codes.append(unpack('H')[0]);take(n-2)
    assert 0<=info_end-pos<=1 and not any(take(info_end-pos))
    assert unpack('I')==(0,) and pos==end
    return tuple(codes),unpack('H')[0]


def exact_pixels(media,row,default,*,op=OP,changed=False,label=NAME):
    from qa.test_psb_720_crop import png
    import psd_icc
    base,_,coverage=pixels(W,H,default,changed)
    matte=bytes(x for m in coverage for x in (0,0,0,m))
    assert (row['name'],row['opacity'],row['visible'])==(label,op/255,True)
    assert row['psdMatteOrigin']=={'bounds':list(rect()),'positionedMaskDefault':default}
    ids=[]
    for asset,raw,suffix in ((row['asset'],base,''),(row['matteAsset'],matte,' matte')):
        aid=asset['id'];assert ID.fullmatch(aid);ids.append(aid)
        stem=re.sub(r'[/\\:]','_',label).strip(' .')[:76-len(suffix)].rstrip(' .') or 'Layer'
        assert asset['name']==stem+suffix+'.png' and len(asset['name'])<=80
        assert all(c.isprintable() and c not in '/\\:' for c in asset['name'])
        assert asset['type']=='image' and asset['hasAudio'] is False and (asset['width'],asset['height'])==(W,H)
        assert asset['url']=='/media/'+aid and not ({'previewFilename','previewUrl'}&asset.keys())
        meta=json.loads((media/(aid+'.json')).read_text())
        assert meta['filename']==aid+'.png' and meta['id']==aid and meta['type']=='image' and meta['name']==asset['name']
        dims,rgba,icc=png(media/(aid+'.png'))
        assert dims==(W,H) and rgba==raw and icc==psd_icc.srgb()
    assert len(set(ids))==2
    return ids


def project(pid,row=None,matte=None,op=OP,*,label=None):
    tracks=[];clips=[];assets=[]
    if row:
        base=row['asset']['id'];ma=(matte or row['matteAsset'])['id']
        assets=[dict(id=base),dict(id=ma)]
        origin=row['psdMatteOrigin']
        tracks=[dict(id='base',name=label if label is not None else row['name'],type='visual',muted=False),dict(id='matte',name='Matte',type='visual',muted=True,
            psdRaster={'bounds':list(origin['bounds']),'positionedMaskDefault':origin['positionedMaskDefault']})]
        clips=[dict(id=tid,kind='image',assetId=aid,trackId=tid,x=.5,y=.5,scale=1,opacity=op/255 if tid=='base' else 1,
                    start=0,duration=4,sourceIn=0) for tid,aid in zip(('base','matte'),(base,ma))]
        clips[0]['trackMatte']={'track':'matte','mode':'alpha'}
    else:tracks=[dict(id='empty',type='visual',name='Empty',muted=False)]
    return dict(version=1,id=pid,name='Owned positioned mask',width=W,height=H,fps=30,tracks=tracks,clips=clips,assets=assets)


def exact_graph(actual,row,matte=None,op=OP,*,label=None):
    expected=project(actual['id'],row,matte,op,label=label)
    assert (actual['width'],actual['height'],actual['fps'])==(W,H,30)
    assert len(actual['tracks'])==2 and len(actual['clips'])==2 and len(actual['assets'])==2
    assert [a['id'] for a in actual['assets']]==[a['id'] for a in expected['assets']]
    for got,want in zip(actual['tracks'],expected['tracks'],strict=True):assert all(got.get(k)==v for k,v in want.items())
    for got,want in zip(actual['clips'],expected['clips'],strict=True):assert all(got.get(k)==v for k,v in want.items())
    return actual['clips'][0]['opacity'],actual['tracks'][1]['psdRaster']


def exact_export(raw,*,w=W,h=H,default=255,changed=False,op=OP,label=NAME):
    # Independent wire structure parser, exact authored mask rect and alpha
    # plane, separate base pixels and opacity, complete merged RGB.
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
    outer=unpack('I')[0];end=pos+outer;length=unpack('I')[0];info_end=pos+length
    assert unpack('hiiiiH')==(1,0,0,h,w,5)
    l,t,sw,sh=rect(w,h);p=w*h
    assert [unpack('hI') for _ in range(5)]==[(k,(sw*sh if k==-2 else p)+2) for k in (0,1,2,-1,-2)]
    assert unpack('4s4sBBBB')==(b'8BIM',b'norm',op,0,0,0)
    extra=memoryview(sized())
    assert extra[:28]==struct.pack('>IiiiiBBH',20,t,l,t+sh,l+sw,default,0,0)+bytes(4)
    a=28;n=extra[a];a+=1;name=bytes(extra[a:a+n]).decode('mac_roman');a+=n;a+=(-(n+1))%4
    if a<len(extra):
        sig,key,size=struct.unpack_from('>4s4sI',extra,a);a+=12
        assert sig==b'8BIM' and key==b'luni'
        value=bytes(extra[a:a+size]);a+=size+size%2
        count=struct.unpack_from('>I',value)[0];assert count*2==len(value)-4
        assert value[4:].decode('utf-16-be')==name
    assert a==len(extra) and name==label
    base,mask,_=pixels(w,h,default,changed)
    for k in range(4):assert unpack('H')==(0,) and bytes(take(p))==base[k::4]
    assert unpack('H')==(0,) and bytes(take(sw*sh))==mask
    assert 0<=info_end-pos<=1 and not any(take(info_end-pos))
    assert unpack('I')==(0,) and pos==end and unpack('H')==(0,)
    assert bytes(take(3*p))==merged(w,h,default,op,changed) and pos==len(f)
    return len(raw)


def fixture(directory,*,compressed=False):
    owned('--compressed-fixture' if compressed else '--fixture',directory)
    from seatbelt_loopback_child import loopback_ok,reserved_denied
    from qa.guarded_psd_positioned_mask_http import EXPECTED,COMPRESSED_EXPECTED
    from qa.positioned_psd_wire import RAW,PROFILES,COMPRESSED_CASES
    stage('policy');loopback_ok();reserved_denied()
    subprocess.run([sys.executable,'-I','-B',str(HERE/'seatbelt_loopback_child.py'),'--child'],
                   check=True,timeout=4,stdin=subprocess.DEVNULL)
    specs=((0,False),(255,False),(255,True));sources=[]
    for i,(default,changed) in enumerate(specs):
        compression=PROFILES[i] if compressed else RAW
        raw=build(default=default,changed=changed,label=LABELS[i],compression=compression)
        assert input_codes(raw,W,H)==compression
        path=directory/f'source-{i}.psd';path.write_bytes(raw)
        sources.append((raw,path,digest(raw)))
    if compressed:
        declared=[input_codes(raw,W,H) for raw,_,_ in sources]
        assert {k for codes,_ in declared for k in codes}=={0,1,2,3}
        assert {codes[-1] for codes,_ in declared}=={1,2,3}=={code for _,code in declared}
    assert len({s[2] for s in sources})==3
    data=directory/'data';data.mkdir(mode=0o700);route='/api/psd/positioned-mask';out='/api/psd/export-positioned-mask'
    prior='a'*32;created0='b'*32;created255='c'*32;edited='d'*32
    stage('server')
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True
        api.post('/api/save',project(prior));initial=inventory(data)
        stage('preview')
        for raw,_,sha in sources:
            report=api.post(route,raw,409)
            assert report['report']['issues']==[dict(code='positioned_mask_ready',level='notice')]
            assert report['digest']==sha and inventory(data)==initial
        assert api.post(route,sources[2][0],422,digest=sources[1][2])['report']['issues'][0]['level']=='block'
        assert inventory(data)==initial
        stage('native')
        ids=[];rows=[]
        for (raw,_,sha),(d,changed),label in zip(sources,specs,LABELS,strict=True):
            r=api.post(route,raw,201,digest=sha);assert r['mode']=='positioned-mask'
            row=r['layers'][0];rows.append(row);ids.extend(exact_pixels(data/'media',row,d,changed=changed,label=label))
        assert len(set(ids))==6;registered=inventory(data)
        assert set(registered)==set(initial)|{'media/'+aid+ext for aid in ids for ext in ('.png','.json')}
        assert all(registered[k]==v for k,v in initial.items())
        jobs=((created0,rows[0],None,0,False,OP,LABELS[0]),(created255,rows[1],None,255,False,OP,LABELS[1]),
              (edited,rows[1],rows[2]['matteAsset'],255,True,EDIT,EDIT_NAME))
        for pid,row,matte,d,changed,op,label in jobs:
            p=project(pid,row,matte,op,label=label);api.post('/api/save',p);snap=inventory(data)
            assert exact_graph(api.get('/api/project/'+pid)['project'],row,matte,op,label=label)==exact_graph(p,row,matte,op,label=label)
            assert inventory(data)==snap
        assert set(snap)==set(registered)|{'projects/'+pid+'.cutstudio.json' for pid,*_ in jobs}
        assert all(snap[k]==v for k,v in registered.items())
        stage('reexport')
        for pid,row,matte,d,changed,op,label in jobs:
            p=api.get('/api/project/'+pid)['project'];exported=api.post(out,dict(project=p,frame=1))
            assert exact_export(exported,default=d,changed=changed,op=op,label=label)>0 and inventory(data)==snap
            rpt=api.post(route,exported,409);assert rpt['digest']==digest(exported) and inventory(data)==snap
        r=api.post(route,exported,201,digest=digest(exported));assert r['mode']=='positioned-mask'
        ids2=exact_pixels(data/'media',r['layers'][0],255,op=EDIT,changed=True,label=EDIT_NAME);assert set(ids2).isdisjoint(ids)
        saved=inventory(data);assert set(saved)==set(snap)|{'media/'+aid+ext for aid in ids2 for ext in ('.png','.json')}
        assert all(saved[k]==v for k,v in snap.items())
        stage('refusals')
        for case in CASES:
            bad=build(invalid=case,compression=PROFILES[1] if compressed else RAW)
            denied=api.post(route,bad,422)
            assert denied['report']['issues'][0]['level']=='block' and inventory(data)==saved
            if compressed:
                denied=api.post(route,bad,422,digest=digest(bad))
                assert denied['report']['issues'][0]['level']=='block' and inventory(data)==saved
        if compressed:
            for case in COMPRESSED_CASES:
                bad=build(invalid=case)
                for confirmation in (None,digest(bad)):
                    denied=api.post(route,bad,422,digest=confirmation)
                    assert denied['report']['issues'][0]['level']=='block' and inventory(data)==saved
        for case in ('alias','crop','outsideDefault','opacity','shortSpan','rawLabel','rawControl','legacy'):
            p=project(created255,rows[1])
            if case=='alias':p['clips'][1]['assetId']=p['clips'][0]['assetId']
            elif case=='crop':p['tracks'][1]['psdRaster']['bounds'][2]-=1
            elif case=='outsideDefault':p['tracks'][1]['psdRaster']['positionedMaskDefault']=0
            elif case=='opacity':p['clips'][0]['opacity']=.5
            elif case=='shortSpan':p['clips'][1]['duration']=1
            elif case=='rawLabel':p['tracks'][0]['name']=' Mask target '
            elif case=='rawControl':p['tracks'][0]['name']='Mask\x00target'
            denied=api.post('/api/psd/export-raster-mask' if case=='legacy' else out,dict(project=p,frame=1),400)
            assert denied['error'] and inventory(data)==saved
        for data_bytes,path,sha in sources:assert path.read_bytes()==data_bytes and digest(data_bytes)==sha
        for row,(d,changed),label in zip(rows,specs,LABELS):exact_pixels(data/'media',row,d,changed=changed,label=label)
        assert inventory(data)==saved
    stage('cleanup');stage('accepted')
    print('PSD_POSITIONED_MASK HTTP proof: '+json.dumps(COMPRESSED_EXPECTED if compressed else EXPECTED,sort_keys=True),flush=True)


if __name__=='__main__':
    assert len(sys.argv)==3
    mode,directory=sys.argv[1],Path(sys.argv[2])
    if mode=='--fixture':fixture(directory)
    elif mode=='--compressed-fixture':fixture(directory,compressed=True)
    elif mode=='--serve':serve(directory)
    else:raise SystemExit(1)
