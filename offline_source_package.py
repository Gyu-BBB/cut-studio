"""Local source-only offline deployment. This does not bundle/install any runtime."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import zipfile

FORMAT='cut-studio-offline-source-v1'
MANIFEST='OFFLINE_SOURCE_MANIFEST.json'
LAUNCHER='컷 스튜디오 열기.command'
README='OFFLINE_START.md'
MAX_FILE=2*1024**2
MAX_TOTAL=24*1024**2
MAX_ENTRIES=600
CORE={'VERSION',LAUNCHER,'server.py','media_toolchain.py','parallel_launcher.py','static/index.html',README}
GUARD=b'OFFLINE_SOURCE_MANIFEST.json'
TEXT=r'''# Cut Studio local offline source deployment

Keep this source folder private. It does not contain an installer/runtime,
media, user data, or a browser. Supply local Python 3.10+ and a directory
containing your already prepared FFmpeg and FFprobe. Their licenses and
redistribution conditions are separate; nothing is downloaded or installed
by Cut Studio. The source manifest verifies content consistency but is not
a publisher signature; install only a package from a source you trust.

From this folder:
  ./컷\ 스튜디오\ 열기.command --offline-toolchain-check /absolute/python3 /absolute/media-tools
  ./컷\ 스튜디오\ 열기.command --offline-workspace 18879 /absolute/python3 /absolute/media-tools

Use an unused private port. This package refuses ordinary launcher mode and
normal editor/preview ports. Open the printed loopback URL yourself. The
app's existing local-platform, data-store and available-media-tool limits
still apply. This source bundle is not a dependency-free fresh-Mac installer.
'''.encode('utf-8')


def safe_name(name):
    return (name in {LAUNCHER,'VERSION',README,'LICENSE','COPYING'}
            or re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_]*\.py',name) is not None
            or re.fullmatch(r'static/[a-zA-Z0-9_][a-zA-Z0-9_.-]*\.(?:js|css|html|svg)',name) is not None)


def run_git(root,*args):
    return subprocess.run(['git','-C',str(root),*args],capture_output=True,check=True,timeout=10).stdout


def sha(data):
    return hashlib.sha256(data).hexdigest()


def tracked_sources(root):
    revision=run_git(root,'rev-parse','--verify','HEAD^{commit}').decode('ascii').strip()
    rows=run_git(root,'ls-tree','-rz',revision).split(b'\0')
    yield revision
    for row in rows:
        if not row:continue
        meta,filename=row.split(b'\t',1)
        name=filename.decode('utf-8')
        if not safe_name(name) or name==README:continue
        mode,kind,ident=meta.decode('ascii').split()
        if kind!='blob' or mode not in ('100644','100755'):
            raise ValueError(f'Unsupported tracked source type: {name}')
        size=int(run_git(root,'cat-file','-s',ident))
        if not 0<size<=MAX_FILE:raise ValueError(f'Source file exceeds archive limits: {name}')
        yield name,run_git(root,'cat-file','blob',ident)


def build(root,target):
    source=tracked_sources(root)
    revision=next(source)
    files={}
    total=len(TEXT)
    for name,data in source:
        total+=len(data)
        if total>MAX_TOTAL or len(files)>=MAX_ENTRIES-2:
            raise ValueError('Source tree exceeds deployment limits.')
        files[name]=data
    files[README]=TEXT
    if not CORE<=files.keys() or GUARD not in files[LAUNCHER]:
        raise ValueError('This committed tree does not include the offline-only launcher guard.')
    manifest={'format':FORMAT,'revision':revision,'files':{k:sha(v) for k,v in files.items()}}
    files[MANIFEST]=(json.dumps(manifest,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode('utf-8')
    with target.open('xb') as handle:
        try:
            with zipfile.ZipFile(handle,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as container:
                for name,data in sorted(files.items()):
                    entry=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0))
                    entry.create_system=3
                    entry.external_attr=(stat.S_IFREG | (0o755 if name==LAUNCHER else 0o644))<<16
                    entry.compress_type=zipfile.ZIP_DEFLATED
                    container.writestr(entry,data)
        except BaseException:
            target.unlink(missing_ok=True)
            raise
    return manifest


def checked(source):
    if not source.is_file() or source.is_symlink() or not 0<source.stat().st_size<=MAX_TOTAL:
        raise ValueError('Supply a bounded, ordinary source deployment file.')
    with zipfile.ZipFile(source,'r') as z:
        infos=z.infolist()
        if not 1<=len(infos)<=MAX_ENTRIES or sum(i.file_size for i in infos)>MAX_TOTAL:
            raise ValueError('Archive exceeds deployment limits.')
        files={}
        for entry in infos:
            name=entry.filename
            if ((name!=MANIFEST and not safe_name(name)) or name in files or entry.is_dir()
                    or stat.S_IFMT(entry.external_attr>>16)!=stat.S_IFREG
                    or not 0<entry.file_size<=MAX_FILE or entry.flag_bits&1
                    or entry.compress_type not in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED)):
                raise ValueError('Unsupported files in the deployment archive.')
            files[name]=z.read(entry)
    if not CORE|{MANIFEST}<=files.keys() or GUARD not in files[LAUNCHER]:
        raise ValueError('Required portable source or offline guard is missing.')
    manifest=json.loads(files[MANIFEST].decode('utf-8'))
    if (type(manifest) is not dict or set(manifest)!={'format','revision','files'}
            or manifest['format']!=FORMAT
            or not re.fullmatch(r'[a-f0-9]{40,64}',str(manifest['revision']))
            or manifest['files']!={name:sha(data) for name,data in files.items() if name!=MANIFEST}):
        raise ValueError('Source and deployment manifest do not match.')
    return manifest,files


def install(source,dest):
    if not dest.is_absolute():raise ValueError('Choose an absolute path for a new destination folder.')
    manifest,files=checked(source)
    # mkdir is exclusive; an existing destination is never modified.
    dest.mkdir(mode=0o700)
    try:
        (dest/'static').mkdir(mode=0o700)
        for name,data in files.items():
            output=dest/name
            with output.open('xb') as f:f.write(data)
            output.chmod(0o700 if name==LAUNCHER else 0o600)
    except BaseException:
        shutil.rmtree(dest)
        raise
    return manifest


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    ops=parser.add_subparsers(dest='op',required=True)
    ops.add_parser('build').add_argument('path',type=Path)
    ops.add_parser('check').add_argument('path',type=Path)
    put=ops.add_parser('install')
    put.add_argument('path',type=Path);put.add_argument('destination',type=Path)
    args=parser.parse_args()
    try:
        if args.op=='build':
            summary=build(Path(__file__).resolve().parent,args.path)
        elif args.op=='check':
            summary,_=checked(args.path)
        else:
            summary=install(args.path,args.destination)
        print(json.dumps({'format':FORMAT,'revision':summary['revision'],'files':len(summary['files']),
                          'action':args.op,'bundledRuntime':False},ensure_ascii=False))
        return 0
    except (ValueError,OSError,subprocess.SubprocessError,zipfile.BadZipFile,RuntimeError) as exc:
        print(str(exc),file=sys.stderr)
        return 1


if __name__=='__main__':sys.exit(main())
