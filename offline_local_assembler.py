"""Assemble explicitly trusted, pinned local source/runtime inputs privately.

No third-party downloads, runtime execution, signing, or publication. A static
closure receipt is not a clean-Mac install proof or license certification.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import zipfile

import offline_source_package as source_package
import offline_runtime_manifest as runtime_manifest

MAX_MANIFEST=16*1024**2


def private_write(path,data,mode=0o600):
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode),'wb') as out:
        out.write(data)
    path.chmod(mode)


def read_pinned(path,expected,limit):
    runtime_manifest.need(path.is_absolute() and path==path.resolve(strict=True),'input path must be canonical')
    runtime_manifest.need(isinstance(expected,str) and runtime_manifest.HEX.fullmatch(expected),'expected SHA-256 required')
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW),'rb') as f:
        info=os.fstat(f.fileno())
        runtime_manifest.need(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and 0<info.st_size<=limit,'invalid input file')
        data=f.read(limit+1)
    runtime_manifest.need(0<len(data)<=limit and hashlib.sha256(data).hexdigest()==expected,'input digest mismatch')
    return data


def copy_pinned(source,dest,expected,executable,budget):
    digest=hashlib.sha256(); size=0
    with os.fdopen(os.open(source,os.O_RDONLY|os.O_NOFOLLOW),'rb') as inf:
        info=os.fstat(inf.fileno())
        runtime_manifest.need(stat.S_ISREG(info.st_mode) and info.st_nlink==1,'invalid runtime source file')
        mode=0o700 if executable else 0o600
        with os.fdopen(os.open(dest,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode),'wb') as out:
            for data in iter(lambda:inf.read(1024*1024),b''):
                size+=len(data); runtime_manifest.need(size<=budget,'runtime copy size limit')
                digest.update(data);out.write(data)
        dest.chmod(mode)
    runtime_manifest.need(digest.hexdigest()==expected,'runtime file changed during copy')
    return size


def assemble(source_zip,source_sha256,runtime_root,manifest_file,manifest_sha256,dest,*,approve_local_only=False):
    need=runtime_manifest.need
    need(approve_local_only is True,'explicit private assembly approval required')
    source_zip,runtime_root,manifest_file,dest=map(Path,(source_zip,runtime_root,manifest_file,dest))
    need(dest.is_absolute() and dest.parent==dest.parent.resolve(strict=True) and dest.name not in ('','.', '..'),'output must be a canonical new destination')
    need(not dest.is_relative_to(runtime_root),'output must be outside runtime input')
    source_bytes=read_pinned(source_zip,source_sha256,source_package.MAX_TOTAL)
    manifest_bytes=read_pinned(manifest_file,manifest_sha256,MAX_MANIFEST)
    doc=json.loads(manifest_bytes,object_pairs_hook=runtime_manifest.unique_fields)
    receipt=runtime_manifest.verify(runtime_root,doc)
    # Existing launcher requires adjacent executables with these exact names.
    entries={role:doc['entries'][role]['path'] for role in ('python','ffmpeg','ffprobe')}
    paths={role:Path(name) for role,name in entries.items()}
    need(len(set(entries.values()))==3 and paths['ffmpeg'].name=='ffmpeg' and paths['ffprobe'].name=='ffprobe' and paths['ffmpeg'].parent==paths['ffprobe'].parent,'launcher requires distinct adjacent ffmpeg/ffprobe entries')
    # Exclusive creation, never alter an existing output path or original inputs.
    dest.mkdir(mode=0o700)
    try:
        dest.chmod(0o700)
        private_write(dest/'SOURCE.zip',source_bytes)
        private_write(dest/'RUNTIME_MANIFEST.json',manifest_bytes)
        source=source_package.install(dest/'SOURCE.zip',dest/'app')
        need(source['format']==source_package.FORMAT,'native source package v2 required')
        runtime_out=dest/'runtime';runtime_out.mkdir(mode=0o700)
        # Preserve empty relative rpath directories; static checker enforces all files.
        for folder,dirs,_ in os.walk(runtime_root,followlinks=False):
            for name in sorted(dirs):
                original=Path(folder)/name
                need(stat.S_ISDIR(original.lstat().st_mode),'runtime directory changed or linked')
                (runtime_out/original.relative_to(runtime_root)).mkdir(mode=0o700)
        remaining=runtime_manifest.MAX_BYTES
        for name,record in sorted(doc['files'].items()):
            remaining-=copy_pinned(runtime_root/name,runtime_out/name,record['sha256'],record['kind']=='mach-o',remaining)
        copied=runtime_manifest.verify(runtime_out,doc)
        need(copied==receipt,'copied runtime static verification differs')
        # No platform execution or implicit installation follows this receipt.
        recipe={'format':'cut-studio.private-offline-assembly-v1','source_zip_sha256':source_sha256,'source_revision':source['revision'],
                'runtime_manifest_sha256':manifest_sha256,'runtime_static_receipt':copied,
                'layout':{'source_zip':'SOURCE.zip','source_tree':'app','runtime_manifest':'RUNTIME_MANIFEST.json','runtime_tree':'runtime'},
                'launcher_relative_inputs':{'python':'runtime/'+entries['python'],'media_directory':'runtime/'+paths['ffmpeg'].parent.as_posix()},
                'independent_runtime_verified':False,'redistribution_rights_verified':False,'runtime_executed':False,'publishing_permitted':False}
        private_write(dest/'ASSEMBLY.json',(json.dumps(recipe,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode())
        return recipe
    except BaseException:
        shutil.rmtree(dest)
        raise


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source_zip');p.add_argument('source_sha256');p.add_argument('runtime_root');p.add_argument('runtime_manifest');p.add_argument('manifest_sha256');p.add_argument('destination')
    p.add_argument('--approve-private-local-assembly',action='store_true')
    a=p.parse_args()
    try:
        result=assemble(a.source_zip,a.source_sha256,a.runtime_root,a.runtime_manifest,a.manifest_sha256,a.destination,approve_local_only=a.approve_private_local_assembly)
    except (ValueError,OSError,TypeError,KeyError,RuntimeError,zipfile.BadZipFile,subprocess.SubprocessError) as exc:
        print(json.dumps({'status':'blocked','reason':str(exc),'independent_runtime_verified':False,'redistribution_rights_verified':False}));return 1
    print(json.dumps(result,ensure_ascii=False,indent=2));return 0

if __name__=='__main__':sys.exit(main())
