"""Explicit owned PSD_OVERLAY_PAIR native HTTP fixture; no browser or SDK process."""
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
OPT='CUT_STUDIO_QA_GUARDED_PSD_OVERLAY_PAIR_HTTP'
FF='/opt/homebrew/bin/ffmpeg'
ID=re.compile(r'[0-9a-f]{32}')
CAP=2*1024*1024
PSD_CAP=12*1024*1024


def stage(name):
    print('PSD_OVERLAY_PAIR HTTP stage: '+name,flush=True)


def owned(mode,directory):
    assert mode in ('--fixture','--serve')
    assert ROOT.parent==Path('/private/tmp') and ROOT==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('psd-overlay-pair-http-owned-')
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
        print('PSD_OVERLAY_PAIR HTTP ready: '+str(app.server_port),flush=True)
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
            m=re.fullmatch(rb'PSD_OVERLAY_PAIR HTTP ready: ([0-9]{1,5})\n',line);assert m
            yield Api(int(m.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2)
                    raise RuntimeError('PSD_OVERLAY_PAIR server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):
        assert type(port) is int and 1024<port<=65535 and port!=8768
        self.port=port

    def call(self,method,route,status,body=None,*,digest=None,capacity=2):
        headers={'X-Cut-Studio':'local'}
        assert route in ('/api/health','/api/save','/api/psd/blend-pair','/api/psd/export-layers') or re.fullmatch(r'/api/project/[0-9a-f]{32}',route)
        assert method in ('GET','POST')
        if method=='POST':
            if route=='/api/psd/blend-pair':
                assert type(body)is bytes and 0<len(body)<=PSD_CAP
                assert type(capacity)is int and 1<=capacity<=16
                headers.update({'Content-Type':'application/octet-stream','X-PSD-Max-Layers':str(capacity),
                    'X-PSD-Project-Width':'1280','X-PSD-Project-Height':'720'})
                if digest is not None:
                    assert re.fullmatch(r'[0-9a-f]{64}',digest)
                    headers.update({'X-PSD-Confirm-Loss':'1','X-PSD-Blend-Digest':digest})
            elif route=='/api/psd/export-layers':
                assert type(body)is bytes and 0<len(body)<=PSD_CAP and digest is None
                headers['Content-Type']='application/octet-stream'
            else:
                assert route=='/api/save' and digest is None
                body=json.dumps(body,separators=(',',':')).encode()
                headers['Content-Type']='application/json'
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=12)) as c:
            c.request(method,route,body=body,headers=headers)
            with c.getresponse() as resp:
                binary=route=='/api/psd/export-layers' and status==200
                limit=PSD_CAP if binary else CAP
                data=resp.read(limit+1);assert len(data)<=limit
                if resp.status!=status:
                    kind='save' if route=='/api/save' else ('export' if route=='/api/psd/export-layers' else ('other' if route!='/api/psd/blend-pair' else ('preview' if digest is None else 'import')))
                    print('PSD_OVERLAY_PAIR HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':resp.status}),flush=True)
                    raise AssertionError('HTTP mismatch')
                if binary:
                    assert resp.getheader('Content-Type')=='image/vnd.adobe.photoshop'
                    assert int(resp.getheader('Content-Length','0'))==len(data)
                    assert resp.getheader('Content-Disposition')=='attachment; filename="cut-studio-layers.psd"'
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


def project(pid,ids):
    tracks=[dict(id='base',type='visual',name='Base',muted=False)]
    clips=[]
    if ids:
        tracks.append(dict(id='overlay',type='visual',name='Overlay',muted=False))
        clips=[dict(id='cb',kind='image',trackId='base',assetId=ids[0],start=0,sourceIn=0,duration=4,
                    x=.5,y=.5,scale=1,opacity=1),
               dict(id='co',kind='image',trackId='overlay',assetId=ids[1],start=0,sourceIn=0,duration=4,
                    x=.5,y=.5,scale=1,opacity=1,blendMode='overlay')]
    return dict(version=1,id=pid,name='Owned Overlay PSD',width=W,height=H,fps=30,tracks=tracks,
                assets=[dict(id=aid) for aid in ids],clips=clips)


def exact_graph(actual,ids):
    assert (actual['width'],actual['height'],actual['fps'])==(W,H,30)
    assert [t['id'] for t in actual['tracks']]==['base','overlay'] and not any(t.get('muted') for t in actual['tracks'])
    assert [a['id'] for a in actual['assets']]==ids and len(actual['clips'])==2
    for got,wanted in zip(actual['clips'],project(actual['id'],ids)['clips'],strict=True):
        assert all(got.get(k)==v for k,v in wanted.items())
        assert got.get('maskShape','none')=='none'
    assert actual['clips'][0].get('blendMode','normal')=='normal'
    return [(c['id'],c['assetId'],c['trackId'],c.get('blendMode','normal'),c['x'],c['y'],c['opacity']) for c in actual['clips']]


def exact_pixels(media,layers):
    from qa.test_psd_overlay_pair import pixels,png
    import psd_icc
    base,upper,merged=pixels(W,H);ids=[]
    assert len(layers)==2 and all(row['visible'] is True for row in layers)
    assert [r['blendMode'] for r in layers]==['normal','overlay']
    for row,expected in zip(layers,(base,upper),strict=True):
        a=row['asset'];aid=a['id'];assert ID.fullmatch(aid);ids.append(aid)
        assert a['type']=='image' and (a['width'],a['height'])==(W,H) and a['hasAudio'] is False
        assert a['url']=='/media/'+aid and not ({'previewFilename','previewUrl'}&a.keys())
        meta=json.loads((media/(aid+'.json')).read_text())
        assert meta['filename']==aid+'.png' and meta['id']==aid and meta['type']=='image'
        dims,pixel,profile=png(media/(aid+'.png'))
        assert dims==(W,H) and profile==psd_icc.srgb() and pixel==expected
    assert len(set(ids))==2
    return ids


def packet(*,alpha=False,wrong=False,w=W,h=H):
    from qa.test_psd_overlay_pair import pixels
    base,upper,merged=pixels(w,h)
    if alpha:upper=upper[:3]+b'\xfe'+upper[4:]
    if wrong:merged=bytes([merged[0]^1])+merged[1:]
    manifest=json.dumps(dict(width=w,height=h,names=['Base','Overlay'],upperBlend='overlay')).encode()
    return struct.pack('>I',len(manifest))+manifest+merged+base+upper


def exact_export(raw,original,*,w=W,h=H):
    # Independent fixed raw PSD v1 proof for the native binary snapshot;
    # no native PSD parser is used to certify its own output.
    from qa.test_psd_overlay_pair import pixels
    import psd_icc
    base,upper,merged=pixels(w,h);pixel_count=w*h
    assert type(raw)is bytes and 0<len(raw)<=PSD_CAP
    f=memoryview(raw);pos=0
    def take(n):
        nonlocal pos
        assert type(n)is int and 0<=n<=len(f)-pos
        value=f[pos:pos+n];pos+=n;return value
    def unpack(fmt):return struct.unpack('>'+fmt,take(struct.calcsize('>'+fmt)))
    assert unpack('4sH6sHIIHH')==(b'8BPS',1,bytes(6),3,h,w,8,3)
    assert unpack('I')==(0,)
    resource_length=unpack('I')[0]
    assert bytes(take(resource_length))==psd_icc.resource_bytes(psd_icc.srgb())
    outer_size=unpack('I')[0];outer_end=pos+outer_size
    info_size=unpack('I')[0];info_end=pos+info_size
    assert unpack('h')==(2,)
    for key in (b'over',b'norm'):
        assert unpack('iiiiH')==(0,0,h,w,4)
        assert [unpack('hI') for _ in range(4)]==[(k,pixel_count+2) for k in (0,1,2,-1)]
        assert unpack('4s4sBBBB')==(b'8BIM',key,255,0,0,0)
        extra_size=unpack('I')[0];extra=bytes(take(extra_size))
        assert extra[:8]==bytes(8) and 8<extra_size<=1024
    for rgba in (upper,base):
        for k in range(4):
            assert unpack('H')==(0,) and bytes(take(pixel_count))==rgba[k::4]
    assert 0<=info_end-pos<=1 and not any(take(info_end-pos))
    assert unpack('I')==(0,) and pos==outer_end and unpack('H')==(0,)
    original_rgb=original[-3*pixel_count:]
    assert bytes(take(3*pixel_count))==original_rgb==b''.join(merged[k::4] for k in range(3))
    assert pos==len(f)
    return len(raw)


def fixture(directory):
    owned('--fixture',directory)
    from seatbelt_loopback_child import loopback_ok,reserved_denied
    from qa.test_psd_overlay_pair import fixture as build
    from qa.guarded_psd_overlay_pair_http import EXPECTED
    stage('policy');loopback_ok();reserved_denied()
    subprocess.run([sys.executable,'-I','-B',str(HERE/'seatbelt_loopback_child.py'),'--child'],
                   check=True,timeout=4,stdin=subprocess.DEVNULL)
    body=build(W,H);changed=build(W,H,variant=True)
    assert body!=changed and len(body)==len(changed)<=PSD_CAP
    source=directory/'source.psd';source.write_bytes(body);sha=digest(body)
    data=directory/'data';data.mkdir(mode=0o700);route='/api/psd/blend-pair';out='/api/psd/export-layers'
    prior='a'*32;created='b'*32
    stage('server')
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True
        api.post('/api/save',project(prior,[]));initial=inventory(data)
        stage('preview')
        report=api.post(route,body,409)
        assert report['report']['issues']==[dict(code='blend_pair_overlay_ready',level='notice',tag='overlay')]
        assert report['digest']==sha and inventory(data)==initial
        den=api.post(route,changed,422,digest=sha)
        assert den['report']['issues'][0]['level']=='block' and inventory(data)==initial
        stage('native')
        result=api.post(route,body,201,digest=sha);assert result['mode']=='blend-pair'
        ids=exact_pixels(data/'media',result['layers']);registered=inventory(data)
        assert set(registered)==set(initial)|{'media/'+aid+ext for aid in ids for ext in ('.png','.json')}
        assert all(registered[k]==v for k,v in initial.items())
        p=project(created,ids);graph=exact_graph(p,ids);api.post('/api/save',p)
        saved=inventory(data)
        assert set(saved)==set(registered)|{'projects/'+created+'.cutstudio.json'}
        assert all(saved[k]==v for k,v in registered.items())
        assert exact_graph(api.get('/api/project/'+created)['project'],ids)==graph and inventory(data)==saved
        stage('reexport')
        # Native snapshot API accepts exact per-layer bytes, not a project
        # compositor. Bind the witness to already verified registered PNGs.
        exported=api.post(out,packet())
        assert exact_export(exported,body)>0 and inventory(data)==saved
        rpt=api.post(route,exported,409)
        assert rpt['report']['issues']==[dict(code='blend_pair_overlay_ready',level='notice',tag='overlay')] and inventory(data)==saved
        stage('refusals')
        for bad,capacity in ((body,1),(build(W,H,alpha=True),2),(build(W,H,opacity=True),2),(build(W,H,wrong_merge=True),2)):
            denied=api.post(route,bad,422,capacity=capacity)
            assert denied['report']['issues'][0]['level']=='block' and inventory(data)==saved
        for invalid in (packet(alpha=True),packet(wrong=True)):
            denied=api.post(out,invalid,400);assert denied['error'] and inventory(data)==saved
        assert exact_pixels(data/'media',result['layers'])==ids
        assert source.read_bytes()==body and digest(source.read_bytes())==sha and inventory(data)==saved
    stage('cleanup');stage('accepted')
    print('PSD_OVERLAY_PAIR HTTP proof: '+json.dumps(EXPECTED,sort_keys=True),flush=True)


if __name__=='__main__':
    assert len(sys.argv)==3
    mode,directory=sys.argv[1],Path(sys.argv[2])
    if mode=='--fixture':fixture(directory)
    elif mode=='--serve':serve(directory)
    else:raise SystemExit(1)
