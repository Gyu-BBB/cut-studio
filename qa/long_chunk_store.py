"""Private durable QA03 ledger/artifact store; no rendering or source access.

Caller supplies the exact bound Plan, independently certified Record and
actual output bytes, an externally pinned current manifest digest, and a
precomputed/pinned prospective digest before committing. All operations use
a fixed child in an explicitly given private parent. Cooperative callers
serialize via flock. No guarantee against a malicious owner racing syscalls
or physical disk/power loss; no source or media verification is performed
other than SHA-256 of the bounded chunk artifacts supplied to this store.
"""
import fcntl
import os
from pathlib import Path
import stat

from qa import long_chunk_plan as plan

ROOT = 'qa03-long-checkpoint-v1'
STATE = 'state.json'
STAGED_STATE = 'state.next'
STAGED_PART = 'part.pending'
ERROR = 'QA03_STORE_REFUSED'


def need(ok, code=ERROR):
    if not ok:
        raise ValueError(code)


def _directory(info):
    need(stat.S_ISDIR(info.st_mode) and info.st_uid==os.geteuid()
         and stat.S_IMODE(info.st_mode)==0o700, 'QA03_STORE_DIRECTORY_UNSAFE')


def _file(info, cap, nlinks=1):
    need(stat.S_ISREG(info.st_mode) and info.st_uid==os.geteuid()
         and stat.S_IMODE(info.st_mode)==0o600 and info.st_nlink==nlinks
         and 0<=info.st_size<=cap, 'QA03_STORE_FILE_UNSAFE')


def _identity(info):
    return info.st_dev,info.st_ino


def _signature(info):
    return (_identity(info),info.st_mode,info.st_uid,info.st_nlink,info.st_size,
            info.st_mtime_ns,info.st_ctime_ns)


def _open_dir(path, parent=None):
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=parent)
    try:
        _directory(os.fstat(fd))
    except BaseException:
        os.close(fd)
        raise
    return fd


class Store:
    """Use only in with/open/close scope; no implicit retries or cleanup."""
    def __init__(self,parent,bound_plan,expected_state_sha256,*,create=False):
        need(type(bound_plan) is plan.Plan and plan.matches(plan.SHA,expected_state_sha256))
        self.parent=Path(parent)
        need(self.parent.is_absolute() and '..' not in self.parent.parts)
        self.plan=bound_plan;self.anchor=expected_state_sha256
        self.parent_fd=self.root_fd=None
        try:
            self.parent_fd=_open_dir(self.parent)
            if create:
                initial=plan.encode(self.plan,plan.initial(self.plan))
                need(plan.digest(initial)==self.anchor,'QA03_STATE_CHANGED')
                os.mkdir(ROOT,0o700,dir_fd=self.parent_fd)
                os.fsync(self.parent_fd)
            self.root_fd=_open_dir(ROOT,self.parent_fd)
            try:fcntl.flock(self.root_fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:raise ValueError('QA03_STORE_BUSY') from None
            self._unchanged()
            if create:
                # A failed initial creation leaves only this private root and
                # possible partial state. Never auto-reinitialize over it.
                self._write(STATE,initial,plan.MAX_LEDGER_BYTES)
                self._sync()
            self.snapshot()
            # If a previous process died just after replace() but before its
            # directory fsync, a caller reopening with the independently
            # pinned new digest completes that durability barrier.
            need(plan.digest(self._read(STATE,plan.MAX_LEDGER_BYTES,sync=True))==self.anchor,
                 'QA03_STATE_CHANGED')
            self._sync()
            self.snapshot()
        except BaseException:
            self.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self,*_):
        self.close()

    def close(self):
        if self.root_fd is not None:
            os.close(self.root_fd);self.root_fd=None
        if self.parent_fd is not None:
            os.close(self.parent_fd);self.parent_fd=None

    def _unchanged(self):
        need(self.root_fd is not None and self.parent_fd is not None)
        p=os.fstat(self.parent_fd);r=os.fstat(self.root_fd)
        _directory(p);_directory(r)
        pnow=os.stat(self.parent,follow_symlinks=False)
        rnow=os.stat(ROOT,dir_fd=self.parent_fd,follow_symlinks=False)
        _directory(pnow);_directory(rnow)
        need(_identity(p)==_identity(pnow) and _identity(r)==_identity(rnow),
             'QA03_STORE_DIRECTORY_CHANGED')

    def _sync(self):
        self._unchanged()
        os.fsync(self.root_fd)

    def _stat(self,name):
        return os.stat(name,dir_fd=self.root_fd,follow_symlinks=False)

    def _read(self,name,cap,nlinks=1,*,sync=False):
        fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=self.root_fd)
        with os.fdopen(fd,'rb') as file:
            before=os.fstat(file.fileno());_file(before,cap,nlinks)
            need(_signature(self._stat(name))==_signature(before),'QA03_STORE_FILE_CHANGED')
            body=file.read(cap+1)
            if sync:os.fsync(file.fileno())
            need(len(body)==before.st_size and _signature(os.fstat(file.fileno()))==
                 _signature(before) and _signature(self._stat(name))==_signature(before),
                 'QA03_STORE_FILE_CHANGED')
            return body

    def _write(self,name,body,cap):
        self._unchanged()
        need(type(body) is bytes and 0<len(body)<=cap)
        fd=os.open(name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=self.root_fd)
        # If interrupted, keep the partial file. Exact recovery is explicit.
        with os.fdopen(fd,'wb') as file:
            info=os.fstat(file.fileno());_file(info,cap)
            file.write(body);file.flush();os.fsync(file.fileno())
        need(self._read(name,cap)==body,'QA03_STORE_FILE_CHANGED')

    def _names(self):
        names=set()
        with os.scandir(self.root_fd) as entries:
            for entry in entries:
                names.add(entry.name)
                need(len(names)<=plan.SEGMENT_COUNT+4,'QA03_STORE_FILE_SET_CHANGED')
        return names

    def _state(self):
        self._unchanged()
        raw=self._read(STATE,plan.MAX_LEDGER_BYTES)
        return plan.reopen(self.plan,raw,self.anchor)

    def _inventory(self,ledger):
        """Check committed files, and *shape only* for known pending artifacts.
        Pending bytes are never accepted or deleted until exact recovery."""
        names=self._names()
        committed={STATE}|{self.plan.segment(i).filename for i in range(len(ledger.records))}
        need(committed<=names,'QA03_STORE_FILE_SET_CHANGED')
        extras=names-committed
        if ledger.complete:
            need(not extras,'QA03_STORE_FILE_SET_CHANGED')
        else:
            orphan=self.plan.segment(len(ledger.records)).filename
            need(extras<={STAGED_PART,STAGED_STATE,orphan},'QA03_STORE_FILE_SET_CHANGED')
            # A crash after link() but before unlink() legitimately leaves the
            # pair with nlink=2; no other hard links or alias arrangements.
            if STAGED_PART in extras and orphan in extras:
                a,b=self._stat(STAGED_PART),self._stat(orphan)
                _file(a,plan.MAX_SEGMENT_BYTES,2);_file(b,plan.MAX_SEGMENT_BYTES,2)
                need(_identity(a)==_identity(b),'QA03_STORE_FILE_CHANGED')
            else:
                for name in extras - {STAGED_STATE}:
                    _file(self._stat(name),plan.MAX_SEGMENT_BYTES)
            if STAGED_STATE in extras:
                _file(self._stat(STAGED_STATE),plan.MAX_LEDGER_BYTES)
                need(orphan in extras and STAGED_PART not in extras,'QA03_STORE_FILE_SET_CHANGED')
        for i,r in enumerate(ledger.records):
            body=self._read(self.plan.segment(i).filename,plan.MAX_SEGMENT_BYTES)
            need(len(body)==r.size and plan.digest(body)==r.file_sha256,'QA03_CHUNK_CHANGED')
        self._unchanged()
        need(self._state()==ledger and self._names()==names,'QA03_STORE_FILE_SET_CHANGED')
        return frozenset(extras)

    def snapshot(self):
        """Reopen approved canonical manifest and verify every committed byte
        digest under the private lease. Expose pending *names* only."""
        ledger=self._state()
        pending=self._inventory(ledger)
        return ledger,pending

    def prospective(self,record,body):
        """Data-only next manifest digest to externally pin before commit."""
        ledger,_=self.snapshot()
        after=self._next(ledger,record,body)
        return plan.digest(plan.encode(self.plan,after))

    def _next(self,ledger,record,body):
        after=plan.append(self.plan,ledger,record)
        need(type(body) is bytes and len(body)==record.size
             and plan.digest(body)==record.file_sha256,'QA03_CHUNK_CHANGED')
        return after

    def _remove_exact(self,name,expected,cap,nlinks=1):
        """Remove only explicitly verified owned pending data under the lease;
        expected is the read prefix (or full linked artifact), never an
        arbitrary user-supplied path."""
        need(self._read(name,cap,nlinks)==expected,'QA03_STORE_FILE_CHANGED')
        os.unlink(name,dir_fd=self.root_fd)
        self._sync()

    def _recover(self,pending,orphan,body,next_raw):
        """An interrupted stage may be an exact prefix. Unknown/tampered bytes
        remain untouched; validate all pending objects before mutation."""
        staged=None;manifest=None
        linked=STAGED_PART in pending and orphan in pending
        if orphan in pending:
            need(self._read(orphan,plan.MAX_SEGMENT_BYTES,2 if linked else 1)==body,
                 'QA03_CHUNK_CHANGED')
        if STAGED_PART in pending:
            staged=self._read(STAGED_PART,plan.MAX_SEGMENT_BYTES,2 if linked else 1)
            need(body.startswith(staged) and (not linked or staged==body),'QA03_CHUNK_CHANGED')
        if STAGED_STATE in pending:
            manifest=self._read(STAGED_STATE,plan.MAX_LEDGER_BYTES)
            need(next_raw.startswith(manifest),'QA03_STATE_CHANGED')
        # Retry only on explicit recovery with the same externally pinned next
        # digest. Validate before removing any stage, never remove final part.
        if staged is not None:
            self._remove_exact(STAGED_PART,staged,plan.MAX_SEGMENT_BYTES,2 if linked else 1)
        if manifest is not None:
            self._remove_exact(STAGED_STATE,manifest,plan.MAX_LEDGER_BYTES)
        if orphan in pending:
            need(self._read(orphan,plan.MAX_SEGMENT_BYTES,sync=True)==body,'QA03_CHUNK_CHANGED')
            self._sync()
            return True
        return False

    def commit(self,record,body,expected_next_sha256,*,recover=False):
        """Commit one already certified part. Caller pins next SHA before this
        call. If an exception occurs, reopen using the old or precomputed next
        digest (never trust the on-disk digest just because it is consistent).
        Exact old-state pending recovery is a separate explicit opt-in.

        Linearization: no-overwrite part link -> fsync part/directory -> write
        and fsync next manifest -> atomic manifest replace -> fsync directory.
        The committed manifest never references an intentionally unstaged part.
        """
        need(type(recover) is bool and plan.matches(plan.SHA,expected_next_sha256))
        ledger,pending=self.snapshot()
        after=self._next(ledger,record,body)
        next_raw=plan.encode(self.plan,after)
        need(plan.digest(next_raw)==expected_next_sha256,'QA03_NEXT_STATE_CHANGED')
        orphan=self.plan.segment(record.index).filename
        if pending:
            need(recover,'QA03_STORE_RECOVERY_REQUIRED')
            exists=self._recover(pending,orphan,body,next_raw)
        else:exists=False
        if not exists:
            self._write(STAGED_PART,body,plan.MAX_SEGMENT_BYTES)
            # link fails if any object already exists at the final name.
            os.link(STAGED_PART,orphan,src_dir_fd=self.root_fd,dst_dir_fd=self.root_fd,
                    follow_symlinks=False)
            # Crash may leave both names linked. Explicit recovery checks that
            # exact inode and link count before unlinking the pending name.
            a,b=self._stat(STAGED_PART),self._stat(orphan)
            _file(a,plan.MAX_SEGMENT_BYTES,2);_file(b,plan.MAX_SEGMENT_BYTES,2)
            need(_identity(a)==_identity(b),'QA03_STORE_FILE_CHANGED')
            self._remove_exact(STAGED_PART,body,plan.MAX_SEGMENT_BYTES,2)
            need(self._read(orphan,plan.MAX_SEGMENT_BYTES,sync=True)==body,'QA03_CHUNK_CHANGED')
            self._sync()
        self._write(STAGED_STATE,next_raw,plan.MAX_LEDGER_BYTES)
        self._sync()
        self._unchanged()
        need(self._state()==ledger and self._inventory(ledger)=={orphan,STAGED_STATE},
             'QA03_STORE_FILE_SET_CHANGED')
        need(self._read(orphan,plan.MAX_SEGMENT_BYTES)==body and
             self._read(STAGED_STATE,plan.MAX_LEDGER_BYTES)==next_raw,'QA03_STORE_FILE_CHANGED')
        os.replace(STAGED_STATE,STATE,src_dir_fd=self.root_fd,dst_dir_fd=self.root_fd)
        self._sync()
        # Only report the new anchor after its directory sync and readback.
        self.anchor=expected_next_sha256
        actual,extras=self.snapshot()
        need(actual==after and not extras,'QA03_STORE_FILE_SET_CHANGED')
        return self.anchor

    def iter_committed(self):
        """Bounded one-part-at-a-time read, no file path or media execution.
        Caller must retain this store/lease through the entire iterator."""
        ledger,pending=self.snapshot()
        need(not pending,'QA03_STORE_RECOVERY_REQUIRED')
        for i,r in enumerate(ledger.records):
            self._unchanged()
            body=self._read(self.plan.segment(i).filename,plan.MAX_SEGMENT_BYTES)
            need(len(body)==r.size and plan.digest(body)==r.file_sha256,'QA03_CHUNK_CHANGED')
            yield i,body
        need(self._state()==ledger,'QA03_STATE_CHANGED')
