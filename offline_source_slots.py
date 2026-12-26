"""Private, SHA-pinned source-only installation slots; never launch or install runtimes."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import unicodedata
import zipfile

import offline_source_package as source

FORMAT = 'cut-studio.private-source-slot-v1'
READY = 'READY.json'
ARCHIVE = 'SOURCE.zip'
ERROR = 'Private source slot refused.'
PIN = re.compile(r'[0-9a-f]{64}\Z')
VERSION = re.compile(rb'[0-9]+\.[0-9]+\.[0-9]+\n?\Z')
READ = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
DIRECTORY = READ | os.O_DIRECTORY


def need(ok):
    if not ok:
        raise ValueError(ERROR)


def pin_ok(pin):
    need(type(pin) is str and PIN.fullmatch(pin))


def digest(body):
    return hashlib.sha256(body).hexdigest()


def identity(st):
    return st.st_dev, st.st_ino, st.st_uid, st.st_gid, st.st_mode


def stamp(st):
    return (*identity(st), st.st_nlink, st.st_size, st.st_mtime_ns, st.st_ctime_ns)


def directory(st):
    return (stat.S_ISDIR(st.st_mode) and st.st_uid == os.geteuid()
            and stat.S_IMODE(st.st_mode) == 0o700)


def regular(st, cap, mode):
    return (stat.S_ISREG(st.st_mode) and st.st_uid == os.geteuid() and st.st_nlink == 1
            and stat.S_IMODE(st.st_mode) == mode and 0 < st.st_size <= cap)


def entry(fd, name):
    return os.stat(name, dir_fd=fd, follow_symlinks=False)


@contextmanager
def root_fd(path):
    path = Path(path)
    need(path.is_absolute() and path == path.resolve(strict=True))
    first = path.lstat()
    need(directory(first))
    fd = os.open(path, DIRECTORY)
    try:
        need(identity(os.fstat(fd)) == identity(first) == identity(path.lstat()))
        yield fd
        need(identity(os.fstat(fd)) == identity(first) == identity(path.lstat()))
    finally:
        os.close(fd)


@contextmanager
def child_dir(parent, name, *, create=False):
    if create:
        os.mkdir(name, mode=0o700, dir_fd=parent)
    first = entry(parent, name)
    need(directory(first))
    fd = os.open(name, DIRECTORY, dir_fd=parent)
    try:
        need(identity(os.fstat(fd)) == identity(first) == identity(entry(parent, name)))
        yield fd
        need(identity(os.fstat(fd)) == identity(first) == identity(entry(parent, name)))
    finally:
        os.close(fd)


def read_leaf(parent, name, cap, mode=0o600):
    first = entry(parent, name)
    need(regular(first, cap, mode))
    with os.fdopen(os.open(name, READ, dir_fd=parent), 'rb') as f:
        before = os.fstat(f.fileno())
        need(regular(before, cap, mode) and stamp(first) == stamp(before))
        data = f.read(cap+1)
        need(len(data) == before.st_size and stamp(os.fstat(f.fileno())) == stamp(before)
             and stamp(entry(parent, name)) == stamp(before))
    return data


def source_bytes(path, expected):
    pin_ok(expected)
    path = Path(path)
    need(path.is_absolute() and path == path.resolve(strict=True))
    # The source file need not share the designated slot root; it is
    # independently private and read through a nofollow nonblocking FD.
    first = path.lstat()
    need(regular(first, source.MAX_TOTAL, 0o600))
    with os.fdopen(os.open(path, READ), 'rb') as f:
        before = os.fstat(f.fileno())
        need(regular(before, source.MAX_TOTAL, 0o600) and stamp(before) == stamp(first))
        data = f.read(source.MAX_TOTAL+1)
        need(len(data) == before.st_size and stamp(os.fstat(f.fileno())) == stamp(before)
             and stamp(path.lstat()) == stamp(before) and digest(data) == expected)
    return data


def write_leaf(parent, name, data, mode=0o600):
    fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                 mode, dir_fd=parent)
    with os.fdopen(fd, 'wb') as f:
        os.fchmod(f.fileno(), mode)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
        actual = os.fstat(f.fileno())
        need(regular(actual, len(data), mode) and actual.st_size == len(data)
             and stamp(actual) == stamp(entry(parent, name)))


def archive_plan(raw, expected):
    pin_ok(expected)
    need(digest(raw) == expected)
    manifest, files = source.checked_bytes(raw)
    need(manifest['format'] == source.FORMAT and VERSION.fullmatch(files['VERSION']))
    version = files['VERSION'].decode('ascii').strip()
    receipt = {'format': FORMAT, 'archiveSha256': expected,
               'sourceRevision': manifest['revision'], 'version': version,
               'sourceFileCount': len(files), 'sourceManifestSha256': digest(files[source.MANIFEST]),
               'launcherRelative': 'app/' + source.LAUNCHER,
               'sourceOnly': True, 'runtimeBundled': False, 'runtimeExecuted': False,
               'independentRuntimeVerified': False, 'cleanMacVerified': False,
               'redistributionRightsVerified': False, 'publisherSignatureVerified': False,
               'localPrerequisites': ['Python 3.10+', 'FFmpeg', 'FFprobe', 'browser'],
               'activeAppChanged': False}
    return files, receipt


def receipt_bytes(receipt):
    return (json.dumps(receipt, ensure_ascii=False, sort_keys=True, separators=(',', ':'))+'\n').encode('utf-8')


def names(parent, expected):
    # HFS+ can expose decomposed Unicode names; permit only normalization
    # equivalence, never arbitrary case aliases or duplicate entries.
    expected = {unicodedata.normalize('NFD', n): n for n in expected}
    actual = {}
    for n in os.listdir(parent):
        key = unicodedata.normalize('NFD', n)
        need(key not in actual and key in expected)
        actual[key] = n
    need(actual.keys() == expected.keys())
    return {expected[k]: actual[k] for k in actual}


def app_layout(files):
    groups = {'': {}}
    for name, body in files.items():
        if '/' in name:
            folder, leaf = name.split('/', 1)
            need(folder in ('static', 'native') and '/' not in leaf)
            groups.setdefault(folder, {})[leaf] = body
        else:
            groups[''][name] = body
    return groups


def write_app(parent, files):
    groups = app_layout(files)
    with child_dir(parent, 'app', create=True) as app:
        for leaf, body in groups[''].items():
            write_leaf(app, leaf, body, 0o700 if leaf == source.LAUNCHER else 0o600)
        for group, members in groups.items():
            if not group:
                continue
            with child_dir(app, group, create=True) as sub:
                for leaf, body in members.items():
                    write_leaf(sub, leaf, body)


def verify_app(parent, files):
    groups = app_layout(files)
    with child_dir(parent, 'app') as app:
        all_names = names(app, set(groups['']) | (set(groups)-{''}))
        for leaf, body in groups[''].items():
            need(read_leaf(app, all_names[leaf], source.MAX_FILE,
                           0o700 if leaf == source.LAUNCHER else 0o600) == body)
        for group, members in groups.items():
            if not group:
                continue
            with child_dir(app, all_names[group]) as sub:
                got = names(sub, members)
                for leaf, body in members.items():
                    need(read_leaf(sub, got[leaf], source.MAX_FILE) == body)


def checked_slot(slot, expected, *, ready=True):
    inventory = {ARCHIVE, 'app', READY} if ready else {ARCHIVE, 'app'}
    names(slot, inventory)
    archived = read_leaf(slot, ARCHIVE, source.MAX_TOTAL)
    files, receipt = archive_plan(archived, expected)
    verify_app(slot, files)
    if ready:
        need(read_leaf(slot, READY, 16*1024) == receipt_bytes(receipt))
    names(slot, inventory)
    return receipt


def prepare(root, archive, expected, *, approved=False):
    """Create a new pinned slot, never modify/delete an old slot or any input."""
    need(approved is True)
    raw = source_bytes(archive, expected)
    files, receipt = archive_plan(raw, expected)
    slot_name = 'source-' + expected
    with root_fd(root) as parent:
        # No rename/overwrite, pointer switching, or automatic deletion.
        # A failure leaves an incomplete private slot without valid READY;
        # a subsequent verify refuses it, and older slots remain untouched.
        with child_dir(parent, slot_name, create=True) as slot:
            write_leaf(slot, ARCHIVE, raw)
            write_app(slot, files)
            need(checked_slot(slot, expected, ready=False) == receipt)
            write_leaf(slot, READY, receipt_bytes(receipt))
            need(checked_slot(slot, expected) == receipt)
    return receipt


def verify(root, expected):
    """Select an explicitly pinned complete slot for manual use/rollback."""
    pin_ok(expected)
    with root_fd(root) as parent:
        with child_dir(parent, 'source-' + expected) as slot:
            receipt = checked_slot(slot, expected)
    return receipt


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    ops = p.add_subparsers(dest='op', required=True)
    put = ops.add_parser('prepare')
    put.add_argument('root', type=Path); put.add_argument('archive', type=Path)
    put.add_argument('sha256'); put.add_argument('--approve-private-source-install', action='store_true')
    get = ops.add_parser('verify')
    get.add_argument('root', type=Path); get.add_argument('sha256')
    a = p.parse_args(argv)
    try:
        if a.op == 'prepare':
            info = prepare(a.root, a.archive, a.sha256, approved=a.approve_private_source_install)
        else:
            info = verify(a.root, a.sha256)
        print(json.dumps({'operation': a.op, 'verifiedSourceSlot': True, 'receipt': info,
                          'launcher': str(a.root / ('source-'+a.sha256) / info['launcherRelative'])},
                         ensure_ascii=False, sort_keys=True))
        return 0
    except (ValueError, OSError, TypeError, KeyError, RuntimeError, zipfile.BadZipFile, RecursionError):
        print(ERROR, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
