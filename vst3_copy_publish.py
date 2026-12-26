"""Scoped direct publication for the app-owned selectable VST gain only.

No pending links or unlink cleanup. The metadata file is created last,
but a same-UID observer can see incomplete files; this is not atomic
pair publication. Post-create uncertainty consumes the approval and
leaves the exact private file(s) for reviewed recovery, never a retry.
"""
from contextlib import contextmanager,ExitStack
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import threading
from uuid import uuid4

MAX_WAV=192000*6+65536
MAX_META=16384
ID=re.compile(r'[0-9a-f]{32}\Z')
DIR_FLAGS=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
READ_FLAGS=os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC
NEW_FLAGS=os.O_RDWR|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC
REFUSED='FIXED_VST3_PARAMETER_PUBLICATION_REFUSED'
UNCERTAIN='FIXED_VST3_PARAMETER_PUBLICATION_UNCERTAIN'
STAGE_UNCERTAIN='FIXED_VST3_PARAMETER_PRIVATE_STAGE_UNCERTAIN'
RETENTION_ROOT='.fixed-vst3-parameter-retained-v2'
RETENTION_SCHEMA='cut-studio.vst3-private-stage-retention.v1'
RETENTION_RECEIPT='.retained-v1.json'
RETENTION_COUNT=12
STAGE_BUDGET=8*1024*1024
RETENTION_BYTES=RETENTION_COUNT*STAGE_BUDGET
RETENTION_META=8192
STAGE_ID=re.compile(r'stage-[0-9a-f]{32}\Z')
STAGE_FILE=re.compile(r'(?:[0-9a-f]{32}\.(?:wav|json)|derived\.wav)\Z')
RETENTION_LIMIT='FIXED_VST3_PARAMETER_STAGE_RETENTION_LIMIT'
RETENTION_BUSY='FIXED_VST3_PARAMETER_STAGE_RETENTION_BUSY'
RETENTION_UNCERTAIN='FIXED_VST3_PARAMETER_STAGE_RETENTION_UNCERTAIN'


class PublishError(ValueError):pass
class PublishUncertain(PublishError):pass
class StageUncertain(PublishError):pass
class RetentionBlocked(PublishError):
    def __init__(self,code,summary):
        super().__init__(code);self.summary=summary


def retention_report(status,count=None,bytes_=None):
    return {'status':status,'count':count,'bytes':bytes_,
            'limitCount':RETENTION_COUNT,'limitBytes':RETENTION_BYTES,'stageReservationBytes':STAGE_BUDGET}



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


def bounded_names(fd,limit):
    names=[]
    with os.scandir(fd) as entries:
        for entry in entries:
            need(len(names)<limit);names.append(entry.name)
    need(len(set(names))==len(names));return set(names)


def known_names(names):
    need(type(names) in (set,frozenset,tuple,list) and 1<=len(names)<=5
         and len(set(names))==len(names) and all(type(n) is str and STAGE_FILE.fullmatch(n) for n in names))
    return set(names)


def stage_file_stamp(fd,name):
    need(STAGE_FILE.fullmatch(name))
    value=os.stat(name,dir_fd=fd,follow_symlinks=False)
    cap=MAX_WAV if name.endswith('.wav') else MAX_META
    need(ordinary(value) and value.st_dev==os.fstat(fd).st_dev and 0<value.st_size<=cap)
    return list(stamp(value))


def stage_inventory(fd,expected,*,sealed):
    # No recursive walking or file-content read of prior retained audio.
    allowed=known_names(expected)
    names=bounded_names(fd,6 if sealed else 5)
    if sealed:need(RETENTION_RECEIPT in names);names.remove(RETENTION_RECEIPT)
    need(names<=allowed)
    return {n:stage_file_stamp(fd,n) for n in sorted(names)}


def seal_retained_stage(fd,expected,state,stage_name):
    need(state in ('complete','incomplete','publicationUncertain'))
    files=stage_inventory(fd,expected,sealed=False)
    raw=json.dumps({'schema':RETENTION_SCHEMA,'stage':stage_name,'state':state,
                    'directoryIdentity':list(directory(fd,private=True)),'expected':sorted(expected),'files':files},sort_keys=True,separators=(',',':')).encode()
    need(0<len(raw)<=RETENTION_META and sum(row[6] for row in files.values())+len(raw)<=STAGE_BUDGET)
    handle=open_new(fd,RETENTION_RECEIPT)
    try:
        output=HeldOutput(fd,RETENTION_RECEIPT,handle);output.write(raw)
        need(stage_inventory(fd,expected,sealed=True)==files);output.verify(raw)
    finally:os.close(handle)


def retained_inventory(root_fd):
    """Finite nonrecursive exact declared-name/stamp inventory. No deletions."""
    names=bounded_names(root_fd,RETENTION_COUNT);total=0
    for name in sorted(names):
        need(STAGE_ID.fullmatch(name))
        before=os.stat(name,dir_fd=root_fd,follow_symlinks=False)
        fd=os.open(name,DIR_FLAGS,dir_fd=root_fd)
        try:
            identity=directory(fd,private=True)
            need(identity==dir_ident(before) and before.st_dev==os.fstat(root_fd).st_dev)
            marker=os.open(RETENTION_RECEIPT,READ_FLAGS,dir_fd=fd)
            try:
                s=os.fstat(marker)
                need(ordinary(s,private=True) and s.st_dev==before.st_dev and stamp(s)==stamp(os.stat(RETENTION_RECEIPT,dir_fd=fd,follow_symlinks=False)))
                body=read_all(marker,s.st_size,RETENTION_META);doc=json.loads(body,object_pairs_hook=unique)
                need(type(doc) is dict and set(doc)=={'schema','stage','state','directoryIdentity','expected','files'}
                     and doc['schema']==RETENTION_SCHEMA and doc['stage']==name and doc['state'] in ('complete','incomplete','publicationUncertain')
                     and type(doc['directoryIdentity']) is list and all(type(i) is int for i in doc['directoryIdentity']) and doc['directoryIdentity']==list(identity))
                files=stage_inventory(fd,doc['expected'],sealed=True)
                need(type(doc['files']) is dict and all(type(v) is list and len(v)==9 and all(type(x) is int for x in v) for v in doc['files'].values()) and doc['files']==files)
                need(stamp(s)==stamp(os.fstat(marker))==stamp(os.stat(RETENTION_RECEIPT,dir_fd=fd,follow_symlinks=False)))
                count_bytes=s.st_size+sum(row[6] for row in files.values())
                need(count_bytes<=STAGE_BUDGET);total+=count_bytes
            finally:os.close(marker)
            need(identity==directory(fd,private=True)==dir_ident(os.stat(name,dir_fd=root_fd,follow_symlinks=False)))
        finally:os.close(fd)
    need(total<=RETENTION_BYTES and bounded_names(root_fd,RETENTION_COUNT)==names)
    return len(names),total


@contextmanager
def retention_directory(root,*,create):
    with open_directory(root) as (media_fd,verify_media):
        if create:
            try:os.mkdir(RETENTION_ROOT,0o700,dir_fd=media_fd)
            except FileExistsError:pass
        try:fd=os.open(RETENTION_ROOT,DIR_FLAGS,dir_fd=media_fd)
        except FileNotFoundError:
            if not create:yield None,None;return
            raise
        try:
            identity=directory(fd,private=True)
            need(identity==dir_ident(os.stat(RETENTION_ROOT,dir_fd=media_fd,follow_symlinks=False))
                 and os.fstat(fd).st_dev==os.fstat(media_fd).st_dev)
            try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:raise RetentionBlocked(RETENTION_BUSY,retention_report('busy')) from None
            def verify():
                verify_media();need(identity==directory(fd,private=True)==dir_ident(os.stat(RETENTION_ROOT,dir_fd=media_fd,follow_symlinks=False)))
            verify();yield fd,verify
        finally:os.close(fd)


def retention_status(root):
    try:
        with retention_directory(root,create=False) as (fd,verify):
            if fd is None:return retention_report('ready',0,0)
            count,total=retained_inventory(fd);verify()
            return retention_report('limit' if count>=RETENTION_COUNT or total+STAGE_BUDGET>RETENTION_BYTES else 'ready',count,total)
    except RetentionBlocked as e:return e.summary
    except (OSError,ValueError,TypeError,RecursionError):return retention_report('uncertain')


class RetainedStage:
    def __init__(self,path):self.path=path;self.report=None


@contextmanager
def private_stage(root,expected_names):
    """Retain all selected VST stage files. Never remove any path tree.

    One cooperative cross-process directory lock spans allocation through
    sealing. Each invocation reserves an entire bounded stage budget;
    missing/changed receipt or unknown content blocks further allocation.
    """
    expected=known_names(expected_names)
    with ExitStack() as stack:
        try:
            root_fd,verify_root=stack.enter_context(retention_directory(root,create=True))
            count,total=retained_inventory(root_fd)
        except RetentionBlocked:raise
        except (OSError,ValueError,TypeError,RecursionError):raise RetentionBlocked(RETENTION_UNCERTAIN,retention_report('uncertain')) from None
        if count>=RETENTION_COUNT or total+STAGE_BUDGET>RETENTION_BYTES:
            raise RetentionBlocked(RETENTION_LIMIT,retention_report('limit',count,total))
        name='stage-'+uuid4().hex
        try:os.mkdir(name,0o700,dir_fd=root_fd)
        except OSError:raise RetentionBlocked(RETENTION_UNCERTAIN,retention_report('uncertain')) from None
        try:
            stage_fd=os.open(name,DIR_FLAGS,dir_fd=root_fd);stack.callback(os.close,stage_fd)
            identity=directory(stage_fd,private=True)
            stage=RetainedStage(Path(root)/RETENTION_ROOT/name)
            def verify_stage():
                verify_root()
                need(identity==directory(stage_fd,private=True)==dir_ident(os.stat(name,dir_fd=root_fd,follow_symlinks=False))==dir_ident(stage.path.lstat()))
            verify_stage()
        except (OSError,PublishError,TypeError):raise StageUncertain(STAGE_UNCERTAIN) from None
        def seal(state):
            try:
                verify_stage();seal_retained_stage(stage_fd,expected,state,name);verify_stage()
                count_after,total_after=retained_inventory(root_fd);verify_root()
                need(count_after==count+1 and total_after<=total+STAGE_BUDGET)
                stage.report=retention_report('retained',count_after,total_after)
            except (OSError,ValueError,TypeError,RecursionError):raise StageUncertain(STAGE_UNCERTAIN) from None
        try:yield stage
        except StageUncertain:raise
        except PublishUncertain:
            # Retain uncertainty; if sealing itself is unsafe, leave
            # unsealed and block later allocations.
            try:seal('publicationUncertain')
            except StageUncertain:pass
            raise
        except BaseException:
            seal('incomplete');raise
        else:seal('complete')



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
