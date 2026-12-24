"""Private ARM64 static load-command relocation of explicitly pinned Mach-O inputs.

No installation, downloads, copied binary execution, or redistribution. This
lane resolves only unambiguous pinned absolute or contextual loader paths.
It is not a Python stdlib/dlopen, FFmpeg data or clean-host runtime installer.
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

from offline_dependency_audit import run, SYSTEM_PREFIXES
from offline_runtime_manifest import need, relative, unique_fields, HEX, SPECIAL, MAGICS

FORMAT='cut-studio.private-arm64-static-relocation-v2'
MAX_FILES=512
MAX_BYTES=512*1024**2
MAX_PLAN=4*1024**2
MAX_CONTEXTS=MAX_FILES*8
ENTRY_ROLES={'python','ffmpeg','ffprobe'}


def canonical(path):
    p=Path(path)
    need(p.is_absolute() and p==Path(os.path.normpath(p)),'noncanonical absolute path')
    return p


def under(path,roots):return any(path.is_relative_to(root) for root in roots)


def trusted_roots(raw):
    need(type(raw) is list and 1<=len(raw)<=8,'explicit trusted roots required')
    roots=[canonical(x) for x in raw]
    need(len(set(roots))==len(roots),'duplicate trusted root')
    for root in roots:
        need(root==root.resolve(strict=True) and root.is_dir() and root!=Path('/') and
             not any((root==Path(x) or root.is_relative_to(Path(x)) or Path(x).is_relative_to(root))
                     for x in ('/System','/usr/lib')),'trusted root must exclude system libraries')
    return roots


def resolve_source(alias,roots):
    path=canonical(alias).resolve(strict=True)
    need(under(path,roots),'dependency outside explicit trusted roots')
    info=path.lstat()
    need(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and info.st_uid in (0,os.geteuid()) and not info.st_mode&0o022,
         'untrusted or linked regular Mach-O input')
    return path


def fingerprint(path,copy_to=None):
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW),'rb') as stream:
        old=os.fstat(stream.fileno())
        need(stat.S_ISREG(old.st_mode) and old.st_nlink==1 and 0<old.st_size<=MAX_BYTES,'invalid Mach-O file size/link')
        h=hashlib.sha256();n=0;first=stream.read(4)
        need(first in MAGICS,'input is not Mach-O')
        def chunks():
            yield first
            yield from iter(lambda:stream.read(1024**2),b'')
        for block in chunks():
            n+=len(block);need(n<=MAX_BYTES,'input size limit');h.update(block)
            if copy_to is not None:copy_to.write(block)
        after=os.fstat(stream.fileno())
        need(n==old.st_size and (old.st_dev,old.st_ino,old.st_size,old.st_mtime_ns,old.st_ctime_ns)==
             (after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns),'Mach-O changed during read')
        return h.hexdigest(),n


def parse(listing):
    """Retain command types/IDs, including absolute (unmodified) install names."""
    parts=re.split(r'^Load command [0-9]+\s*$',listing,flags=re.M)
    need(len(parts)>1 and parts[0].strip().endswith(':'),'unrecognized Mach-O command listing')
    loads=[];rpaths=[];identity=None
    for part in parts[1:]:
        names=re.findall(r'^\s*cmd (LC_\w+)\s*$',part,flags=re.M)
        need(len(names)==1,'malformed loader command');cmd=names[0]
        need(cmd!='LC_DYLD_ENVIRONMENT' and not (cmd.startswith(('LC_LOAD_','LC_REEXPORT_','LC_LAZY_LOAD_')) and cmd not in SPECIAL),'unsupported loader command')
        if cmd not in SPECIAL:continue
        label='path' if cmd=='LC_RPATH' else 'name'
        values=re.findall(r'^\s*'+label+r' (.+) \(offset [0-9]+\)\s*$',part,flags=re.M)
        need(len(values)==1,'malformed loader path');value=values[0]
        need(len(value)<=1024 and not any(ord(c)<32 for c in value),'invalid loader path')
        if cmd=='LC_RPATH':rpaths.append(value)
        elif cmd=='LC_ID_DYLIB':
            need(identity is None,'duplicate install name');identity=value
        else:loads.append([cmd,value])
    need(len(rpaths)==len(set(rpaths)),'duplicate loader search path')
    return {'loads':loads,'rpaths':rpaths,'identity':identity}


def inspect(path,runner=run):
    # Never change uninspected universal slices. Apple Silicon-only lane.
    need(runner(['/usr/bin/lipo','-archs',str(path)]).strip()=='arm64','exact ARM64 Mach-O required')
    return parse(runner(['/usr/bin/otool','-arch','arm64','-l',str(path)]))


def system_path(name):
    return name.startswith('/') and name==os.path.normpath(name) and any(name.startswith(prefix) for prefix in SYSTEM_PREFIXES)


def anchored_expansions(value,loader_alias,loader_real,exe_alias,exe_real):
    """Both plausible loader/executable aliases must imply identical targets.

    Retain logical normalized paths for pinning; reject a symlink+dotdot
    spelling that resolves differently from lexical normalization.
    """
    for token,anchors in (('@loader_path',(Path(loader_alias).parent,Path(loader_real).parent)),
                           ('@executable_path',(Path(exe_alias).parent,Path(exe_real).parent))):
        if value==token or value.startswith(token+'/'):
            suffix=value[len(token):].removeprefix('/')
            need(not suffix.startswith('/') and '@' not in suffix and '\\' not in suffix,'invalid contextual loader suffix')
            expanded=[]
            for anchor in anchors:
                raw=anchor/suffix;logical=Path(os.path.normpath(raw))
                need(raw.resolve(strict=False)==logical.resolve(strict=False),'ambiguous symlink-relative loader expansion')
                expanded.append(str(logical))
            return tuple(expanded)
    absolute=str(canonical(value))
    return absolute,absolute


def candidate_pair(pair,roots,*,missing_ok=False):
    """Resolve the alias and canonical expansion, agree or refuse."""
    resolved=[]
    for name in pair:
        if not os.path.lexists(name):resolved.append(None)
        else:resolved.append(str(resolve_source(name,roots)))
    if resolved[0] is None and resolved[1] is None and missing_ok:return None
    need(resolved[0] is not None and resolved[0]==resolved[1],'missing or inconsistent alias/canonical contextual dependency')
    return resolved[0]


def contextual_candidates(name,search,loader_alias,loader_real,exe_alias,exe_real,roots):
    if name.startswith('@rpath/'):
        suffix=relative(name[len('@rpath/'):]);hits={}
        # Preserve the local-then-inherited ordered rpath search. Require a
        # unique physical target across all plausible hits, never guess first.
        for pair in search:
            candidates=tuple(str(Path(base)/suffix) for base in pair)
            resolved=candidate_pair(candidates,roots,missing_ok=True)
            if resolved is not None:
                for alias in candidates:hits[alias]=resolved
        need(hits and len(set(hits.values()))==1,'missing or ambiguous contextual rpath dependency: '+name)
        return hits
    pair=anchored_expansions(name,loader_alias,loader_real,exe_alias,exe_real)
    target=candidate_pair(pair,roots)
    return {alias:target for alias in pair}


def discover(roots,entries,runner=run):
    roots=trusted_roots(roots)
    need(type(entries) is dict and 1<=len(entries)<=3 and set(entries)<=ENTRY_ROLES,'explicit supported entry roles required')
    need(runner(['/usr/bin/xcode-select','-p']).strip(),'existing Apple developer tools required')
    selected={role:str(resolve_source(path,roots)) for role,path in sorted(entries.items())}
    need(len(set(selected.values()))==len(selected),'entry paths must be distinct')
    aliases={path:str(resolve_source(path,roots)) for path in entries.values()}
    records={};total=0;contexts=set();contextual_edges=set()
    queue=[(selected[role],entries[role],selected[role],entries[role],()) for role in sorted(entries)]
    pending=set(queue)
    while queue:
        canonical_path,loader_alias,exe_real,exe_alias,inherited=queue.pop(0)
        key=(canonical_path,loader_alias,exe_real,exe_alias,inherited)
        if key in contexts:continue
        need(len(contexts)<MAX_CONTEXTS,'static contextual traversal limit exceeded');contexts.add(key)
        if canonical_path not in records:
            path=Path(canonical_path);sha,size=fingerprint(path);total+=size
            need(len(records)<MAX_FILES and total<=MAX_BYTES,'static closure budget exceeded')
            commands=inspect(path,runner)
            if commands['identity'] is not None:
                if not any(commands['identity'].startswith(token+'/') for token in ('@loader_path','@executable_path','@rpath')):canonical(commands['identity'])
            records[canonical_path]={'sourceSha256':sha,'sourceSize':size,'before':commands,'resolvedLoads':{}}
        record=records[canonical_path];commands=record['before']
        local=[anchored_expansions(value,loader_alias,canonical_path,exe_alias,exe_real) for value in commands['rpaths']]
        search=tuple(dict.fromkeys(local+list(inherited)))
        for _,name in commands['loads']:
            if system_path(name):continue
            hits=contextual_candidates(name,search,loader_alias,canonical_path,exe_alias,exe_real,roots)
            target=next(iter(hits.values()));old=record['resolvedLoads'].setdefault(name,target)
            need(old==target,'same image has conflicting contextual dependency: '+name)
            if name.startswith('@'):contextual_edges.add((canonical_path,name,target))
            for alias,resolved in hits.items():
                need(aliases.setdefault(alias,resolved)==resolved,'source alias changed between contexts')
                need(len(aliases)<=MAX_FILES*64,'static alias count limit')
                child=(resolved,alias,exe_real,exe_alias,search)
                if child not in pending:
                    need(len(pending)<MAX_CONTEXTS,'static contextual traversal limit exceeded');pending.add(child);queue.append(child)
    # Distinct short filenames avoid install-name collisions and excessive
    # header growth. No Homebrew directories are reproduced or exposed.
    destinations={p:'bin/'+role for role,p in selected.items()}
    for i,p in enumerate(sorted(set(records)-set(destinations)),1):destinations[p]='lib/d'+str(i).zfill(4)+'.dylib'
    for p,record in records.items():
        dest=destinations[p];record['destination']=dest
        before=record['before'];after=[]
        for cmd,name in before['loads']:
            if system_path(name):translated=name
            else:
                target=destinations[record['resolvedLoads'][name]]
                translated='@loader_path/'+os.path.relpath(target,Path(dest).parent)
            after.append([cmd,translated])
        identity='@loader_path/'+Path(dest).name if before['identity'] is not None else None
        record['after']={'loads':after,'rpaths':[],'identity':identity}
    return {'format':FORMAT,'trustedRoots':[str(p) for p in roots],'entryAliases':entries,'entries':selected,
            'resolvedAliases':aliases,'records':records,'sourceBytes':total,'binaryCount':len(records),
            'loaderContextCount':len(contexts),'contextualEdgeCount':len(contextual_edges),
            'privateOnly':True,'copiedBinaryExecuted':False,'dynamicLoadingVerified':False,
            'independentRuntimeVerified':False,'redistributionRightsVerified':False,'publishingPermitted':False}


def write_private(path,data):
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),'wb') as f:f.write(data)


def read_plan(path,expected):
    p=canonical(path);need(p==p.resolve(strict=True) and HEX.fullmatch(expected),'canonical pinned plan required')
    with os.fdopen(os.open(p,os.O_RDONLY|os.O_NOFOLLOW),'rb') as f:
        s=os.fstat(f.fileno());need(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and 0<s.st_size<=MAX_PLAN,'invalid plan file')
        b=f.read(MAX_PLAN+1)
    need(len(b)==s.st_size and hashlib.sha256(b).hexdigest()==expected,'plan digest mismatch')
    return json.loads(b,object_pairs_hook=unique_fields)


def edit_args(record,target):
    before,after=record['before'],record['after'];args=[];changes={}
    for (_,old),(_,new) in zip(before['loads'],after['loads']):
        if old!=new:
            need(old not in changes or changes[old]==new,'conflicting alias replacement')
            changes[old]=new
    for old,new in changes.items():args.extend(('-change',old,new))
    if before['identity']!=after['identity']:args.extend(('-id',after['identity']))
    for name in before['rpaths']:args.extend(('-delete_rpath',name))
    return ['/usr/bin/install_name_tool',*args,str(target)] if args else None


def apply(plan,destination,*,approve=False,runner=run):
    need(approve is True,'explicit private relocation only approval required')
    # Re-discover the entire pinned source graph before writing any bytes;
    # no externally supplied rewrite command or relative output is trusted.
    checked=discover(plan['trustedRoots'],plan['entryAliases'],runner)
    need(checked==plan,'pinned source graph changed or tampered plan')
    dest=canonical(destination)
    need(dest.parent==dest.parent.resolve(strict=True) and not under(dest,[Path(x) for x in plan['trustedRoots']]),'new private destination outside trusted inputs required')
    dest.mkdir(mode=0o700)
    try:
        dest.chmod(0o700);(dest/'bin').mkdir(mode=0o700);(dest/'lib').mkdir(mode=0o700)
        receipt={};remaining=MAX_BYTES;output_total=0
        for name,record in sorted(plan['records'].items()):
            target=dest/record['destination']
            with os.fdopen(os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o700),'wb') as out:
                sha,size=fingerprint(Path(name),out)
            need(sha==record['sourceSha256'] and size==record['sourceSize'] and size<=remaining,'pinned source changed during copy')
            remaining-=size
        for name,record in sorted(plan['records'].items()):
            target=dest/record['destination'];command=edit_args(record,target)
            if command:runner(command)
            # Ad hoc only: no keychain credentials, entitlements, notarization
            # or source signature impersonation is requested here.
            runner(['/usr/bin/codesign','--force','--sign','-','--timestamp=none',str(target)])
            runner(['/usr/bin/codesign','--verify','--strict',str(target)])
            need(inspect(target,runner)==record['after'],'copied load commands differ after relocation')
            sha,size=fingerprint(target);output_total+=size
            need(output_total<=MAX_BYTES,'relocated output budget exceeded')
            receipt[record['destination']]={'sha256':sha,'bytes':size,'sourceSha256':record['sourceSha256']}
        # Post-copy graph proof and source recheck. Context is unnecessary
        # because every non-system edge is now exact relative loader path.
        destinations=set(receipt)
        for record in plan['records'].values():
            for _,name in record['after']['loads']:
                if system_path(name):continue
                need(name.startswith('@loader_path/'),'non-loader-relative edge')
                resolved=os.path.normpath(str(Path(record['destination']).parent/name[len('@loader_path/'):]))
                need(resolved in destinations,'relocated static edge escapes closure')
        need(discover(plan['trustedRoots'],plan['entryAliases'],runner)==plan,'original inputs changed during relocation')
        for folder in ('bin','lib'):
            need({str(x.relative_to(dest)) for x in (dest/folder).iterdir()}=={n for n in destinations if n.startswith(folder+'/')},'unexpected copied file inventory')
        need(all(fingerprint(dest/name)==(record['sha256'],record['bytes']) for name,record in receipt.items()),'copied bytes changed after verification')
        result={'format':FORMAT,'status':'private_copied_static_closure_verified','files':receipt,
                'planCanonicalSha256':hashlib.sha256(json.dumps(plan,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
                'entries':{role:plan['records'][name]['destination'] for role,name in plan['entries'].items()},
                'adHocSignaturesVerified':True,'copiedBinaryExecuted':False,'dynamicLoadingVerified':False,
                'independentRuntimeVerified':False,'redistributionRightsVerified':False,'publishingPermitted':False}
        write_private(dest/'RELOCATION.json',(json.dumps(result,indent=2,sort_keys=True)+'\n').encode())
        return result
    except BaseException:
        shutil.rmtree(dest)
        raise


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='action',required=True)
    d=sub.add_parser('plan');d.add_argument('--root',action='append',required=True);d.add_argument('--entry',action='append',required=True)
    a=sub.add_parser('relocate');a.add_argument('plan');a.add_argument('plan_sha256');a.add_argument('destination');a.add_argument('--approve-private-local-relocation',action='store_true')
    args=p.parse_args(argv)
    try:
        if args.action=='plan':
            entries={}
            for item in args.entry:
                role,path=item.split('=',1);need(role not in entries,'duplicate entry role');entries[role]=path
            result=discover(args.root,entries)
        else:result=apply(read_plan(args.plan,args.plan_sha256),args.destination,approve=args.approve_private_local_relocation)
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as exc:
        print(json.dumps({'format':FORMAT,'status':'blocked','reason':str(exc),'copiedBinaryExecuted':False,'independentRuntimeVerified':False,'redistributionRightsVerified':False,'publishingPermitted':False}));return 1
    print(json.dumps(result,indent=2,sort_keys=True));return 0

if __name__=='__main__':sys.exit(main())
