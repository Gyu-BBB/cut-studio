"""Preserve and verify an explicitly prepared relocatable CPython 3.13 home.

The source home must already have a local-link ARM64 native closure. This
never repairs Homebrew, follows aliases, rewrites Python, or runs a runtime.
It does not establish Python dynamic imports, licenses, or editor acceptance.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys

from offline_runtime_manifest import (need, relative, fingerprint, inspect as inspect_macho,
                                       local_path, unique_fields, HEX)
from offline_dependency_audit import run, SYSTEM_PREFIXES
from offline_local_assembler import copy_pinned

FORMAT='cut-studio.private-python-home-v1'
STDLIB='lib/python3.13'
ENTRY='bin/python3.13'
DYNLOAD=STDLIB+'/lib-dynload'
MAX_FILES=10000
MAX_BYTES=256*1024**2
MAX_MANIFEST=4*1024**2
REQUIRED=(ENTRY,STDLIB+'/os.py',STDLIB+'/encodings/__init__.py',STDLIB+'/importlib/__init__.py',
          STDLIB+'/json/__init__.py',STDLIB+'/asyncio/__init__.py',STDLIB+'/ssl.py',
          STDLIB+'/socket.py',STDLIB+'/subprocess.py',STDLIB+'/ctypes/__init__.py')


def canonical(path):
    p=Path(path);need(p.is_absolute() and p==Path(os.path.normpath(p)),'canonical absolute path required');return p


def tree(root):
    root=canonical(root)
    need(root==root.resolve(strict=True) and root.is_dir(),'canonical prepared Python home required')
    info=root.lstat();need(info.st_uid in (0,os.geteuid()) and not info.st_mode&0o022,'untrusted prepared Python home root')
    dirs=set();files={};total=0
    def inaccessible(exc):raise exc
    for folder,children,names in os.walk(root,followlinks=False,onerror=inaccessible):
        for name in sorted(children+names):
            path=Path(folder)/name;info=path.lstat();rel=relative(path.relative_to(root).as_posix())
            need(info.st_uid in (0,os.geteuid()) and not info.st_mode&0o022,'untrusted Python home member mode/owner: '+rel)
            need(not stat.S_ISLNK(info.st_mode),'Python home symbolic link not permitted: '+rel)
            need(not any(x in ('site-packages','dist-packages','__pycache__') for x in Path(rel).parts),
                 'site packages and bytecode cache must be excluded: '+rel)
            if name in children:
                need(stat.S_ISDIR(info.st_mode),'special Python home directory');dirs.add(rel);continue
            need(stat.S_ISREG(info.st_mode) and info.st_nlink==1,'linked or special Python home file: '+rel)
            need(not name.endswith(('.pyc','.pyo','.pth')),'generated or external import path file: '+rel)
            total+=info.st_size;need(total<=MAX_BYTES and len(files)<MAX_FILES,'prepared Python home budget exceeded')
            files[rel]=path
    need(all(name in files for name in REQUIRED) and DYNLOAD in dirs,'missing CPython 3.13 home/stdlib landmarks')
    return root,dirs,files,total


def closure(root,files,native,modules,runner):
    # The executable and every explicitly listed lib-dynload extension are
    # loader roots. No extension outside that canonical directory is accepted.
    cache={};seen=set();active=set();visited=set();edges=set();exe=files[ENTRY]
    def inside(path):
        need(path.is_relative_to(root),'Python native loader path escapes prepared home');return path.relative_to(root).as_posix()
    def visit(name,inherited):
        key=(name,tuple(inherited));need(len(seen)<MAX_FILES*4,'Python native closure traversal limit')
        if key in seen:return
        need(name not in active,'cyclic contextual Python native graph unsupported')
        seen.add(key);active.add(name);visited.add(name)
        if name not in cache:cache[name]=inspect_macho(files[name],runner)
        deps,rpaths=cache[name];local=[];loader=files[name]
        for rpath in rpaths:
            p=local_path(rpath,loader,exe);rel=inside(p)
            need(p.is_dir() and not p.is_symlink(),'Python native rpath directory missing: '+rel);local.append(p)
        candidates=list(dict.fromkeys(local+list(inherited)))
        for dep in deps:
            if dep.startswith('/'):
                need(dep==os.path.normpath(dep) and any(dep.startswith(prefix) for prefix in SYSTEM_PREFIXES),
                     'external absolute Python native dependency: '+dep);continue
            if dep.startswith('@rpath/'):
                suffix=relative(dep.removeprefix('@rpath/'))
                candidate_paths=[inside(Path(os.path.normpath(base/suffix))) for base in candidates]
                hits=[n for n in dict.fromkeys(candidate_paths) if n in files]
                need(len(hits)==1,'missing or ambiguous Python native rpath dependency: '+dep);dest=hits[0]
            else:dest=inside(local_path(dep,loader,exe))
            need(dest in native,'Python native dependency is not a pinned Mach-O: '+dest)
            edges.add((name,dest));visit(dest,candidates)
        active.remove(name)
    visit(ENTRY,[])
    inherited=[local_path(name,exe,exe) for name in cache[ENTRY][1]]
    for module in modules:visit(module,inherited)
    need(visited==native,'unreachable Mach-O in prepared Python home')
    return {'nativeFiles':len(native),'staticEdges':len(edges),'explicitRuntimeModules':len(modules)}


def inspect(root,runner=run):
    root,dirs,files,total=tree(root);records={};native=set();modules=[]
    for name,p in sorted(files.items()):
        sha,macho,_=fingerprint(p)
        if macho:
            native.add(name)
            if name.startswith(DYNLOAD+'/'):
                need(Path(name).parent.as_posix()==DYNLOAD and name.endswith('.so'),'unexpected Python extension placement: '+name)
                modules.append(name)
            else:need(name==ENTRY or (name.startswith('lib/') and name.endswith('.dylib')),'unexpected native Python home executable: '+name)
        else:need(not name.endswith(('.so','.dylib')),'non-Mach-O native module or library: '+name)
        records[name]={'sha256':sha,'kind':'mach-o' if macho else 'data'}
    need(ENTRY in native and modules,'prepared Python native entry and lib-dynload modules required')
    need(runner(['/usr/bin/xcode-select','-p']).strip(),'existing developer inspection tools required')
    evidence=closure(root,files,native,modules,runner)
    # No native/stdlib bytes changed during the contextual loader inspection.
    _,again_dirs,again_files,again_total=tree(root)
    need(again_dirs==dirs and set(again_files)==set(files) and again_total==total and
         all(fingerprint(path)[0]==records[name]['sha256'] for name,path in again_files.items()),'prepared Python home changed during check')
    return {'format':FORMAT,'pythonVersionLine':'3.13','entry':ENTRY,'stdlib':STDLIB,
            'directories':sorted(dirs),'files':records,'nativeModules':sorted(modules),'inputBytes':total,
            'staticClosure':evidence,'runtimeExecuted':False,'stdlibImportsVerified':False,
            'dynamicLoadingVerified':False,'independentRuntimeVerified':False,'redistributionRightsVerified':False,
            'publishingPermitted':False}


def read_manifest(path,pin):
    p=canonical(path);need(p==p.resolve(strict=True) and isinstance(pin,str) and HEX.fullmatch(pin),'canonical pinned Python home manifest required')
    with os.fdopen(os.open(p,os.O_RDONLY|os.O_NOFOLLOW),'rb') as f:
        old=os.fstat(f.fileno());need(stat.S_ISREG(old.st_mode) and old.st_nlink==1 and 0<old.st_size<=MAX_MANIFEST,'invalid Python manifest file')
        data=f.read(MAX_MANIFEST+1)
    need(len(data)==old.st_size and hashlib.sha256(data).hexdigest()==pin,'Python home manifest digest mismatch')
    return json.loads(data,object_pairs_hook=unique_fields)


def verify(home,manifest,runner=run):
    checked=inspect(home,runner)
    need(checked==manifest,'prepared Python home differs from pinned manifest');return checked


def preserve(home,manifest,destination,*,approve=False,runner=run):
    need(approve is True,'explicit private Python home preservation approval required')
    home=canonical(home);dest=canonical(destination)
    need(dest.parent==dest.parent.resolve(strict=True) and not dest.is_relative_to(home),'new private output outside prepared home required')
    checked=verify(home,manifest,runner)
    dest.mkdir(mode=0o700)
    try:
        dest.chmod(0o700)
        for name in sorted(checked['directories'],key=lambda p:(len(Path(p).parts),p)):(dest/name).mkdir(mode=0o700)
        remaining=MAX_BYTES
        for name,record in checked['files'].items():remaining-=copy_pinned(home/name,dest/name,record['sha256'],record['kind']=='mach-o',remaining)
        verify(dest,checked,runner);verify(home,checked,runner)
        return {'format':FORMAT,'status':'private_python_home_preserved_static','pinnedFiles':len(checked['files']),
                'manifestCanonicalSha256':hashlib.sha256(json.dumps(checked,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
                'entry':ENTRY,'runtimeExecuted':False,'stdlibImportsVerified':False,'dynamicLoadingVerified':False,
                'independentRuntimeVerified':False,'redistributionRightsVerified':False,'publishingPermitted':False}
    except BaseException:
        shutil.rmtree(dest);raise


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);ops=p.add_subparsers(dest='action',required=True)
    i=ops.add_parser('inspect');i.add_argument('home')
    for op in ('verify','preserve'):
        q=ops.add_parser(op);q.add_argument('home');q.add_argument('manifest');q.add_argument('sha256')
        if op=='preserve':q.add_argument('destination');q.add_argument('--approve-private-python-home',action='store_true')
    args=p.parse_args(argv)
    try:
        if args.action=='inspect':result=inspect(args.home)
        else:
            manifest=read_manifest(args.manifest,args.sha256)
            if args.action=='verify':result=verify(args.home,manifest)
            else:result=preserve(args.home,manifest,args.destination,approve=args.approve_private_python_home)
    except (OSError,ValueError,TypeError,KeyError,RecursionError,subprocess.SubprocessError) as exc:
        print(json.dumps({'format':FORMAT,'status':'blocked','reason':str(exc),'runtimeExecuted':False,
                          'independentRuntimeVerified':False,'redistributionRightsVerified':False,'publishingPermitted':False}));return 1
    print(json.dumps(result,indent=2,sort_keys=True));return 0

if __name__=='__main__':sys.exit(main())
