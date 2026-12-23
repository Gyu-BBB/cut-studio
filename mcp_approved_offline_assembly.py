"""Read one owner-pinned private assembly; hash bytes, never execute runtime."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import zipfile

from mcp_approved_render import _private
from mcp_approved_video_import import DIGEST,TOKEN
from mcp_range_plan_store import _signature
from mcp_read_store import DIR_FLAGS,READ_FLAGS,ProjectStore,ReadFault
from mcp_approved_offline_source import _committed_tree_matches,ROOT
import offline_source_package as source
import offline_runtime_manifest as runtime

MAX_TOTAL=32*1024**2
MAX_FILES=1200
MAX_META=1024*1024


def require(ok):
    if not ok:raise ReadFault('OFFLINE_ASSEMBLY_INVALID_OR_CHANGED')


def scan(fd,prefix='',depth=0,budget=None):
    if budget is None:budget=[0,0]
    require(depth<=16 and _private(fd));files={}
    for name in os.listdir(fd):
        p=prefix+name;runtime.relative(p)
        budget[0]+=1;require(budget[0]<=MAX_FILES)
        info=os.stat(name,dir_fd=fd,follow_symlinks=False)
        require(info.st_uid==os.geteuid() and not stat.S_IMODE(info.st_mode)&0o077)
        if stat.S_ISDIR(info.st_mode):
            child=os.open(name,DIR_FLAGS,dir_fd=fd)
            try:
                require(_signature(info)==_signature(os.fstat(child)))
                files.update(scan(child,p+'/',depth+1,budget))
                require(_signature(info)==_signature(os.fstat(child)))
            finally:os.close(child)
        else:
            require(stat.S_ISREG(info.st_mode) and info.st_nlink==1)
            budget[1]+=info.st_size;require(budget[1]<=MAX_TOTAL)
            files[p]=_signature(info)
    return files


def read_at(fd,name,signature,*,retain=False,limit=MAX_TOTAL):
    parts=runtime.relative(name).split('/');here=os.dup(fd)
    try:
        for part in parts[:-1]:
            nxt=os.open(part,DIR_FLAGS,dir_fd=here);os.close(here);here=nxt;require(_private(here))
        with os.fdopen(os.open(parts[-1],READ_FLAGS,dir_fd=here),'rb') as f:
            before=os.fstat(f.fileno());require(_signature(before)==signature and stat.S_ISREG(before.st_mode) and before.st_size<=limit)
            digest=hashlib.sha256();size=0;chunks=[]
            for data in iter(lambda:f.read(128*1024),b''):
                size+=len(data);require(size<=limit);digest.update(data)
                if retain:chunks.append(data)
            require(size==before.st_size and _signature(os.fstat(f.fileno()))==signature)
        require(_signature(os.stat(parts[-1],dir_fd=here,follow_symlinks=False))==signature)
        return digest.hexdigest(),b''.join(chunks) if retain else None
    finally:os.close(here)


def inspect(fd,receipt_digest):
    inventory=scan(fd)
    required={'ASSEMBLY.json','SOURCE.zip','RUNTIME_MANIFEST.json'}
    require(required<=set(inventory))
    actual,raw=read_at(fd,'ASSEMBLY.json',inventory['ASSEMBLY.json'],retain=True,limit=MAX_META)
    require(actual==receipt_digest)
    receipt=json.loads(raw,object_pairs_hook=runtime.unique_fields)
    runtime.fields(receipt,('format','source_zip_sha256','source_revision','runtime_manifest_sha256','runtime_static_receipt','layout','launcher_relative_inputs','independent_runtime_verified','redistribution_rights_verified','runtime_executed','publishing_permitted'))
    require(receipt['format']=='cut-studio.private-offline-assembly-v1' and all(receipt[k] is False for k in ('independent_runtime_verified','redistribution_rights_verified','runtime_executed','publishing_permitted')))
    require(receipt['layout']=={'source_zip':'SOURCE.zip','source_tree':'app','runtime_manifest':'RUNTIME_MANIFEST.json','runtime_tree':'runtime'})
    source_digest,source_bytes=read_at(fd,'SOURCE.zip',inventory['SOURCE.zip'],retain=True,limit=8*1024**2)
    manifest_digest,manifest_bytes=read_at(fd,'RUNTIME_MANIFEST.json',inventory['RUNTIME_MANIFEST.json'],retain=True,limit=MAX_META)
    require(source_digest==receipt['source_zip_sha256'] and manifest_digest==receipt['runtime_manifest_sha256'])
    with tempfile.TemporaryDirectory(prefix='cut-mcp-offline-assembly-') as td:
        p=Path(td)/'source.zip';p.write_bytes(source_bytes)
        sm,app_files=source.checked(p)
    require(sm['format']==source.FORMAT and sm['revision']==receipt['source_revision'] and _committed_tree_matches(ROOT,sm,app_files))
    manifest=json.loads(manifest_bytes,object_pairs_hook=runtime.unique_fields)
    runtime.fields(manifest,('format','files','entries','components','system_roots'))
    require(manifest['format']=='cut-studio.arm64-runtime-manifest-v1' and isinstance(manifest['files'],dict) and isinstance(manifest['components'],dict))
    runtime_files=manifest['files'];components=manifest['components'];entries=manifest['entries']
    require(0<len(runtime_files)<=MAX_FILES and 0<len(components)<=50 and isinstance(entries,dict) and {'python','ffmpeg','ffprobe'}<=set(entries))
    pinned={};mach_count=0
    for name,record in runtime_files.items():
        runtime.relative(name);runtime.fields(record,('sha256','component','kind'))
        require(isinstance(record['sha256'],str) and DIGEST.fullmatch(record['sha256']) and record['component'] in components and record['kind'] in ('mach-o','data','license','corresponding_source','build_config'))
        mach_count+=record['kind']=='mach-o';pinned['runtime/'+name]=record['sha256']
    for component,record in components.items():
        runtime.fields(record,('source_url','version','license','corresponding_source','build_config'))
        for kind in ('license','corresponding_source','build_config'):
            require(isinstance(record[kind],list) and record[kind] and all(n in runtime_files and runtime_files[n]['component']==component and runtime_files[n]['kind']==kind for n in record[kind]))
    for entry in entries.values():
        runtime.fields(entry,('path','explicit_dynamic_modules'))
        require(entry['path'] in runtime_files and runtime_files[entry['path']]['kind']=='mach-o' and isinstance(entry['explicit_dynamic_modules'],list) and all(n in runtime_files and runtime_files[n]['kind']=='mach-o' for n in entry['explicit_dynamic_modules']))
    ep={r:runtime.relative(entries[r]['path']) for r in ('python','ffmpeg','ffprobe')}
    require(len(set(ep.values()))==3 and Path(ep['ffmpeg']).name=='ffmpeg' and Path(ep['ffprobe']).name=='ffprobe' and Path(ep['ffmpeg']).parent==Path(ep['ffprobe']).parent)
    require(receipt['launcher_relative_inputs']=={'python':'runtime/'+ep['python'],'media_directory':'runtime/'+Path(ep['ffmpeg']).parent.as_posix()})
    static=receipt['runtime_static_receipt']
    runtime.fields(static,('status','pinned_files','mach_o_files','static_edges','components','independent_runtime_verified','redistribution_rights_verified','runtime_dynamic_loading_verified'))
    require(static['status']=='static_manifest_and_closure_verified' and type(static['static_edges']) is int and 0<=static['static_edges']<=MAX_FILES**2 and static['pinned_files']==len(runtime_files) and static['mach_o_files']==mach_count and static['components']==len(components) and all(static[k] is False for k in ('independent_runtime_verified','redistribution_rights_verified','runtime_dynamic_loading_verified')))
    pinned.update({'app/'+name:hashlib.sha256(data).hexdigest() for name,data in app_files.items()})
    require(set(inventory)==required|set(pinned))
    for name,digest in pinned.items():
        require(read_at(fd,name,inventory[name])[0]==digest)
    require(scan(fd)==inventory)
    return {'kind':'approved_offline_assembly_readiness','sourceFiles':len(app_files)-1,'runtimeFiles':len(runtime_files),'machOFiles':mach_count,'receiptStaticEdges':static['static_edges'],'components':len(components),'fileInventoryVerified':True,'currentCommittedTreeMatched':True,'nativeStaticReceiptMatched':True,'staticClosureReverified':False,'runtimeExecuted':False,'independentRuntimeVerified':False,'redistributionRightsVerified':False,'publisherSignatureVerified':False}


class ApprovedOfflineAssemblyStore(ProjectStore):
    def __init__(self,root,approval):
        token,digest=approval
        if not isinstance(token,str) or not TOKEN.fullmatch(token) or not isinstance(digest,str) or not DIGEST.fullmatch(digest):raise ReadFault('INVALID_OFFLINE_ASSEMBLY_APPROVAL')
        super().__init__(root,pin_media_import=True)
        if not _private(self._media_import_fd):self.close();raise ReadFault('OFFLINE_ASSEMBLY_ROOT_NOT_PRIVATE')
        self.approval=approval

    def get_approved_offline_assembly_readiness(self,approval_id):
        token,digest=self.approval
        if approval_id!=token:raise ReadFault('OFFLINE_ASSEMBLY_NOT_APPROVED')
        with self._lock:
            try:
                require(_private(self._media_import_fd));name=token+'.assembly'
                fd=os.open(name,DIR_FLAGS,dir_fd=self._media_import_fd)
                try:
                    signature=_signature(os.fstat(fd));answer=inspect(fd,digest)
                    require(_signature(os.stat(name,dir_fd=self._media_import_fd,follow_symlinks=False))==signature)
                    return answer
                finally:os.close(fd)
            except ReadFault:raise
            except (OSError,ValueError,TypeError,KeyError,UnicodeError,RuntimeError,subprocess.SubprocessError,zipfile.BadZipFile):
                raise ReadFault('OFFLINE_ASSEMBLY_INVALID_OR_CHANGED') from None
