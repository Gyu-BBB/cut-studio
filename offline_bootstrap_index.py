"""Recheck an approved private assembly and write a stock-macOS integrity index.

This transfers byte/mode/inventory evidence to a machine without Python;
it neither executes runtime programs nor certifies clean-host installation.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import zipfile

import offline_local_assembler as assembler
import offline_runtime_manifest as runtime
import offline_source_package as source

FORMAT='cut-studio-private-boot-index-v1'
MAX_INDEX=32*1024**2
MAX_ROWS=runtime.MAX_FILES*2+source.MAX_ENTRIES+100
MAX_ASSEMBLY=runtime.MAX_BYTES+2*source.MAX_TOTAL+assembler.MAX_MANIFEST+1024**2


def verified_inventory(root,receipt_sha256):
    """Strict recheck on the preparation host; no staged program is executed."""
    need=runtime.need
    root=Path(root)
    need(root.is_absolute() and root==root.resolve(strict=True),'assembly root must be canonical')
    rbytes=assembler.read_pinned(root/'ASSEMBLY.json',receipt_sha256,1024**2)
    receipt=json.loads(rbytes,object_pairs_hook=runtime.unique_fields)
    runtime.fields(receipt,('format','source_zip_sha256','source_revision','runtime_manifest_sha256',
        'runtime_static_receipt','layout','launcher_relative_inputs','independent_runtime_verified',
        'redistribution_rights_verified','runtime_executed','publishing_permitted'))
    need(receipt['format']=='cut-studio.private-offline-assembly-v1' and all(receipt[k] is False for k in
         ('independent_runtime_verified','redistribution_rights_verified','runtime_executed','publishing_permitted')),'unrecognized assembly receipt')
    need(receipt['layout']=={'source_zip':'SOURCE.zip','source_tree':'app','runtime_manifest':'RUNTIME_MANIFEST.json','runtime_tree':'runtime'},'unexpected assembly layout')
    srcbytes=assembler.read_pinned(root/'SOURCE.zip',receipt['source_zip_sha256'],source.MAX_TOTAL)
    sm,app=source.checked(root/'SOURCE.zip')
    need(sm['format']==source.FORMAT and sm['revision']==receipt['source_revision'] and source.sha(srcbytes)==receipt['source_zip_sha256'],'source archive not bound to receipt')
    mbytes=assembler.read_pinned(root/'RUNTIME_MANIFEST.json',receipt['runtime_manifest_sha256'],assembler.MAX_MANIFEST)
    manifest=json.loads(mbytes,object_pairs_hook=runtime.unique_fields)
    static=runtime.verify(root/'runtime',manifest)
    need(static==receipt['runtime_static_receipt'],'runtime static receipt differs')
    entries={role:Path(runtime.relative(manifest['entries'][role]['path'])) for role in ('python','ffmpeg','ffprobe')}
    need(len(set(entries.values()))==3 and entries['ffmpeg'].name=='ffmpeg' and entries['ffprobe'].name=='ffprobe'
         and entries['ffmpeg'].parent==entries['ffprobe'].parent,'unsupported launcher inputs')
    need(receipt['launcher_relative_inputs']=={'python':'runtime/'+entries['python'].as_posix(),
        'media_directory':'runtime/'+entries['ffmpeg'].parent.as_posix()},'launcher inputs differ')
    expected={'ASSEMBLY.json':(receipt_sha256,0o600),'SOURCE.zip':(receipt['source_zip_sha256'],0o600),
              'RUNTIME_MANIFEST.json':(receipt['runtime_manifest_sha256'],0o600)}
    expected.update({'app/'+name:(source.sha(data),0o700 if name==source.LAUNCHER else 0o600)
                     for name,data in app.items()})
    expected.update({'runtime/'+name:(record['sha256'],0o700 if record['kind']=='mach-o' else 0o600)
                     for name,record in manifest['files'].items()})
    rows={};total=0
    def metadata(path):
        st=path.lstat()
        need(st.st_uid==os.geteuid() and not stat.S_ISLNK(st.st_mode),'nonprivate or linked assembly entry')
        return st
    def dircheck(path):
        st=metadata(path);need(stat.S_ISDIR(st.st_mode) and stat.S_IMODE(st.st_mode)==0o700,'nonprivate assembly directory')
    dircheck(root)
    for folder,dirs,files in os.walk(root,followlinks=False):
        for name in dirs+files:
            path=Path(folder)/name;rel=runtime.relative(path.relative_to(root).as_posix())
            st=metadata(path)
            need(len(rows)<MAX_ROWS,'assembly index row limit')
            # The only top-level directories permitted are app and runtime.
            if name in dirs:
                dircheck(path)
                need((rel in ('app','app/static','app/native')) or rel=='runtime' or rel.startswith('runtime/'),'unexpected assembly directory')
                rows[rel]=('d','-',700,0)
                continue
            need(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and rel in expected,'unexpected or linked assembly file')
            digest,mode=expected[rel]
            need(stat.S_IMODE(st.st_mode)==mode,'assembly file mode differs')
            total+=st.st_size;need(total<=MAX_ASSEMBLY,'assembly index byte limit')
            result,_,_=runtime.fingerprint(path)
            after=path.lstat()
            need(result==digest and (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)==
                 (after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns),'assembly file changed')
            rows[rel]=('f',digest,int(f'{mode:o}'),st.st_size)
    need(set(expected)=={k for k,row in rows.items() if row[0]=='f'},'assembly inventory differs')
    return rows


def write_index(root,receipt_sha256,destination):
    root=Path(root);out=Path(destination)
    runtime.need(out.is_absolute() and out.parent==out.parent.resolve(strict=True) and
                 not out.is_relative_to(root),'index must be a canonical external new file')
    rows=verified_inventory(root,receipt_sha256)
    data=(FORMAT+'\n'+''.join('\t'.join(map(str,(*row,name)))+'\n'
                                  for name,row in sorted(rows.items()))).encode('utf-8')
    runtime.need(0<len(data)<=MAX_INDEX,'assembly index exceeds byte limit')
    fd=os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    try:
        with os.fdopen(fd,'wb') as f:
            os.fchmod(f.fileno(),0o600);f.write(data);os.fsync(f.fileno())
    except BaseException:
        out.unlink()
        raise
    return {'format':FORMAT,'index_sha256':hashlib.sha256(data).hexdigest(),'files':sum(r[0]=='f' for r in rows.values()),
        'directories':sum(r[0]=='d' for r in rows.values()),'runtime_executed':False,'independent_runtime_verified':False,
        'redistribution_rights_verified':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('assembly');parser.add_argument('receipt_sha256');parser.add_argument('index')
    args=parser.parse_args()
    try:result=write_index(args.assembly,args.receipt_sha256,args.index)
    except (OSError,ValueError,KeyError,TypeError,RuntimeError,subprocess.SubprocessError,zipfile.BadZipFile) as exc:
        print(json.dumps({'status':'blocked','reason':str(exc)}));return 1
    print(json.dumps(result,indent=2));return 0

if __name__=='__main__':sys.exit(main())
