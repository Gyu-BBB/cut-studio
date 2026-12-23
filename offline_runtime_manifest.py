"""Conservative, read-only relocation/provenance check of an explicit trusted bundle.

No installation, execution of bundle programs, signing, or license certification.
Only ARM64 Mach-O static load-command closure is checked. Runtime dlopen, script
imports, OS-version compatibility and actual independent installation are separate.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys

from offline_dependency_audit import run, SYSTEM_PREFIXES

MAGICS = {bytes.fromhex(x) for x in ('feedface','cefaedfe','feedfacf','cffaedfe','cafebabe','bebafeca','cafebabf','bfbafeca')}
LOADS = {'LC_LOAD_DYLIB','LC_LOAD_WEAK_DYLIB','LC_REEXPORT_DYLIB','LC_LOAD_UPWARD_DYLIB','LC_LAZY_LOAD_DYLIB','LC_LOAD_DYLINKER'}
SPECIAL = LOADS | {'LC_RPATH','LC_ID_DYLIB'}
HEX = re.compile(r'[0-9a-f]{64}\Z')
MAX_FILES = 20000
MAX_BYTES = 8 * 1024**3


def need(condition, message):
    if not condition:
        raise ValueError(message)


def relative(value):
    need(isinstance(value,str) and len(value)<=1024 and value and '\\' not in value and not any(ord(c)<32 for c in value), 'invalid relative path')
    parts = PurePosixPath(value).parts
    need(not value.startswith('/') and '..' not in parts and value==str(PurePosixPath(value)) and value!='.', 'noncanonical relative path')
    return value


def fields(doc, expected):
    need(isinstance(doc,dict) and set(doc)==set(expected), 'unexpected manifest fields')


def fingerprint(path):
    """Read regular, single-link file bytes without following a last-component link."""
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW),'rb') as stream:
        before=os.fstat(stream.fileno())
        need(stat.S_ISREG(before.st_mode) and before.st_nlink==1,'file link or special file')
        digest=hashlib.sha256(); first=stream.read(4); digest.update(first)
        nonfree=False; tail=first
        for chunk in iter(lambda: stream.read(1024*1024),b''):
            digest.update(chunk)
            nonfree |= b'--enable-nonfree' in tail+chunk
            tail=chunk[-32:]
        after=os.fstat(stream.fileno())
        need((before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns)==(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns),'file changed during check')
        return digest.hexdigest(),first in MAGICS,nonfree


def inventory(root):
    need(root.is_absolute() and root==root.resolve(strict=True) and root.is_dir(),'bundle root must be canonical existing directory')
    files={}; total=0
    for folder, dirs, names in os.walk(root,followlinks=False):
        for name in dirs+names:
            p=Path(folder)/name; s=p.lstat()
            need(not stat.S_ISLNK(s.st_mode),'bundle contains symbolic link')
            if name in dirs:
                need(stat.S_ISDIR(s.st_mode),'bundle directory is special file');continue
            need(stat.S_ISREG(s.st_mode) and s.st_nlink==1,'bundle contains linked or special file')
            total+=s.st_size
            need(total<=MAX_BYTES and len(files)<MAX_FILES,'bundle inventory limit exceeded')
            files[relative(p.relative_to(root).as_posix())]=p
    return files


def parse_commands(listing):
    parts=re.split(r'^Load command [0-9]+\s*$',listing,flags=re.M)
    need(len(parts)>1 and parts[0].strip().endswith(':'),'unrecognized Mach-O command listing')
    deps=[]; rpaths=[]
    for part in parts[1:]:
        cmds=re.findall(r'^\s*cmd (LC_\w+)\s*$',part,flags=re.M)
        need(len(cmds)==1,'malformed load command')
        cmd=cmds[0]
        need(cmd!='LC_DYLD_ENVIRONMENT' and not (cmd.startswith(('LC_LOAD_','LC_REEXPORT_','LC_LAZY_LOAD_')) and cmd not in SPECIAL),'unsupported loader command')
        if cmd not in SPECIAL:continue
        key='path' if cmd=='LC_RPATH' else 'name'
        matches=re.findall(r'^\s*'+key+r' (.+) \(offset [0-9]+\)\s*$',part,flags=re.M)
        need(len(matches)==1,'malformed loader path')
        value=matches[0]
        if cmd=='LC_RPATH':rpaths.append(value)
        elif cmd!='LC_ID_DYLIB':deps.append(value)
        else:need(value.startswith(('@loader_path/','@executable_path/','@rpath/')),'absolute or unknown dylib install name')
    return deps,rpaths


def inspect(path, runner=run):
    arch=runner(['/usr/bin/lipo','-archs',str(path)]).strip().split()
    need('arm64' in arch and len(set(arch))==len(arch) and set(arch)<={'arm64','x86_64'},'unknown or missing ARM64 architecture')
    return parse_commands(runner(['/usr/bin/otool','-arch','arm64','-l',str(path)]))


def local_path(value, loader, exe):
    for token, anchor in (('@loader_path/',loader.parent),('@executable_path/',exe.parent)):
        if value.startswith(token):
            suffix=value[len(token):]
            need(suffix and not suffix.startswith('/') and '@' not in suffix and '\\' not in suffix,'invalid loader relative path')
            return Path(os.path.normpath(anchor/suffix))
    raise ValueError('unknown or absolute loader path')


def verify(root, manifest, runner=run):
    root=Path(root)
    fields(manifest,('format','files','entries','components','system_roots'))
    need(manifest['format']=='cut-studio.arm64-runtime-manifest-v1','invalid manifest format')
    system=manifest['system_roots']
    need(isinstance(system,list) and len(system)==len(set(system)) and set(system)<=set(SYSTEM_PREFIXES),'invalid declared system roots')
    files=inventory(root); declared=manifest['files']; need(isinstance(declared,dict) and set(declared)==set(files),'bundle file inventory differs from manifest')
    components=manifest['components']; need(isinstance(components,dict) and components,'missing provenance components')
    for name, comp in components.items():
        need(isinstance(name,str) and name,'invalid component name')
        fields(comp,('source_url','version','license','corresponding_source','build_config'))
        need(isinstance(comp['source_url'],str) and comp['source_url'].startswith('https://') and isinstance(comp['version'],str) and comp['version'],'missing provenance URL/version')
        for key in ('license','corresponding_source','build_config'):
            need(isinstance(comp[key],list) and comp[key] and all(isinstance(p,str) and p in files for p in comp[key]),'missing provenance artifact')
    binary={}; digests={}
    for name,p in files.items():
        record=declared[name]; fields(record,('sha256','component','kind'))
        need(isinstance(record['sha256'],str) and HEX.fullmatch(record['sha256']) and record['component'] in components,'invalid digest or component')
        kind=record['kind'];need(kind in ('mach-o','data','license','corresponding_source','build_config'),'unknown artifact kind')
        digest,macho,nonfree=fingerprint(p)
        need(digest==record['sha256'],'artifact digest mismatch')
        need(not (nonfree and (macho or kind=='build_config')),'nonfree build flag found')
        need(macho==(kind=='mach-o'),'Mach-O kind mismatch')
        digests[name]=digest
        if macho:binary[name]=p
    for name,comp in components.items():
        for kind in ('license','corresponding_source','build_config'):
            for artifact in comp[kind]:
                need(declared[artifact]['kind']==kind and declared[artifact]['component']==name,'provenance artifact kind/component mismatch')
    entries=manifest['entries'];need(isinstance(entries,dict) and entries and {'python','ffmpeg','ffprobe'}<=set(entries),'required runtime entries missing')
    cache={};seen=set();active=set();edges=set();active_binary=set()
    def inside(p):
        need(p.is_relative_to(root),'loader path escapes bundle')
        return p.relative_to(root).as_posix()
    def visit(name, exe, inherited):
        key=(name,exe,tuple(inherited));need(len(seen)<MAX_FILES*4,'closure traversal limit exceeded')
        if key in seen:return
        # Conservative cycle cut: every contextual incoming candidate was already checked.
        need((name,exe) not in active_binary,'cyclic contextual loader graph unsupported')
        seen.add(key);active_binary.add((name,exe));active.add(name)
        if name not in cache:cache[name]=inspect(binary[name],runner)
        loader=binary[name]; deps,rpaths=cache[name]
        local=[]
        for rpath in rpaths:
            p=local_path(rpath,loader,exe);inside(p)
            need(p.is_dir(),'declared rpath directory missing');local.append(p)
        candidates=list(dict.fromkeys(local+list(inherited)))
        for dep in deps:
            if dep.startswith('/'):
                need(dep==os.path.normpath(dep) and any(dep.startswith(prefix) for prefix in system),'external or noncanonical absolute load path');continue
            if dep.startswith('@rpath/'):
                suffix=dep[len('@rpath/'):];relative(suffix)
                resolved=[inside(Path(os.path.normpath(k/suffix))) for k in candidates]
                hits=[n for n in dict.fromkeys(resolved) if n in files]
                need(len(hits)==1,'missing or ambiguous rpath dependency');dest=hits[0]
            else:dest=inside(local_path(dep,loader,exe))
            need(dest in binary,'dependency is not a pinned Mach-O')
            edges.add((name,dest));visit(dest,exe,candidates)
        active_binary.remove((name,exe))
    need(runner(['/usr/bin/xcode-select','-p']).strip(),'existing Apple developer tools required')
    for role, entry in entries.items():
        fields(entry,('path','explicit_dynamic_modules'))
        path=entry['path'];need(isinstance(path,str) and path in binary,'entry not pinned Mach-O')
        modules=entry['explicit_dynamic_modules'];need(isinstance(modules,list) and all(isinstance(n,str) and n in binary for n in modules),'unknown dynamic module')
        exe=binary[path];visit(path,exe,[])
        inherited=[local_path(r,exe,exe) for r in cache[path][1]]
        for mod in modules:visit(mod,exe,inherited)
    need(active==set(binary),'unreachable Mach-O without explicit executable context')
    # Check bytes and inventory again after static developer-tool inspection.
    need(set(inventory(root))==set(files) and all(fingerprint(p)[0]==digests[n] for n,p in files.items()),'bundle changed during check')
    return {'status':'static_manifest_and_closure_verified','pinned_files':len(files),'mach_o_files':len(binary),'static_edges':len(edges),'components':len(components),'independent_runtime_verified':False,'redistribution_rights_verified':False,'runtime_dynamic_loading_verified':False}


def unique_fields(pairs):
    result={}
    for key,value in pairs:
        need(key not in result,'duplicate manifest key')
        result[key]=value
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('bundle');p.add_argument('manifest');a=p.parse_args()
    try:
        report=verify(Path(a.bundle),json.loads(Path(a.manifest).read_text(),object_pairs_hook=unique_fields))
    except (ValueError,OSError,TypeError,KeyError,RecursionError,subprocess.SubprocessError) as exc:
        print(json.dumps({'status':'blocked','reason':str(exc),'independent_runtime_verified':False,'redistribution_rights_verified':False}));return 1
    print(json.dumps(report,indent=2));return 0

if __name__=='__main__':sys.exit(main())
