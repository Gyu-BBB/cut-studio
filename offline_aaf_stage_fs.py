"""Minimal fixed AAF static staging file primitives, standard library only.

Copied/narrowed from the existing SDK static staging model. No package
imports, subprocesses, generic installer, or broad staging dependency.
"""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys

DIR_FLAGS=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
READ_FLAGS=os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK
FILE_FLAGS=os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC
CAP=1024*1024


def need(ok,message):
    if not ok:raise ValueError(message)


def sha(data):return hashlib.sha256(data).hexdigest()
def canonical_json(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def unique_fields(pairs):
    result=dict(pairs);need(len(result)==len(pairs),'duplicate fields');return result


def relative(value):
    need(isinstance(value,str) and 0<len(value)<=256 and '\\' not in value and
         not any(ord(c)<32 for c in value),'invalid private relative path')
    p=PurePosixPath(value)
    need(not p.is_absolute() and '..' not in p.parts and value==str(p) and value!='.','invalid private path')
    return value


def signature(st):
    return (st.st_dev,st.st_ino,st.st_uid,st.st_gid,st.st_mode,st.st_nlink,st.st_size,st.st_mtime_ns,st.st_ctime_ns)


def read(path,cap=CAP,*,expected=None,exact_mode=None):
    path=Path(path)
    need(path.is_absolute() and path==path.resolve(strict=True) and 0<=cap<=CAP,'noncanonical AAF path')
    directory=os.open('/',DIR_FLAGS)
    try:
        for part in path.parts[1:-1]:
            child=os.open(part,DIR_FLAGS,dir_fd=directory);os.close(directory);directory=child
        # O_NONBLOCK is essential before fstat: a race replacing a regular
        # source by a FIFO must not hang on open. O_NOFOLLOW rejects links.
        fd=os.open(path.name,READ_FLAGS,dir_fd=directory)
        with os.fdopen(fd,'rb') as f:
            a=os.fstat(f.fileno());stamp=signature(a);mode=stat.S_IMODE(a.st_mode)
            need(stat.S_ISREG(a.st_mode) and a.st_nlink==1 and a.st_uid==os.geteuid()
                 and mode&0o400 and not mode&0o022 and 0<=a.st_size<=cap
                 and (exact_mode is None or stat.S_IMODE(a.st_mode)==exact_mode)
                 and (expected is None or stamp==expected),'unsafe or changed AAF file')
            body=f.read(cap+1)
            need(len(body)==a.st_size and stamp==signature(os.fstat(f.fileno()))==
                 signature(os.stat(path.name,dir_fd=directory,follow_symlinks=False))==signature(path.lstat()),
                 'AAF file changed during read')
            return body
    finally:os.close(directory)


def tree(root,private=False):
    # Enumerate only through no-follow directory descriptors. An opened
    # directory's identity, metadata, names and parent binding are checked
    # at entry and exit. Never descend through a path-based os.walk.
    need(root.is_absolute() and root==root.resolve(strict=True),'noncanonical AAF root')
    before=root.lstat();files={};dirs=set();stamps={};total=0
    def valid_dir(st):
        mode=stat.S_IMODE(st.st_mode)
        need(stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid() and st.st_dev==before.st_dev
             and mode&0o500==0o500 and not mode&0o022 and (not private or mode==0o700),'unsafe AAF directory')
        return signature(st)
    def scan(fd,parts,expected):
        nonlocal total
        initial=valid_dir(os.fstat(fd));key='/'.join(parts) or '.'
        need(initial==expected and key not in stamps and len(parts)<=6,'AAF directory identity changed')
        stamps[key]=initial
        if parts:dirs.add(key)
        names=sorted(os.listdir(fd))
        need(len(names)==len(set(names)) and len(names)<=116 and len(dirs)<=16,'AAF directory inventory cap')
        for name in names:
            need(relative(name)==name and '/' not in name,'invalid AAF directory entry')
            child_parts=(*parts,name);key=relative('/'.join(child_parts))
            st=os.stat(name,dir_fd=fd,follow_symlinks=False)
            stamp=signature(st)
            if stat.S_ISDIR(st.st_mode):
                valid_dir(st)
                child=os.open(name,DIR_FLAGS,dir_fd=fd)
                try:
                    need(valid_dir(os.fstat(child))==stamp,'AAF child directory replaced')
                    scan(child,child_parts,stamp)
                    need(signature(os.fstat(child))==stamp==signature(os.stat(name,dir_fd=fd,follow_symlinks=False)),
                         'AAF child directory binding changed')
                finally:os.close(child)
            else:
                mode=stat.S_IMODE(st.st_mode)
                need(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_uid==os.geteuid()
                     and st.st_dev==before.st_dev and mode&0o400 and not mode&0o022
                     and (not private or mode==0o600),'unsafe AAF package file')
                total+=st.st_size
                need(key not in stamps and total<=8*CAP and len(files)<100 and st.st_size<=CAP,'AAF inventory cap')
                files[key]=root.joinpath(*child_parts);stamps[key]=stamp
                need(signature(os.stat(name,dir_fd=fd,follow_symlinks=False))==stamp,'AAF file binding changed')
        need(sorted(os.listdir(fd))==names and valid_dir(os.fstat(fd))==initial,'AAF directory changed during enumeration')
        # Recheck every immediate child metadata stamp, even if no directory
        # mtime change is produced by rewriting an existing regular file.
        for name in names:
            k='/'.join((*parts,name))
            need(signature(os.stat(name,dir_fd=fd,follow_symlinks=False))==stamps[k],'AAF entry changed during enumeration')
    parent=os.open('/',DIR_FLAGS)
    try:
        for part in root.parts[1:-1]:
            child=os.open(part,DIR_FLAGS,dir_fd=parent);os.close(parent);parent=child
        fd=os.open(root.name,DIR_FLAGS,dir_fd=parent)
        try:
            expected=valid_dir(before)
            need(expected==valid_dir(os.fstat(fd))==signature(os.stat(root.name,dir_fd=parent,follow_symlinks=False)),
                 'AAF root replaced before enumeration')
            scan(fd,(),expected)
            need(expected==valid_dir(os.fstat(fd))==signature(os.stat(root.name,dir_fd=parent,follow_symlinks=False))
                 ==signature(root.lstat()),'AAF root replaced during enumeration')
        finally:os.close(fd)
    finally:os.close(parent)
    return files,dirs,stamps


def cache(name):
    p=Path(name)
    return p.parent.name=='__pycache__' and re.fullmatch(r'[A-Za-z0-9_.-]+\.cpython-313(?:\.opt-[12])?\.pyc',p.name) is not None


def cache_source(name):
    p=Path(name);return (p.parent.parent/(p.name.split('.cpython-313',1)[0]+'.py')).as_posix()


def private_dir(path):
    st=path.lstat()
    need(path.is_absolute() and path==path.resolve(strict=True) and stat.S_ISDIR(st.st_mode)
         and st.st_uid==os.geteuid() and stat.S_IMODE(st.st_mode)==0o700,'private AAF directory required')
    return st.st_dev,st.st_ino


def identity(fd):
    st=os.fstat(fd)
    need(stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid() and stat.S_IMODE(st.st_mode)==0o700,
         'private AAF directory descriptor required')
    return st.st_dev,st.st_ino


def open_parent(path):
    need(path.is_absolute() and path==path.resolve(strict=True),'canonical private AAF parent required')
    fd=os.open('/',DIR_FLAGS)
    try:
        for part in path.parts[1:]:
            child=os.open(part,DIR_FLAGS,dir_fd=fd);os.close(fd);fd=child
        need(identity(fd)==private_dir(path),'private AAF parent identity changed')
        return fd
    except BaseException:os.close(fd);raise


def open_at(rootfd,parts):
    fd=os.dup(rootfd)
    try:
        for part in parts:
            need(relative(part)==part and '/' not in part,'invalid AAF directory component')
            try:os.mkdir(part,0o700,dir_fd=fd)
            except FileExistsError:pass
            child=os.open(part,DIR_FLAGS,dir_fd=fd)
            try:identity(child)
            except BaseException:os.close(child);raise
            os.close(fd);fd=child
        return fd
    except BaseException:os.close(fd);raise


def write_at(rootfd,name,data):
    parts=Path(relative(name)).parts;parent=open_at(rootfd,parts[:-1])
    try:
        fd=os.open(parts[-1],FILE_FLAGS,0o600,dir_fd=parent)
        with os.fdopen(fd,'wb') as f:
            os.fchmod(f.fileno(),0o600);f.write(data);f.flush();os.fsync(f.fileno())
        os.fsync(parent)
    finally:os.close(parent)


def rename_exclusive(parent_fd,temp_name,destination_name):
    need(sys.platform=='darwin' and os.uname().machine=='arm64','Darwin ARM64 exclusive publication required')
    import ctypes
    library=ctypes.CDLL(None,use_errno=True);rename=library.renameatx_np
    rename.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint]
    rename.restype=ctypes.c_int
    if rename(parent_fd,os.fsencode(temp_name),parent_fd,os.fsencode(destination_name),0x00000004)!=0:
        raise OSError(ctypes.get_errno(),'private AAF exclusive publication failed')
