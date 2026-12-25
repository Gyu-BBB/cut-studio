"""Explicit owned PSD_FOLDER_MOVE native HTTP fixture; no browser or SDK process."""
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
OPT='CUT_STUDIO_QA_GUARDED_PSD_FOLDER_MOVE_HTTP'
FF='/opt/homebrew/bin/ffmpeg'
ID=re.compile(r'[0-9a-f]{32}')
CAP=2*1024*1024
PSD_CAP=12*1024*1024


def stage(name):
    print('PSD_FOLDER_MOVE HTTP stage: '+name,flush=True)


def owned(mode,directory):
    assert mode in ('--fixture','--serve')
    assert ROOT.parent==Path('/private/tmp') and ROOT==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('psd-folder-move-http-owned-')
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
        print('PSD_FOLDER_MOVE HTTP ready: '+str(app.server_port),flush=True)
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
            m=re.fullmatch(rb'PSD_FOLDER_MOVE HTTP ready: ([0-9]{1,5})\n',line);assert m
            yield Api(int(m.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2)
                    raise RuntimeError('PSD_FOLDER_MOVE server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):
        assert type(port) is int and 1024<port<=65535 and port!=8768
        self.port=port

    def call(self,method,route,status,body=None,*,digest=None,capacity=4):
        headers={'X-Cut-Studio':'local'}
        assert route in ('/api/health','/api/save','/api/psd/nested-folders','/api/psd/export-nested-folders','/api/psd/export-folders') or re.fullmatch(r'/api/project/[0-9a-f]{32}',route)
        assert method in ('GET','POST')
        if method=='POST':
            if route=='/api/psd/nested-folders':
                assert type(body)is bytes and 0<len(body)<=PSD_CAP
                assert type(capacity)is int and 1<=capacity<=16
                headers.update({'Content-Type':'application/octet-stream','X-PSD-Max-Layers':str(capacity),
                    'X-PSD-Project-Width':'1280','X-PSD-Project-Height':'720'})
                if digest is not None:
                    assert re.fullmatch(r'[0-9a-f]{64}',digest)
                    headers.update({'X-PSD-Confirm-Loss':'1','X-PSD-Nested-Folder-Digest':digest})
            elif route in ('/api/psd/export-nested-folders','/api/psd/export-folders'):
                if route=='/api/psd/export-folders':assert status==400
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
                binary=route=='/api/psd/export-nested-folders' and status==200
                limit=PSD_CAP if binary else CAP
                data=resp.read(limit+1);assert len(data)<=limit
                if resp.status!=status:
                    kind='save' if route=='/api/save' else ('export' if route in ('/api/psd/export-nested-folders','/api/psd/export-folders') else ('other' if route!='/api/psd/nested-folders' else ('preview' if digest is None else 'import')))
                    print('PSD_FOLDER_MOVE HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':resp.status}),flush=True)
                    raise AssertionError('HTTP mismatch')
                if binary:
                    assert resp.getheader('Content-Type')=='image/vnd.adobe.photoshop'
                    assert int(resp.getheader('Content-Length','0'))==len(data)
                    assert resp.getheader('Content-Disposition')=='attachment; filename="cut-studio-nested-folders.psd"'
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
RENAME='편집 그룹 / 수정: 01'
OUTER=('Outer: / Group',False)
INNER=('.Inner',True)
NAMES=('Subject: 01','.Background','...','A/B\\C','Sibling leaf')
OPS=(255,191,223,128,128)
SIBLING=("Sibling",False)
PATHS=((),(OUTER,),(OUTER,INNER),(OUTER,),(SIBLING,))
ORIGINAL=(0,1,2,3,4)
MOVED=(0,4,1,2,3)


def bounds(w,h):
    return ((0,0,w,h),(w//8,h//6,w//4,h//3),(3*w//16,2*h//9,w//8,h//6),(0,0,w//4,2*h//9),(w//8,h//6,w//4,h//3))


def sample(i,x,y):
    color=((40,110,195),(221,42,92),(6,236,68),(192,88,10),(31,211,177))[i]
    a=(255,200,128,255,150)[i]
    if i==2 and (x+y)%4==0:return (0,0,0,0)
    return (*((c+3*(x%4)+7*(y%4))%256 for c in color),a)


def tiled_row(fn,start,n):
    tile=bytes(k for x in range(start,start+4) for k in fn(x))
    return tile*(n//4)+tile[:4*(n%4)]


def pixels(w,h):
    rows=[]
    for i,(_,_,sw,sh) in enumerate(bounds(w,h)):
        assert sw>0 and sh>0
        pattern=[tiled_row(lambda x:sample(i,x,y),0,sw) for y in range(4)]
        rows.append(b''.join(pattern)*(sh//4)+b''.join(pattern[:sh%4]))
    return rows


def merged(w,h,order=ORIGINAL):
    # Independently compute each region between crop edges. Within a row
    # region source colors repeat every four pixels; independent floating
    # arithmetic rounds per layer, not the product writer's integer routine.
    boxes=bounds(w,h)
    edges=sorted({0,w,*[x for l,t,sw,sh in boxes for x in (l,l+sw)]})
    def color(x,y):
        rgb=list(sample(0,x,y)[:3])
        for i in order[1:]:
            l,t,sw,sh=boxes[i]
            if l<=x<l+sw and t<=y<t+sh:
                f=sample(i,x-l,y-t);a=f[3]/255*OPS[i]/255
                rgb=[round(b*(1-a)+v*a) for b,v in zip(rgb,f)]
        return (*rgb,255)
    out=[]
    # Preserve boundaries even for a short region, where a four-pixel tile
    # would span another crop. Calculate the region's actual sample slots.
    for y in range(h):
        row=[]
        for l,r in zip(edges,edges[1:]):
            n=r-l;tile=bytes(k for x in range(l,l+min(4,n)) for k in color(x,y))
            row.append(tile*(n//4)+tile[:(n%4)*4] if n>=4 else tile)
        out.append(b''.join(row))
    return b''.join(out)


def expanded(w,h,box,raw):
    l,t,sw,sh=box;out=bytearray(w*h*4)
    for y in range(sh):out[4*((t+y)*w+l):4*((t+y)*w+l+sw)]=raw[4*y*sw:4*(y+1)*sw]
    return bytes(out)


def section(data):return struct.pack('>I',len(data))+data


def build(w=W,h=H,*,renamed=False,invalid=None,changed=False):
    import psd_icc
    raw=pixels(w,h);boxes=bounds(w,h);rgb=merged(w,h)
    if invalid=='wrong':rgb=bytes([rgb[0]^1])+rgb[1:]
    if invalid=='concealed':
        b=bytearray(raw[2]);b[0]=1;raw[2]=bytes(b)
    if changed:
        # Change only the outer folder name; all source pixels remain valid.
        outer='Another outer'
    else:outer=RENAME if renamed else OUTER[0]
    def make(name,box,data,opacity,marker=None):
        l,t,sw,sh=box;n=name.encode('mac_roman','replace')
        labels=bytes([len(n)])+n+bytes((-(len(n)+1))%4)
        if name!=n.decode('mac_roman'):
            uni=name.encode('utf-16-be');labels+=b'8BIMluni'+section(struct.pack('>I',len(uni)//2)+uni)
        if marker is not None:
            labels+=b'8BIMlsct'+section(struct.pack('>I',marker)+(b'' if marker==3 else b'8BIMpass'))
        planes=[bytes(2)+data[k::4] for k in range(4)]
        record=struct.pack('>iiiiH',t,l,t+sh,l+sw,4)+b''.join(struct.pack('>hI',k,len(p)) for k,p in zip((0,1,2,-1),planes))
        return record+b'8BIMnorm'+bytes((opacity,0,24 if marker is not None else 8,0))+section(bytes(8)+labels),b''.join(planes)
    leaves=[make(n,b,d,255 if invalid=='opaque' and i==3 else op) for i,(n,b,d,op) in enumerate(zip(NAMES,boxes,raw,OPS))]
    def boundary():return make('Boundary',(0,0,0,0),b'',255,3)
    def folder(name,closed):return make(name,(0,0,0,0),b'',255,2 if closed else 1)
    records=[leaves[0],boundary(),leaves[1],boundary(),leaves[2],folder(INNER[0],True),leaves[3],folder(outer,False),boundary(),leaves[4],folder(SIBLING[0],False)]
    if invalid=='unclosed':records.pop()
    if invalid=='thirdDepth':records.insert(4,boundary());records.insert(6,folder('Deep',False))
    layer=struct.pack('>h',len(records))+b''.join(r for r,_ in records)+b''.join(p for _,p in records)
    layer+=bytes(len(layer)%2)
    profile=psd_icc.srgb();icc=b'8BIM'+struct.pack('>HBBI',1039,0,0,len(profile))+profile+bytes(len(profile)%2)
    return (struct.pack('>4sH6sHIIHH',b'8BPS',1,bytes(6),3,h,w,8,3)+bytes(4)+
        section(b'' if invalid=='untagged' else icc)+section(section(layer)+bytes(4))+bytes(2)+b''.join(rgb[k::4] for k in range(3)))


def paths(rows,order=ORIGINAL):
    ids={};reverse={}
    for row,i in zip(rows,order,strict=True):
        want=PATHS[i];path=row['psdRaster']['folderPath']
        assert [(f['name'],f['closed']) for f in path]==list(want)
        for k,f in enumerate(path):
            key=want[:k+1];ident=f['id']
            assert isinstance(ident,str) and ident
            assert ids.setdefault(key,ident)==ident and reverse.setdefault(ident,key)==key
    assert len(ids)==3
    return ids


def exact_pixels(media,layers,order=ORIGINAL):
    from qa.test_psb_720_crop import png
    import psd_icc
    ids=[];assert len(layers)==5
    boxes=bounds(W,H);raw=pixels(W,H)
    for row,i in zip(layers,order,strict=True):
        assert (row['name'],row['opacity'],row['visible'])==(NAMES[i],OPS[i]/255,True)
        assert tuple(row['psdRaster']['bounds'])==boxes[i]
        a=row['asset'];aid=a['id'];assert ID.fullmatch(aid);ids.append(aid)
        assert a['type']=='image' and a['hasAudio'] is False and (a['width'],a['height'])==(W,H)
        assert a['url']=='/media/'+aid and not ({'previewFilename','previewUrl'}&a.keys())
        meta=json.loads((media/(aid+'.json')).read_text())
        assert meta['filename']==aid+'.png' and meta['id']==aid and meta['type']=='image'
        dims,rgba,icc=png(media/(aid+'.png'))
        assert dims==(W,H) and rgba==expanded(W,H,boxes[i],raw[i]) and icc==psd_icc.srgb()
    assert len(set(ids))==5;paths(layers,order)
    return ids


def project(pid,layers=None):
    tracks=[dict(id='empty',type='visual',name='Empty',muted=False),dict(id='empty-audio',type='audio',name='Audio',muted=False)];clips=[];assets=[]
    for i,row in enumerate(layers or []):
        aid=row['asset']['id'];assets.append(dict(id=aid));tid=f'layer-{i}'
        tracks.append(dict(id=tid,type='visual',name=row['name'],muted=False,locked=False,
            psdRaster={'bounds':list(row['psdRaster']['bounds']),'folderPath':[dict(f) for f in row['psdRaster']['folderPath']]}))
        clips.append(dict(id=f'clip-{i}',kind='image',trackId=tid,assetId=aid,start=0,sourceIn=0,duration=4,x=.5,y=.5,scale=1,opacity=row['opacity']))
    return dict(version=1,id=pid,name='Owned nested PSD move',width=W,height=H,fps=30,tracks=tracks,assets=assets,clips=clips)


def exact_graph(actual,expected):
    assert (actual['width'],actual['height'],actual['fps'])==(W,H,30)
    assert len(actual['tracks'])==7 and len(actual['clips'])==5 and len(actual['assets'])==5
    assert [a['id'] for a in actual['assets']]==[a['id'] for a in expected['assets']]
    for key in ('tracks','clips'):
        for got,want in zip(actual[key],expected[key],strict=True):
            assert all(got.get(k)==v for k,v in want.items())


def independent_move(original):
    # Fixed data-only oracle corresponding to the separately tested actual
    # editor planner's exact five-track outer-folder operation. Not a UI call.
    from copy import deepcopy
    assert tuple(t['name'] for t in original['tracks'][2:])==NAMES
    paths(original['tracks'][2:])
    assert not any(t.get('locked') for t in original['tracks'][3:])
    p=deepcopy(original)
    p['tracks']=p['tracks'][:2]+[p['tracks'][i+2] for i in MOVED]
    return p


def exact_export(raw,*,w=W,h=H,order=ORIGINAL):
    # Strict independent parser for regular records/markers/planes.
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
    assert unpack('h')==(11,)
    boxes=bounds(w,h);plane_rows=pixels(w,h)
    assert order in (ORIGINAL,MOVED)
    expected=([0,'boundary',1,'boundary',2,'inner',3,'outer','boundary',4,'sibling'] if order==ORIGINAL
        else [0,'boundary',4,'sibling','boundary',1,'boundary',2,'inner',3,'outer'])
    for item in expected:
        if type(item)is int:
            l,t,sw,sh=boxes[item];op=OPS[item];marker=None;flag=8;name=NAMES[item]
        else:
            l=t=sw=sh=0;op=255;flag=24
            marker={'boundary':3,'inner':2,'outer':1,'sibling':1}[item]
            name={'boundary':'</Layer group>','inner':INNER[0],'outer':OUTER[0],'sibling':SIBLING[0]}[item]
        assert unpack('iiiiH')==(t,l,t+sh,l+sw,4)
        assert [unpack('hI') for _ in range(4)]==[(k,sw*sh+2) for k in (0,1,2,-1)]
        assert unpack('4s4sBBBB')==(b'8BIM',b'norm',op,0,flag,0)
        extra=memoryview(sized());assert extra[:8]==bytes(8)
        a=8;n=extra[a];a+=1
        label=bytes(extra[a:a+n]).decode('mac_roman');a+=n;a+=(-(n+1))%4
        tag=None
        while a<len(extra):
            sig,key,size=struct.unpack_from('>4s4sI',extra,a);a+=12
            assert sig==b'8BIM' and a+size<=len(extra)
            value=bytes(extra[a:a+size]);a+=size+size%2
            if key==b'luni':
                count=struct.unpack_from('>I',value)[0];assert count*2==len(value)-4
                label=value[4:].decode('utf-16-be')
            else:assert key==b'lsct' and tag is None;tag=value
        assert a==len(extra) and label==name
        assert tag==(None if marker is None else struct.pack('>I',marker)+(b'' if marker==3 else b'8BIMpass'))
    for item in expected:
        for k in range(4):
            assert unpack('H')==(0,)
            if type(item)is int:assert bytes(take(boxes[item][2]*boxes[item][3]))==plane_rows[item][k::4]
    assert 0<=info_end-pos<=1 and not any(take(info_end-pos))
    assert unpack('I')==(0,) and pos==end and unpack('H')==(0,)
    rgb=merged(w,h,order);assert bytes(take(3*w*h))==b''.join(rgb[k::4] for k in range(3))
    assert pos==len(f)
    return len(raw)


def fixture(directory):
    owned('--fixture',directory)
    from seatbelt_loopback_child import loopback_ok,reserved_denied
    from qa.guarded_psd_folder_move_http import EXPECTED
    stage('policy');loopback_ok();reserved_denied()
    subprocess.run([sys.executable,'-I','-B',str(HERE/'seatbelt_loopback_child.py'),'--child'],
                   check=True,timeout=4,stdin=subprocess.DEVNULL)
    body=build();source=directory/'source.psd';source.write_bytes(body);sha=digest(body)
    data=directory/'data';data.mkdir(mode=0o700);route='/api/psd/nested-folders';out='/api/psd/export-nested-folders'
    prior='a'*32;created='b'*32;edited='c'*32
    stage('server')
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True
        api.post('/api/save',project(prior));initial=inventory(data)
        stage('preview')
        report=api.post(route,body,409,capacity=5);assert report['digest']==sha and inventory(data)==initial
        stage('native')
        r=api.post(route,body,201,digest=sha,capacity=5);assert r['mode']=='nested-folders'
        layers=r['layers'];ids=exact_pixels(data/'media',layers);registered=inventory(data)
        assert set(registered)==set(initial)|{'media/'+aid+ext for aid in ids for ext in ('.png','.json')}
        assert all(registered[k]==v for k,v in initial.items())
        original=project(created,layers);api.post('/api/save',original)
        before=api.get('/api/project/'+created)['project'];exact_graph(before,original)
        # The real editor planner is independently exercised by Node DOM
        # mocks; this guarded HTTP witness uses only the fixed data ordering.
        moved=independent_move(original);moved['id']=edited
        api.post('/api/save',moved);after=api.get('/api/project/'+edited)['project'];exact_graph(after,moved)
        assert after['clips']==before['clips'] and after['assets']==before['assets']
        assert after['tracks']==before['tracks'][:2]+[before['tracks'][i+2] for i in MOVED]
        assert paths(after['tracks'][2:],MOVED)==paths(before['tracks'][2:])
        snap=inventory(data)
        assert set(snap)==set(registered)|{'projects/'+pid+'.cutstudio.json' for pid in (created,edited)}
        assert all(snap[k]==v for k,v in registered.items())
        stage('reexport')
        original_psd=api.post(out,dict(project=before,frame=1));exact_export(original_psd)
        exported=api.post(out,dict(project=after,frame=1));exact_export(exported,order=MOVED)
        assert original_psd[-3*P:]!=exported[-3*P:] and inventory(data)==snap
        report=api.post(route,exported,409,capacity=5);assert report['digest']==digest(exported) and inventory(data)==snap
        r2=api.post(route,exported,201,digest=digest(exported),capacity=5);assert r2['mode']=='nested-folders'
        ids2=exact_pixels(data/'media',r2['layers'],MOVED);assert set(ids).isdisjoint(ids2)
        saved=inventory(data);assert set(saved)==set(snap)|{'media/'+aid+ext for aid in ids2 for ext in ('.png','.json')}
        assert all(saved[k]==v for k,v in snap.items())
        stage('refusals')
        from copy import deepcopy
        locked=deepcopy(original);locked['tracks'][4]['locked']=True
        try:independent_move(locked)
        except AssertionError:pass
        else:raise AssertionError('locked data oracle accepted')
        split=deepcopy(original);split['tracks']=split['tracks'][:2]+[split['tracks'][i+2] for i in (0,1,4,2,3)]
        assert api.post('/api/save',split,400)['error'] and inventory(data)==saved
        assert api.post(out,dict(project=split,frame=1),400)['error'] and inventory(data)==saved
        assert exact_pixels(data/'media',layers)==ids
        assert source.read_bytes()==body and inventory(data)==saved
    stage('cleanup');stage('accepted')
    print('PSD_FOLDER_MOVE HTTP proof: '+json.dumps(EXPECTED,sort_keys=True),flush=True)


if __name__=='__main__':
    assert len(sys.argv)==3
    mode,directory=sys.argv[1],Path(sys.argv[2])
    if mode=='--fixture':fixture(directory)
    elif mode=='--serve':serve(directory)
    else:raise SystemExit(1)
