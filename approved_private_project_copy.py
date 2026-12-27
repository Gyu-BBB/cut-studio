"""Explicit owner-private copy artifact, not a native project registry writer.

The caller must provide an already validated, revision-bound command result.
This module is deliberately not exposed in the editor or MCP catalog yet.
"""
import hashlib
import json
import os
import re
import stat
import threading
from uuid import uuid4

MAX_BYTES = 2 * 1024**2
DIRECTORY = 'mcp-project-copy-output'
SUFFIX = '.private-copy-envelope'
MAGIC = b'CUTSTUDIO PRIVATE COPY 1\n'
HEX = re.compile(r'[0-9a-f]{64}\Z')
REV = re.compile(r'sha256:[0-9a-f]{64}\Z')
ID = re.compile(r'[0-9a-f]{32}\Z')
DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
FILE = os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC


class CopyFault(ValueError):
    pass


def need(ok, code='COPY_INVALID'):
    if not ok:
        raise CopyFault(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pairs(rows):
    out = dict(rows)
    need(len(out) == len(rows))
    return out


def canonical(project):
    return json.dumps(project, sort_keys=True, ensure_ascii=False,
                      separators=(',', ':'), allow_nan=False).encode('utf-8')


def body(raw, source_id, copy_id):
    """Require the exact canonical ordinary project bytes approved by caller."""
    need(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES)
    need(type(source_id) is str and ID.fullmatch(source_id) and
         type(copy_id) is str and ID.fullmatch(copy_id) and source_id != copy_id)
    try:
        p = json.loads(raw.decode('utf-8', 'strict'), object_pairs_hook=pairs,
                       parse_constant=lambda _: need(False))
        need(type(p) is dict and type(p.get('version')) is int and p['version'] == 1
             and p.get('id') == copy_id and 'clipGroups' not in p and canonical(p) == raw)
    except (ValueError, TypeError, UnicodeError, RecursionError, OverflowError) as exc:
        raise CopyFault('COPY_INVALID') from None
    # Deliberately non-JSON envelope, never a .cutstudio.json project; its
    # partial bytes are not an importable native project. Consumer must verify
    # complete envelope and digest, and separately validate/import the graph.
    return MAGIC + sha(raw).encode('ascii') + b'\n' + raw


def private(info):
    return stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o700


def stamp(info):
    return (info.st_dev, info.st_ino, info.st_uid, info.st_mode, info.st_nlink,
            info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def inode(info):
    return info.st_dev, info.st_ino


class PrivateCopyPublisher:
    """Internal one-shot publisher, pinned trusted root FD + fixed private child.

    The caller has already selected the root and exact payload digest/revision;
    no path or filename is ever accepted from a model. The callback must
    re-read and verify the approved source from a held, checked descriptor.
    No creation of directories, symlink following, rename/link/unlink, or live
    registry writing. On Darwin, a same-UID actor can still observe/replace a
    private artifact; we never promise inode-anchored atomic publication.
    """
    def __init__(self, trusted_root_fd, approval):
        need(type(approval) is tuple and len(approval) == 4, 'COPY_INVALID_APPROVAL')
        source, revision, copy_id, digest = approval
        need(type(source) is str and ID.fullmatch(source) and type(copy_id) is str and ID.fullmatch(copy_id)
             and source != copy_id and type(revision) is str and REV.fullmatch(revision)
             and type(digest) is str and HEX.fullmatch(digest), 'COPY_INVALID_APPROVAL')
        self._root = self._out = None
        self._lock = threading.Lock()
        self._used = False
        self._approval = approval
        try:
            self._root = os.dup(trusted_root_fd)
            self._root_id = inode(os.fstat(self._root))
            self._out = os.open(DIRECTORY, DIR, dir_fd=self._root)
            self._out_id = inode(os.fstat(self._out))
            self._privacy()
        except (OSError, TypeError, ValueError):
            try:self.close()
            except CopyFault:pass
            raise CopyFault('COPY_ROOT_NOT_PRIVATE') from None

    def close(self):
        with self._lock:
            failed = False
            for attr in ('_out', '_root'):
                fd = getattr(self, attr)
                if fd is not None:
                    setattr(self, attr, None)
                    try:os.close(fd)
                    except OSError:failed = True
            if failed:raise CopyFault('COPY_CLOSE_UNCERTAIN')

    def _privacy(self):
        need(self._root is not None and self._out is not None, 'COPY_ROOT_NOT_PRIVATE')
        root = os.fstat(self._root)
        out = os.fstat(self._out)
        named = os.stat(DIRECTORY, dir_fd=self._root, follow_symlinks=False)
        need(private(root) and private(out) and private(named) and inode(root) == self._root_id
             and inode(out) == self._out_id == inode(named) and self._root_id != self._out_id,
             'COPY_ROOT_NOT_PRIVATE')

    def publish(self, approval, raw, current_revision):
        with self._lock:
            need(not self._used, 'COPY_APPROVAL_ALREADY_USED')
            need(type(approval) is tuple and len(approval) == 4 and all(type(v) is str for v in approval)
                 and approval == self._approval and callable(current_revision), 'COPY_NOT_APPROVED')
            source, expected, copy_id, digest = self._approval
            envelope = body(raw, source, copy_id)
            need(sha(raw) == digest, 'COPY_DIGEST_MISMATCH')
            def unchanged():
                self._privacy()
                try:value = current_revision()
                except Exception:raise CopyFault('COPY_SOURCE_UNAVAILABLE') from None
                self._privacy()
                need(type(value) is str and value == expected, 'COPY_SOURCE_CHANGED')
            try:
                unchanged()
            except (OSError, ValueError, TypeError, RuntimeError):
                raise CopyFault('COPY_SOURCE_OR_ROOT_UNAVAILABLE') from None
            artifact = uuid4().hex
            need(ID.fullmatch(artifact) and artifact not in (source, copy_id))
            name = artifact + SUFFIX
            # Consume at exclusive-create attempt; no automatic retry even on
            # uncertain creation. Never remove a name that might be replaced.
            self._used = True
            fd = None
            created = False
            try:
                fd = os.open(name, FILE, 0o600, dir_fd=self._out)
                created = True
                def check(size):
                    value = os.fstat(fd)
                    named = os.stat(name, dir_fd=self._out, follow_symlinks=False)
                    need(stat.S_ISREG(value.st_mode) and value.st_uid == os.geteuid()
                         and stat.S_IMODE(value.st_mode) == 0o600 and value.st_nlink == 1
                         and value.st_size == size and stamp(value) == stamp(named))
                    return value
                first = check(0)
                unchanged()
                need(stamp(first) == stamp(check(0)))
                view = memoryview(envelope)
                while view:
                    n = os.write(fd, view)
                    need(0 < n <= len(view))
                    view = view[n:]
                os.fsync(fd)
                observed = check(len(envelope))
                need(inode(first) == inode(observed))
                os.lseek(fd, 0, os.SEEK_SET)
                actual = bytearray()
                while len(actual) <= len(envelope):
                    chunk = os.read(fd, min(65536, len(envelope) + 1 - len(actual)))
                    if not chunk:
                        break
                    actual.extend(chunk)
                need(actual == envelope)
                unchanged()
                need(stamp(observed) == stamp(check(len(envelope))))
                self._privacy()
                need(stamp(observed) == stamp(check(len(envelope))))
                # Detach before the one close attempt; a close error is
                # uncertain, and retry could close an unrelated reused FD.
                closing, fd = fd, None
                os.close(closing)
            except FileExistsError:
                if not created:
                    raise CopyFault('COPY_NAME_CONFLICT') from None
                raise CopyFault('COPY_PUBLICATION_UNCERTAIN') from None
            except (OSError, ValueError, TypeError, RuntimeError, OverflowError, RecursionError):
                raise CopyFault('COPY_PUBLICATION_UNCERTAIN') from None
            finally:
                if fd is not None:
                    closing, fd = fd, None
                    try:os.close(closing)
                    except OSError:pass
            return {'kind': 'private_project_copy_artifact', 'artifactId': artifact,
                    'payloadSha256': digest, 'envelopeSha256': sha(envelope),
                    'byteSize': len(envelope), 'published': True,
                    'nativeProjectRegistered': False, 'sourceWritten': False}
