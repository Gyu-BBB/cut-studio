"""Explicit owned PSD_BOTTOM_FIRST_PAIR native HTTP fixture; no browser or SDK process."""
import contextlib
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import selectors
import struct
import zlib
import io
import signal
import stat
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
OPT='CUT_STUDIO_QA_GUARDED_PSD_BOTTOM_FIRST_PAIR_HTTP'
FF='/opt/homebrew/bin/ffmpeg'
ID=re.compile(r'[0-9a-f]{32}')
CAP=2*1024*1024
PSD_CAP=12*1024*1024


def stage(name):
    print('PSD_BOTTOM_FIRST_PAIR HTTP stage: '+name,flush=True)


def owned(mode,directory):
    assert mode in ('--fixture','--serve')
    assert ROOT.parent==Path('/private/tmp') and ROOT==ROOT.resolve(strict=True)
    assert sys.platform=='darwin' and os.uname().machine=='arm64'
    assert all(os.environ.get(k)=='1' for k in (OPT,'CUT_STUDIO_QA_OWNED_GROUP','CUT_STUDIO_QA_LOOPBACK_ONLY'))
    assert directory==Path(os.environ['CUT_STUDIO_QA_OWNED_TEMP'])==directory.resolve(strict=True)
    assert directory.parent==Path('/private/tmp') and directory.name.startswith('psd-bottom-first-pair-http-owned-')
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
    assert callable(getattr(sys,'_cut_psd_binding',None));sys._cut_psd_binding()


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
        print('PSD_BOTTOM_FIRST_PAIR HTTP ready: '+str(app.server_port),flush=True)
        try:app.serve_forever()
        except KeyboardInterrupt:pass


@contextlib.contextmanager
def endpoint(directory):
    env=dict(os.environ,CUT_STUDIO_DATA=str(directory/'data'))
    with subprocess.Popen([sys.executable,'-I','-S','-B','-c',sys._cut_psd_bootstrap_code,'serve',str(directory)],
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
            m=re.fullmatch(rb'PSD_BOTTOM_FIRST_PAIR HTTP ready: ([0-9]{1,5})\n',line);assert m
            yield Api(int(m.group(1)))
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill();proc.wait(timeout=2)
                    raise RuntimeError('PSD_BOTTOM_FIRST_PAIR server cleanup timeout') from None
            assert proc.returncode==0


class Api:
    def __init__(self,port):
        assert type(port) is int and 1024<port<=65535 and port not in (8768,18768);self.port=port
    def call(self,route,status,body=None,*,digest=None,capacity=2,profile='bottom-first-pair-v1'):
        headers={'X-Cut-Studio':'local'};incoming=route=='/api/psd/bottom-first-pair';outgoing=route=='/api/psd/export-bottom-first-pair'
        assert incoming or outgoing or route=='/api/health'
        if incoming:
            assert type(body) is bytes and 0<len(body)<=PSD_CAP
            headers.update({'Content-Type':'application/octet-stream','X-PSD-Wire-Order':profile,'X-PSD-Max-Layers':str(capacity)})
            if digest is not None:
                assert re.fullmatch(r'[0-9a-f]{64}',digest);headers.update({'X-PSD-Confirm-Loss':'1','X-PSD-Bottom-First-Digest':digest})
        elif outgoing:
            assert type(body) is dict and digest is None
            headers['Content-Type']='application/json';body=json.dumps(body,separators=(',',':')).encode();assert len(body)<=4096
        else:assert body is None
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',self.port,timeout=12)) as c:
            c.request('POST' if incoming or outgoing else 'GET',route,body=body,headers=headers)
            with c.getresponse() as resp:
                binary=outgoing and status==200;limit=PSD_CAP if binary else CAP;data=resp.read(limit+1);assert len(data)<=limit
                if resp.status!=status:
                    print('PSD_BOTTOM_FIRST_PAIR HTTP mismatch: '+json.dumps({'route':'export' if outgoing else 'preview' if incoming and digest is None else 'import' if incoming else 'other','expected':status,'actual':resp.status}),flush=True);raise AssertionError('HTTP mismatch')
                if binary:
                    assert resp.getheader('Content-Type')=='image/vnd.adobe.photoshop' and int(resp.getheader('Content-Length','0'))==len(data) and resp.getheader('Content-Disposition')=='attachment; filename="cut-studio-bottom-first-pair.psd"';return data
                assert resp.getheader('Content-Type','').startswith('application/json');return json.loads(data)

def sha(b):return hashlib.sha256(b).hexdigest()
def inventory(data):
    out={}
    for p in sorted(data.rglob('*')):
        s=p.lstat();assert s.st_uid==os.geteuid() and not s.st_mode&0o077 and len(out)<48
        key=str(p.relative_to(data))
        if stat.S_ISDIR(s.st_mode):out[key]=('dir',stat.S_IMODE(s.st_mode))
        else:assert stat.S_ISREG(s.st_mode) and s.st_nlink==1 and 0<s.st_size<=CAP;out[key]=('file',s.st_size,sha(p.read_bytes()))
    assert not list((data/'projects').iterdir()) and not list((data/'exports').iterdir())
    return out

W,H=8,6
BASE=bytes((12,45,78,255))*(W*H)
TOP=bytes(v for i in range(W*H) for v in ((0,0,0,0) if i%4==0 else (209,33,101,255)))
EXPECTED=b''.join(BASE[4*i:4*i+4] if i%4==0 else TOP[4*i:4*i+4] for i in range(W*H))
def parse_wire(data):
    # Independent struct offsets rather than product Reader/document functions.
    pos=26
    for _ in range(2):pos+=4+struct.unpack_from('>I',data,pos)[0]
    lm=struct.unpack_from('>I',data,pos)[0];merged_at=pos+4+lm;pos+=4
    size,n=struct.unpack_from('>Ih',data,pos);end=pos+4+size;pos+=6
    assert n==2
    names=[];layout=[]
    for _ in range(2):
        assert struct.unpack_from('>iiiiH',data,pos)==(0,0,H,W,4);pos+=18
        lengths=[]
        for key in (0,1,2,-1):
            k,s=struct.unpack_from('>hI',data,pos);assert (k,s)==(key,W*H+2);pos+=6;lengths.append(s)
        assert data[pos:pos+10]==b'8BIMnorm\xff\0';pos+=12
        extra=struct.unpack_from('>I',data,pos)[0];pos+=4
        name_len=data[pos+8];names.append(data[pos+9:pos+9+name_len].decode('ascii'));pos+=extra;layout.append(lengths)
    layers=[]
    for lengths in layout:
        planes=[]
        for length in lengths:
            assert data[pos:pos+2]==b'\0\0';planes.append(data[pos+2:pos+length]);pos+=length
        layers.append(bytes(v for pix in zip(*planes,strict=True) for v in pix))
    assert end-pos in (0,1) and not any(data[pos:end])
    assert data[merged_at:merged_at+2]==b'\0\0'
    rgb=data[merged_at+2:]
    return names,layers,rgb

def png(path):
    raw=path.read_bytes();assert raw[:8]==b'\x89PNG\r\n\x1a\n'
    f=io.BytesIO(raw[8:]);streams=[];icc=None;dims=None
    while True:
        n=struct.unpack('>I',f.read(4))[0];key=f.read(4);body=f.read(n)
        assert struct.unpack('>I',f.read(4))[0]==zlib.crc32(key+body)
        if key==b'IHDR':
            w,h,d,c,cm,fil,inter=struct.unpack('>IIBBBBB',body)
            assert (d,c,cm,fil,inter)==(8,6,0,0,0);dims=w,h
        elif key==b'iCCP':
            tag,value=body.split(b'\0',1);assert value[0]==0
            icc=zlib.decompress(value[1:])
        elif key==b'IDAT':streams.append(body)
        elif key==b'IEND':break
        else:raise AssertionError(key)
    assert not f.read()
    scan=zlib.decompress(b''.join(streams));stride=dims[0]*4+1
    assert len(scan)==stride*dims[1] and all(scan[i]==0 for i in range(0,len(scan),stride))
    rgba=b''.join(scan[i+1:i+stride] for i in range(0,len(scan),stride))
    return dims,rgba,icc

def registered(data,receipt,smart,prior):
    import psd_icc
    layers=receipt['layers'];assert receipt['mode']=='bottom-first-pair-v1' and [(r['name'],r['originalLayerIndex'],r['smartSource']) for r in layers]==[('Base',0,False),('Top',1,smart)]
    ids=[]
    for row,expected in zip(layers,(BASE,TOP),strict=True):
        a=row['asset'];ident=a['id'];assert ID.fullmatch(ident);ids.append(ident)
        assert row['visible'] is True and row['opacity']==1 and (a['width'],a['height'],a['type'],a['hasAudio'])==(W,H,'image',False) and a['url']=='/media/'+ident
        meta=json.loads((data/'media'/(ident+'.json')).read_text());assert meta['filename']==ident+'.png' and meta['id']==ident
        dims,rgba,profile=png(data/'media'/(ident+'.png'));assert dims==(W,H) and rgba==expected and profile==psd_icc.srgb()
    after=inventory(data);assert len(set(ids))==2 and set(after)==set(prior)|{'media/'+i+e for i in ids for e in ('.png','.json')} and all(after[k]==v for k,v in prior.items())
    return ids,after

def fixture(directory):
    owned('--fixture',directory)
    from seatbelt_loopback_child import loopback_ok,reserved_denied
    from qa.guarded_psd_bottom_first_pair_http import EXPECTED as PROOF
    import psd_bottom_first_pair as pair
    stage('policy');loopback_ok();reserved_denied()
    subprocess.run([sys.executable,'-I','-S','-B','-c',sys._cut_psd_bootstrap_code,'control'],check=True,timeout=4,stdin=subprocess.DEVNULL)
    body=pair.write(W,H,'Base',BASE,'Top',TOP);changed=pair.write(W,H,'Base',BASE,'Changed',TOP)
    assert body!=changed and parse_wire(body)==(['Base','Top'],[BASE,TOP],b''.join(EXPECTED[i::4] for i in range(3)))
    source=directory/'source.psd';source.write_bytes(body);data=directory/'data';data.mkdir(mode=0o700)
    incoming='/api/psd/bottom-first-pair';outgoing='/api/psd/export-bottom-first-pair'
    stage('server')
    with endpoint(directory) as api:
        assert api.call('/api/health',200)['ok'] is True;initial=inventory(data)
        stage('preview');preview=api.call(incoming,409,body);assert preview['digest']==sha(body) and preview['report']=={'profile':'bottom-first-pair-v1','width':W,'height':H,'layerCount':2,'wireOrder':['base','top'],'smartTop':False} and inventory(data)==initial
        stage('native');ids,current=registered(data,api.call(incoming,201,body,digest=preview['digest']),False,initial)
        original_ids=ids;original_top=(data/'media'/(ids[1]+'.png')).read_bytes();original_base=(data/'media'/(ids[0]+'.png')).read_bytes()
        stage('reexport');exports=[]
        for smart in (False,True):
            req={'profile':'bottom-first-pair-v1','base':{'assetId':ids[0],'name':'Base'},'top':{'assetId':ids[1],'name':'Top'},'smartTop':smart}
            old=current;r=api.call(outgoing,409,req);assert r['report']['smartTop'] is smart and inventory(data)==old
            binding={'profile':req['profile'],'width':W,'height':H,'smartTop':smart,'base':{**req['base'],'sha256':sha(original_base)},'top':{**req['top'],'sha256':sha(original_top)}}
            assert r['digest']==sha(json.dumps(binding,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
            raw=api.call(outgoing,200,{**req,'confirmationDigest':r['digest']});assert parse_wire(raw)==(['Base','Top'],[BASE,TOP],b''.join(EXPECTED[i::4] for i in range(3))) and inventory(data)==old
            if smart:assert raw.count(original_top)==1
            else:assert original_top not in raw
            rp=api.call(incoming,409,raw);assert rp['digest']==sha(raw) and rp['report']['smartTop'] is smart and inventory(data)==old
            newids,current=registered(data,api.call(incoming,201,raw,digest=rp['digest']),smart,old)
            if smart:assert (data/'media'/(newids[1]+'.png')).read_bytes()==original_top
            exports.append((req,r['digest'],raw))
        stage('refusals')
        for bad,kwargs in ((body,{'digest':'0'*64}),(changed,{'digest':sha(body)}),(body,{'profile':'legacy'}),(body,{'capacity':1})):
            api.call(incoming,422,bad,**kwargs);assert inventory(data)==current
        req,digest,_=exports[-1]
        invalid=({**req,'confirmationDigest':'0'*64},{**req,'confirmationDigest':digest,'smartTop':False},{**req,'confirmationDigest':digest,'top':{'assetId':ids[1],'name':'Changed'}},{**req,'project':{}},{**req,'top':{'assetId':ids[0],'name':'Top'}})
        for bad in invalid:api.call(outgoing,400,bad);assert inventory(data)==current
        path=data/'media'/(ids[1]+'.png');path.unlink();pair.png(path,W,H,bytes((88,21,97,255))*(W*H))
        changed_inventory=inventory(data);assert changed_inventory!=current
        api.call(outgoing,400,{**req,'confirmationDigest':digest});assert inventory(data)==changed_inventory
        path.unlink();path.write_bytes(original_top);assert inventory(data)==current
        assert source.read_bytes()==body and (data/'media'/(original_ids[0]+'.png')).read_bytes()==original_base and (data/'media'/(original_ids[1]+'.png')).read_bytes()==original_top
        assert not list((data/'projects').iterdir()) and not list((data/'exports').iterdir())
    stage('cleanup');stage('accepted');print('PSD_BOTTOM_FIRST_PAIR HTTP proof: '+json.dumps(PROOF,sort_keys=True),flush=True)

if __name__=='__main__':
    assert len(sys.argv)==3
    mode,directory=sys.argv[1],Path(sys.argv[2])
    if mode=='--fixture':fixture(directory)
    elif mode=='--serve':serve(directory)
    else:raise SystemExit(1)
