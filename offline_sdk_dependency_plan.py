"""Read-only exact local MCP 2.4.0 site-packages staging plan/receipt.

Never import, load, copy, install, launch or download any SDK package.
Only local wheel RECORD bytes and static Mach-O load commands are checked.
"""
from __future__ import annotations

import argparse
import base64
import csv
from email.parser import BytesParser
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import subprocess

import offline_runtime_manifest as native
from audio_plugin_static_loader import declarations as native_declarations

FORMAT='cut-studio.local-sdk-dependency-plan-v1'
RECEIPT='cut-studio.local-sdk-static-stage-receipt-v1'
FROZEN_TARGET='cpython-3.13-darwin-arm64'
MAX_FILES=5000
MAX_BYTES=128*1024**2
MAX_METADATA=1024**2
MAX_FILE=64*1024**2
SYSTEM=('/usr/lib/','/System/Library/')
EXTERNAL_SCRIPTS=frozenset(('cffi-gen-src','httpx2','idna','jsonschema','mcp','pip','pip3','pip3.13','uvicorn'))
TAGS=frozenset(('py3-none-any','cp311-abi3-macosx_11_0_arm64','cp313-cp313-macosx_11_0_arm64'))
FALSE_FLAGS=('sdkExecuted','runtimeDynamicLoadingVerified','wheelProvenanceVerified',
             'correspondingSourceVerified','redistributionRightsVerified','executionReady',
             'independentEditorRuntimeVerified','publishingPermitted','copiedCPythonBindingVerified')
need=native.need


def canon(name):
    return re.sub(r'[-_.]+','-',name).lower()


# Exact installed distribution metadata SHA, version. A future environment
# change requires a new explicit dependency review; no generic resolver.
FROZEN={
    'annotated-types':('0.8.0','614985b278f601b8ef863f82783b991cc3ada4b89f592eb71c7c48c5f2ef2298'),
    'anyio':('4.16.0','b184ac9cd097e2bb7f90d42799346cc91c276095d000d95d7f7ddd407d0c887e'),
    'attrs':('26.1.0','4cd40e690f23bf37cbcad34efd6758e062df1df07c86833f7e3ce95bf1fa38cc'),
    'cffi':('2.1.1','558bafb9093a8e790175d9ecff9688382981d744877dad86fd6770db0f4dc918'),
    'click':('8.5.1','63d23e734a4c63191d956c85a399291729141377c9af847dcd2b4b450e0b81cc'),
    'cryptography':('51.0.1','ded529ae70bd0d96088af3745376f28a814adf41f465b5ec89d482dc112eed00'),
    'h11':('0.16.0','28f326098ac09fcba79b8f180f96087c841fe2456215cb7b872a9c7d5cd19d64'),
    'httpcore2':('2.18.1','a7c50e830e5af756d2667d840e6ed4af0b39a3db636d0b25f5bc5950f9be16c4'),
    'httpx2':('2.18.1','216df11f352e603521da35ddf5d1c46964d808cccb0230c187172656d1ad03c9'),
    'idna':('3.22','cd6f4b1f0b35d68da5da0e00fafbc5880c3624709bc4cf77759b34e3608e0416'),
    'jsonschema':('4.26.0','05b189866ca98a96da3934bf6b83687ced3ff85325273b77e16b705f6d8b26d2'),
    'jsonschema-specifications':('2025.9.1','35abd41757f32b4ea24756920ded47b70173d77cbc052a5a6d3ab583b2e8d89d'),
    'mcp':('2.4.0','ec17ac5a1a929c3d9b7d419a4a41ba1da6428160efc8991ea84b42445c7918ae'),
    'mcp-types':('2.4.0','8d690502750d815d09871a112d891c2591830b3057dfb46f5e29107491ce1d71'),
    'opentelemetry-api':('1.46.2','3f0b13edb5653151761efab706b1d49bb0886d7c9e227283265b8c71a76702a2'),
    'pip':('25.0.1','a9b55abeaccd77cfb28a40ad4a80cf1ea214868acced0abf96cb1cc9e2bc935f'),
    'pycparser':('3.12','ad8db5fe2b0e0a3b0e8419fe5041b80be92470a40b06bd9c1462a0a8bb637c92'),
    'pydantic':('2.14.4','8f5e54d1880bfcdd9a002ae23f584484f73347b8e67b9c0697fd2a450dc2baae'),
    'pydantic-core':('2.50.5','e2974df53f117ed0aa9af6b0ca3de6ee75ec50e774cf8a7499c8f80eaca07b75'),
    'pyjwt':('2.15.1','1ea0c9f139b8c928276b3628af165955f6f764491448a6ad8f103cdcbb382da3'),
    'python-multipart':('0.0.37','2f0953169a69aa8a93f51d4dc7abcdb5aa3955b88b5740409e19c6cced42dd6a'),
    'referencing':('0.37.0','c93b00e6ab1524fd60848376604c189a114374776475c25a31d57be47b29de6a'),
    'rpds-py':('2026.9.1','5d72dca2e387c8d2b4180b68ee87c15b64751e059100a6db58891ec9995445c3'),
    'sse-starlette':('4.0.1','cce35962913a71434696de24514340f1fa238070a4281361fd4fadb97d1e0a8c'),
    'starlette':('1.11.2','fc72427d1adcb59fb3842d972c461cde6bc48cf37d7d9463b7dc36496a6fefda'),
    'truststore':('0.10.5','1fd496f290853214e630d96f7163d2dd916f84ebe634b58aa827d6853e8f8610'),
    'typing-extensions':('4.16.0','b05084ca1d50879865178d9fff9fabeab61bdfb1f361bfbde95421ffc8f9be46'),
    'typing-inspection':('0.4.5','7306933907768b0098784e56dfd678242f52383ff3e35c10a4c150539393d6ec'),
    'uvicorn':('0.58.0','df447d346914b0797271b2a379470e3840de6b2dc0d2a0336e4c92872162a63a'),
}
# Independently reviewed positive dependency edges from the exact pinned
# metadata, CPython 3.13/Darwin and required pyjwt[crypto]; no optional CLI
# extras. Include anyio on HTTP core asyncio path. Installer pip is excluded.
EDGES={
 'mcp':('anyio','httpx2','jsonschema','mcp-types','opentelemetry-api','pydantic',
        'pyjwt','python-multipart','sse-starlette','starlette','typing-extensions','typing-inspection','uvicorn'),
 'mcp-types':('pydantic','typing-extensions'),
 'anyio':('idna','typing-extensions'),
 'httpx2':('anyio','httpcore2','idna','truststore'),
 'httpcore2':('anyio','h11','truststore'),
 'jsonschema':('attrs','jsonschema-specifications','referencing','rpds-py'),
 'jsonschema-specifications':('referencing',),
 'referencing':('attrs','rpds-py'),
 'opentelemetry-api':('typing-extensions',),
 'pydantic':('annotated-types','pydantic-core','typing-extensions','typing-inspection'),
 'pydantic-core':('typing-extensions',),'typing-inspection':('typing-extensions',),
 'pyjwt':('cryptography',),'cryptography':('cffi',),'cffi':('pycparser',),
 'sse-starlette':('starlette','anyio'),'starlette':('anyio',),
 'uvicorn':('click','h11'),
}
NATIVE_PATHS=frozenset(('_cffi_backend.cpython-313-darwin.so',
 'cryptography/hazmat/bindings/_rust.abi3.so','pydantic_core/_pydantic_core.cpython-313-darwin.so',
 'rpds/rpds.cpython-313-darwin.so'))


def canonical_json(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def sha(data):return hashlib.sha256(data).hexdigest()


def positive_closure():
    seen=set();pending=['mcp']
    while pending:
        name=pending.pop()
        need(name in FROZEN and name!='pip','unknown approved SDK dependency')
        if name in seen:continue
        seen.add(name);pending.extend(EDGES.get(name,()))
    need(seen==set(FROZEN)-{'pip'},'incomplete exact selected dependency closure')
    return seen


def signature(st):
    return (st.st_dev,st.st_ino,st.st_uid,st.st_gid,st.st_mode,st.st_nlink,
            st.st_size,st.st_mtime_ns,st.st_ctime_ns)


def read(path,cap=MAX_FILE,*,expected=None,probe=False):
    path=Path(path)
    need(path.is_absolute() and path==path.resolve(strict=True),'noncanonical SDK file')
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
    directory=os.open('/',flags)
    try:
        for part in path.parts[1:-1]:
            child=os.open(part,flags,dir_fd=directory)
            os.close(directory);directory=child
        with os.fdopen(os.open(path.name,os.O_RDONLY|os.O_NOFOLLOW,dir_fd=directory),'rb') as f:
            a=os.fstat(f.fileno());stamp=signature(a)
            need(stat.S_ISREG(a.st_mode) and a.st_nlink==1 and a.st_uid==os.geteuid()
                 and stat.S_IMODE(a.st_mode)&0o400 and not stat.S_IMODE(a.st_mode)&0o022
                 and 0<=a.st_size<=cap and (expected is None or stamp==expected),'unsafe or changed SDK file')
            raw=f.read(cap+1)
            # Hash/parse the same opened descriptor, never lipo/otool by
            # pathname. The established pure pread parser bounds every
            # load command and rejects unknown commands and host context.
            decl=native_declarations(f.fileno(),a.st_size) if probe and raw[:4] in native.MAGICS else None
            b=os.fstat(f.fileno())
            latest=os.stat(path.name,dir_fd=directory,follow_symlinks=False)
            need(len(raw)==a.st_size and stamp==signature(b)==signature(latest)==signature(path.lstat()),
                 'SDK file changed during read or static parse')
        return (raw,decl) if probe else raw
    finally:os.close(directory)


def walk_error(error):
    raise ValueError('SDK directory enumeration failed') from None


def tree(root,private=False):
    need(root.is_absolute() and root==root.resolve(strict=True),'noncanonical SDK root')
    base=root.lstat();files={};dirs=set();stamps={};discovered={'.':signature(base)};total=0
    def valid_dir(path):
        st=path.lstat();mode=stat.S_IMODE(st.st_mode)
        need(stat.S_ISDIR(st.st_mode) and st.st_uid==os.geteuid() and st.st_dev==base.st_dev
             and mode&0o500==0o500 and not mode&0o022
             and (not private or mode==0o700),'unsafe SDK directory')
        return signature(st)
    for folder,children,names in os.walk(root,followlinks=False,onerror=walk_error):
        p=Path(folder);key=p.relative_to(root).as_posix();stamp=valid_dir(p)
        need(key in discovered and discovered[key]==stamp and key not in stamps,'SDK directory changed during walk')
        stamps[key]=stamp
        if p!=root:dirs.add(key)
        for name in children:
            path=p/name;key=native.relative(path.relative_to(root).as_posix())
            need(key not in discovered,'duplicate SDK directory')
            # Validate at enumeration time too: an unreadable or wrong-mode
            # child may otherwise be silently omitted by os.walk.
            discovered[key]=valid_dir(path)
        for name in names:
            path=p/name;s=path.lstat();mode=stat.S_IMODE(s.st_mode)
            need(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_uid==os.geteuid() and s.st_dev==base.st_dev
                 and mode&0o400 and not mode&0o022 and (not private or mode==0o600),'unsafe SDK file')
            key=native.relative(path.relative_to(root).as_posix());total+=s.st_size
            need(key not in stamps and total<=MAX_BYTES and len(files)<MAX_FILES and s.st_size<=MAX_FILE,'SDK inventory cap')
            files[key]=path;stamps[key]=signature(s)
        need(len(discovered)+len(files)<MAX_FILES*2,'SDK directory cap')
    need(set(discovered)==dirs|{'.'},'SDK directory enumeration incomplete')
    return files,dirs,stamps


def cache(name):
    p=Path(name)
    return p.parent.name=='__pycache__' and re.fullmatch(r'[A-Za-z0-9_.-]+\.cpython-313(?:\.opt-[12])?\.pyc',p.name) is not None


def cache_source(name):
    p=Path(name)
    return (p.parent.parent/(p.name.split('.cpython-313',1)[0]+'.py')).as_posix()

def record_rows(raw):
    need(0<len(raw)<=MAX_METADATA,'RECORD cap')
    rows={}
    for row in csv.reader(io.StringIO(raw.decode('utf-8',errors='strict'),newline='')):
        need(len(row)==3 and row[0] not in rows and len(rows)<MAX_FILES,'invalid or duplicate RECORD row')
        name,h,size=row
        if name.startswith('../../../bin/'):
            need(name.removeprefix('../../../bin/') in EXTERNAL_SCRIPTS,'unexpected outside RECORD script')
            role='console-script-excluded'
        else:
            native.relative(name)
            need(not name.endswith(('.pth','.egg-link')),'startup path injection unsupported')
            role='cache-excluded' if cache(name) else 'file'
        if h or size:
            need(re.fullmatch(r'sha256=[A-Za-z0-9_-]{43}',h) and re.fullmatch(r'0|[1-9][0-9]{0,8}',size),
                 'unverified RECORD hash algorithm or size')
            decoded=base64.urlsafe_b64decode(h[7:]+'=')
            need(base64.urlsafe_b64encode(decoded).decode().rstrip('=')==h[7:],'noncanonical RECORD digest')
            digest=decoded.hex()
            need(int(size)<=MAX_FILE,'RECORD file cap')
            value=(digest,int(size))
        else:
            need(role=='cache-excluded' or name.endswith('.dist-info/RECORD'),'unhashed RECORD file')
            value=None
        rows[name]=(role,value)
    return rows


def metadata(raw):
    m=BytesParser().parsebytes(raw)
    need(len(m.get_all('Name',[]))==len(m.get_all('Version',[]))==1,'invalid distribution metadata')
    name=canon(m['Name']);version=m['Version']
    need(name in FROZEN and FROZEN[name]==(version,sha(raw)),'distribution metadata pin changed')
    license_files=m.get_all('License-File',[])
    need(license_files and len(set(license_files))==len(license_files),'missing license declaration')
    for p in license_files:native.relative(p)
    # Keep only exact hashed metadata declarations as provenance evidence,
    # not a claim that its source URL or installed wheel is authentic.
    links=m.get_all('Project-URL',[])
    homepage=m.get('Home-page')
    return name,version,license_files,{
        'declaredLicense':m.get('License-Expression') or m.get('License'),
        'declaredProjectURLs':links,'declaredHomePage':homepage,
        'declaredRequirements':m.get_all('Requires-Dist',[])}


def native_closure(declarations):
    need(set(declarations)==NATIVE_PATHS,'unexpected native SDK binary set')
    rows={}
    for name,(kind,deps) in sorted(declarations.items()):
        # Exact installed native extensions are self-contained except
        # approved macOS libraries. The pure parser already rejected RPATH,
        # unknown load commands and host-relative context.
        need(kind in (6,8) and type(deps) is tuple and len(deps)==len(set(deps)) and all(
            d.startswith(SYSTEM) and d==os.path.normpath(d) for d in deps),
            'SDK native external/local dependency unsupported')
        rows[name]={'architecture':'arm64','systemLoadCommands':sorted(deps),'localLoadCommands':[]}
    return rows


def build(root,*,prepared=False):
    selected=positive_closure();root=Path(root);files,dirs,stamps=tree(root,private=prepared)
    def pinned(name,cap=MAX_FILE,*,probe=False):return read(files[name],cap,expected=stamps[name],probe=probe)
    claimed=set();included={};components={};binaries={};excluded_scripts=set()
    dist_dirs={name.split('/')[0] for name in files if name.endswith('.dist-info/METADATA')}
    needs=selected if prepared else set(FROZEN)
    observed=set()
    for dist in sorted(dist_dirs):
        meta=dist+'/METADATA';wheel=dist+'/WHEEL';record=dist+'/RECORD'
        need(all(k in files for k in (meta,wheel,record)),'missing distribution metadata or RECORD')
        raw=pinned(meta,MAX_METADATA);name,version,licenses,prov=metadata(raw)
        need(name not in observed and name in needs,'unexpected distribution')
        observed.add(name)
        w=BytesParser().parsebytes(pinned(wheel,MAX_METADATA))
        tags=w.get_all('Tag',[])
        need(tags and len(tags)==len(set(tags)) and set(tags)<=TAGS,'unexpected wheel platform tags')
        rows=record_rows(pinned(record,MAX_METADATA))
        need(rows.get(record)==('file',None) and meta in rows and wheel in rows,'missing pinned RECORD metadata')
        component_files=set()
        for item,(role,expected) in sorted(rows.items()):
            if role=='console-script-excluded':
                need(expected is not None,'unhashed excluded console script')
                excluded_scripts.add(item.split('/')[-1]);continue
            need(item not in claimed,'overlapping distribution RECORD entries');claimed.add(item)
            if role=='cache-excluded':
                # Never use source-less caches or copy bytecode. Existing
                # uninstalled cache records need not have a present file.
                py=cache_source(item)
                need(py in rows and rows[py][0]=='file','source-less RECORD cache')
                continue
            need(item in files,'missing RECORD file')
            body,decl=pinned(item,probe=True) if name in selected else (pinned(item),None);digest=sha(body)
            if expected is not None:need(expected==(digest,len(body)),'RECORD byte mismatch')
            else:need(item==record,'unknown unhashed file')
            component_files.add(item)
            if name not in selected:continue
            is_native=body[:4] in native.MAGICS
            need(not is_native or item.endswith(('.so','.dylib')),'unexpected executable SDK data')
            if is_native:
                need(decl is not None,'native declarations missing')
                binaries[item]=decl
            included[item]={'sha256':digest,'bytes':len(body),'distribution':name,'machO':is_native}
        license_paths=[]
        for artifact in licenses:
            matches=[x for x in (dist+'/licenses/'+artifact,dist+'/'+artifact) if x in component_files]
            need(len(matches)==1,'missing or ambiguous license file')
            license_paths.extend(matches)
        if name in selected:
            components[name]={'version':version,'metadataSha256':sha(raw),'recordSha256':included[record]['sha256'],
                              'wheelSha256':included[wheel]['sha256'],'wheelTags':tags,'licensePaths':license_paths,
                              'reviewedDependencies':sorted(EDGES.get(name,())),**prov}
    need(observed==needs,'incomplete exact installed distribution set')
    unclaimed=set(files)-claimed
    # Existing runtime-generated pycache can be absent from RECORD when a
    # module was imported after installation. Exclude only cache for a
    # known RECORD source; never an arbitrary extra file.
    for item in unclaimed:
        need(not prepared and cache(item),'unexpected unowned SDK file')
        py=cache_source(item)
        need(py in claimed and py in files,'unowned source-less cache')
    if prepared:
        need(set(files)==set(included),'prepared SDK includes excluded files')
        expected_dirs={str(p) for n in included for p in Path(n).parents if p!=Path('.')}
        need(dirs==expected_dirs,'prepared SDK has unexpected directories')
    graph=native_closure(binaries)
    final,final_dirs,final_stamps=tree(root,private=prepared)
    need(set(final)==set(files) and final_dirs==dirs and final_stamps==stamps and all(
         sha(read(final[name],expected=stamps[name]))==row['sha256'] for name,row in included.items()),
         'SDK changed during static closure check')
    # Final inventory must still match after all repeated byte checks.
    last,last_dirs,last_stamps=tree(root,private=prepared)
    need(set(last)==set(files) and last_dirs==dirs and last_stamps==stamps,'SDK changed during final byte check')
    return {'format':FORMAT,'target':FROZEN_TARGET,'components':components,'files':included,
            'nativeLoadClosure':graph,'systemRoots':list(SYSTEM),'excludedConsoleScripts':sorted(excluded_scripts-{'pip','pip3','pip3.13'}),
            'excludedBytecode':True,'excludedInstaller':True,'plannedFileCount':len(included),
            'plannedBytes':sum(row['bytes'] for row in included.values()),
            'status':'local_record_and_native_static_plan_only',**{k:False for k in FALSE_FLAGS}}


def receipt(root,manifest_bytes,approved_sha,*,approve=False):
    need(approve is True and type(manifest_bytes) is bytes and 0<len(manifest_bytes)<=MAX_METADATA
         and type(approved_sha) is str and native.HEX.fullmatch(approved_sha) and sha(manifest_bytes)==approved_sha,
         'exact prepared SDK manifest approval required')
    manifest=json.loads(manifest_bytes,object_pairs_hook=native.unique_fields)
    current=build(root,prepared=True)
    need(manifest_bytes==canonical_json(manifest)==canonical_json(current),'prepared SDK inventory differs or manifest not canonical')
    return {'format':RECEIPT,'status':'private_sdk_static_stage_verified','manifestSha256':approved_sha,
            'fileCount':current['plannedFileCount'],'nativeModuleCount':len(current['nativeLoadClosure']),
            'staticPlanRechecked':True,**{k:False for k in FALSE_FLAGS}}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root');p.add_argument('--approve-static-plan',action='store_true')
    p.add_argument('--verify-prepared-manifest');p.add_argument('--expected-manifest-sha256')
    args=p.parse_args(argv)
    try:
        from offline_sdk_startup import require
        require(Path(__file__).resolve().parent)
        need(args.approve_static_plan,'explicit read-only SDK inventory approval required')
        if args.verify_prepared_manifest is not None or args.expected_manifest_sha256 is not None:
            need(args.verify_prepared_manifest and args.expected_manifest_sha256,'exact prepared manifest pair required')
            path=Path(args.verify_prepared_manifest)
            need(stat.S_IMODE(path.lstat().st_mode)==0o600,'private approved manifest required')
            raw=read(path,MAX_METADATA)
            result=receipt(Path(args.root),raw,args.expected_manifest_sha256,approve=True)
        else:result=build(Path(args.root))
    except (ValueError,OSError,TypeError,KeyError,UnicodeError,RecursionError,subprocess.SubprocessError):
        print(json.dumps({'format':FORMAT,'status':'blocked','reason':'exact local SDK closure not eligible',**{k:False for k in FALSE_FLAGS}}));return 1
    import sys
    sys.stdout.buffer.write(canonical_json(result));return 0


if __name__=='__main__':raise SystemExit(main())
