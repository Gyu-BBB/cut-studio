"""Explicit owned PSD_NORMAL_MATTE native HTTP fixture; no browser or SDK process."""
import contextlib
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
OPT='CUT_STUDIO_QA_GUARDED_PSD_NORMAL_MATTE_HTTP'
FF='/opt/homebrew/bin/ffmpeg'
ID=re.compile(r'[0-9a-f]{32}')
CAP=2*1024*1024
PSD_CAP=12*1024*1024


def stage(name):
    print('PSD_NORMAL_MATTE HTTP stage: '+name,flush=True)


def owned(mode,directory):
    assert mode in ('--fixture','--serve')
    assert ROOT.parent==Path('/private/tmp') and ROOT==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('psd-normal-matte-http-owned-')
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
        print('PSD_NORMAL_MATTE HTTP ready: '+str(app.server_port),flush=True)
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
            m=re.fullmatch(rb'PSD_NORMAL_MATTE HTTP ready: ([0-9]{1,5})\n',line);assert m
            yield Api(int(m.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2)
                    raise RuntimeError('PSD_NORMAL_MATTE server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):
        assert type(port) is int and 1024<port<=65535 and port!=8768
        self.port=port

    def call(self,method,route,status,body=None,*,digest=None,capacity=3):
        headers={'X-Cut-Studio':'local'}
        assert route in ('/api/health','/api/save','/api/psd/normal-matte','/api/psd/export-normal-matte') or re.fullmatch(r'/api/project/[0-9a-f]{32}',route)
        assert method in ('GET','POST')
        if method=='POST':
            if route=='/api/psd/normal-matte':
                assert type(body)is bytes and 0<len(body)<=PSD_CAP
                assert type(capacity)is int and 1<=capacity<=16
                headers.update({'Content-Type':'application/octet-stream','X-PSD-Max-Layers':str(capacity),
                    'X-PSD-Project-Width':'1280','X-PSD-Project-Height':'720'})
                if digest is not None:
                    assert re.fullmatch(r'[0-9a-f]{64}',digest)
                    headers.update({'X-PSD-Confirm-Loss':'1','X-PSD-Normal-Matte-Digest':digest})
            elif route=='/api/psd/export-normal-matte':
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
                binary=route=='/api/psd/export-normal-matte' and status==200
                limit=PSD_CAP if binary else CAP
                data=resp.read(limit+1);assert len(data)<=limit
                if resp.status!=status:
                    kind='save' if route=='/api/save' else ('export' if route=='/api/psd/export-normal-matte' else ('other' if route!='/api/psd/normal-matte' else ('preview' if digest is None else 'import')))
                    print('PSD_NORMAL_MATTE HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':resp.status}),flush=True)
                    raise AssertionError('HTTP mismatch')
                if binary:
                    assert resp.getheader('Content-Type')=='image/vnd.adobe.photoshop'
                    assert int(resp.getheader('Content-Length','0'))==len(data)
                    assert resp.getheader('Content-Disposition')=='attachment; filename="cut-studio-normal-matte.psd"'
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
EDIT=143


def pattern(w,h,*,op=OP,changed=False):
    # Form independent row tiles, including real RGB and spatial mask variation.
    # Use floating-point compositing in the oracle, away from half ties.
    low=((11,99,241),(220,39,18),(94,211,76),(1,255,131))
    high=((244,10,60),(5,231,165),(28,13,246),(251,0,86))
    weights=(38,97,166,231)
    rows=[[] for _ in range(4)]
    for y in range(4):
        tile=[bytearray() for _ in range(4)]
        for x in range(4):
            b=low[(x+y)%4];u=high[(x+2*y+int(changed))%4];m=weights[(x+3*y)%4]
            a=m/255*op/255
            tile[0].extend((*b,255));tile[1].extend((*u,255))
            tile[2].extend((0,0,0,m));tile[3].extend((*[round(i*(1-a)+j*a) for i,j in zip(b,u)],255))
        for group,t in zip(rows,tile):
            group.append(bytes(t)*(w//4)+bytes(t[:4*(w%4)]))
    return tuple(b''.join(r)*(h//4)+b''.join(r[:h%4]) for r in rows)


UPPER_LABEL='Subject '+('A'*72)
assert len(UPPER_LABEL)==80 and UPPER_LABEL.isascii()


def build(w=W,h=H,*,op=OP,changed=False,invalid=None):
    import psd_icc
    b,u,matte,m=pattern(w,h,op=op,changed=changed);pixels=w*h
    mask=matte[3::4]
    if invalid=='alpha':u=u[:3]+b'\xfe'+u[4:]
    if invalid=='mask0':mask=b'\x00'+mask[1:]
    if invalid=='mask255':mask=b'\xff'+mask[1:]
    if invalid=='wrong':m=bytes([m[0]^1])+m[1:]
    def section(buf):return struct.pack('>I',len(buf))+buf
    def record(name,data,op,mask=None):
        ids=[0,1,2,-1];planes=[data[k::4] for k in range(4)];extra=bytes(4)
        if mask is not None:
            ids.append(-2);planes.append(mask)
            extra=section(struct.pack('>iiiiBBH',0,0,h,w,0,0,0))
        label=name.encode('ascii');extra+=bytes(4)+bytes([len(label)])+label+bytes((-(len(label)+1))%4)
        row=struct.pack('>iiiiH',0,0,h,w,len(ids))+b''.join(struct.pack('>hI',k,pixels+2) for k in ids)
        return row+b'8BIMnorm'+bytes((op,0,0,0))+section(extra),b''.join(bytes(2)+p for p in planes)
    front,fp=record(UPPER_LABEL,u,255 if invalid=='opacity' else op,mask);back,bp=record('Base',b,255)
    layer=struct.pack('>h',2)+front+back+fp+bp;layer+=bytes(len(layer)%2)
    profile=psd_icc.srgb()
    resources=b'8BIM'+struct.pack('>HBBI',1039,0,0,len(profile))+profile+bytes(len(profile)%2)
    return (struct.pack('>4sH6sHIIHH',b'8BPS',1,bytes(6),3,h,w,8,3)+bytes(4)+
        section(resources)+section(section(layer)+bytes(4))+bytes(2)+b''.join(m[k::4] for k in range(3)))


def project(pid,ids,op=OP):
    tracks=[dict(id='base',type='visual',name='Base',muted=False)]
    clips=[]
    if ids:
        tracks.extend([dict(id='upper',type='visual',name=UPPER_LABEL,muted=False),dict(id='matte',type='visual',name='Matte',muted=True)])
        for i,(tid,aid) in enumerate(zip(('base','upper','matte'),ids,strict=True)):
            row=dict(id='c'+tid,kind='image',trackId=tid,assetId=aid,start=0,sourceIn=0,duration=4,
                x=.5,y=.5,scale=1,opacity=op/255 if i==1 else 1)
            if i==1:row['trackMatte']={'track':'matte','mode':'alpha'}
            clips.append(row)
    return dict(version=1,id=pid,name='Owned normal matte PSD',width=W,height=H,fps=30,tracks=tracks,
        assets=[dict(id=aid) for aid in ids],clips=clips)


def exact_graph(actual,ids,op=OP):
    assert (actual['width'],actual['height'],actual['fps'])==(W,H,30)
    assert [(t['id'],t.get('muted',False)) for t in actual['tracks']]==[('base',False),('upper',False),('matte',True)]
    assert [t['name'] for t in actual['tracks']]==['Base',UPPER_LABEL,'Matte']
    assert [a['id'] for a in actual['assets']]==ids and len(actual['clips'])==3
    for got,wanted in zip(actual['clips'],project(actual['id'],ids,op)['clips'],strict=True):
        assert all(got.get(k)==v for k,v in wanted.items())
        assert got.get('blendMode','normal')=='normal' and got.get('maskShape','none')=='none'
    return [(c['id'],c['assetId'],c['trackId'],c['x'],c['y'],c['opacity'],c.get('trackMatte')) for c in actual['clips']]


def png_display_name(value):
    return type(value) is str and len(value)<=80 and value.lower().endswith('.png')


def exact_reopened_assets(actual,ids):
    assert [a['id'] for a in actual['assets']]==ids
    assert all(png_display_name(a['name']) for a in actual['assets'])
    assert actual['assets'][2]['name'].endswith(' matte.png')
    assert all(a['type']=='image' and (a['width'],a['height'])==(W,H) and a['hasAudio'] is False
               for a in actual['assets'])


def exact_pixels(media,layers):
    from qa.test_psb_720_crop import png
    import psd_icc
    base,upper,matte,_=pattern(W,H);ids=[]
    assert len(layers)==2 and all(row['visible'] is True and row['blendMode']=='normal' for row in layers)
    assert layers[0]['opacity']==1 and layers[1]['opacity']==OP/255
    assert [row['name'] for row in layers]==['Base',UPPER_LABEL]
    for a,expected in zip((layers[0]['asset'],layers[1]['asset'],layers[1]['matteAsset']),(base,upper,matte),strict=True):
        aid=a['id'];assert ID.fullmatch(aid);ids.append(aid)
        assert a['type']=='image' and (a['width'],a['height'])==(W,H) and a['hasAudio'] is False
        assert a['url']=='/media/'+aid and not ({'previewFilename','previewUrl'}&a.keys())
        meta=json.loads((media/(aid+'.json')).read_text())
        assert meta['filename']==aid+'.png' and meta['id']==aid and meta['type']=='image'
        assert meta['name']==a['name'] and png_display_name(a['name'])
        dims,pixel,profile=png(media/(aid+'.png'))
        assert dims==(W,H) and profile==psd_icc.srgb() and pixel==expected
    assert len(set(ids))==3
    assert layers[1]['matteAsset']['name'].endswith(' matte.png')
    return ids


def exact_export(raw,original,*,w=W,h=H,op=OP):
    # Inspect native output independently, strictly compare complete authored
    # RGB(A) and mask planes and all merged channels. No renderer claim.
    import psd_icc
    b,u,matte,m=pattern(w,h,op=op);pixels=w*h
    assert type(raw)is bytes and 0<len(raw)<=PSD_CAP
    f=memoryview(raw);pos=0
    def take(n):
        nonlocal pos
        assert type(n)is int and 0<=n<=len(f)-pos
        value=f[pos:pos+n];pos+=n;return value
    def unpack(fmt):return struct.unpack('>'+fmt,take(struct.calcsize('>'+fmt)))
    assert unpack('4sH6sHIIHH')==(b'8BPS',1,bytes(6),3,h,w,8,3)
    assert unpack('I')==(0,)
    assert bytes(take(unpack('I')[0]))==psd_icc.resource_bytes(psd_icc.srgb())
    outer_size=unpack('I')[0];outer_end=pos+outer_size
    size=unpack('I')[0];info_end=pos+size
    assert unpack('h')==(2,)
    for i in range(2):
        keys=(0,1,2,-1,-2) if i==0 else (0,1,2,-1)
        assert unpack('iiiiH')==(0,0,h,w,len(keys))
        assert [unpack('hI') for _ in keys]==[(k,pixels+2) for k in keys]
        assert unpack('4s4sBBBB')==(b'8BIM',b'norm',op if i==0 else 255,0,0,0)
        extra_size=unpack('I')[0];extra=bytes(take(extra_size))
        expected=struct.pack('>IiiiiBBH',20,0,0,h,w,0,0,0) if i==0 else bytes(4)
        assert extra.startswith(expected+bytes(4)) and len(expected)+4<extra_size<=1024
        # Independent Pascal and Unicode label readback. Re-export of a
        # long source name must preserve the authored *track* label rather
        # than substituting the shortened registered PNG asset title.
        name=(UPPER_LABEL if i==0 else 'Base');label=extra[len(expected)+4:]
        length=label[0];assert length==len(name) and label[1:1+length].decode('mac_roman')==name
        at=1+length+(-(1+length))%4
        assert not any(label[1+length:at]) and label[at:at+8]==b'8BIMluni'
        uni_size,count=struct.unpack_from('>II',label,at+8)
        assert uni_size==4+count*2 and count==len(name) and at+12+uni_size==len(label)
        assert label[at+16:].decode('utf-16-be')==name
    for i,rgba in enumerate((u,b)):
        for k in range(4):assert unpack('H')==(0,) and bytes(take(pixels))==rgba[k::4]
        if i==0:assert unpack('H')==(0,) and bytes(take(pixels))==matte[3::4]
    assert 0<=info_end-pos<=1 and not any(take(info_end-pos))
    assert unpack('I')==(0,) and pos==outer_end and unpack('H')==(0,)
    assert bytes(take(3*pixels))==original[-3*pixels:]==b''.join(m[k::4] for k in range(3))
    assert pos==len(f)
    return len(raw)


def fixture(directory):
    owned('--fixture',directory)
    from seatbelt_loopback_child import loopback_ok,reserved_denied
    from qa.guarded_psd_normal_matte_http import EXPECTED
    stage('policy');loopback_ok();reserved_denied()
    subprocess.run([sys.executable,'-I','-B',str(HERE/'seatbelt_loopback_child.py'),'--child'],
                   check=True,timeout=4,stdin=subprocess.DEVNULL)
    body=build();changed=build(changed=True)
    assert body!=changed and len(body)==len(changed)<=PSD_CAP
    source=directory/'source.psd';source.write_bytes(body);sha=digest(body)
    data=directory/'data';data.mkdir(mode=0o700);route='/api/psd/normal-matte';out='/api/psd/export-normal-matte'
    prior='a'*32;created='b'*32;edited='c'*32
    stage('server')
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True
        api.post('/api/save',project(prior,[]));initial=inventory(data)
        stage('preview')
        report=api.post(route,body,409)
        assert report['report']['issues']==[dict(code='normal_matte_ready',level='notice')]
        assert report['digest']==sha and inventory(data)==initial
        assert api.post(route,changed,422,digest=sha)['report']['issues'][0]['level']=='block' and inventory(data)==initial
        stage('native')
        result=api.post(route,body,201,digest=sha);assert result['mode']=='normal-matte'
        ids=exact_pixels(data/'media',result['layers']);registered=inventory(data)
        assert set(registered)==set(initial)|{'media/'+aid+ext for aid in ids for ext in ('.png','.json')}
        assert all(registered[k]==v for k,v in initial.items())
        for pid,op in ((created,OP),(edited,EDIT)):
            api.post('/api/save',project(pid,ids,op))
            saved=inventory(data)
            reopened=api.get('/api/project/'+pid)['project']
            assert exact_graph(reopened,ids,op)==exact_graph(project(pid,ids,op),ids,op)
            exact_reopened_assets(reopened,ids)
            assert inventory(data)==saved
        assert set(saved)==set(registered)|{'projects/'+pid+'.cutstudio.json' for pid in (created,edited)}
        assert all(saved[k]==v for k,v in registered.items())
        stage('reexport')
        for pid,op in ((created,OP),(edited,EDIT)):
            p=api.get('/api/project/'+pid)['project']
            exported=api.post(out,dict(project=p,frame=1))
            assert exact_export(exported,body if op==OP else build(op=op),op=op)>0 and inventory(data)==saved
            rpt=api.post(route,exported,409)
            assert rpt['report']['issues']==[dict(code='normal_matte_ready',level='notice')] and inventory(data)==saved
        stage('refusals')
        for bad,capacity in [(body,2)]+[(build(invalid=variant),3) for variant in ('alpha','mask0','mask255','wrong','opacity')]:
            denied=api.post(route,bad,422,capacity=capacity)
            assert denied['report']['issues'][0]['level']=='block' and inventory(data)==saved
        for field,value in (('opacity',.5),('x',.4),('trackMatte',{'track':'matte','mode':'luma'})):
            p=project(created,ids);p['clips'][1][field]=value
            denied=api.post(out,dict(project=p,frame=1),400)
            assert denied['error'] and inventory(data)==saved
        # A 1s matte is still active at frame 1, but does not cover the
        # 4s upper clip. The actual editor's preview/render requires the
        # entire target span, so this must not publish an export.
        short=project(created,ids)
        short['clips'][2]['duration']=1
        denied=api.post(out,dict(project=short,frame=1),400)
        assert denied['error'] and inventory(data)==saved
        assert exact_pixels(data/'media',result['layers'])==ids
        assert source.read_bytes()==body and digest(source.read_bytes())==sha and inventory(data)==saved
    stage('cleanup');stage('accepted')
    print('PSD_NORMAL_MATTE HTTP proof: '+json.dumps(EXPECTED,sort_keys=True),flush=True)


if __name__=='__main__':
    assert len(sys.argv)==3
    mode,directory=sys.argv[1],Path(sys.argv[2])
    if mode=='--fixture':fixture(directory)
    elif mode=='--serve':serve(directory)
    else:raise SystemExit(1)
