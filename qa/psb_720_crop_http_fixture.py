"""Explicit owned PSB_720_CROP native HTTP fixture; no browser or SDK process."""
import contextlib
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import selectors
import struct
import copy
import signal
import stat
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
OPT='CUT_STUDIO_QA_GUARDED_PSB_720_CROP_HTTP'
FF='/opt/homebrew/bin/ffmpeg'
ID=re.compile(r'[0-9a-f]{32}')
CAP=2*1024*1024
PSB_CAP=8*1024*1024


def stage(name):
    print('PSB_720_CROP HTTP stage: '+name,flush=True)


def owned(mode,directory):
    assert mode in ('--fixture','--serve')
    assert ROOT.parent==Path('/private/tmp') and ROOT==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('psb-720-crop-http-owned-')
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
        print('PSB_720_CROP HTTP ready: '+str(app.server_port),flush=True)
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
            m=re.fullmatch(rb'PSB_720_CROP HTTP ready: ([0-9]{1,5})\n',line);assert m
            yield Api(int(m.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2)
                    raise RuntimeError('PSB_720_CROP server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):
        assert type(port) is int and 1024<port<=65535 and port!=8768
        self.port=port

    def call(self,method,route,status,body=None,*,confirm=False,capacity=3,matching=(1280,720)):
        headers={'X-Cut-Studio':'local'}
        assert route in ('/api/health','/api/save','/api/psb/editable-layers','/api/psb/export-layers') or re.fullmatch(r'/api/project/[0-9a-f]{32}',route)
        assert method in ('GET','POST')
        if method=='POST':
            if route=='/api/psb/editable-layers':
                assert type(body)is bytes and 0<len(body)<=PSB_CAP
                assert type(capacity)is int and 1<=capacity<=16
                headers.update({'Content-Type':'application/octet-stream','X-PSD-Max-Layers':str(capacity),
                    'X-PSD-Project-Width':str(matching[0]),'X-PSD-Project-Height':str(matching[1])})
                if confirm:headers['X-PSD-Confirm-Loss']='1'
            else:
                assert route in ('/api/save','/api/psb/export-layers') and not confirm
                body=json.dumps(body,separators=(',',':')).encode()
                headers['Content-Type']='application/json'
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=12)) as c:
            c.request(method,route,body=body,headers=headers)
            with c.getresponse() as resp:
                binary=route=='/api/psb/export-layers' and status==200
                limit=PSB_CAP if binary else CAP
                data=resp.read(limit+1);assert len(data)<=limit
                if resp.status!=status:
                    kind='save' if route=='/api/save' else ('export' if route=='/api/psb/export-layers' else ('other' if route!='/api/psb/editable-layers' else ('import' if confirm else 'preview')))
                    print('PSB_720_CROP HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':resp.status}),flush=True)
                    raise AssertionError('HTTP mismatch')
                if binary:
                    assert resp.getheader('Content-Type')=='image/vnd.adobe.photoshop'
                    assert int(resp.getheader('Content-Length','0'))==len(data)
                    assert resp.getheader('Content-Disposition')=='attachment; filename="cut-studio-layers.psb"'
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


def project(pid,rows):
    from qa.test_psb_720_crop import W,H,RECTS,OPS
    tracks=[dict(id='t0',name='Bottom RGB',type='visual',muted=False)]
    clips=[];assets=[]
    if rows:
        tracks.append(dict(id='t1',name='위 레이어',type='visual',muted=False))
        for i,(asset,rect,op) in enumerate(zip(rows,RECTS,OPS)):
            l,t,w,h=rect
            assets.append(dict(id=asset))
            clips.append(dict(id=f'c{i}',kind='image',trackId=f't{i}',assetId=asset,start=0,sourceIn=0,duration=4,
                x=(l+w/2)/W,y=(t+h/2)/H,scale=max(w/W,h/H),opacity=op/255))
    return dict(version=1,id=pid,name='Owned PSB crop',width=W,height=H,fps=30,tracks=tracks,assets=assets,clips=clips)


def exact_graph(actual,ids):
    assert (actual['width'],actual['height'],actual['fps'])==(1280,720,30)
    wanted=project(actual['id'],ids)
    assert [a['id'] for a in actual['assets']]==ids
    assert [t['id'] for t in actual['tracks']]==['t0','t1']
    assert [t['name'] for t in actual['tracks']]==[t['name'] for t in wanted['tracks']]
    assert not any(t.get('muted') for t in actual['tracks'])
    assert len(actual['clips'])==2
    for got,expect in zip(actual['clips'],wanted['clips']):
        assert all(got.get(k)==v for k,v in expect.items())
        assert got.get('maskShape','none')=='none'
    return [(c['id'],c['assetId'],c['trackId'],c['x'],c['y'],c['scale'],c['opacity'])
            for c in actual['clips']]


def exact_pixels(media,rows):
    from qa.test_psb_720_crop import W,H,RECTS,RGBA,OPS,png
    import psd_icc
    assert len(rows)==2 and all(row['visible'] is True for row in rows)
    assert [r['name'] for r in rows]==['Bottom RGB','위 레이어']
    ids=[]
    for row,rect,rgba,op in zip(rows,RECTS,RGBA,OPS):
        assert row['nativeRect']==list(rect) or row['nativeRect']==rect
        assert row['opacity']==op/255
        a=row['asset'];aid=a['id'];assert ID.fullmatch(aid);ids.append(aid)
        w,h=rect[2:]
        assert a['type']=='image' and (a['width'],a['height'])==(w,h) and a['hasAudio'] is False
        assert a['url']=='/media/'+aid and not ({'previewFilename','previewUrl'}&a.keys())
        meta=json.loads((media/(aid+'.json')).read_text())
        assert meta['filename']==aid+'.png' and meta['id']==aid and meta['type']=='image'
        dims,pixels,profile=png(media/(aid+'.png'))
        assert dims==(w,h) and profile==psd_icc.srgb() and pixels==bytes(rgba)*w*h
    assert len(set(ids))==2
    return ids


def exact_export(raw,original):
    # Separate native writer witness: parse only the fixed raw PSB v2
    # layout of the tiny owned export, never rely on application reimport
    # to prove its own output. Verify every source channel and merged byte.
    from qa.test_psb_720_crop import W,H,P,RECTS,RGBA,OPS
    import psd_icc
    assert type(raw) is bytes and 0<len(raw)<=PSB_CAP
    f=memoryview(raw);pos=0
    def take(n):
        nonlocal pos
        assert type(n) is int and 0<=n<=len(f)-pos
        value=f[pos:pos+n];pos+=n
        return value
    def unpack(fmt):return struct.unpack('>'+fmt,take(struct.calcsize('>'+fmt)))
    assert unpack('4sH6sHIIHH')==(b'8BPS',2,bytes(6),3,H,W,8,3)
    assert unpack('I')==(0,)
    resource_length=unpack('I')[0]
    assert bytes(take(resource_length))==psd_icc.resource_bytes(psd_icc.srgb())
    outer_size=unpack('Q')[0];outer_end=pos+outer_size
    info_size=unpack('Q')[0];info_end=pos+info_size
    assert unpack('h')==(2,)
    for rect,rgba,op in zip(RECTS,RGBA,OPS):
        l,t,w,h=rect
        assert unpack('iiiiH')==(t,l,t+h,l+w,4)
        assert [unpack('hQ') for _ in range(4)]==[(k,w*h+2) for k in (0,1,2,-1)]
        assert unpack('4s4sBBBB')==(b'8BIM',b'norm',op,0,0,0)
        extra_size=unpack('I')[0];extra=bytes(take(extra_size))
        assert extra[:8]==bytes(8) and 8<extra_size<=1024
    for rect,rgba in zip(RECTS,RGBA):
        pixels=rect[2]*rect[3]
        for sample in rgba:
            assert unpack('H')==(0,) and bytes(take(pixels))==bytes([sample])*pixels
    assert 0<=info_end-pos<=3 and not any(take(info_end-pos))
    assert unpack('I')==(0,) and pos==outer_end and unpack('H')==(0,)
    assert bytes(take(3*P))==original[-3*P:] and pos==len(f)
    return len(raw)


def fixture(directory):
    owned('--fixture',directory)
    from seatbelt_loopback_child import loopback_ok,reserved_denied
    from qa.test_psb_720_crop import fixture as build
    from qa.guarded_psb_720_crop_http import EXPECTED
    stage('policy');loopback_ok();reserved_denied()
    subprocess.run([sys.executable,'-I','-B',str(HERE/'seatbelt_loopback_child.py'),'--child'],
                   check=True,timeout=4,stdin=subprocess.DEVNULL)
    body=build();assert 0<len(body)<=PSB_CAP
    input_file=directory/'source.psb';input_file.write_bytes(body)
    input_sha=digest(body)
    data=directory/'data';data.mkdir(mode=0o700)
    route='/api/psb/editable-layers';out_route='/api/psb/export-layers'
    prior='a'*32;created='b'*32
    stage('server')
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True
        api.post('/api/save',project(prior,[]))
        initial=inventory(data)
        stage('preview')
        report=api.post(route,body,409)
        assert report['report']['layerCount']==2 and report['report']['issues']==[dict(code='psb_editable_sparse',level='notice')]
        assert inventory(data)==initial and digest(input_file.read_bytes())==input_sha
        stage('native')
        result=api.post(route,input_file.read_bytes(),201,confirm=True);assert result['mode']=='psb-layers'
        ids=exact_pixels(data/'media',result['layers'])
        registered=inventory(data)
        assert set(registered)==set(initial)|{'media/'+aid+ext for aid in ids for ext in ('.png','.json')}
        assert all(registered[k]==v for k,v in initial.items())
        p=project(created,ids);graph=exact_graph(p,ids)
        api.post('/api/save',p)
        saved=inventory(data)
        assert set(saved)==set(registered)|{'projects/'+created+'.cutstudio.json'}
        assert all(saved[k]==v for k,v in registered.items())
        reopened=api.get('/api/project/'+created)['project'];assert exact_graph(reopened,ids)==graph
        assert inventory(data)==saved
        stage('reexport')
        exported=api.post(out_route,{'project':reopened,'frame':0})
        assert exact_export(exported,body)>0 and inventory(data)==saved
        rpt=api.post(route,exported,409)
        assert rpt['report']['issues']==[dict(code='psb_editable_sparse',level='notice')] and inventory(data)==saved
        stage('refusals')
        # Preserve prior padded preview, not exact crop claims, under the
        # legacy +/-1 case. No asset registration during these reads.
        for candidate,matching in ((build(difference=1),(1280,720)),(body,(720,720))):
            rpt=api.post(route,candidate,409,matching=matching)
            assert rpt['report']['issues']==[dict(code='psb_editable_confirm',level='notice')] and inventory(data)==saved
        for candidate,capacity,confirm in ((body,1,False),(build(difference=2),3,False),(build(difference=2),3,True)):
            denied=api.post(route,candidate,422,capacity=capacity,confirm=confirm)
            assert denied['report']['issues'] and denied['report']['issues'][0]['level']=='block'
            assert inventory(data)==saved
        for field,value in (('x',161/1280),('opacity',.1),('rotation',.1)):
            changed=copy.deepcopy(reopened);changed['clips'][1][field]=value
            denied=api.post(out_route,{'project':changed,'frame':0},400)
            assert denied.get('error') and inventory(data)==saved
        assert exact_pixels(data/'media',result['layers'])==ids
        assert input_file.read_bytes()==body and digest(input_file.read_bytes())==input_sha and inventory(data)==saved
    stage('cleanup');stage('accepted')
    print('PSB_720_CROP HTTP proof: '+json.dumps(EXPECTED,sort_keys=True),flush=True)


if __name__=='__main__':
    assert len(sys.argv)==3
    mode,directory=sys.argv[1],Path(sys.argv[2])
    if mode=='--fixture':fixture(directory)
    elif mode=='--serve':serve(directory)
    else:raise SystemExit(1)
