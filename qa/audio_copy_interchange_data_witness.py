"""Explicit scoped data-only witness for public audio-copy loss prevention.

No HTTP listener, socket, worker, FFmpeg/FFprobe, SDK, plugin or host.
The actual native Handler operates on in-memory request/response streams.
Only privately authored silent WAVs and synthetic JSON registrations are used.
The process audit is a test assertion, not a replacement OS sandbox.
"""
from __future__ import annotations
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import re
import sys
import tempfile
from types import SimpleNamespace
import wave
import zipfile

MODE='CUT_STUDIO_QA_AUDIO_COPY_INTERCHANGE_DATA_WITNESS'
SOURCE=Path(__file__).resolve().parents[1]
PREFIX=Path('/opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13')
SPEC=('appleEq','appleHighpass','appleDynamics','fixedVst3Gain')
FRAMES=24000
RATE=48000
ROUTES={'/api/save','/api/relink','/api/project-migration/check','/api/project-migration/copy'}
ERROR='AUDIO_COPY_DATA_WITNESS_REFUSED'
ALLOWLIST_SHA='a68ad8362f341d9b6f251d4185b5a95b342ff63d19624f793d26836b7e56982d'
ENV={'PATH':'/usr/bin:/bin','LC_ALL':'C','LANG':'C',MODE:'1'}
MAC_CF_ENV='__CF_USER_TEXT_ENCODING'


def need(condition):
    if not condition:raise ValueError(ERROR)


def sha(raw):return hashlib.sha256(raw).hexdigest()


def json_bytes(value):return json.dumps(value,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def silent(bits):
    need(bits in (16,24))
    out=io.BytesIO()
    with wave.open(out,'wb') as w:
        w.setparams((2,bits//8,RATE,0,'NONE','not compressed'))
        w.writeframes(bytes(FRAMES*2*(bits//8)))
    return out.getvalue()


def registration(ident,bits,key=None):
    need(key is None or key in SPEC)
    value={'id':ident,'name':ident+'.wav','filename':ident+'.wav','url':'/media/'+ident,
           'type':'audio','width':0,'height':0,'duration':.5,'hasAudio':True,
           'appleEqPcmSource':{'frames':FRAMES,'bits':bits},'nativeWavSamples':FRAMES,
           'aafStereoSource':True,'aafStereoPcmSource':{'samples':FRAMES,'bits':bits}}
    if key:
        recipe={'sourceId':'source','frames':FRAMES}
        if key=='appleEq':recipe.update(recipeVersion=2,gainDb=6,centerHz=1000,bandwidthOctaves=.5,inputPcmSha256=sha(bytes(FRAMES*8)))
        elif key=='appleHighpass':recipe.update(recipeVersion=2,cutoffHz=120,inputPcmSha256=sha(bytes(FRAMES*8)))
        elif key=='appleDynamics':recipe.update(recipeVersion=1,thresholdDb=-25,inputPcmSha256=sha(bytes(FRAMES*8)))
        else:recipe.update(schema='cut-studio.fixed-vst3-gain-copy.v1',stateHex='4353473102000000',
                           inputPcmSha256=sha(bytes(FRAMES*4)),outputPcmSha256=sha(bytes(FRAMES*6)))
        value[key]=recipe
    return value


def draft(ident,assets,clip_asset):
    return {'id':ident,'version':1,'name':ident,'width':1280,'height':720,'fps':25,
            'tracks':[{'id':'audio','type':'audio','name':'Audio'}],
            'assets':[{'id':aid} for aid in assets],
            'clips':[{'id':'clip','kind':'audio','trackId':'audio','assetId':clip_asset,
                      'start':0,'sourceIn':.04,'duration':.2,'volume':1}]}


def stamp(st):
    return (st.st_dev,st.st_ino,st.st_uid,st.st_mode,st.st_nlink,st.st_size,st.st_mtime_ns,st.st_ctime_ns)


def startup_environment(environment,uid):
    # macOS may add this single CoreFoundation process-encoding hint even
    # after env -i. Never pass it on to the app, or accept any unrelated key.
    actual=dict(environment)
    if MAC_CF_ENV in actual:
        value=actual.pop(MAC_CF_ENV)
        match=re.fullmatch(r'0x([0-9A-Fa-f]{1,8}):0x[0-9A-Fa-f]{1,8}:0x[0-9A-Fa-f]{1,8}',value) if type(value) is str else None
        need(match is not None and int(match[1],16)==uid)
    need(actual==ENV)
    return actual


def boundary():
    f=sys.flags
    need(sys.platform=='darwin' and os.uname().machine=='arm64' and sys.version_info[:3]==(3,13,3)
         and sys.implementation.name=='cpython' and f.isolated and f.no_site and f.no_user_site
         and f.dont_write_bytecode and f.ignore_environment and f.safe_path and not f.optimize
         and Path(sys.executable).resolve(strict=True)==PREFIX/'bin/python3.13'
         and Path(sys._base_executable).resolve(strict=True)==PREFIX/'bin/python3.13'
         and all(Path(x)==PREFIX for x in (sys.prefix,sys.base_prefix,sys.exec_prefix,sys.base_exec_prefix))
         and sys.path==[str(PREFIX/'lib/python313.zip'),str(PREFIX/'lib/python3.13'),str(PREFIX/'lib/python3.13/lib-dynload')]
         and SOURCE.parent==Path('/private/tmp') and SOURCE.name=='cut-hidden-ffmpeg-integrated-195'
         and Path.cwd()==SOURCE and 'site' not in sys.modules)
    expected=startup_environment(os.environ,os.geteuid())
    os.environ.pop(MAC_CF_ENV,None)
    need(dict(os.environ)==expected)


def pinned_source_paths(source):
    # Parent independently checks the exact clean witness commit before
    # launch. Within the fixed checkout, pin every permitted source open by
    # explicit path and reviewed source-byte digest, not a broad extension.
    def read(path,cap):
        with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
            before=os.fstat(f.fileno())
            need(stat.S_ISREG(before.st_mode) and before.st_uid==os.geteuid() and
                 before.st_nlink==1 and not before.st_mode&0o022 and 0<before.st_size<=cap)
            raw=f.read(cap+1)
            need(len(raw)==before.st_size and stamp(before)==stamp(os.fstat(f.fileno()))==stamp(path.lstat()))
            return raw
    raw=read(source/'qa/audio_copy_interchange_source_allowlist.json',65536)
    need(sha(raw)==ALLOWLIST_SHA)
    rows=json.loads(raw)
    need(type(rows) is dict and len(rows)==411 and 'VERSION' in rows and 'server.py' in rows)
    total=0;allowed=set()
    for name,digest in sorted(rows.items()):
        need(type(name) is str and (name=='VERSION' or re.fullmatch(r'[A-Za-z0-9_]+\.py',name)) and
             type(digest) is str and re.fullmatch(r'[0-9a-f]{64}',digest))
        path=source/name;data=read(path,2*1024**2);total+=len(data)
        need(total<=16*1024**2 and sha(data)==digest)
        allowed.add(path)
    return frozenset(allowed)


class AuditBoundary:
    """Trusted Python fixture boundary, not protection from native syscall code."""
    PROCESS={'os.exec','os.system','os.fork','os.forkpty','os.posix_spawn','os.spawn','pty.spawn'}
    DENY={'os.chdir','os.chroot','os.symlink','os.chmod','os.chown','os.chflags',
          'os.truncate','os.utime','os.setxattr','os.removexattr','os.getxattr','os.listxattr',
          'os.mknod','os.mkfifo','os.walk','os.fwalk','glob.glob','glob.glob/2','os.kill','os.killpg',
          'os.putenv','os.unsetenv','os.setuid','os.setgid','os.setreuid','os.setregid','os.setgroups'}
    def __init__(self,root,source,prefix,allowed):
        self.root=Path(root);self.source=Path(source);self.prefix=Path(prefix);self.allowed=frozenset(allowed)
        self.denied=[];self.descriptors={}
    def deny(self,event):
        self.denied.append(event)
        raise RuntimeError(ERROR)
    def path(self,value,event):
        if not isinstance(value,(str,bytes,Path)):self.deny(event)
        p=Path(os.fsdecode(value))
        if not p.is_absolute() or p!=p.resolve(strict=False):self.deny(event)
        return p
    def owned(self,p,event):
        if not p.is_relative_to(self.root):self.deny(event)
        return p
    def directory(self,p,event):
        if p==self.source:return
        if p.is_relative_to(self.prefix/'lib/python3.13') and not any(x in p.parts for x in ('site-packages','dist-packages')):return
        self.owned(p,event)
    def readable(self,p):
        if p.is_relative_to(self.root) or p in self.allowed:return True
        if p.is_relative_to(self.prefix/'lib/python3.13') and not any(x in p.parts for x in ('site-packages','dist-packages')):return True
        if p==self.prefix/'lib/python313.zip':return True
        if p.parent==self.source/'__pycache__' and p.name.endswith('.'+sys.implementation.cache_tag+'.pyc'):
            name=p.name.removesuffix('.'+sys.implementation.cache_tag+'.pyc')+'.py'
            return self.source/name in self.allowed and not p.exists()
        return False
    def verified_fd(self,fd):
        row=self.descriptors.get(fd)
        if row is None:return False
        path,identity=row
        try:
            current=os.fstat(fd);live=path.lstat()
            return (stat.S_ISREG(current.st_mode) and stamp(current)==identity==stamp(live))
        except OSError:return False
    def track_open(self,raw_open,path,flags,mode=0o777,*,dir_fd=None):
        p=self.owned(self.path(path,'os.open.bound'),'os.open.bound')
        if (dir_fd is not None or p.parent!=self.root/'media' or p.suffix!='.json' or
            flags!=os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK):
            self.deny('os.open.bound')
        fd=raw_open(p,flags,mode)
        try:
            st=os.fstat(fd)
            if (not stat.S_ISREG(st.st_mode) or st.st_uid!=os.geteuid() or st.st_nlink!=1
                or st.st_mode&0o077 or stamp(st)!=stamp(p.lstat())):
                self.deny('os.open.bound')
            self.descriptors[fd]=(p,stamp(st))
            return fd
        except BaseException:
            os.close(fd);raise
    def audit(self,event,args):
        if event.startswith(('socket.','subprocess.','ctypes.')) or event in self.PROCESS|self.DENY:
            self.deny(event)
        if event=='open':
            name,_,flags=args
            if type(flags) is not int:self.deny(event)
            writing=bool(flags&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND))
            if isinstance(name,int):
                if writing or not self.verified_fd(name):self.deny(event)
            else:
                p=self.path(name,event)
                if (writing and not p.is_relative_to(self.root)) or (not writing and not self.readable(p)):
                    self.deny(event)
        elif event in ('os.listdir','os.scandir'):
            self.directory(self.path(args[0],event),event)
        elif event in ('os.remove','os.rmdir','os.mkdir'):
            if args[-1] not in (-1,None):self.deny(event)
            self.owned(self.path(args[0],event),event)
        elif event in ('os.rename','os.link'):
            if len(args)!=4 or any(x not in (-1,None) for x in args[2:]):self.deny(event)
            source=self.owned(self.path(args[0],event),event)
            target=self.owned(self.path(args[1],event),event)
            if event=='os.link':
                try:st=source.lstat()
                except OSError:self.deny(event)
                if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.geteuid() or st.st_nlink!=1 or target.exists():
                    self.deny(event)
        elif event.startswith('shutil.'):
            self.deny(event)


def audit_policy(root,source,prefix,allowed):
    return AuditBoundary(root,source,prefix,allowed)


def call(server,route,value=None,*,get=False,revision=None):
    # Fixed route allowlist. No real socket/connection is created.
    need((get and route.startswith('/api/project/')) or (not get and route in ROUTES))
    body=b'' if get else json_bytes(value)
    need(len(body)<=128*1024)
    h=object.__new__(server.Handler)
    h.server=SimpleNamespace(server_port=18879)
    h.command='GET' if get else 'POST'
    h.path=route
    h.headers={'Host':'127.0.0.1:18879','X-Cut-Studio':'local','Content-Length':str(len(body))}
    if revision is not None:h.headers['X-Cut-Revision']=revision
    h.rfile=io.BytesIO(body);h.wfile=io.BytesIO()
    status=[]
    h.send_response=lambda code:status.append(code)
    h.send_header=lambda *_:None
    h.end_headers=lambda:None
    (server.Handler.do_GET if get else server.Handler.do_POST)(h)
    need(len(status)==1 and len(h.wfile.getvalue())<=256*1024)
    return status[0],json.loads(h.wfile.getvalue())


def bounded_fixture_bytes(path,st):
    with path.open('rb') as f:
        need(stamp(st)==stamp(os.fstat(f.fileno())))
        raw=f.read(st.st_size+1)
        need(len(raw)==st.st_size and stamp(st)==stamp(os.fstat(f.fileno()))==stamp(path.lstat()))
    return raw


def inventory(root):
    # Exact bounded generated tree including root ZIP, held WAV when renamed,
    # exports/recovery and directory inventory. No symlinks or external walk.
    rows={};total=0
    identity=root.lstat()
    need(stat.S_ISDIR(identity.st_mode) and identity.st_uid==os.geteuid() and not identity.st_mode&0o077)
    def visit(path,depth):
        nonlocal total
        need(depth<=2 and len(rows)<64)
        st=path.lstat();rel=path.relative_to(root).as_posix()
        need(st.st_uid==os.geteuid() and st.st_dev==identity.st_dev and not st.st_mode&0o077)
        if stat.S_ISDIR(st.st_mode):
            need(rel in ('.','media','projects','exports','recovery'))
            rows[rel]={'directory':True}
            for child in sorted(path.iterdir()):visit(child,depth+1)
        else:
            need(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and 0<st.st_size<=512*1024)
            need(rel in ('ordinary.zip','held.wav') or
                 re.fullmatch(r'media/(source|replacement|derived[0-3])\.(json|wav)',rel) or
                 re.fullmatch(r'projects/(fixture[0-3]|missing[0-3]|missing-source[0-3]|[0-9a-f]{32})\.cutstudio\.json',rel))
            total+=st.st_size;need(total<=2*1024**2)
            rows[rel]={'bytes':st.st_size,'sha256':sha(bounded_fixture_bytes(path,st))}
    visit(root,0)
    need('refused.zip' not in rows)
    return rows


def refused(thunk,message):
    try:thunk()
    except ValueError as exc:need(str(exc)==message)
    else:raise ValueError(ERROR)


def write_registration(root,record,bits):
    ident=record['id']
    (root/'media'/(ident+'.json')).write_bytes(json_bytes(record))
    (root/'media'/(ident+'.wav')).write_bytes(silent(bits))


def observe(server,root):
    import project_package
    import audio_copy_provenance as provenance
    need(server.DATA==root and server.MEDIA==root/'media' and server.PROJECTS==root/'projects')
    for name in ('media','projects','exports','recovery'):(root/name).mkdir(mode=0o700)
    for ident in ('source','replacement'):write_registration(root,registration(ident,16),16)
    for i,key in enumerate(SPEC):
        write_registration(root,registration('derived'+str(i),24,key),24)
    proof={'ordinaryPackageExact':False,'nativeSaveReopen':0,'zipRefusals':0,'exchangeRefusals':0,
           'sameRegistryMigrationExact':0,'alteredMigrationRefused':0,'missingDerivedRefused':0,
           'derivedReplacementRefused':0,'ordinaryRelinkUnchanged':False,'refusalsUnchanged':True,
           'fixtureOnly':True,'workerExecuted':False,'browserVerified':False,'hostVerified':False,
           'renderVerified':False,'mcpVerified':False}
    ordinary=draft('ordinary',['source'],'source')
    normalized=server.validate(ordinary)
    out=root/'ordinary.zip'
    project_package.export(out,normalized,server.read_asset,{'.wav'})
    with zipfile.ZipFile(out) as z:
        manifest=json.loads(z.read('manifest.json'))
        need(set(z.namelist())=={'manifest.json','media/000.wav'}
             and manifest['project']==normalized|{'assets':[{'id':'source'}]}
             and z.read('media/000.wav')==silent(16))
    proof['ordinaryPackageExact']=True
    for i,key in enumerate(SPEC):
        aid='derived'+str(i);raw=draft('fixture'+str(i),['source',aid],aid)
        real,path=server.read_asset(aid)
        need(path.read_bytes()==silent(24) and real==registration(aid,24,key))
        status,body=call(server,'/api/save',raw)
        need(status==200 and body['project']['assets'][1][key]==real[key])
        native=body['project']
        need(call(server,'/api/project/'+raw['id'],get=True)==(200,{'project':native}))
        proof['nativeSaveReopen']+=1
        message=provenance.VST3_DEPEND if key=='fixedVst3Gain' else provenance.APPLE_DEPEND
        before=inventory(root)
        for form in (raw,native):
            target=root/'refused.zip'
            refused(lambda:project_package.export(target,form,server.read_asset,{'.wav'}),message)
            need(not target.exists() and inventory(root)==before)
            proof['zipRefusals']+=1
            refused(lambda:server.exchange_project(form),message)
            need(inventory(root)==before);proof['exchangeRefusals']+=1
        status,report=call(server,'/api/project-migration/check',native)
        need(status==200 and report['canCopy'] is True)
        status,copied=call(server,'/api/project-migration/copy',native,revision=report['revision'])
        need(status==201 and copied['project']['id']!=native['id']
             and copied['project']==native|{'id':copied['project']['id']})
        need(call(server,'/api/project/'+copied['project']['id'],get=True)==(200,copied))
        proof['sameRegistryMigrationExact']+=1
        altered=json.loads(json_bytes(native));altered['assets'][1][key]['sourceId']='different'
        before=inventory(root)
        status,report=call(server,'/api/project-migration/check',altered)
        need(status==200 and report['canCopy'] is False)
        status,_=call(server,'/api/project-migration/copy',altered,revision=report['revision'])
        need(status==409 and inventory(root)==before)
        proof['alteredMigrationRefused']+=1
        # Write deliberately stripped saved metadata as a separate, owned
        # project fixture. Normal save would restore canonical metadata.
        stripped=json.loads(json_bytes(native));stripped['id']='missing'+str(i)
        del stripped['assets'][1][key]
        (root/'projects'/(stripped['id']+'.cutstudio.json')).write_bytes(json_bytes(stripped))
        held=root/'held.wav'
        path.rename(held)
        try:
            need(server.read_relink_asset_metadata(aid)==real)
            before=inventory(root)
            status,error=call(server,'/api/relink',{'id':stripped['id'],'mapping':{aid:'replacement'}})
            need(status==400 and error['error']==message and inventory(root)==before)
            proof['missingDerivedRefused']+=1
        finally:held.rename(path)
        plain=server.validate(draft('missing-source'+str(i),['source'],'source'))
        (root/'projects'/(plain['id']+'.cutstudio.json')).write_bytes(json_bytes(plain))
        original=root/'media/source.wav';original.rename(held)
        try:
            before=inventory(root)
            status,error=call(server,'/api/relink',{'id':plain['id'],'mapping':{'source':aid}})
            need(status==400 and error['error']==message and inventory(root)==before)
            proof['derivedReplacementRefused']+=1
            if i==0:
                status,answer=call(server,'/api/relink',{'id':plain['id'],'mapping':{'source':'replacement'}})
                need(status==200 and answer['project']['clips'][0]['assetId']=='replacement'
                     and inventory(root)==before)
                proof['ordinaryRelinkUnchanged']=True
        finally:held.rename(original)
    need(proof==EXPECTED)
    return proof


EXPECTED={'ordinaryPackageExact':True,'nativeSaveReopen':4,'zipRefusals':8,'exchangeRefusals':8,
          'sameRegistryMigrationExact':4,'alteredMigrationRefused':4,'missingDerivedRefused':4,
          'derivedReplacementRefused':4,'ordinaryRelinkUnchanged':True,'refusalsUnchanged':True,
          'fixtureOnly':True,'workerExecuted':False,'browserVerified':False,'hostVerified':False,
          'renderVerified':False,'mcpVerified':False}


def cleanup_owned(root,identity):
    # Absolute path operations only; no fd-relative open after audit.
    # Never follow a symlink or traverse a replacement directory identity.
    count=0
    need((root.lstat().st_dev,root.lstat().st_ino)==identity)
    def clean(path,depth):
        nonlocal count
        count+=1
        st=path.lstat()
        need(depth<=3 and count<=64 and st.st_uid==os.geteuid() and st.st_dev==identity[0])
        if stat.S_ISDIR(st.st_mode):
            need(not st.st_mode&0o077)
            for child in path.iterdir():clean(child,depth+1)
            path.rmdir()
        else:
            need(stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode))
            path.unlink()
    clean(root,0)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--approve-private-data-only-audio-interchange',action='store_true')
    args=parser.parse_args()
    need(args.approve_private_data_only_audio_interchange)
    boundary()
    allowed=pinned_source_paths(SOURCE)
    os.umask(0o077)
    root=Path(tempfile.mkdtemp(prefix='cut-audio-copy-data-',dir='/private/tmp')).resolve()
    identity=(root.lstat().st_dev,root.lstat().st_ino)
    try:
        need(root.parent==Path('/private/tmp') and stat.S_IMODE(root.lstat().st_mode)==0o700)
        policy=audit_policy(root,SOURCE,PREFIX,allowed)
        # Scope server global DATA before import; no user stores are accessed.
        os.environ['CUT_STUDIO_DATA']=str(root)
        sys.path.insert(0,str(SOURCE))
        raw_open=os.open
        sys.addaudithook(policy.audit)
        os.open=lambda path,flags,mode=0o777,*,dir_fd=None:policy.track_open(raw_open,path,flags,mode,dir_fd=dir_fd)
        try:
            import server
            proof=observe(server,root)
            need(not policy.denied)
        finally:os.open=raw_open
    finally:cleanup_owned(root,identity)
    need(not root.exists() and not policy.denied)
    print(json.dumps({'proof':proof,'ownedScratchRemoved':True,'noProcessOrSocketAttempts':True},sort_keys=True))


if __name__=='__main__':main()
