"""Explicit fixed, read-only trusted-Python OTIO data witness.

Separate authorization required. This is not a native HTTP or OS sandbox
proof. A fixed previously generated synthetic fixture is read by descriptor,
and its measured receipt and observed source/probe hashes must all match.
No media generation, FFprobe, worker, subprocess, sockets, or app data store.
The Python audit is an assertion over trusted, source-pinned code.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

MODE='CUT_STUDIO_QA_OTIO_ORIGIN_ADOPTED_DATA'
SOURCE=Path(__file__).resolve().parents[1]
ROOT=Path('/private/tmp/cut-fcpxml-origin-media-fixture-explicit-vui-185')
PREFIX=Path('/opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13')
MANIFEST='qa/otio_origin_adopted_source_allowlist.json'
MANIFEST_SHA='a6177f8542d13ada8384f4ca91734ed4ef4b869bf08c6cb6d96317c7b1863362'
XML='qa/fixtures/fcpxml-ndf-origin-proof.fcpxml'
QA_NAMES=frozenset((
    'qa/fcpxml_origin_media_contract.py','qa/fcpxml_origin_probe_contract.py',
    'qa/fcpxml_origin_adopted_data_contract.py','qa/otio_origin_adopted_data_contract.py',XML))
FILES={
    'sources.json':(64*1024,'e546bbf0f06ae3f5c8b80d4301900f67ece2b68574b9bbf590647ef6c0e6e44a'),
    'Origin Picture.mp4':(16*1024**2,'2f79a1b3f87b9be2f5fe3bebfac7228d9cd24d7df6aae49a4749c429e6ce3c82'),
    'Origin Sound.wav':(200000,'ae55c16061066829b4ae3424f41465f84eb908653df12378f8684307b3318de9'),
    'picture.probe.json':(256*1024,'e4632dcf47f85ee6f113454d4d66f35fff14a2a0dcead6187cccf22a9bcea4fd'),
    'sound.probe.json':(256*1024,'6a5470215beaf169378770863e07fb6a52a059a803baa926286b2f997eca9e86'),
}
ENV={'PATH':'/usr/bin:/bin','LC_ALL':'C','LANG':'C',MODE:'1'}
MAC_CF_ENV='__CF_USER_TEXT_ENCODING'
ERROR='OTIO_FIXED_ADOPTED_DATA_REFUSED'


def need(ok):
    if not ok:raise ValueError(ERROR)


def sha(raw):return hashlib.sha256(raw).hexdigest()


def stamp(st):
    return (st.st_dev,st.st_ino,st.st_uid,st.st_mode,st.st_nlink,st.st_size,st.st_mtime_ns,st.st_ctime_ns)


def startup_environment(environ,uid):
    actual=dict(environ)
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
         and SOURCE==Path('/private/tmp/cut-hidden-ffmpeg-integrated-195')
         and Path.cwd()==SOURCE and 'site' not in sys.modules)
    expect=startup_environment(os.environ,os.geteuid())
    os.environ.pop(MAC_CF_ENV,None)
    need(dict(os.environ)==expect)


def read_bound(path,cap,*,private):
    # No path aliases, no symlinks, no hardlinks, owner and exact stable file
    # identity. All opens are read-only; callers enumerate finite names.
    need(path.is_absolute() and path==path.resolve(strict=True))
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    try:
        before=os.fstat(fd)
        need(stat.S_ISREG(before.st_mode) and before.st_uid==os.geteuid() and before.st_nlink==1
             and (stat.S_IMODE(before.st_mode)==0o600 if private else not before.st_mode&0o022)
             and 0<before.st_size<=cap and stamp(before)==stamp(path.lstat()))
        chunks=[];remaining=before.st_size
        while remaining:
            chunk=os.read(fd,min(131072,remaining))
            need(bool(chunk))
            chunks.append(chunk);remaining-=len(chunk)
        need(os.read(fd,1)==b'' and stamp(before)==stamp(os.fstat(fd))==stamp(path.lstat()))
        return b''.join(chunks),stamp(before)
    finally:
        os.close(fd)


def unique(rows):
    result={}
    for k,v in rows:
        need(k not in result);result[k]=v
    return result


def source_manifest(raw):
    need(type(raw) is bytes and len(raw)<=65536 and sha(raw)==MANIFEST_SHA)
    rows=json.loads(raw,object_pairs_hook=unique)
    need(type(rows) is dict and len(rows)==416 and set(QA_NAMES)<=set(rows))
    need(len(set(rows)-QA_NAMES)==411 and {'VERSION','server.py'}<=set(rows)
         and all(n=='VERSION' or re.fullmatch(r'[A-Za-z0-9_]+\.py',n) for n in set(rows)-QA_NAMES)
         and all(type(v) is str and re.fullmatch(r'[0-9a-f]{64}',v) for v in rows.values()))
    return rows


def pinned_source_paths():
    raw,_=read_bound(SOURCE/MANIFEST,65536,private=False)
    rows=source_manifest(raw)
    total=0;allowed=set()
    for name,pin in sorted(rows.items()):
        path=SOURCE/name;body,_=read_bound(path,2*1024**2,private=False)
        total+=len(body)
        need(total<=16*1024**2 and sha(body)==pin)
        allowed.add(path)
    return frozenset(allowed),rows[XML]


def read_fixture(root):
    # Before any metadata/data access accept only this fixed successful root.
    # In particular never visit any historical failed or caller-selected root.
    need(type(root) is type(ROOT) and root==ROOT)
    need(root==root.resolve(strict=True))
    s=root.lstat()
    need(stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o700)
    before=stamp(s);need(set(os.listdir(root))==set(FILES))
    bodies={};identities={}
    for name,(cap,pin) in FILES.items():
        data,identity=read_bound(root/name,cap,private=True)
        need(identity[0]==s.st_dev and sha(data)==pin)
        bodies[name]=data;identities[name]=identity
    need(stamp(root.lstat())==before and set(os.listdir(root))==set(FILES))
    need(all(stamp((root/n).lstat())==identities[n] for n in FILES))
    return bodies,(before,identities)


class AuditBoundary:
    """Read-only trusted-code assertions, not native syscall containment."""
    PROCESS={'os.exec','os.system','os.fork','os.forkpty','os.posix_spawn','os.spawn','pty.spawn'}
    DENY={'os.chdir','os.chroot','os.symlink','os.chmod','os.chown','os.chflags','os.remove','os.rmdir',
          'os.mkdir','os.rename','os.link','os.truncate','os.utime','os.setxattr','os.removexattr',
          'os.getxattr','os.listxattr','os.mknod','os.mkfifo','os.walk','os.fwalk','glob.glob','glob.glob/2',
          'os.kill','os.killpg','os.putenv','os.unsetenv','os.setuid','os.setgid','os.setreuid','os.setregid','os.setgroups'}
    def __init__(self,source,prefix,root,allowed):
        self.source=source;self.prefix=prefix;self.root=root;self.allowed=frozenset(allowed)
        self.denied=[]
    def deny(self,event):
        self.denied.append(event);raise RuntimeError(ERROR)
    def path(self,value,event):
        if not isinstance(value,(str,bytes,Path)):self.deny(event)
        p=Path(os.fsdecode(value))
        if not p.is_absolute() or p!=p.resolve(strict=False):self.deny(event)
        return p
    def stdlib(self,p):
        return p.is_relative_to(self.prefix/'lib/python3.13') and not any(x in p.parts for x in ('site-packages','dist-packages'))
    def readable(self,p):
        if p in self.allowed or p in {self.root/name for name in FILES}:return True
        if self.stdlib(p) or p==self.prefix/'lib/python313.zip':return True
        if p.parent.name=='__pycache__' and p.name.endswith('.'+sys.implementation.cache_tag+'.pyc'):
            name=p.name.removesuffix('.'+sys.implementation.cache_tag+'.pyc')+'.py'
            return p.parent.parent/name in self.allowed and not p.exists()
        return False
    def audit(self,event,args):
        if event.startswith(('socket.','subprocess.','ctypes.','shutil.')) or event in self.PROCESS|self.DENY:
            self.deny(event)
        if event=='open':
            name,_,flags=args
            if type(flags) is not int or isinstance(name,int):self.deny(event)
            if flags&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND):self.deny(event)
            if not self.readable(self.path(name,event)):self.deny(event)
        elif event in ('os.listdir','os.scandir'):
            p=self.path(args[0],event)
            if p not in (self.root,self.source,self.source/'qa') and not self.stdlib(p):self.deny(event)


def execute():
    boundary()
    allowed,xml_pin=pinned_source_paths()
    # Cannot point server at actual project data; this child name must not
    # exist because the successfully sealed root inventory is exact.
    os.environ['CUT_STUDIO_DATA']=str(ROOT/'never-data')
    sys.path.insert(0,str(SOURCE))
    policy=AuditBoundary(SOURCE,PREFIX,ROOT,allowed)
    sys.addaudithook(policy.audit)
    bodies,identity=read_fixture(ROOT)
    xml,_=read_bound(SOURCE/XML,64*1024,private=False)
    need(sha(xml)==xml_pin)
    from qa import fcpxml_origin_adopted_data_contract as contract
    need(contract.ROOT==ROOT and contract.XML_SHA==xml_pin)
    need(contract.RECEIPT_SHA==FILES['sources.json'][1]
         and contract.SOURCE_SHA=={n:FILES[n][1] for n in ('Origin Picture.mp4','Origin Sound.wav')}
         and contract.PROBE_SHA=={'Origin Picture.mp4':FILES['picture.probe.json'][1],
                                  'Origin Sound.wav':FILES['sound.probe.json'][1]})
    from qa import otio_origin_adopted_data_contract as otio
    need(otio.ROOT==ROOT and otio.PICTURE==ROOT/'Origin Picture.mp4')
    proof=otio.roundtrip(bodies['sources.json'],
         {n:bodies[n] for n in ('Origin Picture.mp4','Origin Sound.wav')},
         {'Origin Picture.mp4':bodies['picture.probe.json'],'Origin Sound.wav':bodies['sound.probe.json']},xml)
    bodies_after,identity_after=read_fixture(ROOT)
    need(identity_after==identity and bodies_after==bodies and not policy.denied)
    return {'status':'accepted','proof':proof,'fixedFixtureInventoryUnchanged':True,
            'noProcessSocketOrWriteAttempts':True,'osContainmentVerified':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--approve-fixed-adopted-otio-data',action='store_true')
    args=parser.parse_args()
    try:
        need(args.approve_fixed_adopted_otio_data)
        print(json.dumps(execute(),sort_keys=True))
    except (ValueError,TypeError,KeyError,AttributeError,AssertionError,RuntimeError,ImportError,OSError,UnicodeError,RecursionError):
        print(json.dumps({'status':'blocked','reason':ERROR,'actualNativeHttpVerified':False},sort_keys=True))
        raise SystemExit(1) from None


if __name__=='__main__':main()
