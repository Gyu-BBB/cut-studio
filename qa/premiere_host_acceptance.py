"""Offline acceptance evidence checker for the bounded Premiere UXP picture-cut handoff.

No Adobe application, native project parser, media reader or network call.
The operator prepares only synthetic files and manually runs the documented host.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

# Allow direct invocation from repository root as well as python -m qa...
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from premiere_cut_import import EXCLUSIONS,SCHEMA,TICKS,parse

FPS=30
SIZE=(1280,720)
STEP=TICKS//FPS
SOURCES=('source-a.mp4','source-b.mp4')
ORIGINAL='original.prproj'
COPY='copy.prproj'
WITNESS='original-witness.json'
VERSION=re.compile(r'([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,3})(?:\+([0-9]{1,8}))?')
MAX_FILE=16*1024**2
MAX_MANIFEST=64*1024
SHA=re.compile(r'[0-9a-f]{64}')
INITIAL=(('source-a.mp4',3,13,4,14),('source-b.mp4',18,28,11,21),('source-a.mp4',31,37,21,27))
EDITED=(INITIAL[0],('source-b.mp4',18,25,11,18),INITIAL[2])
CAPTURES={'original-before.json':INITIAL,'copy-before-edit.json':INITIAL,
          'copy-after-reopen.json':EDITED,'original-after-reopen.json':INITIAL}


def expected(rows):
    return {'schema':SCHEMA,'ticksPerSecond':TICKS,'ticksPerFrame':STEP,'width':SIZE[0],'height':SIZE[1],
            'sources':[{'id':f'src{i+1}','name':name} for i,name in enumerate(SOURCES)],
            'cuts':[dict(zip(('sourceId','start','end','sourceIn','sourceOut'),
                            (f'src{SOURCES.index(name)+1}',*(v*STEP for v in frame))))
                    for name,*frame in rows],'exclusions':list(EXCLUSIONS)}


def evidence(raw,rows):
    """Compare actual Cut Studio interchange JSON; never interpret project file bytes."""
    try:
        fps,w,h,sources,cuts=parse(raw)
        names={x['id']:x['name'] for x in sources}
        observed=tuple((names[id_],*frames) for id_,*frames in cuts)
        return ((fps,w,h)==(FPS,*SIZE) and set(names.values())==set(SOURCES) and observed==rows)
    except (ValueError,TypeError,KeyError):
        return False


def _ordinary(root,name,cap):
    path=root/name
    # No file links, device files, directories, or potentially blocking pipes.
    pre=path.lstat()
    if not stat.S_ISREG(pre.st_mode) or pre.st_nlink!=1 or not 0<pre.st_size<=cap:
        raise ValueError('Evidence file unavailable or outside bounds.')
    flags=os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0)|getattr(os,'O_BINARY',0)
    fd=os.open(path,flags)
    with os.fdopen(fd,'rb') as stream:
        initial=os.fstat(stream.fileno())
        sig=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_nlink)
        if sig(pre)!=sig(initial):raise ValueError('Evidence changed while opening.')
        raw=stream.read(cap+1)
        final=os.fstat(stream.fileno())
    if len(raw)!=pre.st_size or sig(pre)!=sig(final) or sig(pre)!=sig(path.lstat()):
        raise ValueError('Evidence changed during read.')
    return raw,(pre.st_dev,pre.st_ino)


def _root(folder):
    folder=Path(folder)
    if not stat.S_ISDIR(folder.lstat().st_mode) or folder.is_symlink():raise ValueError('Use an ordinary dedicated evidence directory.')
    return folder


def _hash(root,name):
    raw,identity=_ordinary(root,name,MAX_FILE)
    return hashlib.sha256(raw).hexdigest(),identity


def _json_write(root,name,value):
    # Exclusive create; never overwrites operator evidence.
    with (root/name).open('x',encoding='utf8') as out:
        json.dump(value,out,ensure_ascii=False,indent=2);out.write('\n')


def _version(value):
    match=VERSION.fullmatch(value) if type(value) is str else None
    if not match or tuple(map(int,match.groups()[:3]))<(26,5,0):
        raise ValueError('Record a concrete Premiere build at least 26.5.0 (preflight prerequisite).')
    return value


def prepare(folder):
    root=Path(folder)
    root.mkdir(mode=0o700,parents=False,exist_ok=False)
    for capture,rows in CAPTURES.items():
        _json_write(root,'expected-'+capture,expected(rows))
    (root/'README.txt').write_text(INSTRUCTIONS,encoding='utf8')


def record_original(folder,host_version):
    root=_root(folder);host_version=_version(host_version)
    # Record only before copy exists — fail closed on a late baseline.
    if (root/COPY).exists() or (root/COPY).is_symlink():raise ValueError('Copy exists; baseline must be recorded before creating a copy.')
    original,_=_hash(root,ORIGINAL)
    sources={name:_hash(root,name)[0] for name in SOURCES}
    raw,_=_ordinary(root,'original-before.json',MAX_MANIFEST)
    if not evidence(raw.decode('utf8'),INITIAL):raise ValueError('Original before-capture differs from independent expected cuts.')
    _json_write(root,WITNESS,{'schema':'cut-studio-premiere-acceptance-witness-v1','operatorDeclaredVersion':host_version,
                             'originalSha256':original,'sourceSha256':sources,
                             'originalBeforeManifestSha256':hashlib.sha256(raw).hexdigest()})


def verify(folder):
    root=_root(folder)
    witness_raw,_=_ordinary(root,WITNESS,MAX_MANIFEST)
    def unique(pairs):
        d=dict(pairs)
        if len(d)!=len(pairs):raise ValueError('Duplicate witness key.')
        return d
    witness=json.loads(witness_raw.decode('utf8'),object_pairs_hook=unique)
    if (type(witness) is not dict or witness.keys()!={'schema','operatorDeclaredVersion','originalSha256','sourceSha256','originalBeforeManifestSha256'}
            or witness['schema']!='cut-studio-premiere-acceptance-witness-v1'
            or type(witness['sourceSha256']) is not dict or set(witness['sourceSha256'])!=set(SOURCES)
            or not all(type(v) is str and SHA.fullmatch(v) for v in (witness['originalSha256'],witness['originalBeforeManifestSha256'],*witness['sourceSha256'].values()))):
        raise ValueError('Invalid witness.')
    version=_version(witness['operatorDeclaredVersion'])
    original,original_id=_hash(root,ORIGINAL)
    _,copy_id=_hash(root,COPY)
    checks={'originalProjectBytesUnchanged':original==witness['originalSha256'],
            'copyDistinctFile':copy_id!=original_id,
            'sourceABytesUnchanged':_hash(root,SOURCES[0])[0]==witness['sourceSha256'][SOURCES[0]],
            'sourceBBytesUnchanged':_hash(root,SOURCES[1])[0]==witness['sourceSha256'][SOURCES[1]]}
    for capture,rows in CAPTURES.items():
        raw,_=_ordinary(root,capture,MAX_MANIFEST)
        checks[capture.removesuffix('.json')]=evidence(raw.decode('utf8'),rows)
        if capture=='original-before.json':
            checks['originalBeforeCaptureUnchanged']=hashlib.sha256(raw).hexdigest()==witness['originalBeforeManifestSha256']
    return {'schema':'cut-studio-premiere-acceptance-report-v1','operatorDeclaredVersion':version,
            'allEvidenceChecksMatch':all(checks.values()),'checks':checks,
            'hostRunIndependentlyVerified':False,'nativeProjectFormatImplemented':False,'actualRenderParityVerified':False,
            'excluded':list(EXCLUSIONS)}


INSTRUCTIONS="""Premiere host acceptance — synthetic picture cuts only
========================================================
This folder is an independent expected-metadata kit, NOT a Premiere project,
not a host run, and not proof of native Adobe interoperability. Use a licensed,
explicitly approved disposable Premiere host (26.5+), no real user media.
Do not copy the expected-*.json files to the captured evidence names.

1. Create 2-second, 30 fps, 1280x720 synthetic source videos. Example local ffmpeg
   commands (use your already-installed ffmpeg; no network or installer):
   ffmpeg -f lavfi -i testsrc2=size=1280x720:rate=30:duration=2 -c:v libx264 -bf 0 -pix_fmt yuv420p -threads 1 -an source-a.mp4
   ffmpeg -f lavfi -i smptebars=size=1280x720:rate=30:duration=2 -c:v libx264 -bf 0 -pix_fmt yuv420p -threads 1 -an source-b.mp4
   Place both files in this dedicated directory. Preserve the source files.

2. In Premiere manually make a disposable 1280x720 30 fps unmuted single
   picture track sequence; all cuts are half-open integer frames from zero:
   source          record start/end  source in/out
   source-a.mp4     3               13        4      14
   source-b.mp4     18              28        11     21
   source-a.mp4     31              37        21     27
   Save original.prproj in this directory. Use the existing approved UXP
   picture-cut panel to capture original-before.json from the actual host.
   Record the exact operator-observed host version (e.g. 26.5.0+123):
   python -m qa.premiere_host_acceptance record-original FOLDER VERSION

3. Use Premiere's Save As UI to save copy.prproj; verify active project is the
   copy. Adobe documents that saveAs updates the original Project handle to
   the copy — do not assume it still refers to the original. Capture actual
   copy-before-edit.json. Trim the right edge of the middle B cut by exactly
   three frames, keeping all other cuts fixed. Save the copy, close it,
   reopen copy.prproj explicitly and capture copy-after-reopen.json.
   Close copy without changing original files. Open original.prproj explicitly,
   verify the old cuts are present, capture original-after-reopen.json, close
   without saving changes. Do not overwrite originals or evidence.

4. python -m qa.premiere_host_acceptance verify FOLDER
   A match means only that these captured metadata values and source/original
   file hashes match the independently defined synthetic oracle. The version
   is self-reported by the operator, not authenticated. Real host playback,
   marker/audio/PCM parity, effects, project format support, genuine host
   provenance, and Cut Studio import/re-export still require separate evidence.
   No actual host is started by this tool. If a check fails, inspect the real
   Premiere UI, do not change the oracle to fit the observed output.
"""


def main(argv=None):
    cli=argparse.ArgumentParser(description=__doc__)
    subs=cli.add_subparsers(dest='action',required=True)
    for action in ('prepare','record-original','verify'):
        cmd=subs.add_parser(action);cmd.add_argument('folder',type=Path)
        if action=='record-original':cmd.add_argument('version')
    args=cli.parse_args(argv)
    try:
        if args.action=='prepare':prepare(args.folder)
        elif args.action=='record-original':record_original(args.folder,args.version)
        else:
            result=verify(args.folder);print(json.dumps(result,indent=2))
            return 0 if result['allEvidenceChecksMatch'] else 1
    except (ValueError,OSError,UnicodeError,RecursionError):
        # Do not echo arbitrary input paths or file contents.
        print('Acceptance evidence unavailable, invalid or outside the allowed scope.',file=sys.stderr)
        return 2
    return 0


if __name__=='__main__':sys.exit(main())
