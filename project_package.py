"""Bounded, media-inclusive native project packages. No archive paths are extracted."""
import contextlib
import json
import re
import shutil
import stat
import struct
import uuid
import zipfile
import hdr10_copy, hdr10_package, psd_rgb16_source
import audio_copy_provenance
from pathlib import Path

MAX_MEDIA=512*1024**2
MAX_COUNT=32
MAX_PROJECT=2*1024**2
MAX_PACKAGE=MAX_MEDIA+MAX_PROJECT+64*1024
BAD='지원하지 않거나 손상된 프로젝트 패키지예요.'
MISSING_MEDIA='패키지에 원본 미디어가 빠져 있어요. 원본이 포함된 패키지를 다시 저장해 주세요.'
LIMIT='패키지는 미디어 32개와 원본 합계 512 MiB까지 지원해요.'
COPY='패키지에 복사한 파일이 원본과 달라요. 다시 저장해 주세요.'
FREI0R_DEPEND='Frei0r 고정 효과가 있는 프로젝트는 패키지로 이동할 수 없어요.'
VST3_DEPEND=audio_copy_provenance.VST3_DEPEND
APPLE_DEPEND=audio_copy_provenance.APPLE_DEPEND
DEPEND='LUT 또는 기본 글꼴 이외의 글꼴을 쓰는 프로젝트는 아직 패키지로 옮길 수 없어요.'
RGB16_PATH='source/original-rgb16.psd'
OMITTED_FIELDS={'id','name','type','duration','width','height','hasAudio','bytes'}
MAX_OMITTED=500
ID=re.compile(r'[A-Za-z0-9_-]{1,64}')

def object_no_duplicates(rows):
    d=dict(rows)
    if len(d)!=len(rows):raise ValueError(BAD)
    return d

def dependencies(project, default_font, fonts, effects):
    assets=project.get('assets',[])
    if not isinstance(assets,list):raise ValueError(BAD)
    audio_copy_provenance.reject_move(assets)
    clips=project.get('clips')
    if not isinstance(clips,list) or any(not isinstance(c,dict) for c in clips):raise ValueError(BAD)
    for c in clips:
        if c.get('frei0rStillInvert') or c.get('frei0rVideoInvert') or c.get('frei0rSeatbeltSourceSha256'):
            raise ValueError(FREI0R_DEPEND)
        if c.get('lutId') or c.get('pluginId'):
            raise ValueError(DEPEND)
        if c.get('kind')=='text' and (c.get('fontFamily',default_font)!=default_font or default_font not in fonts):
            raise ValueError(DEPEND)
        if 'effects' in c and (not isinstance(c['effects'],list) or any(
            not isinstance(f,dict) or not isinstance(f.get('type'),str) or f['type'] not in effects for f in c['effects'])):
            raise ValueError(BAD)

def omitted_rows(rows):
    """Strict list of the media a used-media package left out; it is shown when the package is opened."""
    if type(rows) is not list or not 1<=len(rows)<=MAX_OMITTED:raise ValueError(BAD)
    for row in rows:
        if (type(row) is not dict or set(row)!=OMITTED_FIELDS or type(row['id']) is not str or not ID.fullmatch(row['id'])
                or type(row['name']) is not str or not 1<=len(row['name'])<=100 or any(ord(c)<32 for c in row['name'])
                or row['type'] not in ('video','audio','image') or type(row['hasAudio']) is not bool
                or any(type(row[k]) is not int or not 0<=row[k]<=2**50 for k in ('width','height','bytes'))
                or type(row['duration']) not in (int,float) or not 0<=row['duration']<=10**7):raise ValueError(BAD)
    if len({row['id'] for row in rows})!=len(rows):raise ValueError(BAD)
    return rows

def export(path, project, read_asset, extensions, *, rgb16_original=None, hdr10_original=None, omitted=None):
    assets=project['assets']
    audio_copy_provenance.reject_move(assets)
    if len(assets)>MAX_COUNT:raise ValueError(LIMIT)
    rows=[];total=0
    for i,asset in enumerate(assets):
        aid=asset['id']
        real,source=read_asset(aid)
        audio_copy_provenance.reject_move([real])
        ext=source.suffix.lower()
        if ext not in extensions:raise ValueError(BAD)
        total+=source.stat().st_size
        if total>MAX_MEDIA:raise ValueError(LIMIT)
        rows.append(({'id':aid,'name':real['name'],'file':f'media/{i:03d}{ext}'},source))
    # Strip all local filenames, browser URLs, proxies, and probe tag sidecars.
    manifest={'kind':'cut-studio-project-package','version':1,
              'project':{**project,'assets':[{'id':a['id']} for a in assets]},
              'media':[r for r,_ in rows]}
    if rgb16_original is not None and hdr10_original is not None:
        raise ValueError(BAD)
    if rgb16_original is not None:
        if not 0<len(rgb16_original)<=psd_rgb16_source.MAX_SOURCE or total+len(rgb16_original)>MAX_MEDIA:
            raise ValueError(LIMIT)
        manifest['version']=2
        manifest['rgb16Source']={'file':RGB16_PATH,'sha256':psd_rgb16_source.digest(rgb16_original)}
    if hdr10_original is not None:
        ident,original,digest=hdr10_original
        if not 0<len(original)<=hdr10_copy.MAX_SIZE or total+len(original)>MAX_MEDIA:
            raise ValueError(LIMIT)
        manifest['version']=3
        manifest['hdr10Source']={'file':hdr10_package.ENTRY,'assetId':ident,'sha256':digest}
    if omitted:
        if manifest['version']!=1:raise ValueError(BAD)
        manifest['version']=4
        manifest['omitted']=omitted_rows(omitted)
    raw=json.dumps(manifest,ensure_ascii=False,allow_nan=False).encode()
    if len(raw)>MAX_PROJECT:raise ValueError(LIMIT)
    with zipfile.ZipFile(path,'x',compression=zipfile.ZIP_STORED) as out:
        out.writestr('manifest.json',raw)
        for record,src in rows:out.write(src,record['file'])
        if rgb16_original is not None:out.writestr(RGB16_PATH,rgb16_original)
        if hdr10_original is not None:out.writestr(hdr10_package.ENTRY,original)
    if path.stat().st_size>MAX_PACKAGE:raise ValueError(LIMIT)

def _check(z, extensions):
    infos=z.infolist()
    if not 1<=len(infos)<=MAX_COUNT+2 or len(infos)!=len({i.filename for i in infos}):raise ValueError(BAD)
    total=0
    for info in infos:
        mode=stat.S_IFMT(info.external_attr>>16)
        if (info.is_dir() or mode not in (0,stat.S_IFREG) or info.compress_type!=zipfile.ZIP_STORED
                or info.flag_bits&1 or info.compress_size!=info.file_size or info.file_size<=0):
            raise ValueError(BAD)
        if info.filename=='manifest.json':
            if info.file_size>MAX_PROJECT:raise ValueError(LIMIT)
        else:
            total+=info.file_size
            if total>MAX_MEDIA:raise ValueError(LIMIT)
    doc=json.loads(z.read('manifest.json'),object_pairs_hook=object_no_duplicates,
                   parse_constant=lambda _value: (_ for _ in ()).throw(ValueError(BAD)))
    if (type(doc) is not dict or doc.get('kind')!='cut-studio-project-package'
        or type(doc.get('version')) is not int or doc['version'] not in (1,2,3,4)
        or type(doc.get('media')) is not list or len(doc['media'])>MAX_COUNT
        or type(doc.get('project')) is not dict):raise ValueError(BAD)
    fields={'kind','version','project','media'}|{1:set(),2:{'rgb16Source'},3:{'hdr10Source'},4:{'omitted'}}[doc['version']]
    if set(doc)!=fields:raise ValueError(BAD)
    expected={'manifest.json'};ids=set()
    for i,row in enumerate(doc['media']):
        if type(row) is not dict or set(row)!={'id','name','file'} or any(type(v) is not str for v in row.values()):
            raise ValueError(BAD)
        ext=Path(row['file']).suffix.lower()
        if (ext not in extensions or row['file']!=f'media/{i:03d}{ext}' or not ID.fullmatch(row['id'])
                or row['id'] in ids or not 1<=len(row['name'])<=100 or any(ord(c)<32 or c in '/\\' for c in row['name'])):
            raise ValueError(BAD)
        expected.add(row['file']);ids.add(row['id'])
    if doc['version']==2:
        row=doc['rgb16Source']
        if (type(row) is not dict or set(row)!={'file','sha256'} or row['file']!=RGB16_PATH
                or not isinstance(row['sha256'],str) or not re.fullmatch(r'[0-9a-f]{64}',row['sha256'])
                or z.getinfo(RGB16_PATH).file_size>psd_rgb16_source.MAX_SOURCE):
            raise ValueError(BAD)
        expected.add(RGB16_PATH)
    if doc['version']==3:
        row=doc['hdr10Source']
        if (type(row) is not dict or set(row)!={'file','assetId','sha256'} or row['file']!=hdr10_package.ENTRY
                or not isinstance(row['assetId'],str) or row['assetId'] not in ids
                or not isinstance(row['sha256'],str) or not re.fullmatch(r'[0-9a-f]{64}',row['sha256'])
                or z.getinfo(hdr10_package.ENTRY).file_size>hdr10_copy.MAX_SIZE
                or not any(r['id']==row['assetId'] and r['file'].endswith('.mp4') for r in doc['media'])):
            raise ValueError(BAD)
        expected.add(hdr10_package.ENTRY)
    if doc['version']==4 and ids.intersection(row['id'] for row in omitted_rows(doc['omitted'])):raise ValueError(BAD)
    actual={i.filename for i in infos}
    if actual-expected or doc['project'].get('assets')!=[{'id':r['id']} for r in doc['media']]:
        raise ValueError(BAD)
    if expected-actual:
        raise ValueError(MISSING_MEDIA)
    return doc

def verify(path,read_asset,extensions):
    """Reopen a package that was just written and compare every member with its library file."""
    _check_directory(path)
    with zipfile.ZipFile(path) as archive:
        doc=_check(archive,extensions)
        for row in doc['media']:
            _,source=read_asset(row['id'])
            with archive.open(row['file']) as member, source.open('rb') as original:
                while True:
                    a,b=member.read(1024**2),original.read(1024**2)
                    if a!=b:raise ValueError(COPY)
                    if not a:break
    return doc

def omitted(path,extensions):
    """The media that a package says it left out."""
    with zipfile.ZipFile(path) as archive:return _check(archive,extensions).get('omitted',[])

def check_directory_record(length,footer):
    # Fixed native end record. No ZIP64, comments or split volumes.
    if not 22<=length<=MAX_PACKAGE or len(footer)!=22:raise ValueError(BAD)
    sig,disk,cd_disk,here,num,size,offset,comment=struct.unpack('<4s4H2IH',footer)
    if (sig!=b'PK\x05\x06' or disk or cd_disk or here!=num or comment
            or not 1<=num<=MAX_COUNT+2 or not 46<=size<=16*1024
            or offset+size!=length-22):raise ValueError(BAD)


def _check_directory(file):
    # Check the fixed end record before ZipFile allocates central-directory records.
    length=file.stat().st_size
    if not 22<=length<=MAX_PACKAGE:raise ValueError(BAD)
    with file.open('rb') as f:
        f.seek(-22,2)
        check_directory_record(length,f.read(22))

def read_package(file, staging, extensions, store_media, validate, dependencies_check, proj_dir, media_dir, write_json, *, hdr_tools=None, remap=None):
    installed=[]; archive_lock=None
    def publish(source,destination):
        # Atomic create-if-absent, rather than replace. Both directories are on the same data filesystem.
        destination.hardlink_to(source)
        installed.append(destination)
    try:
        _check_directory(file)
        with zipfile.ZipFile(file) as archive:
            doc=_check(archive,extensions)
            project=doc['project']
            dependencies_check(project)
            project['id']=uuid.uuid4().hex
            replacements={};local={}
            for row in doc['media']:
                ident=uuid.uuid4().hex
                source=staging/('in'+Path(row['file']).suffix)
                with archive.open(row['file']) as src, source.open('xb') as dst:
                    shutil.copyfileobj(src,dst,1024**2)
                asset=store_media(source,ident,row['name'],source.suffix)
                source.unlink()
                local[ident]=(asset,None);replacements[row['id']]=ident
            project['assets']=[{'id':v} for v in replacements.values()]
            for clip in project['clips']:
                if 'assetId' in clip:clip['assetId']=replacements[clip['assetId']]
                if 'maskSourceSpan' in clip:
                    span=clip['maskSourceSpan']
                    ident=span.get('assetId') if isinstance(span,dict) else None
                    if not isinstance(ident,str) or ident not in replacements:raise ValueError(BAD)
                    span['assetId']=replacements[ident]
                if 'multicamGroup' in clip:
                    group=clip['multicamGroup']
                    angles=group.get('angles') if isinstance(group,dict) else None
                    if not isinstance(angles,list):raise ValueError(BAD)
                    for angle in angles:
                        ident=angle.get('assetId') if isinstance(angle,dict) else None
                        if not isinstance(ident,str) or ident not in replacements:raise ValueError(BAD)
                        angle['assetId']=replacements[ident]
                if 'linkedSource' in clip:
                    source=clip['linkedSource']
                    ident=source.get('originalId') if isinstance(source,dict) else None
                    if not isinstance(ident,str) or ident not in replacements:raise ValueError(BAD)
                    source['originalId']=replacements[ident]
                if 'stampDocument' in clip:
                    stamp=clip['stampDocument']
                    if not isinstance(stamp,dict):raise ValueError(BAD)
                    for key in ('originalId','rasterId'):
                        ident=stamp.get(key)
                        if not isinstance(ident,str) or ident not in replacements:raise ValueError(BAD)
                        stamp[key]=replacements[ident]
                if 'regionDocument' in clip:clip['regionDocument']['originalId']=replacements[clip['regionDocument']['originalId']]
            if project.get('mediaBin',{}).get('assignments'):
                old=project['mediaBin']['assignments']
                project['mediaBin']['assignments']={replacements[k]:v for k,v in old.items()}
            # References kept by feature modules, which this format does not know by name.
            if remap:project=remap(project,replacements)
            normalized=validate(project,isolated_assets=local)
            # Only assets are substituted by the local canonical records; unknown/dropped edits are rejected.
            if {k:v for k,v in normalized.items() if k!='assets'}!={k:v for k,v in project.items() if k!='assets'}:
                raise ValueError(BAD)
            sidecar=None
            if doc['version']==2:
                from psd_rgb16_copy import ACTIVE
                if not ACTIVE.acquire(blocking=False):raise ValueError(BAD)
                archive_lock=ACTIVE
                original=archive.read(RGB16_PATH)
                if psd_rgb16_source.digest(original)!=doc['rgb16Source']['sha256']:raise ValueError(BAD)
                sidecar=psd_rgb16_source.archive_from_package(original,normalized,validate,local,staging,media_dir)
            if doc['version']==3:
                if hdr_tools is None or not hdr10_copy.LOCK.acquire(blocking=False):raise ValueError(BAD)
                archive_lock=hdr10_copy.LOCK
                row=doc['hdr10Source']
                sidecar=hdr10_package.prepare(archive.read(hdr10_package.ENTRY),row['sha256'],replacements[row['assetId']],
                         normalized,local,staging,media_dir,write_json,*hdr_tools)
            projectfile=staging/'project.json';write_json(projectfile,normalized)
            for item in staging.iterdir():
                if item not in (file,projectfile) and (sidecar is None or item!=sidecar[0]):publish(item,media_dir/item.name)
            if sidecar is not None:publish(*sidecar)
            publish(projectfile,proj_dir/(project['id']+'.cutstudio.json'))
            return normalized
    except (zipfile.BadZipFile,KeyError,TypeError,ValueError,OSError,RecursionError,RuntimeError) as exc:
        for destination in reversed(installed):
            with contextlib.suppress(OSError):destination.unlink()
        raise ValueError(str(exc) if type(exc) is ValueError and str(exc) in (BAD,MISSING_MEDIA,LIMIT,DEPEND,VST3_DEPEND,APPLE_DEPEND,FREI0R_DEPEND,psd_rgb16_source.DENIED,hdr10_package.DENIED,hdr10_package.COMPARISON) else BAD) from exc
    finally:
        if archive_lock:archive_lock.release()

def receive(handler,file):
    size=int(handler.headers.get('Content-Length','0'))
    if not 0<size<=MAX_PACKAGE:raise ValueError(LIMIT)
    with file.open('xb') as dst:
        while size:
            piece=handler.rfile.read(min(size,1024**2))
            if not piece:raise ValueError(BAD)
            dst.write(piece);size-=len(piece)
