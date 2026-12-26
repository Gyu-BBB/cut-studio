"""Explicit owned PSD_SMART_EXACT native HTTP fixture; no browser or SDK process."""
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
OPT='CUT_STUDIO_QA_GUARDED_PSD_SMART_EXACT_HTTP'
FF='/opt/homebrew/bin/ffmpeg'
ID=re.compile(r'[0-9a-f]{32}')
CAP=2*1024*1024
PSD_CAP=12*1024*1024


def stage(name):
    print('PSD_SMART_EXACT HTTP stage: '+name,flush=True)


def owned(mode,directory):
    assert mode in ('--fixture','--serve')
    assert ROOT.parent==Path('/private/tmp') and ROOT==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('psd-smart-exact-http-owned-')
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
        assert 1024<app.server_port<=65535 and app.server_port not in (8768,18768)
        print('PSD_SMART_EXACT HTTP ready: '+str(app.server_port),flush=True)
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
            m=re.fullmatch(rb'PSD_SMART_EXACT HTTP ready: ([0-9]{1,5})\n',line);assert m
            yield Api(int(m.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2)
                    raise RuntimeError('PSD_SMART_EXACT server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):
        assert type(port) is int and 1024<port<=65535 and port not in (8768,18768)
        self.port=port

    def call(self,method,route,status,body=None,*,digest=None,capacity=1):
        headers={'X-Cut-Studio':'local'}
        assert route in ('/api/health','/api/save','/api/psd/smart-exact','/api/psd/export-smart-exact') or re.fullmatch(r'/api/project/[0-9a-f]{32}',route)
        assert method in ('GET','POST')
        if method=='POST':
            if route=='/api/psd/smart-exact':
                assert type(body)is bytes and 0<len(body)<=PSD_CAP
                assert type(capacity)is int and 1<=capacity<=16
                headers.update({'Content-Type':'application/octet-stream','X-PSD-Max-Layers':str(capacity),
                    'X-PSD-Project-Width':'1280','X-PSD-Project-Height':'720'})
                if digest is not None:
                    assert re.fullmatch(r'[0-9a-f]{64}',digest)
                    headers.update({'X-PSD-Confirm-Loss':'1','X-PSD-Smart-Exact-Digest':digest})
            elif route=='/api/psd/export-smart-exact':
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
                binary=route=='/api/psd/export-smart-exact' and status==200
                limit=PSD_CAP if binary else CAP
                data=resp.read(limit+1);assert len(data)<=limit
                if resp.status!=status:
                    kind='save' if route=='/api/save' else ('export' if route=='/api/psd/export-smart-exact' else ('other' if route!='/api/psd/smart-exact' else ('preview' if digest is None else 'import')))
                    print('PSD_SMART_EXACT HTTP mismatch: '+json.dumps({'route':kind,'expected':status,'actual':resp.status}),flush=True)
                    raise AssertionError('HTTP mismatch')
                if binary:
                    assert resp.getheader('Content-Type')=='image/vnd.adobe.photoshop'
                    assert int(resp.getheader('Content-Length','0'))==len(data)
                    assert resp.getheader('Content-Disposition')=='attachment; filename="cut-studio-embedded-smart-source.psd"'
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


W,H=320,180
P=W*H
LABEL='Proof smart'
CASES=('external','alias','transform','cache','merged','id','alpha','extra','luniTrailing')
WIRE_CASES=('warpValueLong','warpOrderDouble','timeNumeratorDouble','frameCountDouble',
            'transformLong','descriptorNameNul','textIdNul','instanceNul','openFloat','emptyTailNul')


def authored(w=W,h=H,changed=False,invalid=None,*,binary_alpha=False):
    # The compact independent typed author encodes the verified schema
    # itself, not using any product writer/reader or descriptor functions.
    from qa.test_psd_smart_exact import make
    if invalid!='luniTrailing':return make(w,h,changed=changed,invalid=invalid,binary_alpha=binary_alpha)
    body,rgba,png=make(w,h,changed=changed,binary_alpha=binary_alpha)
    # Author a Unicode label with one undeclared extra UTF16 code unit.
    # Update all containing section lengths so only the malformed label is
    # the reason for rejection, not a truncated outer section.
    b=bytearray(body);color_at=26;res_at=color_at+4+struct.unpack_from('>I',b,color_at)[0]
    outer_at=res_at+4+struct.unpack_from('>I',b,res_at)[0];info_at=outer_at+4
    extra_at=info_at+4+2+18+4*6+12
    extra_size=struct.unpack_from('>I',b,extra_at)[0]
    payload=struct.pack('>I',len(LABEL))+LABEL.encode('utf-16-be')+b'\0\0'
    tag=b'8BIMluni'+struct.pack('>I',len(payload))+payload
    for at in (extra_at,info_at,outer_at):
        struct.pack_into('>I',b,at,struct.unpack_from('>I',b,at)[0]+len(tag))
    end=extra_at+4+extra_size;b[end:end]=tag
    return bytes(b),rgba,png


def wire_refusals(api,data,initial,first,second,body,changed,rgba,png,*,w=W,h=H,binary_alpha=False):
    # Exact correct digest in both independent malformed preview and
    # confirmed-apply paths. Every request must refuse while the registry
    # and prior project are still empty of smart imports.
    route='/api/psd/smart-exact'
    previews=confirmed=0;seen=set()
    for variant in WIRE_CASES:
        bad,pixels,encoded=authored(w,h,invalid=variant,binary_alpha=binary_alpha)
        pin=digest(bad)
        assert pin not in seen and pin!=digest(body) and (pixels,encoded)==(rgba,png)
        seen.add(pin)
        for approval in (None,pin):
            denied=api.post(route,bad,422,digest=approval)
            assert denied['report']['issues']==[dict(code='smart_exact_block',level='block')]
            assert not set(denied)&{'digest','asset','layers'}
            assert inventory(data)==initial and digest(bad)==pin
            assert first.read_bytes()==body and second.read_bytes()==changed
            if approval is None:previews+=1
            else:confirmed+=1
    assert previews==confirmed==len(WIRE_CASES)==10
    return previews,confirmed


def exact_pixels(media,row,png,rgba):
    from qa.test_psb_720_crop import png as decode_png
    import psd_icc
    assert (row['name'],row['opacity'],row['visible'])==(LABEL,1,True)
    a=row['asset'];aid=a['id'];assert ID.fullmatch(aid)
    assert a['name']==LABEL+'.png' and a['type']=='image' and a['hasAudio'] is False and (a['width'],a['height'])==(W,H)
    assert a['url']=='/media/'+aid and not ({'previewFilename','previewUrl'}&a.keys())
    path=media/(aid+'.png');assert path.read_bytes()==png
    meta=json.loads((media/(aid+'.json')).read_text())
    assert meta['filename']==path.name and meta['id']==aid and meta['type']=='image'
    dims,pixels,icc=decode_png(path)
    assert dims==(W,H) and pixels==rgba and icc==psd_icc.srgb()
    return aid


def project(pid,original=None,current=None):
    tracks=[dict(id='visual',type='visual',name=LABEL,muted=False)];clips=[];assets=[]
    if original:
        assert current;assets=[dict(id=aid) for aid in dict.fromkeys((original,current))]
        clips=[dict(id='smartclip',kind='image',assetId=current,trackId='visual',x=.5,y=.5,scale=1,opacity=1,start=0,
                    duration=4,sourceIn=0,linkedSource={'version':1,'originalId':original})]
    return dict(version=1,id=pid,name='Owned embedded smart source',width=1280,height=720,fps=30,
                tracks=tracks,assets=assets,clips=clips)


def exact_graph(actual,original,current):
    expected=project(actual['id'],original,current)
    assert (actual['width'],actual['height'],actual['fps'])==(1280,720,30)
    assert len(actual['tracks'])==1 and len(actual['clips'])==1
    assert [a['id'] for a in actual['assets']]==[a['id'] for a in expected['assets']]
    assert all(actual['tracks'][0].get(k)==v for k,v in expected['tracks'][0].items())
    assert all(actual['clips'][0].get(k)==v for k,v in expected['clips'][0].items())
    return (actual['clips'][0]['assetId'],actual['clips'][0]['linkedSource']['originalId'])


class Reader:
    """Independent binary cursor, no production PSD reader invocation."""
    def __init__(self,data):self.data=memoryview(data);self.pos=0
    def take(self,n):
        assert type(n)is int and 0<=n<=len(self.data)-self.pos
        p=self.pos;self.pos+=n;return bytes(self.data[p:p+n])
    def unpack(self,fmt):return struct.unpack('>'+fmt,self.take(struct.calcsize('>'+fmt)))
    def n(self,fmt):return self.unpack(fmt)[0]
    def section(self):return Reader(self.take(self.n('I')))
    def left(self):return len(self.data)-self.pos


def extracted(raw,w,h,*,binary_alpha=False,canonical=False):
    import psd_icc
    r=Reader(raw)
    merged_channels=4 if binary_alpha else 3
    assert r.unpack('4sH6sHIIHH')==(b'8BPS',1,bytes(6),merged_channels,h,w,8,3)
    assert r.n('I')==0
    resources=r.section();assert resources.take(resources.left())==psd_icc.resource_bytes(psd_icc.srgb())
    layers=r.section();info=layers.section();assert layers.n('I')==0
    assert info.unpack('hiiiiH')==(-1 if binary_alpha else 1,0,0,h,w,4)
    assert [info.unpack('hI') for _ in range(4)]==[(k,w*h+2) for k in (0,1,2,-1)]
    assert info.unpack('4s4sBBBB')==(b'8BIM',b'norm',255,0,8,0)
    extra=info.section();assert extra.take(8)==bytes(8)
    n=extra.n('B');name=extra.take(n).decode('mac_roman');assert not any(extra.take((-(n+1))%4))
    tags={}
    while extra.left():
        sig,key,size=extra.unpack('4s4sI');assert sig==b'8BIM' and key in (b'PlLd',b'SoLd',b'luni') and key not in tags
        if canonical and key in (b'PlLd',b'SoLd'):assert size%4==0
        tags[key]=extra.take(size);assert not any(extra.take(size%2))
    if b'luni' in tags:
        label=Reader(tags.pop(b'luni'));count=label.n('I');name=label.take(count*2).decode('utf-16-be');assert not label.left()
    assert set(tags)=={b'PlLd',b'SoLd'}
    planes=[]
    for _ in range(4):
        assert info.n('H')==0;planes.append(info.take(w*h))
    assert info.left()<=1 and not any(info.take(info.left()))
    sig,link,size=layers.unpack('4s4sI');assert sig==b'8BIM' and link==b'lnk2'
    if canonical:assert size%4==0
    blob=Reader(layers.take(size));assert not any(layers.take(size%2)) and not layers.left()
    length=blob.n('Q');item=Reader(blob.take(length))
    if canonical:assert blob.take((-length)%4)==bytes((-length)%4)
    assert not blob.left()
    assert item.unpack('4sI')==(b'liFD',7)
    ident=item.take(item.n('B')).decode('ascii')
    name_size=item.n('I');filename=item.take(name_size*2).decode('utf-16-be')
    mime,creator,n,opened=item.unpack('4s4sQB');assert (mime,creator,opened)==(b'png ',bytes(4),0)
    embedded=item.take(n)
    assert item.unpack('IdB')==(0,0.,0) and not item.left()
    assert r.n('H')==0 and r.left()==merged_channels*w*h
    merged=r.take(r.left())
    return name,tags,planes,ident,filename,embedded,merged


def exact_export(raw,original,rgba,png,*,w=W,h=H,binary_alpha=False):
    # Compare complete known descriptor bytes after normalizing only the
    # two freshly authored UUID fields. Validate cross-record identity and
    # exact PNG bytes rather than trusting the product smart parser.
    from qa.test_psd_smart_exact import ID as FIXED,INSTANCE
    name,tags,planes,ident,filename,embedded,rgb=extracted(raw,w,h,binary_alpha=binary_alpha,canonical=True)
    ref_name,ref_tags,_,ref_id,_,_,_=extracted(original,w,h,binary_alpha=binary_alpha)
    assert name==ref_name==LABEL and ref_id==FIXED and filename=='Embedded.png'
    uuid_pattern=r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}'
    assert re.fullmatch(uuid_pattern,ident) and ident!=FIXED
    placed=Reader(tags[b'PlLd']);assert placed.unpack('4sI')==(b'plcL',3)
    assert placed.take(placed.n('B')).decode('ascii')==ident
    normalized=tags[b'PlLd'].replace(ident.encode('ascii'),FIXED.encode('ascii'))
    ref_placed=ref_tags[b'PlLd'];assert normalized==ref_placed+bytes((-len(ref_placed))%4)
    sold=tags[b'SoLd'];assert sold.count(ident.encode('utf-16-be'))==1
    # Locate the second identity by comparing the independently authored
    # descriptor, whose exact field order and size are fixed in this profile.
    old_instance=INSTANCE.encode('utf-16-be');ref=ref_tags[b'SoLd']
    assert ref.count(old_instance)==1
    at=ref.index(old_instance)
    instance=sold[at:at+len(old_instance)].decode('utf-16-be')
    assert re.fullmatch(uuid_pattern,instance) and instance not in (ident,INSTANCE)
    normalized=sold.replace(ident.encode('utf-16-be'),FIXED.encode('utf-16-be')).replace(
        instance.encode('utf-16-be'),old_instance)
    assert normalized==ref+bytes((-len(ref))%4)
    assert embedded==png and planes==[rgba[i::4] for i in range(4)]
    count=4 if binary_alpha else 3
    assert rgb==b''.join(rgba[i::4] for i in range(count)) and len(rgb)==count*w*h
    return len(raw)


BINARY_CASES=("binaryAllZero","binaryAllOpaque","binaryHiddenRgb","binaryPartial",
              "binaryPositiveCount","binaryHeaderThree","binaryShortMerge",
              "binaryMergedAlpha","binaryPngMismatch","cache","merged")
def binary_refusals(api,data,initial,first,second,body,changed,*,w=W,h=H):
    route="/api/psd/smart-exact";seen=set()
    for variant in BINARY_CASES:
        bad,_,_=authored(w,h,invalid=variant,binary_alpha=True);pin=digest(bad)
        assert pin not in seen and pin not in (digest(body),digest(changed));seen.add(pin)
        for approval in (None,pin):
            denied=api.post(route,bad,422,digest=approval)
            assert denied["report"]["issues"]==[dict(code="smart_exact_block",level="block")]
            assert not set(denied)&{"digest","asset","layers"}
            assert inventory(data)==initial and digest(bad)==pin
            assert first.read_bytes()==body and second.read_bytes()==changed
    return len(seen)
def fixture(directory,*,binary_alpha=False):
    owned('--fixture',directory)
    from seatbelt_loopback_child import loopback_ok,reserved_denied
    from qa.guarded_psd_smart_exact_http import EXPECTED,BINARY_EXPECTED
    expected_proof=BINARY_EXPECTED if binary_alpha else EXPECTED
    stage('policy');loopback_ok();reserved_denied()
    subprocess.run([sys.executable,'-I','-B',str(HERE/'seatbelt_loopback_child.py'),'--child'],
                   check=True,timeout=4,stdin=subprocess.DEVNULL)
    body,rgba,png=authored(binary_alpha=binary_alpha);changed,rgba2,png2=authored(changed=True,binary_alpha=binary_alpha)
    first=directory/'original.psd';second=directory/'replacement.psd'
    first.write_bytes(body);second.write_bytes(changed)
    sha=digest(body);sha2=digest(changed);assert sha!=sha2 and png!=png2
    data=directory/'data';data.mkdir(mode=0o700)
    route='/api/psd/smart-exact';out='/api/psd/export-smart-exact'
    prior='a'*32;created='b'*32;replaced='c'*32;restored='d'*32
    stage('server')
    with endpoint(directory) as api:
        assert api.get('/api/health')['ok'] is True
        api.post('/api/save',project(prior));initial=inventory(data)
        stage('preview')
        for src,expected in ((body,sha),(changed,sha2)):
            report=api.post(route,src,409)
            assert report['report']['issues']==[dict(code='smart_exact_ready',level='notice')]
            assert report['digest']==expected and inventory(data)==initial
        assert api.post(route,changed,422,digest=sha)['report']['issues'][0]['level']=='block' and inventory(data)==initial
        assert wire_refusals(api,data,initial,first,second,body,changed,rgba,png,binary_alpha=binary_alpha)==(
            expected_proof['invalidWirePreviewRefused'],expected_proof['invalidWireConfirmedRefused'])
        assert expected_proof['wireRefusalsUnchangedBeforeRegistration'] is True and inventory(data)==initial
        if binary_alpha:
            assert set(rgba[3::4])==set(rgba2[3::4])=={0,255}
            assert all(all(v==0 for v in pixels[i:i+3]) for pixels in (rgba,rgba2) for i in range(0,len(pixels),4) if pixels[i+3]==0)
            assert binary_refusals(api,data,initial,first,second,body,changed)==expected_proof['invalidBinaryPreviewRefused']==expected_proof['invalidBinaryConfirmedRefused']
        stage('native')
        ids=[]
        for src,expected,pixels,png_bytes in ((body,sha,rgba,png),(changed,sha2,rgba2,png2)):
            r=api.post(route,src,201,digest=expected);assert r['mode']=='smart-exact' and len(r['layers'])==1
            ids.append(exact_pixels(data/'media',r['layers'][0],png_bytes,pixels))
        original,current=ids;assert original!=current
        registered=inventory(data)
        assert set(registered)==set(initial)|{'media/'+aid+ext for aid in ids for ext in ('.png','.json')}
        assert all(registered[k]==v for k,v in initial.items())
        for pid,aid in ((created,original),(replaced,current),(restored,original)):
            # Native linked source replacement/restore are represented by
            # project-data changes only; do not claim a browser gesture.
            p=project(pid,original,aid);api.post('/api/save',p);snap=inventory(data)
            assert exact_graph(api.get('/api/project/'+pid)['project'],original,aid)==(aid,original)
            assert inventory(data)==snap
        assert set(snap)==set(registered)|{'projects/'+pid+'.cutstudio.json' for pid in (created,replaced,restored)}
        assert all(snap[k]==v for k,v in registered.items())
        stage('reexport')
        replacement_output=None
        for pid,authored_raw,pixels,png_bytes in ((created,body,rgba,png),(replaced,changed,rgba2,png2),(restored,body,rgba,png)):
            p=api.get('/api/project/'+pid)['project']
            exported=api.post(out,dict(project=p,clipId='smartclip'))
            assert exact_export(exported,authored_raw,pixels,png_bytes,binary_alpha=binary_alpha)>0 and inventory(data)==snap
            report=api.post(route,exported,409);assert report['digest']==digest(exported) and inventory(data)==snap
            if pid==replaced:replacement_output=exported
        assert replacement_output
        r=api.post(route,replacement_output,201,digest=digest(replacement_output));assert r['mode']=='smart-exact'
        new=exact_pixels(data/'media',r['layers'][0],png2,rgba2);assert new not in ids
        saved=inventory(data);assert set(saved)==set(snap)|{'media/'+new+ext for ext in ('.png','.json')}
        assert all(saved[k]==v for k,v in snap.items())
        stage('refusals')
        for variant in CASES:
            bad,_,_=authored(invalid=variant)
            denied=api.post(route,bad,422);assert denied['report']['issues'][0]['level']=='block' and inventory(data)==saved
        for variant in ('notLinked','opacity','rotation','muted','wrongClip','rawLabel'):
            p=project(created,original,original);clip='smartclip'
            if variant=='notLinked':p['clips'][0].pop('linkedSource')
            elif variant=='opacity':p['clips'][0]['opacity']=.5
            elif variant=='rotation':p['clips'][0]['rotation']=3
            elif variant=='muted':p['tracks'][0]['muted']=True
            elif variant=='rawLabel':p['tracks'][0]['name']='Proof / smart'
            else:clip='absent'
            denied=api.post(out,dict(project=p,clipId=clip),400)
            assert denied['error'] and inventory(data)==saved
        assert first.read_bytes()==body and second.read_bytes()==changed and inventory(data)==saved
        assert (data/'media'/f'{original}.png').read_bytes()==png and (data/'media'/f'{current}.png').read_bytes()==png2
    stage('cleanup');stage('accepted')
    print('PSD_SMART_EXACT HTTP proof: '+json.dumps(expected_proof,sort_keys=True),flush=True)


if __name__=='__main__':
    assert len(sys.argv)==3
    mode,directory=sys.argv[1],Path(sys.argv[2])
    if mode in ('--fixture','--binary-fixture'):fixture(directory,binary_alpha=mode=='--binary-fixture')
    elif mode=='--serve':serve(directory)
    else:raise SystemExit(1)
