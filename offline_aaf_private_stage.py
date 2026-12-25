"""Exact pinned pyaaf2 source-only private staging; never imports pyaaf2."""
from __future__ import annotations

import base64
import csv
import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
from uuid import uuid4

import offline_aaf_stage_fs as static
private=static

FORMAT='cut-studio.private-aaf-package-plan-v1'
RECEIPT='cut-studio.private-aaf-package-static-receipt-v1'
DIST='pyaaf2-1.7.1.dist-info'
RECORD=DIST+'/RECORD'
EXPECTED_PLAN_SHA='47fef1464e53094482fd01ffb380c182bd8b3304ed0a4e5808715fd67d884989'
ROOT_PIN='79b6d893e5ca25d6395b32c2e8bfd8a72f745d0960f58b9f2bef6df300fb9d37'
RECORD_PIN='e232fa433360120aa22cd67baa312e8e7ec9c10487f59911152dc451569960a3'
META_PINS={'METADATA':'3974d23d929e8ba4de0ec22bbc13d90295fe17a6e22a5420dcf4b0a54cce1e7f',
           'WHEEL':'89896fe5f5f7e7b3d0c914f6a3ab70d5b37e61c2851472aa07f2f01cee703fe8',
           'LICENSE':'23a346d51ba7bef5d9a25fce340670126671c2ee31a0c3d26ad11ec8446600f7',
           'top_level.txt':'54c8feb252afd874bd6e6ea697a7fec0ca5cb139c3adcd5da79a0bf085c8a500'}
EXCLUDED={DIST+'/INSTALLER',DIST+'/REQUESTED'}
SOURCE_COUNT=32
CACHE_COUNT=32
HASHED_BYTES=501084
STAGED_BYTES=501080
CAP=1024*1024
PKG='site-packages'
PLAN_NAME='AAF_PACKAGE_PLAN.json'
RECEIPT_NAME='AAF_PACKAGE_RECEIPT.json'
FALSE_FLAGS=('packageExecuted','copiedRuntimeBindingVerified','kernelPolicyVerified',
             'actualTypedAcceptanceVerified','hostVerified','redistributionRightsVerified','publishingPermitted')
need=static.need
sha=static.sha
canonical=static.canonical_json


def startup():
    # The only supported actual CLI loads the two exact manifest-pinned
    # module bodies from verified bytes without app sys.path injection.
    flags=sys.flags
    prefix=Path('/opt/homebrew/Cellar/python@3.13/3.13.3/Frameworks/Python.framework/Versions/3.13')
    stdlib=[str(prefix/'lib/python313.zip'),str(prefix/'lib/python3.13'),str(prefix/'lib/python3.13/lib-dynload')]
    need(sys.platform=='darwin' and os.uname().machine=='arm64' and sys.version_info[:3]==(3,13,3)
         and flags.isolated==flags.no_site==flags.no_user_site==flags.dont_write_bytecode==flags.ignore_environment==1
         and flags.safe_path and not flags.optimize and 'site' not in sys.modules and sys.path==stdlib
         and Path(sys.executable).resolve(strict=True)==prefix/'bin/python3.13'
         and Path(sys._base_executable).resolve(strict=True)==prefix/'bin/python3.13'
         and all(Path(v)==prefix for v in (sys.prefix,sys.base_prefix,sys.exec_prefix,sys.base_exec_prefix))
         and globals().get('__cut_aaf_source_verified__') is True
         and getattr(static,'__cut_aaf_source_verified__',False) is True
         and not any(k=='aaf2' or k.startswith('aaf2.') for k in sys.modules),'isolated AAF static startup required')


def dir_stamp(path,*,private_mode=False):
    st=path.lstat();mode=stat.S_IMODE(st.st_mode)
    need(path==path.resolve(strict=True) and stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid()
         and mode&0o500==0o500 and not mode&0o022 and (not private_mode or mode==0o700),
         'unsafe AAF package source directory')
    return static.signature(st)


def source_root(source):
    need(source.is_absolute() and source==source.resolve(strict=True)
         and sha(str(source).encode())==ROOT_PIN,'exact pinned AAF environment required')
    root=source.parents[3]
    need(source.parts[-4:]==('venv','lib','python3.13','site-packages')
         and root.parent==Path('/private/tmp') and re.fullmatch(r'cut-aaf-qa\.[A-Za-z0-9]+',root.name),
         'exact AAF environment layout required')
    return {str(p):dir_stamp(p,private_mode=p==root) for p in
            (root,source.parents[2],source.parents[1],source.parent,source)}


def snapshot(source):
    # Only selected package and distribution trees; no unrelated venv entries.
    roots=source_root(source);files={};stamps={};dirs=set()
    for prefix in ('aaf2',DIST):
        f,d,s=static.tree(source/prefix)
        need(len(f)<=100 and len(d)<=12,'AAF package tree cap')
        files.update({prefix+'/'+k:v for k,v in f.items()})
        stamps.update({prefix if k=='.' else prefix+'/'+k:v for k,v in s.items()})
        dirs.update({prefix}|{prefix+'/'+k for k in d})
    return files,dirs,stamps,roots


def rows(record):
    need(type(record) is bytes and len(record)<=CAP and sha(record)==RECORD_PIN,'exact pinned AAF RECORD required')
    items={};caches=set();hashes={}
    for row in csv.reader(io.StringIO(record.decode('utf-8'),newline='')):
        need(len(row)==3,'invalid AAF RECORD row')
        name,hashval,size=row
        need(name==static.relative(name) and name not in items,'invalid duplicate AAF RECORD path')
        items[name]=True
        if name==RECORD:
            need(hashval==size=='','invalid RECORD self-row');continue
        if static.cache(name):
            need(name.startswith('aaf2/') and hashval==size=='','invalid AAF cache record')
            caches.add(name);continue
        need((name.startswith('aaf2/') and name.endswith('.py') and
              len(Path(name).parts)<=4) or name in EXCLUDED or name in {DIST+'/'+k for k in META_PINS},
             'unexpected AAF RECORD file')
        need(re.fullmatch(r'sha256=[A-Za-z0-9_-]{43}',hashval) and re.fullmatch(r'[0-9]{1,7}',size),
             'invalid AAF RECORD digest')
        encoded=hashval[7:];raw=base64.urlsafe_b64decode(encoded+'=')
        need(base64.urlsafe_b64encode(raw).decode().rstrip('=')==encoded and int(size)<=CAP,
             'noncanonical AAF RECORD digest')
        hashes[name]={'sha256':raw.hex(),'bytes':int(size)}
    sources={k for k in hashes if k.startswith('aaf2/')}
    need(RECORD in items and len(sources)==SOURCE_COUNT and len(caches)==CACHE_COUNT
         and {static.cache_source(k) for k in caches}==sources
         and set(hashes)==sources|EXCLUDED|{DIST+'/'+k for k in META_PINS}
         and sum(v['bytes'] for v in hashes.values())==HASHED_BYTES,'AAF RECORD inventory differs')
    for k,pin in META_PINS.items():need(hashes[DIST+'/'+k]['sha256']==pin,'AAF distribution metadata differs')
    selected={k:v for k,v in hashes.items() if k not in EXCLUDED}
    need(sum(v['bytes'] for v in selected.values())==STAGED_BYTES,'AAF staged bytes differ')
    return set(items),hashes,selected


def checked_read(path,row,stamp):
    body=static.read(path,CAP,expected=stamp)
    need(len(body)==row['bytes'] and sha(body)==row['sha256'],'AAF package bytes changed')
    return body


def inventory_dirs(names):
    return {p.as_posix() for name in names for p in Path(name).parents if p!=Path('.')}


def build(source):
    source=Path(source);before=snapshot(source);files,dirs,stamps,_=before
    record=static.read(files[RECORD],CAP,expected=stamps[RECORD])
    names,hashes,selected=rows(record)
    need(set(files)==names and dirs==inventory_dirs(names),'unexpected AAF source files or directories')
    for name,row in hashes.items():checked_read(files[name],row,stamps[name])
    need(snapshot(source)==before,'AAF source inventory changed during verification')
    value={'format':FORMAT,'status':'local_record_static_only','recordSha256':RECORD_PIN,'sourceRootSha256':ROOT_PIN,
           'files':selected,'fileCount':len(selected),'plannedBytes':STAGED_BYTES,**{k:False for k in FALSE_FLAGS}}
    return value,before


def output_parent(destination):
    need(destination.is_absolute() and destination.name=='pyaaf2-static'
         and destination.parent.parent==Path('/private/tmp')
         and re.fullmatch(r'cut-aaf-private-package\.[A-Za-z0-9]+',destination.parent.name),
         'exact owner-private AAF destination required')
    private.private_dir(destination.parent)


def check_manifest(raw,pin,approve):
    need(approve is True and type(raw) is bytes and 0<len(raw)<=CAP and
         type(pin) is str and pin==EXPECTED_PLAN_SHA and sha(raw)==pin,'explicit exact AAF plan approval required')
    value=json.loads(raw,object_pairs_hook=static.unique_fields)
    need(type(value) is dict and canonical(value)==raw and value.get('format')==FORMAT
         and value.get('sourceRootSha256')==ROOT_PIN and value.get('recordSha256')==RECORD_PIN,
         'invalid exact AAF plan')
    return value


def validate_packages(root,expected):
    files,dirs,stamps=static.tree(root,private=True)
    records=expected['files']
    need(set(files)==set(records) and dirs==inventory_dirs(records),'unexpected private AAF package files')
    for name,row in records.items():checked_read(files[name],row,stamps[name])
    need(static.tree(root,private=True)==(files,dirs,stamps),'private AAF package changed')
    return {'format':RECEIPT,'status':'private_aaf_static_only','manifestSha256':sha(canonical(expected)),
            'fileCount':len(records),'bytes':sum(r['bytes'] for r in records.values()),**{k:False for k in FALSE_FLAGS}}


def validate_output(root,raw,pin):
    expected=check_manifest(raw,pin,True)
    private.private_dir(root)
    before=static.tree(root,private=True);files,dirs,stamps=before
    names={PLAN_NAME,RECEIPT_NAME}|{PKG+'/'+k for k in expected['files']}
    need(set(files)==names and dirs==inventory_dirs(names),'unexpected private AAF outer inventory')
    need(static.read(files[PLAN_NAME],CAP,exact_mode=0o600,expected=stamps[PLAN_NAME])==raw,'changed private AAF plan')
    current=validate_packages(root/PKG,expected)
    need(static.read(files[RECEIPT_NAME],CAP,exact_mode=0o600,expected=stamps[RECEIPT_NAME])==canonical(current),
         'changed private AAF receipt')
    need(static.tree(root,private=True)==before,'private AAF outer inventory changed')
    return current


class PublicationUnverified(ValueError):pass


def stage(source,raw,pin,destination,*,approve=False):
    startup();expected=check_manifest(raw,pin,approve)
    source,destination=Path(source),Path(destination);output_parent(destination)
    actual,before=build(source)
    need(canonical(actual)==raw,'approved AAF plan differs from exact installed source')
    files,_,stamps,_=before
    parent=private.open_parent(destination.parent);parent_stamp=private.identity(parent)
    temp_name='.cut-aaf-package-'+uuid4().hex;temp=destination.parent/temp_name
    owned=False;published=False;temp_stamp=None
    try:
        try:os.stat(destination.name,dir_fd=parent,follow_symlinks=False)
        except FileNotFoundError:pass
        else:raise ValueError('AAF destination exists')
        os.mkdir(temp_name,0o700,dir_fd=parent);owned=True
        fd=os.open(temp_name,private.DIR_FLAGS,dir_fd=parent)
        try:
            temp_stamp=private.identity(fd)
            need(temp_stamp==private.private_dir(temp),'private AAF stage identity changed')
            os.mkdir(PKG,0o700,dir_fd=fd)
            pkg_fd=os.open(PKG,private.DIR_FLAGS,dir_fd=fd)
            try:
                for name,row in sorted(expected['files'].items()):
                    private.write_at(pkg_fd,name,checked_read(files[name],row,stamps[name]))
                os.fsync(pkg_fd)
            finally:os.close(pkg_fd)
            receipt=validate_packages(temp/PKG,expected)
            need(build(source)==(actual,before),'original AAF package changed')
            private.write_at(fd,PLAN_NAME,raw)
            private.write_at(fd,RECEIPT_NAME,canonical(receipt))
            need(validate_output(temp,raw,pin)==receipt,'private AAF stage validation failed')
            os.fsync(fd)
            need(private.identity(parent)==parent_stamp==private.private_dir(destination.parent)
                 and private.identity(fd)==temp_stamp==private.private_dir(temp),'private AAF publication identity changed')
            private.rename_exclusive(parent,temp_name,destination.name);published=True
            os.fsync(parent)
            need(private.identity(parent)==parent_stamp==private.private_dir(destination.parent)
                 and private.identity(fd)==temp_stamp==private.private_dir(destination),'published AAF identity changed')
        finally:os.close(fd)
        need(validate_output(destination,raw,pin)==receipt and build(source)==(actual,before),
             'published AAF stage or original source changed')
        return {**receipt,'staticReceiptSha256':sha(canonical(receipt)),'sourceUnchanged':True,'exclusiveAtomicPublication':True}
    except (ValueError,TypeError,KeyError,OSError,RuntimeError,UnicodeError,RecursionError):
        # A successful exclusive rename is not final verification. Retain
        # any published destination, but never report success or delete it.
        if published:raise PublicationUnverified('AAF destination present; final verification incomplete') from None
        raise
    finally:
        if owned and not published:
            try:
                st=os.stat(temp_name,dir_fd=parent,follow_symlinks=False)
                need(temp_stamp is not None and stat.S_ISDIR(st.st_mode)
                     and (st.st_dev,st.st_ino)==temp_stamp and shutil.rmtree.avoids_symlink_attacks,
                     'unverified AAF stage cleanup')
                shutil.rmtree(temp_name,dir_fd=parent);os.fsync(parent)
            finally:os.close(parent)
        else:os.close(parent)
