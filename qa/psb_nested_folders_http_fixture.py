"""Explicit owned PSB_NESTED_FOLDERS native HTTP fixture; no browser or SDK process."""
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
OPT='CUT_STUDIO_QA_GUARDED_PSB_NESTED_FOLDERS_HTTP'
FF='/opt/homebrew/bin/ffmpeg'
ID=re.compile(r'[0-9a-f]{32}')
CAP=2*1024*1024
PSB_CAP=12*1024*1024


def stage(name):
    print('PSB_NESTED_FOLDERS HTTP stage: '+name,flush=True)


def owned(mode,directory):
    assert mode in ('--fixture','--compressed-fixture','--serve')
    assert ROOT.parent==Path('/private/tmp') and ROOT==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('psb-nested-folders-http-owned-')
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
        print('PSB_NESTED_FOLDERS HTTP ready: '+str(app.server_port),flush=True)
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
            m=re.fullmatch(rb'PSB_NESTED_FOLDERS HTTP ready: ([0-9]{1,5})\n',line);assert m
            yield Api(int(m.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2)
                    raise RuntimeError('PSB_NESTED_FOLDERS server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):
        assert type(port) is int and 1024<port<=65535 and port!=8768
        self.port=port

    def call(self,method,route,status,body=None,*,digest=None,capacity=4):
        headers={'X-Cut-Studio':'local'}
        assert route in ('/api/health','/api/save','/api/psb/nested-folders','/api/psb/export-nested-folders','/api/psd/export-folders','/api/psd/nested-folders','/api/psb/editable-layers') or re.fullmatch(r'/api/project/[0-9a-f]{32}',route)
        assert method in ('GET','POST')
        if method=='POST':
            if route in ('/api/psb/nested-folders','/api/psd/nested-folders','/api/psb/editable-layers'):
                if route!='/api/psb/nested-folders':assert status==422 and digest is None
                assert type(body)is bytes and 0<len(body)<=PSB_CAP
                assert type(capacity)is int and 1<=capacity<=16
                headers.update({'Content-Type':'application/octet-stream','X-PSD-Max-Layers':str(capacity),
                    'X-PSD-Project-Width':'1280','X-PSD-Project-Height':'720'})
                if digest is not None:
                    assert re.fullmatch(r'[0-9a-f]{64}',digest)
                    headers.update({'X-PSD-Confirm-Loss':'1','X-PSB-Nested-Folder-Digest':digest})
            elif route in ('/api/psb/export-nested-folders','/api/psd/export-folders'):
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
                binary=route=='/api/psb/export-nested-folders' and status==200
                limit=PSB_CAP if binary else CAP
                data=resp.read(limit+1);assert len(data)<=limit
                if resp.status!=status:
                    kind='save' if route=='/api/save' else ('export' if route in ('/api/psb/export-nested-folders','/api/psd/export-folders') else ('other' if route!='/api/psb/nested-folders' else ('preview' if digest is None else 'import')))
                    print('PSB_NESTED_FOLDERS HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':resp.status}),flush=True)
                    raise AssertionError('HTTP mismatch')
                if binary:
                    assert resp.getheader('Content-Type')=='image/vnd.adobe.photoshop'
                    assert int(resp.getheader('Content-Length','0'))==len(data)
                    assert resp.getheader('Content-Disposition')=='attachment; filename="cut-studio-nested-folders.psb"'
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
NAMES=('Subject: 01','.Background','...','A/B\\C')
OPS=(255,191,223,128)
PATHS=((),(OUTER,),(OUTER,INNER),(OUTER,))


def bounds(w,h):
    return ((0,0,w,h),(w//8,h//6,w//4,h//3),(3*w//16,2*h//9,w//8,h//6),(0,0,w//4,2*h//9))


def sample(i,x,y):
    color=((40,110,195),(221,42,92),(6,236,68),(192,88,10))[i]
    a=(255,200,128,255)[i]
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


def merged(w,h):
    # Independently compute each region between crop edges. Within a row
    # region source colors repeat every four pixels; independent floating
    # arithmetic rounds per layer, not the product writer's integer routine.
    boxes=bounds(w,h)
    edges=sorted({0,w,*[x for l,t,sw,sh in boxes for x in (l,l+sw)]})
    def color(x,y):
        rgb=list(sample(0,x,y)[:3])
        for i,(l,t,sw,sh) in enumerate(boxes[1:],1):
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


def build(w=W,h=H,*,renamed=False,invalid=None,changed=False,compression=((0,0,0,0),0)):
    import psd_icc
    from qa.nested_psb_compression_wire import leaf_streams,merged_stream
    codes,merged_code=compression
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
        if name!=n.decode('mac_roman') or (invalid=='fallback' and name==NAMES[2]):
            uni=name.encode('utf-16-be');labels+=b'8BIMluni'+section(struct.pack('>I',len(uni)//2)+uni)
            if invalid=='fallback' and name==NAMES[2]:labels=labels[:1]+b'X'+labels[2:]
        if marker is not None:
            labels+=b'8BIMlsct'+section(struct.pack('>I',marker)+(b'' if marker==3 else b'8BIMpass'))
        if marker is None:
            planes=leaf_streams(data,sw,sh,codes,invalid if name==NAMES[2] else None)
        else:
            planes=[bytes(2)]*4
            if invalid=='groupCompressed' and marker==2:planes[0]=b'\0\1'
        record=struct.pack('>iiiiH',t,l,t+sh,l+sw,4)+b''.join(struct.pack('>hQ',k,len(p)) for k,p in zip((0,1,2,-1),planes))
        return record+b'8BIMnorm'+bytes((opacity,0,24 if marker is not None else 8,0))+section(bytes(8)+labels),b''.join(planes)
    leaves=[make(n,b,d,255 if invalid=='opaque' and i==3 else op) for i,(n,b,d,op) in enumerate(zip(NAMES,boxes,raw,OPS))]
    def boundary():return make('Boundary',(0,0,0,0),b'',255,3)
    def folder(name,closed):return make(name,(0,0,0,0),b'',255,2 if closed else 1)
    records=[leaves[0],boundary(),leaves[1],boundary(),leaves[2],folder(INNER[0],True),leaves[3],folder(outer,False)]
    if invalid=='unclosed':records.pop()
    if invalid=='thirdDepth':records.insert(4,boundary());records.insert(6,folder('Deep',False))
    if invalid!='wrongOrder':records.reverse()
    layer=struct.pack('>h',len(records))+b''.join(r for r,_ in records)+b''.join(p for _,p in records)
    layer+=bytes((-len(layer))%4)
    if invalid=='pad':layer=layer[:-1]+b'\x01'
    profile=psd_icc.srgb();icc=b'8BIM'+struct.pack('>HBBI',1039,0,0,len(profile))+profile+bytes(len(profile)%2)
    return (struct.pack('>4sH6sHIIHH',b'8BPS',2,bytes(6),3,h,w,8,3)+bytes(4)+
        section(b'' if invalid=='untagged' else icc)+struct.pack('>QQ',len(layer)+12+(1<<32 if invalid=='wideLength' else 0),len(layer))+layer+bytes(4)+merged_stream(b''.join(rgb[k::4] for k in range(3)),w,h,merged_code,invalid))


def expected_paths(renamed=False):
    return tuple(tuple((RENAME if renamed and n==OUTER[0] else n,c) for n,c in path) for path in PATHS)


def paths(rows,renamed=False):
    ids={};reverse={}
    for row,want in zip(rows,expected_paths(renamed),strict=True):
        path=row['psdRaster']['folderPath']
        assert [(f['name'],f['closed']) for f in path]==list(want)
        for i,f in enumerate(path):
            key=tuple((n,c) for n,c in want[:i+1]);ident=f['id']
            assert isinstance(ident,str) and ident
            assert ids.setdefault(key,ident)==ident and reverse.setdefault(ident,key)==key
    assert len(ids)==2
    return tuple(ids.values())


def exact_pixels(media,layers,*,renamed=False):
    from qa.test_psb_720_crop import png
    import psd_icc
    ids=[];assert len(layers)==4
    for row,name,op,box,raw in zip(layers,NAMES,OPS,bounds(W,H),pixels(W,H),strict=True):
        assert (row['name'],row['opacity'],row['visible'])==(name,op/255,True)
        assert tuple(row['psdRaster']['bounds'])==box
        a=row['asset'];aid=a['id'];assert ID.fullmatch(aid);ids.append(aid)
        assert a['type']=='image' and a['hasAudio'] is False and (a['width'],a['height'])==(W,H)
        assert a['url']=='/media/'+aid and not ({'previewFilename','previewUrl'}&a.keys())
        meta=json.loads((media/(aid+'.json')).read_text())
        assert meta['filename']==aid+'.png' and meta['id']==aid and meta['type']=='image'
        dims,rgba,icc=png(media/(aid+'.png'))
        assert dims==(W,H) and rgba==expanded(W,H,box,raw) and icc==psd_icc.srgb()
    assert len(set(ids))==4;paths(layers,renamed)
    return ids


def project(pid,layers=None,renamed=False):
    tracks=[dict(id='empty',type='visual',name='Empty',muted=False)];clips=[];assets=[]
    for i,row in enumerate(layers or []):
        aid=row['asset']['id'];assets.append(dict(id=aid));tid=f'layer-{i}'
        folder_path=[{**f,'name':RENAME if renamed and f['name']==OUTER[0] else f['name']} for f in row['psdRaster']['folderPath']]
        tracks.append(dict(id=tid,type='visual',name=row['name'],muted=False,
            psdRaster={'bounds':list(row['psdRaster']['bounds']),'folderPath':folder_path}))
        clips.append(dict(id=f'clip-{i}',kind='image',trackId=tid,assetId=aid,start=0,sourceIn=0,duration=4,x=.5,y=.5,scale=1,opacity=row['opacity']))
    return dict(version=1,id=pid,name='Owned nested PSB',width=W,height=H,fps=30,tracks=tracks,assets=assets,clips=clips)


def exact_graph(actual,layers,*,renamed=False):
    expected=project(actual['id'],layers,renamed)
    assert (actual['width'],actual['height'],actual['fps'])==(W,H,30)
    assert len(actual['tracks'])==5 and len(actual['clips'])==4 and len(actual['assets'])==4
    assert [a['id'] for a in actual['assets']]==[a['id'] for a in expected['assets']]
    for got,want in zip(actual['tracks'],expected['tracks'],strict=True):
        assert all(got.get(k)==v for k,v in want.items())
    for got,want in zip(actual['clips'],expected['clips'],strict=True):
        assert all(got.get(k)==v for k,v in want.items())
    return paths(actual['tracks'][1:],renamed)


def exact_export(raw,*,w=W,h=H,renamed=False,input_wire=False,compression=((0,0,0,0),0)):
    # Strict independent parser for regular records/markers/planes.
    import psd_icc
    f=memoryview(raw);pos=0
    def take(n):
        nonlocal pos
        assert type(n)is int and 0<=n<=len(f)-pos
        value=f[pos:pos+n];pos+=n;return value
    def unpack(fmt):return struct.unpack('>'+fmt,take(struct.calcsize('>'+fmt)))
    def sized():return bytes(take(unpack('I')[0]))
    assert unpack('4sH6sHIIHH')==(b'8BPS',2,bytes(6),3,h,w,8,3)
    assert unpack('I')==(0,) and sized()==psd_icc.resource_bytes(psd_icc.srgb())
    outer=unpack('Q')[0];end=pos+outer;info=unpack('Q')[0];info_end=pos+info
    assert outer==info+12 and info%4==0
    assert unpack('h')==(8,)
    boxes=bounds(w,h);plane_rows=pixels(w,h)
    from qa.nested_psb_compression_wire import leaf_streams,merged_stream,RAW
    assert input_wire or compression==RAW
    codes,merged_code=compression
    expected=['outer',3,'inner',2,'boundary',1,'boundary',0]
    for item in expected:
        if type(item)is int:
            l,t,sw,sh=boxes[item];op=OPS[item];marker=None;flag=8;name=NAMES[item]
        else:
            l=t=sw=sh=0;op=255;flag=24
            marker={'boundary':3,'inner':2,'outer':1}[item]
            name={'boundary':'Boundary' if input_wire else '</Layer group>','inner':INNER[0],'outer':RENAME if renamed else OUTER[0]}[item]
        assert unpack('iiiiH')==(t,l,t+sh,l+sw,4)
        planes=leaf_streams(plane_rows[item],sw,sh,codes) if type(item)is int else [bytes(2)]*4
        assert [unpack('hQ') for _ in range(4)]==[(k,len(p)) for k,p in zip((0,1,2,-1),planes,strict=True)]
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
        planes=leaf_streams(plane_rows[item],*boxes[item][2:],codes) if type(item)is int else [bytes(2)]*4
        for plane in planes:assert bytes(take(len(plane)))==plane
    assert 0<=info_end-pos<=3 and not any(take(info_end-pos))
    assert unpack('I')==(0,) and pos==end
    rgb=merged(w,h);wire=merged_stream(b''.join(rgb[k::4] for k in range(3)),w,h,merged_code)
    assert bytes(take(len(wire)))==wire
    assert pos==len(f)
    return len(raw)


def fixture(directory,*,compressed=False):
    assert type(compressed) is bool
    owned('--compressed-fixture' if compressed else '--fixture',directory)
    from seatbelt_loopback_child import loopback_ok,reserved_denied
    from qa.guarded_psb_nested_folders_http import EXPECTED,COMPRESSED_EXPECTED
    from qa.nested_psb_compression_wire import RAW,PROFILES,CASES
    stage('policy');loopback_ok();reserved_denied()
    subprocess.run([sys.executable,'-I','-B',str(HERE/'seatbelt_loopback_child.py'),'--child'],
                   check=True,timeout=4,stdin=subprocess.DEVNULL)
    profile=PROFILES[-1] if compressed else RAW
    body=build(compression=profile);changed=build(changed=True,compression=profile)
    if compressed:assert exact_export(body,input_wire=True,compression=profile)==len(body)
    assert body!=changed and len(body)<=PSB_CAP and len(changed)<=PSB_CAP
    source=directory/'source.psb';source.write_bytes(body);sha=digest(body)
    data=directory/'data';data.mkdir(mode=0o700);route='/api/psb/nested-folders';out='/api/psb/export-nested-folders'
    prior='a'*32;created='b'*32;edited='c'*32
    stage('server')
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True
        api.post('/api/save',project(prior));initial=inventory(data)
        stage('preview')
        if compressed:
            # Independently bound and verify each complete v2 wire before
            # entering its read-only preview. The selected mixed profile is
            # registered only after its exact digest is confirmed.
            seen=set()
            for candidate in PROFILES:
                raw=body if candidate==profile else build(compression=candidate)
                assert exact_export(raw,input_wire=True,compression=candidate)==len(raw)
                seen.add(digest(raw))
                report=api.post(route,raw,409)
                assert report['report']['issues']==[dict(code='nested_folder_ready',level='notice')]
                assert report['digest']==digest(raw) and inventory(data)==initial
            assert len(seen)==3 and set(profile[0])=={0,1,2,3} and {c[1] for c in PROFILES}=={1,2,3}
        report=api.post(route,body,409)
        assert report['report']['issues']==[dict(code='nested_folder_ready',level='notice')]
        assert report['digest']==sha and inventory(data)==initial
        assert api.post(route,changed,422,digest=sha)['report']['issues'][0]['level']=='block' and inventory(data)==initial
        stage('native')
        r=api.post(route,body,201,digest=sha);assert r['mode']=='nested-folders'
        layers=r['layers'];ids=exact_pixels(data/'media',layers);registered=inventory(data)
        assert set(registered)==set(initial)|{'media/'+aid+ext for aid in ids for ext in ('.png','.json')}
        assert all(registered[k]==v for k,v in initial.items())
        for pid,renamed in ((created,False),(edited,True)):
            # Data-only folder rename across exact members, not a browser/UI witness.
            p=project(pid,layers,renamed);api.post('/api/save',p);snap=inventory(data)
            assert exact_graph(api.get('/api/project/'+pid)['project'],layers,renamed=renamed)==exact_graph(p,layers,renamed=renamed)
            assert inventory(data)==snap
        assert set(snap)==set(registered)|{'projects/'+pid+'.cutstudio.json' for pid in (created,edited)}
        assert all(snap[k]==v for k,v in registered.items())
        stage('reexport')
        for pid,renamed in ((created,False),(edited,True)):
            p=api.get('/api/project/'+pid)['project'];exported=api.post(out,dict(project=p,frame=1))
            assert exact_export(exported,renamed=renamed)>0 and inventory(data)==snap
            report=api.post(route,exported,409);assert report['digest']==digest(exported) and inventory(data)==snap
        # Reimport the actual renamed PSB, require exact all source rasters
        # and structural equivalence; application-local UUIDs aren't serialized.
        r2=api.post(route,exported,201,digest=digest(exported));assert r2['mode']=='nested-folders'
        ids2=exact_pixels(data/'media',r2['layers'],renamed=True);assert set(ids).isdisjoint(ids2)
        # Parser-local group IDs are deterministically associated with each
        # structural node; the PSB has no Cut Studio project UUID field.
        assert paths(r2['layers'],True)==paths(layers,False)
        saved=inventory(data);assert set(saved)==set(snap)|{'media/'+aid+ext for aid in ids2 for ext in ('.png','.json')}
        assert all(saved[k]==v for k,v in snap.items())
        stage('refusals')
        original_cases=('wrong','concealed','opaque','unclosed','thirdDepth','untagged','wrongOrder','wideLength','pad','fallback')
        if compressed:
            for case in (*original_cases,*CASES):
                raw=build(invalid=case,compression=RAW if case in CASES else profile)
                for approval in (None,digest(raw)):
                    denied=api.post(route,raw,422,digest=approval)
                    assert denied['report']['issues'][0]['level']=='block' and inventory(data)==saved
            assert len(original_cases)==10 and len(CASES)==16
        else:
            for case in original_cases:
                denied=api.post(route,build(invalid=case),422)
                assert denied['report']['issues'][0]['level']=='block' and inventory(data)==saved
        for old in ('/api/psd/nested-folders','/api/psb/editable-layers'):
            denied=api.post(old,body,422)
            assert denied['report']['issues'][0]['level']=='block' and inventory(data)==saved
        for case in ('alias','folderAlias','crop','opacity','legacy','reopened'):
            p=project(created,layers)
            if case=='alias':p['clips'][2]['assetId']=p['clips'][1]['assetId']
            elif case=='folderAlias':p['tracks'][3]['psdRaster']['folderPath'][1]['id']=p['tracks'][3]['psdRaster']['folderPath'][0]['id']
            elif case=='crop':p['tracks'][3]['psdRaster']['bounds'][2]-=1
            elif case=='opacity':p['clips'][3]['opacity']=1
            elif case=='reopened':
                # Adjacent ordinary paint-order swap splits the outer
                # group around its loose base. Native save and export
                # both refuse; UI controls are verified separately only.
                p['tracks'][1],p['tracks'][2]=p['tracks'][2],p['tracks'][1]
                denied=api.post('/api/save',p,400)
                assert denied['error'] and inventory(data)==saved
            denied=api.post('/api/psd/export-folders' if case=='legacy' else out,dict(project=p,frame=1),400)
            assert denied['error'] and inventory(data)==saved
        assert exact_pixels(data/'media',layers)==ids
        assert source.read_bytes()==body and digest(source.read_bytes())==sha and inventory(data)==saved
    stage('cleanup');stage('accepted')
    print('PSB_NESTED_FOLDERS HTTP proof: '+json.dumps(COMPRESSED_EXPECTED if compressed else EXPECTED,sort_keys=True),flush=True)


if __name__=='__main__':
    assert len(sys.argv)==3
    mode,directory=sys.argv[1],Path(sys.argv[2])
    if mode in ('--fixture','--compressed-fixture'):fixture(directory,compressed=mode=='--compressed-fixture')
    elif mode=='--serve':serve(directory)
    else:raise SystemExit(1)
