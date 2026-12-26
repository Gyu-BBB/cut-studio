"""Scoped direct publication for the app-owned selectable VST gain only.

No pending links or unlink cleanup. The metadata file is created last,
but a same-UID observer can see incomplete files; this is not atomic
pair publication. Post-create uncertainty consumes the approval and
leaves the exact private file(s) for reviewed recovery, never a retry.
"""
from contextlib import contextmanager,ExitStack
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import stat
import threading

MAX_WAV=192000*6+65536
MAX_META=16384
ID=re.compile(r'[0-9a-f]{32}\Z')
DIR_FLAGS=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
READ_FLAGS=os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC
NEW_FLAGS=os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC
REFUSED='FIXED_VST3_PARAMETER_PUBLICATION_REFUSED'
UNCERTAIN='FIXED_VST3_PARAMETER_PUBLICATION_UNCERTAIN'
STAGE_UNCERTAIN='FIXED_VST3_PARAMETER_PRIVATE_STAGE_UNCERTAIN'


class PublishError(ValueError):pass
class PublishUncertain(PublishError):pass
class StageUncertain(PublishError):pass


def need(ok):
    if not ok:raise PublishError(REFUSED)


def stamp(s):
    return (s.st_dev,s.st_ino,s.st_uid,s.st_gid,s.st_mode,s.st_nlink,s.st_size,s.st_mtime_ns,s.st_ctime_ns)


def ident(s):
    return (s.st_dev,s.st_ino,s.st_uid,s.st_gid,s.st_mode,s.st_nlink)


def dir_ident(s):
    return (s.st_dev,s.st_ino,s.st_uid,s.st_gid,s.st_mode)


def directory(fd,*,private=False):
    s=os.fstat(fd)
    need(stat.S_ISDIR(s.st_mode) and s.st_uid==os.geteuid() and not s.st_mode&0o022 and (not private or stat.S_IMODE(s.st_mode)==0o700))
    return dir_ident(s)


@contextmanager
def open_directory(path,*,private=False):
    path=Path(path)
    need(path.is_absolute() and path==path.resolve(strict=True))
    fd=os.open(path,DIR_FLAGS)
    try:
        identity=directory(fd,private=private)
        def verify():
            need(directory(fd,private=private)==identity==dir_ident(path.lstat()))
        verify()
        yield fd,verify
    finally:os.close(fd)


def ordinary(s,*,private=False):
    return (stat.S_ISREG(s.st_mode) and s.st_uid==os.geteuid() and s.st_nlink==1 and not s.st_mode&0o022
            and (not private or stat.S_IMODE(s.st_mode)==0o600))


def read_all(fd,size,cap):
    need(type(size) is int and 0<size<=cap)
    chunks=[];offset=0
    while offset<size:
        block=os.pread(fd,min(131072,size-offset),offset);need(bool(block))
        chunks.append(block);offset+=len(block)
    need(os.pread(fd,1,size)==b'')
    return b''.join(chunks)


def capture(path,cap):
    """Capture only stable exact bytes; no subsequently reopened path is linked."""
    path=Path(path)
    try:
        with open_directory(path.parent,private=True) as (dirfd,verify_dir):
            fd=os.open(path.name,READ_FLAGS,dir_fd=dirfd)
            try:
                before=os.fstat(fd)
                need(ordinary(before) and stamp(before)==stamp(os.stat(path.name,dir_fd=dirfd,follow_symlinks=False)))
                raw=read_all(fd,before.st_size,cap)
                need(stamp(before)==stamp(os.fstat(fd))==stamp(os.stat(path.name,dir_fd=dirfd,follow_symlinks=False)))
                verify_dir();return raw
            finally:os.close(fd)
    except (OSError,PublishError):
        raise StageUncertain(STAGE_UNCERTAIN) from None


@contextmanager
def private_stage(prefix,root=None):
    """Own a fresh private stage; retain on any observed uncertainty."""
    stage=Path(tempfile.mkdtemp(prefix=prefix,dir=root))
    try:
        stage=stage.resolve(strict=True);initial=stage.lstat()
        need(stat.S_ISDIR(initial.st_mode) and initial.st_uid==os.geteuid() and stat.S_IMODE(initial.st_mode)==0o700)
    except (OSError,PublishError):raise StageUncertain(STAGE_UNCERTAIN) from None
    def clean():
        # Only ordinary owned private-stage cleanup; never remove a stage
        # whose identity changed or whose publication was uncertain.
        try:
            need(dir_ident(stage.lstat())==dir_ident(initial) and shutil.rmtree.avoids_symlink_attacks)
            shutil.rmtree(stage)
        except (OSError,PublishError):raise StageUncertain(STAGE_UNCERTAIN) from None
    try:yield stage
    except (StageUncertain,PublishUncertain):raise
    except BaseException:
        clean();raise
    else:clean()



class HeldOutput:
    # Construction happens only after successful exclusive creation, so the
    # caller records consumption before any validation/write can fail.
    def __init__(self,dirfd,name,fd):
        self.dirfd,self.name,self.fd=dirfd,name,fd
        s=os.fstat(fd)
        need(ordinary(s,private=True) and s.st_dev==os.fstat(dirfd).st_dev and s.st_size==0
             and stamp(s)==stamp(os.stat(name,dir_fd=dirfd,follow_symlinks=False)))
        self.identity=ident(s)

    def verify(self,body):
        before=os.fstat(self.fd)
        need(ordinary(before,private=True) and ident(before)==self.identity and before.st_size==len(body)
             and stamp(before)==stamp(os.stat(self.name,dir_fd=self.dirfd,follow_symlinks=False)))
        need(read_all(self.fd,len(body),len(body))==body)
        need(stamp(before)==stamp(os.fstat(self.fd))==stamp(os.stat(self.name,dir_fd=self.dirfd,follow_symlinks=False)))

    def write(self,body):
        view=memoryview(body)
        while view:
            n=os.write(self.fd,view);need(0<n<=len(view));view=view[n:]
        os.fsync(self.fd)
        self.verify(body)


def open_new(dirfd,name):
    return os.open(name,NEW_FLAGS,0o600,dir_fd=dirfd)


def absent(dirfd,name):
    try:os.stat(name,dir_fd=dirfd,follow_symlinks=False)
    except FileNotFoundError:return True
    return False


def stage_write(path,body,deadline_check):
    """Exclusive private stage write; no path-based deletion on uncertainty."""
    path=Path(path)
    need(type(body) is bytes and 0<len(body)<=MAX_WAV)
    created=False
    try:
        with open_directory(path.parent,private=True) as (dirfd,verify_dir):
            deadline_check()
            fd=open_new(dirfd,path.name);created=True
            try:
                output=HeldOutput(dirfd,path.name,fd)
                output.write(body);deadline_check();verify_dir();output.verify(body)
            finally:os.close(fd)
    except BaseException as exc:
        # Caller owns a disposable private stage, not a published asset.
        # Never unlink a name that could now identify another inode.
        if created or isinstance(exc,FileExistsError):raise StageUncertain(STAGE_UNCERTAIN) from None
        raise


def unique(pairs):
    out={}
    for k,v in pairs:
        need(k not in out);out[k]=v
    return out


def metadata_bytes(doc,asset_id):
    need(type(doc) is dict and doc.get('id')==asset_id and doc.get('filename')==asset_id+'.wav'
         and doc.get('type')=='audio' and type(doc.get('fixedVst3Gain')) is dict)
    raw=json.dumps(doc,ensure_ascii=False,indent=2,allow_nan=False).encode('utf-8')
    need(0<len(raw)<=MAX_META)
    return raw


def publish_pair(dirfd,asset_id,wav_body,meta_body,*,check_inputs,consume,verify_dir):
    """No link or unlink. Finite refusal vs uncertain post-first-create."""
    need(type(asset_id) is str and ID.fullmatch(asset_id) and type(wav_body) is bytes and 0<len(wav_body)<=MAX_WAV
         and type(meta_body) is bytes and 0<len(meta_body)<=MAX_META)
    doc=json.loads(meta_body.decode('utf-8'),object_pairs_hook=unique)
    need(metadata_bytes(doc,asset_id)==meta_body)
    names=(asset_id+'.wav',asset_id+'.json')
    created=False
    initial_dir=directory(dirfd)
    def guard_dir():
        verify_dir();need(directory(dirfd)==initial_dir)
    guard_dir();check_inputs()
    need(all(absent(dirfd,n) for n in names))
    try:
        with ExitStack() as stack:
            wav_fd=open_new(dirfd,names[0]);created=True
            # Consume immediately after exclusive creation, before the
            # first byte or even identity validation. Never roll it back.
            try:consume()
            finally:stack.callback(os.close,wav_fd)
            wav=HeldOutput(dirfd,names[0],wav_fd);wav.write(wav_body)
            check_inputs();guard_dir();wav.verify(wav_body)
            # Marker last, but no atomic invisibility of partial JSON.
            meta_fd=open_new(dirfd,names[1]);stack.callback(os.close,meta_fd)
            meta=HeldOutput(dirfd,names[1],meta_fd);meta.write(meta_body)
            check_inputs();guard_dir();wav.verify(wav_body);meta.verify(meta_body)
    except BaseException as exc:
        if created:raise PublishUncertain(UNCERTAIN) from None
        if isinstance(exc,(OSError,ValueError)):raise PublishError(REFUSED) from None
        raise


class ApprovalLedger:
    """Process-local one-shot HTTP operation IDs; not durable across restart."""
    LIMIT=4096
    def __init__(self):
        self.lock=threading.Lock();self.active=set();self.used=set()

    @contextmanager
    def reserve(self,token):
        need(type(token) is str and ID.fullmatch(token))
        with self.lock:
            need(token not in self.active and token not in self.used and len(self.active)+len(self.used)<self.LIMIT)
            self.active.add(token)
        def consume():
            with self.lock:
                # Token reserved before any effect/registration work.
                need(token in self.active and token not in self.used)
                self.active.remove(token);self.used.add(token)
        try:yield consume
        except (StageUncertain,PublishUncertain):
            # A private artifact may remain even before registry creation;
            # do not let the same operation retry automatically.
            with self.lock:
                self.active.discard(token);self.used.add(token)
            raise
        finally:
            with self.lock:self.active.discard(token)


HTTP_APPROVALS=ApprovalLedger()
