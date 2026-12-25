"""Explicit private staging of one exact installed SDK static dependency plan.

Source-only candidate. Copies bytes only on separately explicit opt-in.
Never imports/loads installed packages, signs, installs or redistributes them.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
from uuid import uuid4

import offline_sdk_dependency_plan as plan

FORMAT='cut-studio.private-sdk-copy-stage-v1'
EXPECTED_PLAN_SHA='9d602abc47c46067a424a829426c7d5bccab2be394c1cac9b279a492f679db9e'
PLAN_NAME='SDK_PLAN.json'
RECEIPT_NAME='SDK_STATIC_RECEIPT.json'
PACKAGES='site-packages'
RENAME_EXCL=0x00000004
DIR_FLAGS=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
FILE_FLAGS=os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC
need=plan.need


def private_dir(path):
    st=path.lstat()
    need(path.is_absolute() and path==path.resolve(strict=True) and stat.S_ISDIR(st.st_mode)
         and st.st_uid==os.geteuid() and stat.S_IMODE(st.st_mode)==0o700,'private directory required')
    return (st.st_dev,st.st_ino)


def identity(fd):
    st=os.fstat(fd)
    need(stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid() and stat.S_IMODE(st.st_mode)==0o700,
         'private directory descriptor required')
    return (st.st_dev,st.st_ino)


def open_parent(path):
    need(path.is_absolute() and path==path.resolve(strict=True),'canonical private parent required')
    fd=os.open('/',DIR_FLAGS)
    try:
        for part in path.parts[1:]:
            child=os.open(part,DIR_FLAGS,dir_fd=fd)
            os.close(fd);fd=child
        need(identity(fd)==private_dir(path),'private parent identity changed')
        return fd
    except BaseException:
        os.close(fd);raise


def open_at(rootfd,parts,*,create=False):
    fd=os.dup(rootfd)
    try:
        for part in parts:
            need(re.fullmatch(r'[^/\\\x00]+',part) and part not in ('.','..'),'invalid private path component')
            if create:
                # Directory may exist only in the new exclusively owned stage.
                try:os.mkdir(part,0o700,dir_fd=fd)
                except FileExistsError:pass
            child=os.open(part,DIR_FLAGS,dir_fd=fd)
            try:identity(child)
            except BaseException:os.close(child);raise
            os.close(fd);fd=child
        return fd
    except BaseException:
        os.close(fd);raise


def write_at(rootfd,name,data):
    parts=Path(plan.native.relative(name)).parts
    parent=open_at(rootfd,parts[:-1],create=True)
    try:
        fd=os.open(parts[-1],FILE_FLAGS,0o600,dir_fd=parent)
        with os.fdopen(fd,'wb') as f:
            os.fchmod(f.fileno(),0o600);f.write(data);f.flush();os.fsync(f.fileno())
        os.fsync(parent)
    finally:os.close(parent)


def rename_exclusive(parent_fd,temp_name,destination_name):
    """macOS renameatx_np(RENAME_EXCL), never overwrite or fallback.

    Imported only for a separately approved actual stage. The system
    constant and API are declared in installed Apple SDK stdio.h.
    """
    need(sys.platform=='darwin' and os.uname().machine=='arm64','Darwin ARM64 exclusive publication required')
    import ctypes
    library=ctypes.CDLL(None,use_errno=True)
    rename=library.renameatx_np
    rename.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint]
    rename.restype=ctypes.c_int
    if rename(parent_fd,os.fsencode(temp_name),parent_fd,os.fsencode(destination_name),RENAME_EXCL)!=0:
        raise OSError(ctypes.get_errno(),'private exclusive publication failed')


def check_manifest(raw,sha,approve):
    need(approve is True and type(raw) is bytes and 0<len(raw)<=plan.MAX_METADATA
         and sha==EXPECTED_PLAN_SHA and plan.sha(raw)==sha,'exact approved private SDK plan required')
    value=json.loads(raw,object_pairs_hook=plan.native.unique_fields)
    need(type(value) is dict and raw==plan.canonical_json(value)
         and value['format']==plan.FORMAT and value['status']=='local_record_and_native_static_plan_only'
         and all(value[k] is False for k in plan.FALSE_FLAGS),'invalid approved plan')
    return value


def validate_output(root,raw,pin):
    need(private_dir(root) and set(p.name for p in root.iterdir())=={PACKAGES,PLAN_NAME,RECEIPT_NAME},
         'unexpected outer stage inventory')
    for name in (PLAN_NAME,RECEIPT_NAME):
        need(stat.S_IMODE((root/name).lstat().st_mode)==0o600,'private stage metadata mode differs')
    need(plan.read(root/PLAN_NAME,plan.MAX_METADATA)==raw,'private staged plan differs')
    receipt_bytes=plan.read(root/RECEIPT_NAME,plan.MAX_METADATA)
    current=plan.receipt(root/PACKAGES,raw,pin,approve=True)
    need(receipt_bytes==plan.canonical_json(current),'private static receipt differs')
    return current


def stage(source,raw,pin,destination,*,approve=False):
    from offline_sdk_startup import require
    require(Path(__file__).resolve().parent)
    need(sys.platform=='darwin' and os.uname().machine=='arm64','Darwin ARM64 private staging required')
    expected=check_manifest(raw,pin,approve)
    source,destination=Path(source),Path(destination)
    need(destination.is_absolute() and destination.parent==destination.parent.resolve(strict=True)
         and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,95}',destination.name) and destination.name not in ('.','..')
         and not destination.is_relative_to(source) and not source.is_relative_to(destination),
         'new private destination outside source required')
    parent_fd=open_parent(destination.parent);parent_stamp=identity(parent_fd)
    temp_name='.cut-sdk-stage-'+uuid4().hex;temp=destination.parent/temp_name
    owned=False;published=False;temp_stamp=None
    try:
        # Read-only exact source recomputation before any output creation.
        files,dirs,stamps=plan.tree(source)
        need(plan.canonical_json(plan.build(source))==raw,'installed SDK plan changed')
        again,again_dirs,again_stamps=plan.tree(source)
        need(set(again)==set(files) and again_dirs==dirs and again_stamps==stamps,'installed SDK changed before staging')
        try:os.stat(destination.name,dir_fd=parent_fd,follow_symlinks=False)
        except FileNotFoundError:pass
        else:raise ValueError('private destination already exists')
        os.mkdir(temp_name,0o700,dir_fd=parent_fd);owned=True
        temp_fd=os.open(temp_name,DIR_FLAGS,dir_fd=parent_fd)
        try:
            temp_stamp=identity(temp_fd)
            need(temp_stamp==private_dir(temp),'owned stage identity changed')
            os.mkdir(PACKAGES,0o700,dir_fd=temp_fd)
            pkg_fd=os.open(PACKAGES,DIR_FLAGS,dir_fd=temp_fd)
            try:
                total=0
                for name,row in sorted(expected['files'].items()):
                    body=plan.read(files[name],expected=stamps[name])
                    need(len(body)==row['bytes'] and plan.sha(body)==row['sha256'],'installed SDK source changed')
                    total+=len(body);need(total<=plan.MAX_BYTES,'private staging byte cap')
                    write_at(pkg_fd,name,body)
                need(total==expected['plannedBytes'],'private staging byte count differs')
                os.fsync(pkg_fd)
            finally:os.close(pkg_fd)
            result=plan.receipt(temp/PACKAGES,raw,pin,approve=True)
            # Before publishing, independently rebind every selected source
            # hash and the entire original tree identity including exclusions.
            need(plan.canonical_json(plan.build(source))==raw,'original SDK changed during staging')
            last,last_dirs,last_stamps=plan.tree(source)
            need(set(last)==set(files) and last_dirs==dirs and last_stamps==stamps,'original SDK tree changed')
            write_at(temp_fd,PLAN_NAME,raw)
            write_at(temp_fd,RECEIPT_NAME,plan.canonical_json(result))
            need(validate_output(temp,raw,pin)==result,'unverified private staged output')
            os.fsync(temp_fd)
            need(identity(parent_fd)==parent_stamp==private_dir(destination.parent)
                 and identity(temp_fd)==temp_stamp==private_dir(temp),'private publication identity changed')
            rename_exclusive(parent_fd,temp_name,destination.name)
            published=True
            os.fsync(parent_fd)
            need(identity(parent_fd)==parent_stamp==private_dir(destination.parent)
                 and identity(temp_fd)==temp_stamp==private_dir(destination),'published private identity changed')
        finally:os.close(temp_fd)
        need(validate_output(destination,raw,pin)==result,'published static receipt differs')
        final,final_dirs,final_stamps=plan.tree(source)
        need(set(final)==set(files) and final_dirs==dirs and final_stamps==stamps,
             'original SDK tree changed at publication')
        return {'format':FORMAT,'status':'private_sdk_copy_static_verified','manifestSha256':pin,
                'staticStageReceiptSha256':plan.sha(plan.canonical_json(result)),
                'fileCount':result['fileCount'],'nativeModuleCount':result['nativeModuleCount'],
                'sourceUnchanged':True,'exclusiveAtomicPublication':True,
                **{k:False for k in plan.FALSE_FLAGS}}
    finally:
        # No cleanup by a guessed name. If exclusive publication succeeded,
        # preserve the completed owner-private output even if final verification
        # later failed; consumers must still recompute the receipt before use.
        if owned and not published:
            try:
                st=os.stat(temp_name,dir_fd=parent_fd,follow_symlinks=False)
                need(temp_stamp is not None and stat.S_ISDIR(st.st_mode)
                     and (st.st_dev,st.st_ino)==temp_stamp and shutil.rmtree.avoids_symlink_attacks,
                     'owned private stage cleanup unverified')
                shutil.rmtree(temp_name,dir_fd=parent_fd);os.fsync(parent_fd)
            finally:os.close(parent_fd)
        else:os.close(parent_fd)


def main(argv=None):
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source');cli.add_argument('manifest');cli.add_argument('manifest_sha');cli.add_argument('destination')
    cli.add_argument('--approve-private-sdk-copy',action='store_true')
    a=cli.parse_args(argv)
    try:
        need(a.approve_private_sdk_copy and sys.platform=='darwin' and os.uname().machine=='arm64',
             'explicit Darwin ARM64 private staging approval required')
        manifest=Path(a.manifest)
        need(stat.S_IMODE(manifest.lstat().st_mode)==0o600,'owner-private manifest required')
        raw=plan.read(manifest,plan.MAX_METADATA)
        result=stage(a.source,raw,a.manifest_sha,a.destination,approve=True)
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,UnicodeError,RecursionError):
        print(json.dumps({'format':FORMAT,'status':'blocked','reason':'private SDK copy stage unverified',
                          **{k:False for k in plan.FALSE_FLAGS}}));return 1
    print(json.dumps(result,sort_keys=True));return 0


if __name__=='__main__':raise SystemExit(main())
