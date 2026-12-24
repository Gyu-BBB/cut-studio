"""Explicit owned PSD_VECTOR_RASTER_BASE native HTTP fixture; no browser or SDK process."""
import contextlib
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import selectors
import signal
import stat
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
OPT='CUT_STUDIO_QA_GUARDED_PSD_VECTOR_RASTER_BASE_HTTP'
FF='/opt/homebrew/bin/ffmpeg'
ID=re.compile(r'[0-9a-f]{32}')
CAP=2*1024*1024


def stage(name):
    print('PSD_VECTOR_RASTER_BASE HTTP stage: '+name,flush=True)


def owned(mode,directory):
    assert mode in ('--fixture','--serve')
    assert ROOT.parent==Path('/private/tmp') and ROOT==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('psd-vector-raster-base-http-owned-')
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
        print('PSD_VECTOR_RASTER_BASE HTTP ready: '+str(app.server_port),flush=True)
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
            m=re.fullmatch(rb'PSD_VECTOR_RASTER_BASE HTTP ready: ([0-9]{1,5})\n',line);assert m
            yield Api(int(m.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2)
                    raise RuntimeError('PSD_VECTOR_RASTER_BASE server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):
        assert type(port) is int and 1024<port<=65535 and port!=8768
        self.port=port

    def call(self,method,route,status,body=None,*,digest=None,capacity=2):
        headers={'X-Cut-Studio':'local'}
        assert route in ('/api/health','/api/save','/api/psd/vector-rectangle') or re.fullmatch(r'/api/project/[0-9a-f]{32}',route)
        assert method in ('GET','POST')
        if method=='POST':
            if route=='/api/psd/vector-rectangle':
                assert type(body)is bytes and 0<len(body)<=12*1024**2
                assert type(capacity)is int and 1<=capacity<=16
                headers.update({'Content-Type':'application/octet-stream','X-PSD-Max-Layers':str(capacity),
                    'X-PSD-Project-Width':'1280','X-PSD-Project-Height':'720'})
                if digest is not None:
                    assert re.fullmatch(r'[0-9a-f]{64}',digest)
                    headers.update({'X-PSD-Confirm-Loss':'1','X-PSD-Vector-Digest':digest})
            else:
                assert route=='/api/save' and digest is None
                body=json.dumps(body,separators=(',',':')).encode()
                headers['Content-Type']='application/json'
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=12)) as c:
            c.request(method,route,body=body,headers=headers)
            with c.getresponse() as resp:
                data=resp.read(CAP+1);assert len(data)<=CAP
                if resp.status!=status:
                    kind='save' if route=='/api/save' else ('other' if route!='/api/psd/vector-rectangle' else ('preview' if digest is None else 'import'))
                    print('PSD_VECTOR_RASTER_BASE HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':resp.status}),flush=True)
                    raise AssertionError('HTTP mismatch')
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


def project(pid,assets):
    from qa.test_psd_vector_raster_base import W,H,L,T,R,B
    assert len(assets) in (0,2)
    tracks=[dict(id='base',type='visual',name='Raster background',muted=False)]
    clips=[]
    if assets:
        tracks.append(dict(id='overlay',type='visual',name='Vector rectangle',muted=False))
        clips=[dict(id='cb',kind='image',trackId='base',assetId=assets[0],start=0,sourceIn=0,duration=4,opacity=1),
               dict(id='co',kind='image',trackId='overlay',assetId=assets[1],start=0,sourceIn=0,duration=4,opacity=1,
                    maskShape='rectangle',maskX=(L+R)/(2*W),maskY=(T+B)/(2*H),maskWidth=(R-L)/W,maskHeight=(B-T)/H,
                    maskFeather=0,maskInvert=False)]
    return dict(version=1,id=pid,name='Owned patterned raster base and vector rectangle',width=W,height=H,fps=30,tracks=tracks,
                assets=[dict(id=aid) for aid in assets],clips=clips)


def exact_graph(actual,ids):
    assert (actual['width'],actual['height'],actual['fps'])==(1280,720,30)
    assert [t['id'] for t in actual['tracks']]==['base','overlay'] and not any(t.get('muted') for t in actual['tracks'])
    assert [a['id'] for a in actual['assets']]==ids
    assert len(actual['clips'])==2
    wanted=project(actual['id'],ids)['clips']
    for got,expect in zip(actual['clips'],wanted):
        assert all(got.get(k)==v and type(got.get(k)) is type(v) if type(v) is bool else got.get(k)==v
                   for k,v in expect.items())
    assert actual['clips'][0].get('maskShape','none')=='none'
    return [(c['id'],c['assetId'],c['trackId'],c.get('maskShape'),c.get('maskX'),c.get('maskY'),c.get('maskWidth'),c.get('maskHeight'))
            for c in actual['clips']]


def exact_pixels(media,layers,body):
    from qa.test_psd_vector_pair import png_rows
    from qa.test_psd_vector_raster_base import W,H,L,T,R,B,BASE,crop_plane,full_plane,base_plane
    p=W*H
    assert len(layers)==2 and all(row['visible'] is True and row['opacity']==1 for row in layers)
    assert [l['name'] for l in layers]==['Raster background','Vector rectangle']
    assert 'nativeMask' not in layers[0]
    assert layers[1]['nativeMask']==dict(maskShape='rectangle',maskX=(L+R)/(2*W),maskY=(T+B)/(2*H),
        maskWidth=(R-L)/W,maskHeight=(B-T)/H,maskFeather=0,maskInvert=False)
    ids=[]
    for row in layers:
        a=row['asset'];aid=a['id'];assert ID.fullmatch(aid);ids.append(aid)
        assert a['type']=='image' and a['width']==W and a['height']==H and a['hasAudio'] is False
        assert a['url']=='/media/'+aid and not ({'previewFilename','previewUrl'}&a.keys())
        meta=json.loads((media/(aid+'.json')).read_text())
        assert meta['filename']==aid+'.png' and meta['id']==aid and meta['type']=='image'
    assert len(set(ids))==2
    base,overlay=(png_rows(media/(aid+'.png')) for aid in ids)
    # Independent complete opaque background, visible variation, and
    # covered patch plus one-pixel visible perimeter, with no inference.
    assert (R-L)*(B-T)==360000
    assert p-(R-L)*(B-T)==561600
    assert (R-L+2)*(B-T+2)-(R-L)*(B-T)==2504
    for k in range(4):
        plane=base[k::4]
        assert plane==base_plane(k)
        patch=bytes([BASE[k]])*(R-L+2)
        assert all(plane[y*W+L-1:y*W+R+1]==patch for y in range(T-1,B+1))
        if k<3:assert len(set(plane[:W]))>100
    # The independent source fixture has alternating rows and different
    # values for each RGB channel. Verify all expanded and original tight
    # channel bytes, including full zero RGBA exterior and exact interior.
    for k in range(4):
        full=overlay[k::4]
        assert full==full_plane(crop_plane(k))
        original=b''.join(full[y*W+L:y*W+R] for y in range(T,B))
        assert original==crop_plane(k)
    assert (R-L)*(B-T)==360000
    # Derive the stored merged RGB from the registered PNG bytes with the
    # independently authored geometry. Not a browser or rendered frame.
    composed=bytearray(base)
    for y in range(T,B):
        start=(y*W+L)*4;end=(y*W+R)*4
        composed[start:end]=overlay[start:end]
    planar=b''.join(composed[k::4] for k in range(3))
    assert body[-3*p:]==planar
    return ids


def fixture(directory):
    owned('--fixture',directory)
    from seatbelt_loopback_child import loopback_ok,reserved_denied
    from qa.test_psd_vector_raster_base import fixture as build
    from qa.guarded_psd_vector_raster_base_http import EXPECTED
    stage('policy')
    loopback_ok();reserved_denied()
    subprocess.run([sys.executable,'-I','-B',str(HERE/'seatbelt_loopback_child.py'),'--child'],
                   check=True,timeout=4,stdin=subprocess.DEVNULL)
    body=build();changed=build(variant=True)
    assert body!=changed and 0<len(body)<=12*1024**2 and len(body)==len(changed)
    input_file=directory/'source.psd';input_file.write_bytes(body)
    data=directory/'data';data.mkdir(mode=0o700)
    route='/api/psd/vector-rectangle'
    prior='a'*32;created='b'*32
    stage('server')
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True
        api.post('/api/save',project(prior,[]))
        initial=inventory(data)
        stage('preview')
        report=api.post(route,body,409)
        assert report['report']['layerCount']==2 and report['report']['issues']==[dict(code='vector_rectangle_raster_base_ready',level='notice')]
        approval=report['digest'];assert approval==digest(body) and inventory(data)==initial
        # Native explicit digest-confirmation, not a client-supplied path.
        denied=api.post(route,changed,422,digest=approval)
        assert denied['report']['issues']==[dict(code='vector_rectangle_block',level='block')] and inventory(data)==initial
        stage('native')
        result=api.post(route,body,201,digest=approval);assert result['mode']=='vector-rectangle'
        ids=exact_pixels(data/'media',result['layers'],body)
        registered=inventory(data)
        assert set(registered)==set(initial)|{'media/'+aid+ext for aid in ids for ext in ('.png','.json')}
        assert all(registered[k]==v for k,v in initial.items())
        # Native save and reopen verify independent geometry and exact asset order.
        projected=project(created,ids)
        projected['clips'][1].update(result['layers'][1]['nativeMask'])
        exact_graph(projected,ids)
        api.post('/api/save',projected)
        saved=inventory(data)
        assert set(saved)==set(registered)|{'projects/'+created+'.cutstudio.json'}
        assert all(saved[k]==v for k,v in registered.items())
        opened=api.get('/api/project/'+created)['project'];assert len(exact_graph(opened,ids))==2
        assert inventory(data)==saved
        stage('refusals')
        denied=api.post(route,body,422,capacity=1)
        assert denied['report']['issues']==[dict(code='vector_rectangle_block',level='block')]
        assert inventory(data)==saved
        for key in ('detail','unrelated','bad_boundary','bad_alpha','bad_merge'):
            invalid=build(**{key:True})
            if key in ('detail','unrelated'):
                # A differing concealed payload has the *same* merged RGB.
                # Even direct confirmation with its own SHA cannot publish.
                assert invalid[-3*1280*720:]==body[-3*1280*720:]
            reply=api.post(route,invalid,422)
            assert reply['report']['issues']==[dict(code='vector_rectangle_block',level='block')]
            assert inventory(data)==saved
            if key in ('detail','unrelated'):
                reply=api.post(route,invalid,422,digest=digest(invalid))
                assert reply['report']['issues']==[dict(code='vector_rectangle_block',level='block')]
                assert inventory(data)==saved
        assert exact_pixels(data/'media',result['layers'],body)==ids
        assert input_file.read_bytes()==body and inventory(data)==saved
    stage('cleanup')
    stage('accepted')
    print('PSD_VECTOR_RASTER_BASE HTTP proof: '+json.dumps(EXPECTED,sort_keys=True),flush=True)


if __name__=='__main__':
    assert len(sys.argv)==3
    mode,directory=sys.argv[1],Path(sys.argv[2])
    if mode=='--fixture':fixture(directory)
    elif mode=='--serve':serve(directory)
    else:raise SystemExit(1)
