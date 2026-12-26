"""Held actual source-only slot proof. Never invoke an installed app or media tool."""
from __future__ import annotations

import ast
import errno
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time
import types
import unicodedata
import zipfile
import zlib

ROOT = Path('/private/tmp/cut-offline-source-slots-actual-214')
OLD = Path('/private/tmp/cut-hidden-ffmpeg-integrated-195')
NEW = Path('/private/tmp/cut-offline-source-slots-213')
PYTHON = Path('/opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13/bin/python3.13')
GIT = '/opt/homebrew/Cellar/git/2.47.0/bin/git'
SELF = ROOT/'qa/held_offline_source_slots_acceptance.py'
ERROR = 'HELD_SOURCE_SLOTS_REFUSED'
HEX = re.compile(r'[0-9a-f]{64}\Z')
OID = re.compile(r'[0-9a-f]{40}\Z')
CAP = 24*1024**2
WALL = 150
GUARD_PINS = {
    'chunk_export_resource_guard.py':'36845375706362c7edacd801d1fc190ab17c0d01dacf4e3fefb9b671279d047f',
    'qa/offline_editor_execution.py':'726d8df0971420649ce16370ac3418cdd8c88e22772d12d499ffea9e68da4510',
    'offline_runtime_manifest.py':'6d87ef8cf227ff24adf9aeec3fb84341b86b61ccb282ff57b955e55c1964db48',
}
PRODUCT_PINS = {
    'offline_source_package.py':'53995d62093893ec599fa59355f8fa66f7a6d1465f29594404af9e99434dad9a',
    'offline_source_slots.py':'ad658cdc026b1b4455247221972c911600ef66580b7a1318e14ab83cce7ef0e5',
}
# Independent in-memory standard-library ZIP calculation from the exact
# two frozen Git blob inventories, not output of the actual packager.
FROZEN = (
    {'root':OLD,'revision':'dfd977b4bfefad94fe4e7270755e9c8af6174179','version':'0.191.0',
     'count':523,'expanded':5370157,'archiveBytes':1691049,
     'archiveSha256':'a9c663b1765097c75c112133914b3dcb870d1b177ac2644d49eaea46435f0ca8',
     'manifestSha256':'20b9b9cc73f223037de347c6bac16f81fbdf4deb1cbc30853b76810eafad693d',
     'inventorySha256':'b4a4a2071e031bf1353fa6ff355e3bf827c391b55953b2f0e142c6c03e5e5b19'},
    {'root':NEW,'revision':'e293e33f812f5d615679754f0f45a90a973da150','version':'0.192.0',
     'count':545,'expanded':5683627,'archiveBytes':1794268,
     'archiveSha256':'a7cf35fea4266832c09c90c73b00278c564dad47c1c5d6afb1033c5a98421906',
     'manifestSha256':'d076a6e502b077d59e3b6ef8fed3debe1127468954dddedf8a8d5572788cd58c',
     'inventorySha256':'6a8cde930dfd2fdccf7638eb2cf0bc4e7d60405729524a80cc2c14697d7cf167'},
)
GIT_ENV = {'PATH':'/usr/bin:/bin','HOME':'/var/empty','LC_ALL':'C','LANG':'C',
           'GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':'/dev/null','GIT_OPTIONAL_LOCKS':'0',
           'GIT_NO_REPLACE_OBJECTS':'1','GIT_NO_LAZY_FETCH':'1','GIT_TERMINAL_PROMPT':'0'}
GIT_BASE = [GIT,'--no-optional-locks','-c','core.fsmonitor=false','-c','core.untrackedCache=false',
            '-c','core.hooksPath=/dev/null','-c','protocol.allow=never']
GUARD_COMMANDS = (
    ['/bin/ps','-axo','pid=,ppid=,rss=,pcpu=,nice=,comm='],
    ['/usr/bin/memory_pressure','-Q'],
    ['/usr/sbin/ioreg','-r','-d','1','-c','IOHIDSystem'],
)


def need(ok):
    if not ok:raise ValueError(ERROR)


def sha(raw):return hashlib.sha256(raw).hexdigest()


def stamp(s):
    return s.st_dev,s.st_ino,s.st_size,s.st_mode,s.st_uid,s.st_gid,s.st_nlink,s.st_mtime_ns,s.st_ctime_ns


def identity(s):
    return s.st_dev,s.st_ino,s.st_mode,s.st_uid,s.st_gid


def capture(path,cap,pin=None,*,mode=None):
    first=path.lstat()
    need(stat.S_ISREG(first.st_mode) and first.st_nlink==1 and not first.st_mode&0o022
         and 0<first.st_size<=cap and (mode is None or (first.st_uid==os.geteuid() and stat.S_IMODE(first.st_mode)==mode)))
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC),'rb') as f:
        before=os.fstat(f.fileno());need(stamp(before)==stamp(first))
        raw=f.read(cap+1)
        need(len(raw)==first.st_size and stamp(os.fstat(f.fileno()))==stamp(before)==stamp(path.lstat()))
    if pin is not None:need(sha(raw)==pin)
    return raw


def owned_dir(path):
    s=path.lstat()
    need(path==path.resolve(strict=True) and stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700)
    return identity(s)


def approved_git(root,args,head):
    need(root in (ROOT,OLD,NEW))
    if args in (('rev-parse','--verify','HEAD^{commit}'),('rev-parse','--verify','HEAD'),
                ('status','--porcelain=v1','--untracked-files=all')):return 256*1024
    if root==ROOT:raise ValueError(ERROR)
    expected=next(r['revision'] for r in FROZEN if r['root']==root)
    need(head==expected)
    if args==('ls-tree','-rz',expected):return 2*1024**2
    if len(args)==3 and args[0]=='cat-file' and OID.fullmatch(args[2]):
        if args[1]=='-s':return 64
        if args[1]=='blob':return 2*1024**2
    raise ValueError(ERROR)


def gone(pid):
    try:os.killpg(pid,0)
    except ProcessLookupError:return True
    return False


class Runner:
    def __init__(self,stage,deadline):
        self.stage=stage;self.deadline=deadline;self.active=None;self.clean=True
        self.checkpoint=None;self.calls=0

    def run(self,root,*args):
        head=next((r['revision'] for r in FROZEN if r['root']==root),None)
        cap=approved_git(root,args,head)
        self.calls+=1
        if self.checkpoint is not None and self.calls%64==0:self.checkpoint(False)
        need(time.monotonic()<self.deadline)
        with tempfile.TemporaryFile(dir=self.stage) as out,tempfile.TemporaryFile(dir=self.stage) as err:
            proc=subprocess.Popen([*GIT_BASE,'-C',str(root),*args],env=GIT_ENV,stdin=subprocess.DEVNULL,
                                  stdout=out,stderr=err,start_new_session=True)
            self.active=proc
            end=min(self.deadline,time.monotonic()+5)
            try:
                while proc.poll() is None:
                    need(time.monotonic()<end and os.fstat(out.fileno()).st_size<=cap and os.fstat(err.fileno()).st_size<=64*1024)
                    time.sleep(.005)
                need(proc.returncode==0 and os.fstat(out.fileno()).st_size<=cap and os.fstat(err.fileno()).st_size==0)
                need(gone(proc.pid))
                out.seek(0);return out.read(cap+1)
            finally:
                if proc.poll() is None:
                    try:os.killpg(proc.pid,9)
                    except ProcessLookupError:pass
                    proc.wait(timeout=5)
                self.clean=self.clean and gone(proc.pid);self.active=None
                need(self.clean)


def clean_head(run,root,revision):
    need(run(root,'rev-parse','--verify','HEAD')==revision.encode()+b'\n')
    need(run(root,'status','--porcelain=v1','--untracked-files=all')==b'')


def load_module(name,path,raw):
    need(name not in sys.modules)
    module=types.ModuleType(name);module.__file__=str(path);sys.modules[name]=module
    exec(compile(raw,str(path),'exec'),module.__dict__)
    return module


def modules(captured):
    load_module('offline_source_package',NEW/'offline_source_package.py',captured['offline_source_package.py'])
    slots=load_module('offline_source_slots',NEW/'offline_source_slots.py',captured['offline_source_slots.py'])
    guard=load_module('chunk_export_resource_guard',NEW/'chunk_export_resource_guard.py',captured['chunk_export_resource_guard.py'])
    env={'subprocess':subprocess,'re':re}
    for file,name in (('offline_runtime_manifest.py','need'),('qa/offline_editor_execution.py','fresh_idle')):
        tree=ast.parse(captured[file]);node=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name]
        need(len(node)==1 and not node[0].decorator_list)
        args=node[0].args
        need([a.arg for a in args.args]==(['condition','message'] if name=='need' else [])
             and not args.posonlyargs and not args.kwonlyargs and not args.vararg and not args.kwarg and not args.defaults)
        exec(compile(ast.Module(body=node,type_ignores=[]),str(NEW/file),'exec'),env)
    return sys.modules['offline_source_package'],slots,guard,env['fresh_idle']


def tree_sizes(root):
    sizes=[]
    for folder,dirs,files in os.walk(root,followlinks=False):
        need(len(sizes)+len(dirs)+len(files)<=3000)
        for n in dirs:
            owned_dir(Path(folder)/n)
        for n in files:
            p=Path(folder)/n;s=p.lstat()
            need(stat.S_ISREG(s.st_mode) and s.st_uid==os.geteuid() and s.st_nlink==1 and not s.st_mode&0o022)
            sizes.append(s.st_size)
    return (sum(sizes),max(sizes,default=0))


def archive_check(path,pin):
    raw=capture(path,CAP,pin['archiveSha256'],mode=0o600)
    need(len(raw)==pin['archiveBytes'])
    with zipfile.ZipFile(io.BytesIO(raw),'r') as z:
        rows=z.infolist()
        need(len(rows)==pin['count'] and sum(x.file_size for x in rows)==pin['expanded']
             and len({x.filename for x in rows})==len(rows) and all(0<x.file_size<=2*1024**2 for x in rows))
        # Already exact compressed hash; independent manifest and member
        # hashes, not the product's checked() or verified slot routine.
        manifest=z.read('OFFLINE_SOURCE_MANIFEST.json')
        need(sha(manifest)==pin['manifestSha256'])
        doc=json.loads(manifest)
        need(doc['revision']==pin['revision'] and doc['format']=='cut-studio-offline-source-v2')
        expected={n:sha(z.read(n)) for n in z.namelist() if n!='OFFLINE_SOURCE_MANIFEST.json'}
        need(doc['files']==expected and sha(json.dumps(expected,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf-8'))==pin['inventorySha256'])
        need(z.read('VERSION').decode('ascii').strip()==pin['version'])
    need(capture(path,CAP,pin['archiveSha256'],mode=0o600)==raw)
    return {**expected,'OFFLINE_SOURCE_MANIFEST.json':pin['manifestSha256']}


def inventory(root):
    owned_dir(root);result={}
    for folder,dirs,files in os.walk(root,followlinks=False):
        for n in dirs:
            p=Path(folder)/n;owned_dir(p);key=unicodedata.normalize('NFD',p.relative_to(root).as_posix())
            need(key not in result);result[key]=('directory',0o700,None)
        for n in files:
            p=Path(folder)/n;key=unicodedata.normalize('NFD',p.relative_to(root).as_posix())
            mode=stat.S_IMODE(p.lstat().st_mode);need(mode in (0o600,0o700) and key not in result)
            result[key]=('file',mode,sha(capture(p,CAP,mode=mode)))
    return result


def verify_independent(root,pin,expected,receipt):
    slot=root/('source-'+pin['archiveSha256']);got=inventory(slot)
    want={'SOURCE.zip':('file',0o600,pin['archiveSha256']),'app':('directory',0o700,None),
          'READY.json':('file',0o600,sha((json.dumps(receipt,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n').encode('utf-8')))}
    launcher='컷 스튜디오 열기.command'
    for n,h in expected.items():
        if '/' in n:want['app/'+n.split('/')[0]]=('directory',0o700,None)
        want['app/'+n]=('file',0o700 if n==launcher else 0o600,h)
    need(got=={unicodedata.normalize('NFD',k):v for k,v in want.items()})
    return got


def refusals(slots,root,archives,receipts,checkpoint):
    old,new=FROZEN;p1,p2=archives;h1,h2=(p['archiveSha256'] for p in FROZEN)
    slot=root/('source-'+h2);counts=0
    def refuse(call):
        nonlocal counts
        try:call()
        except (ValueError,OSError):counts+=1
        else:need(False)
    refuse(lambda:slots.prepare(root,p1,'0'*64,approved=True))
    refuse(lambda:slots.verify(root,'0'*64))
    refuse(lambda:slots.prepare(root,p1,h1,approved=True))
    p2.chmod(0o644)
    try:refuse(lambda:slots.prepare(root,p2,h2,approved=True))
    finally:p2.chmod(0o600)
    file=slot/'app'/'VERSION';original=capture(file,128,mode=0o600)
    file.write_bytes(original+b'tampered')
    try:refuse(lambda:slots.verify(root,h2))
    finally:file.write_bytes(original)
    file.chmod(0o644)
    try:refuse(lambda:slots.verify(root,h2))
    finally:file.chmod(0o600)
    extra=slot/'app'/'synthetic-extra'
    with extra.open('xb') as f:f.write(b'owned synthetic extra')
    try:refuse(lambda:slots.verify(root,h2))
    finally:extra.unlink()
    # Independent separate partial-slot root; inject only a local write
    # failure before any manifest/launcher is installed in that slot.
    partial=root.parent/'incomplete-slots';partial.mkdir(mode=0o700)
    old_write=slots.write_app
    def fail(*args):raise OSError('synthetic interrupted source copy')
    slots.write_app=fail
    try:refuse(lambda:slots.prepare(partial,p1,h1,approved=True))
    finally:slots.write_app=old_write
    need(not (partial/('source-'+h1)/'READY.json').exists())
    refuse(lambda:slots.verify(partial,h1))
    checkpoint(False)
    need(counts==9 and slots.verify(root,h1)==receipts[0] and slots.verify(root,h2)==receipts[1])
    return counts


def main():
    need(len(sys.argv)==4 and sys.argv[1]=='--approve-fixed-source-slot-proof'
         and OID.fullmatch(sys.argv[2]) and HEX.fullmatch(sys.argv[3])
         and os.environ.get('CUT_QA_SOURCE_SLOTS_ACTUAL')=='1')
    flags=sys.flags
    need(Path(__file__)==SELF and Path.cwd()==ROOT and ROOT==ROOT.resolve(strict=True)
         and flags.isolated and flags.no_site and flags.no_user_site and flags.dont_write_bytecode
         and flags.ignore_environment and flags.safe_path and not flags.optimize and 'site' not in sys.modules
         and sys.platform=='darwin' and os.uname().machine=='arm64' and sys.version_info[:3]==(3,13,3)
         and Path(sys.executable).resolve(strict=True)==PYTHON and zlib.ZLIB_VERSION==zlib.ZLIB_RUNTIME_VERSION=='1.2.12'
         and sys.path==[str(PYTHON.parent.parent/'lib/python313.zip'),str(PYTHON.parent.parent/'lib/python3.13'),str(PYTHON.parent.parent/'lib/python3.13/lib-dynload')])
    capture(SELF,64*1024,sys.argv[3])
    capture(PYTHON,16*1024**2,'34af8eed630f46919dcb77457077ae3564f7cd25f5d83c56530e64d00de78804')
    capture(Path(GIT),16*1024**2,'9ee39a8695a042a047f38d001490f17585139694abe7a0795e3fc98741b7dadb')
    capture(Path(zipfile.__file__),256*1024,'6c4dc603a4e63d262a3ddb8671dd68eeacfe26ab868bd8898ca52e85885fca44')
    for root in (ROOT,OLD,NEW):
        need(root==root.resolve(strict=True) and root.stat().st_uid==os.geteuid() and not root.stat().st_mode&0o022)
    # This is a distinct non-runtime lane under one outer network-deny
    # sandbox, never the previously blocked nested runtime bootstrap.
    try:
        with socket.socket() as s:s.bind(('127.0.0.1',0))
    except OSError as exc:need(exc.errno in (errno.EPERM,errno.EACCES))
    else:need(False)
    def audit(event,args):
        if event.startswith('socket.') or event in ('os.system','os.exec'):raise ValueError(ERROR)
        if event in ('subprocess.Popen','os.posix_spawn'):
            if event=='subprocess.Popen':executable,argv,cwd,env=args
            else:executable,argv,env=args
            if list(argv) in GUARD_COMMANDS and executable==argv[0]:return
            need(executable==GIT and list(argv[:len(GIT_BASE)])==GIT_BASE and argv[len(GIT_BASE)]=='-C' and env==GIT_ENV)
            root=Path(argv[len(GIT_BASE)+1]);tail=tuple(argv[len(GIT_BASE)+2:])
            approved_git(root,tail,next((r['revision'] for r in FROZEN if r['root']==root),None))
    sys.addaudithook(audit)
    captured={n:capture(NEW/n,2*1024**2,h) for n,h in {**PRODUCT_PINS,**GUARD_PINS}.items()}
    source,slots,guard,idle=modules(captured)
    os.umask(0o077)
    stage=Path(tempfile.mkdtemp(prefix='cut-source-slot-owned-',dir='/private/tmp'))
    ident=owned_dir(stage);marker=stage/'OWNER';key=os.urandom(32)
    with marker.open('xb') as f:f.write(key)
    flat=stage/'flat';flat.mkdir(mode=0o700)
    runner=Runner(stage,time.monotonic()+WALL)
    def checkpoint(starting):
        need(time.monotonic()<runner.deadline and owned_dir(stage)==ident and capture(marker,32,mode=0o600)==key)
        if starting:idle()
        need(not list(flat.iterdir()))
        sample=guard.sample(flat,None if starting else os.getpid())
        sample['stageBytes'],sample['maxStageFileBytes']=tree_sizes(stage)
        guard.enforce(sample,starting)
    runner.checkpoint=checkpoint
    try:
        checkpoint(True)
        clean_head(runner.run,ROOT,sys.argv[2])
        for pin in FROZEN:clean_head(runner.run,pin['root'],pin['revision'])
        archives=[];expected=[]
        source.run_git=runner.run
        for i,pin in enumerate(FROZEN):
            checkpoint(True)
            path=stage/('source-'+str(i)+'.zip')
            source.build(pin['root'],path)
            expected.append(archive_check(path,pin));archives.append(path)
        root=stage/'slots';root.mkdir(mode=0o700)
        receipts=[];before=[]
        for pin,path,want in zip(FROZEN,archives,expected,strict=True):
            checkpoint(True)
            r=slots.prepare(root,path,pin['archiveSha256'],approved=True)
            need(r['sourceOnly'] is True and all(r[k] is False for k in ('runtimeBundled','runtimeExecuted','cleanMacVerified','independentRuntimeVerified','redistributionRightsVerified','activeAppChanged')))
            need(slots.verify(root,pin['archiveSha256'])==r)
            receipts.append(r);before.append(verify_independent(root,pin,want,r))
        # Manual return to the exact old slot without active pointer changes.
        need(slots.verify(root,FROZEN[0]['archiveSha256'])==receipts[0])
        count=refusals(slots,root,archives,receipts,checkpoint)
        for pin,path,want,r,inv in zip(FROZEN,archives,expected,receipts,before,strict=True):
            need(archive_check(path,pin)==want and verify_independent(root,pin,want,r)==inv)
            clean_head(runner.run,pin['root'],pin['revision'])
        clean_head(runner.run,ROOT,sys.argv[2])
        for n,h in {**PRODUCT_PINS,**GUARD_PINS}.items():need(capture(NEW/n,2*1024**2,h)==captured[n])
        checkpoint(False)
        need(runner.clean and runner.active is None)
        result={'status':'accepted','sourceArchivePinsExact':True,'sourceSlotsInstalled':2,'previousSlotReselected':True,
                'sourceFilesVerified':sum(p['count'] for p in FROZEN),'refusals':count,'sourceAndSlotInventoriesUnchanged':True,
                'networkDenied':True,'ownedGitGroupsGone':True,'runtimeBundled':False,'runtimeExecuted':False,
                'cleanMacVerified':False,'redistributionRightsVerified':False,'activeAppChanged':False,'qaCompleted':False}
    finally:
        # Never remove a replaced root or unowned process. Failed cleanup
        # cannot yield a success receipt.
        need(runner.clean and runner.active is None and owned_dir(stage)==ident and capture(marker,32,mode=0o600)==key
             and shutil.rmtree.avoids_symlink_attacks)
        need(set(p.name for p in stage.iterdir())<={'OWNER','flat','source-0.zip','source-1.zip','slots','incomplete-slots'})
        shutil.rmtree(stage);need(not stage.exists() and not stage.is_symlink())
    print(json.dumps({**result,'ownedScratchRemoved':True},sort_keys=True))


if __name__=='__main__':
    try:main()
    except (ValueError,OSError,RuntimeError,TypeError,KeyError,subprocess.SubprocessError,zipfile.BadZipFile):
        raise SystemExit(ERROR) from None
