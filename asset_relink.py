"""Recognise, check and swap the media behind project assets.

Importing copies a file into the media library, so a "missing" asset is one whose library file is
gone.  Library files, original files and saved projects are only read here: a swap always uses a
new asset ID, and the editor or a new project copy then points to that ID.
"""
import contextlib
import json
import queue
import re
import subprocess
import threading
import time
import uuid
from fractions import Fraction
from pathlib import Path

import audio_copy_provenance
import project_folder
import subclips
from asset_references import needed_seconds, refusal, remap_project, source_uses
from media_index import CHANGED, quick_digest, record, recorded, state_of

MAX_IDS=500
MAX_PROBES=48
SCAN_SECONDS=20

BAD_LIST='미디어 목록이 올바르지 않아요.'
DAMAGED='프로젝트를 확인하지 못했어요.'
UNREADABLE='이 파일을 영상·이미지·오디오로 읽을 수 없어요.'
CHOOSE='연결할 파일을 하나 이상 승인하세요.'
LOST='이 파일로 바꾸면 컷의 위치·길이·소스 구간을 그대로 유지할 수 없어요.'
WHOLE_ONLY='서브클립이 있는 프로젝트는 누락된 파일을 모두 한 번에 연결하세요.'

_waiting=queue.Queue()
_queued=set()


# -- Facts about a file -----------------------------------------------------
def rate_of(video):
    """The declared frame rate as 'num/den', or None when the file does not state one."""
    for key in ('avg_frame_rate','r_frame_rate'):
        value=video.get(key)
        if isinstance(value,str) and re.fullmatch(r'[1-9][0-9]{0,8}/[1-9][0-9]{0,8}',value):
            rate=Fraction(value)
            if 1<=rate<=240:return f'{rate.numerator}/{rate.denominator}'
    return None


def facts(app,path):
    """Type, size, length and audio as registration stores them, plus the frame and sample clocks."""
    extension=path.suffix.lower()
    result=subprocess.run([app.FFPROBE,'-v','error',*app.file_input(extension),'-show_streams','-show_format',
                           '-of','json',str(path)],capture_output=True,timeout=30)
    if result.returncode:raise ValueError(UNREADABLE)
    document=json.loads(result.stdout);streams=document.get('streams',[])
    videos=[s for s in streams if s.get('codec_type')=='video' and not s.get('disposition',{}).get('attached_pic')]
    audio=next((s for s in streams if s.get('codec_type')=='audio'),None)
    if not videos and audio is None:raise ValueError(UNREADABLE)
    number=app.number;video=videos[0] if videos else {}
    kind='image' if videos and extension in app.IMG_EXT else 'video' if videos else 'audio'
    length=max([number(s.get('duration'),0,0,10**7) for s in streams]+[number(document.get('format',{}).get('duration'),0,0,10**7)])
    width,height=(int(number(video.get(k),0,0,32768)) for k in ('width','height'))
    if any(abs(int(number(side.get('rotation'),0,-360,360)))%180==90 for side in video.get('side_data_list',[])[:8]):
        width,height=height,width
    sample_rate=int(number(audio.get('sample_rate'),0,0,768000)) if audio else 0
    return {'type':kind,'duration':5.0 if kind=='image' else round(length,6),'width':width,'height':height,
            'hasAudio':audio is not None,'rate':rate_of(video) if kind=='video' else None,'sampleRate':sample_rate or None}


# -- Relinking a saved project ------------------------------------------------
def relink_plan(app,project,mapping):
    """Check an approved mapping.  Returns the missing rows that stay unlinked, or raises with every reason."""
    report=app.inspect_project(project)
    missing={row['id']:row for row in report['missing']}
    if not mapping or not set(mapping)<=set(missing) or not all(app.cleanid(v) for v in mapping.values()):raise ValueError(CHOOSE)
    audio_copy_provenance.reject_relink(project['assets'],mapping)
    problems=[]
    for old_id,new_id in mapping.items():
        receipt=app.read_relink_asset_metadata(old_id)
        if receipt is not None:audio_copy_provenance.reject_relink([receipt],mapping)
        new,_=app.read_asset(new_id)
        audio_copy_provenance.reject_move([new])
        reason=refusal(missing[old_id],new,needed_seconds(project,old_id),project['fps'])
        if reason:problems.append(f"{app.slug(missing[old_id].get('name'),'미디어')}: {reason}")
    if problems:raise ValueError(' '.join(problems[:10]))
    return report,[row for key,row in missing.items() if key not in mapping]


def refresh_subclips(app,project,mapping):
    """A subclip stays insertable when its source came back with exactly the same content."""
    for row in project.get(subclips.KEY) or []:
        if row.get('assetId') in mapping.values():
            known=recorded(app,row['assetId']) or record(app,row['assetId'])
            if known['sha256']==row.get('sourceSha256'):
                row['metadataSha256']=subclips.revision(app.load(app.MEDIA/(row['assetId']+'.json')))


def relink_saved(registry,request):
    """Link the approved files in a copy of a saved project.  The saved project itself never changes.

    With every file linked the copy goes back to the editor.  Otherwise it is stored as its own
    project, so that the work done so far is kept until the other files are found.
    """
    app=request.app;query=request.json(128*1024,keys=('id','mapping'),optional=('allowOmissions',))
    mapping=query['mapping']
    if type(mapping) is not dict or len(mapping)>MAX_IDS:raise ValueError(BAD_LIST)
    project=app.project_for_relink(query['id'])
    report,remaining=relink_plan(app,project,mapping)
    if any(i['block'] for i in report['issues']) or (report['issues'] and query.get('allowOmissions') is not True):
        raise ValueError('열기 전 검수에서 빠진 항목을 확인하세요.')
    if remaining and project.get('version')==subclips.VERSION:raise ValueError(WHOLE_ONLY)
    linked=remap_project(registry,project,mapping)
    linked['id']=uuid.uuid4().hex
    refresh_subclips(app,linked,mapping)
    if not remaining:
        return {'project':app.validate(linked,allow_clip_groups=True,allow_subclips=True),'saved':None,'remaining':[]}
    absent={row['id'] for row in remaining}
    linked['name']=app.slug(str(linked.get('name') or '')[:68]+' (연결 중)')
    available={a['id']:(a if a['id'] in absent else app.asset_public(app.read_asset(a['id'])[0]),None) for a in linked['assets']}
    stored=app.validate(linked,isolated_assets=available,allow_clip_groups=True)
    app.write_json(app.PROJECTS/(stored['id']+'.cutstudio.json'),stored)
    return {'project':None,'saved':{'id':stored['id'],'name':stored['name']},'remaining':remaining}


# -- Routes ---------------------------------------------------------------
def id_list(app,value,limit=MAX_IDS):
    if type(value) is not list or not 1<=len(value)<=limit or any(app.cleanid(v) is None for v in value) or len(set(value))!=len(value):
        raise ValueError(BAD_LIST)
    return value


def status(request):
    """State and fingerprint of library assets.  ``probe`` adds the clocks, for a short list only."""
    app=request.app;query=request.json(64*1024,keys=('assetIds',),optional=('probe',))
    probe=query.get('probe') is True
    rows=[]
    for asset_id in id_list(app,query['assetIds'],MAX_PROBES if probe else MAX_IDS):
        state,known,path=state_of(app,asset_id)
        row={'id':asset_id,'state':state}
        if known:row.update(size=known['size'],quick=known['quick'])
        if probe and path is not None and state!='damaged':
            with contextlib.suppress(ValueError,OSError,subprocess.SubprocessError):row['facts']=facts(app,path)
        rows.append(row)
    return {'assets':rows}


def project_sources(request):
    """Every source of a saved project with its state and the clips that use it, for the review table."""
    app=request.app;project=app.project_for_relink(request.tail)
    uses=source_uses(project);sources=[]
    for asset in project['assets']:
        state,known,_=state_of(app,asset['id'])
        row={**{k:asset.get(k) for k in ('id','name','type','duration','width','height','hasAudio')},'state':state,'uses':uses[asset['id']]}
        if known:row.update(size=known['size'],quick=known['quick'])
        sources.append(row)
    return {'name':app.slug(project.get('name')),'fps':project['fps'],'sources':sources}


def remember(request):
    """Record fingerprints of assets that have none yet, one file at a time in the background."""
    app=request.app;query=request.json(64*1024,keys=('assetIds',))
    fresh=[i for i in id_list(app,query['assetIds']) if i not in _queued and recorded(app,i) is None]
    for asset_id in fresh:
        _queued.add(asset_id);_waiting.put((app,asset_id))
    return 202,{'queued':len(fresh)}


def record_waiting():
    """Background thread of ``remember``.  A daemon, so that quitting the server never waits for large files."""
    while True:
        app,asset_id=_waiting.get()
        try:record(app,asset_id)
        except (OSError,ValueError,KeyError,TypeError):pass  # Still unknown; the next page load asks again.
        finally:_queued.discard(asset_id)


def scan(request):
    """Files of the working folder that could be one of the wanted assets, with facts to compare."""
    app=request.app;query=request.json(256*1024,keys=('targets',))
    targets=query['targets']
    if type(targets) is not list or not 1<=len(targets)<=MAX_IDS or any(type(t) is not dict for t in targets):raise ValueError(BAD_LIST)
    root=project_folder.require(app);deadline=time.monotonic()+SCAN_SECONDS
    # The same picture may come back with another extension, so names are compared without it.
    names={Path(str(t.get('name') or '')).stem.casefold() for t in targets}-{''}
    sizes={t.get('size') for t in targets if type(t.get('size')) is int}
    open_kinds={t.get('type') for t in targets if type(t.get('size')) is not int}
    rows=[];probes=0;total=0
    for path,info in project_folder.media_files(root,app.SAFE_EXT,app.DATA):
        total+=1
        same_name=Path(app.slug(path.name)).stem.casefold() in names;same_size=info.st_size in sizes
        extension=path.suffix.lower()
        kind='image' if extension in app.IMG_EXT else 'audio' if extension in app.AUD_EXT else 'video'
        if not (same_name or same_size or kind in open_kinds) or not info.st_size:continue
        row={'path':path.relative_to(root).as_posix(),'name':path.name,'size':info.st_size,'type':kind}
        with contextlib.suppress(OSError,ValueError,subprocess.SubprocessError):
            if same_name or same_size:
                with path.open('rb') as stream:row['quick']=quick_digest(stream,info.st_size)
            if probes<MAX_PROBES and time.monotonic()<deadline:
                probes+=1;row.update(facts(app,path))
        rows.append(row)
        if len(rows)>=1000 or time.monotonic()>deadline:break
    return {'files':rows,'searched':total}


def take(request):
    """Import one file of the working folder into the library.  The file itself is only read."""
    app=request.app;query=request.json(8192,keys=('path',),optional=('quick',))
    try:path=project_folder.inside(project_folder.require(app),query['path'])
    except FileNotFoundError:raise ValueError('이 파일이 작업 폴더에 없어요. 다시 찾아 주세요.') from None
    if path.suffix.lower() not in app.SAFE_EXT:raise ValueError('이 미디어 확장자는 아직 지원하지 않아요.')
    size=path.stat().st_size
    if not 0<size<=app.MAX_FILE:raise ValueError('한 파일은 최대 4GiB까지 가져올 수 있어요.')
    if query.get('quick') is not None:
        with path.open('rb') as stream:
            if quick_digest(stream,size)!=query['quick']:raise ValueError(CHANGED)
    asset=app.store_media(path,uuid.uuid4().hex,path.name)
    record(app,asset['id'])
    return 201,{'asset':asset}


def reload(request):
    """Register the current library file again when it changed after it was imported."""
    app=request.app;query=request.json(4096,keys=('assetId',))
    asset_id=id_list(app,[query['assetId']])[0]
    state,_,path=state_of(app,asset_id)
    if state!='changed':return {'state':state,'asset':None}
    old,_=app.read_asset(asset_id)
    audio_copy_provenance.reject_move([old])
    asset=app.store_media(path,uuid.uuid4().hex,old['name'],source_ext=path.suffix.lower())
    record(app,asset['id'])
    return 201,{'state':state,'asset':asset}


def check(request):
    """Validate a project as it would be after a swap, before the editor changes anything."""
    app=request.app;raw=request.json(2*1024**2,keys=('project',))['project']
    if type(raw) is not dict:raise ValueError(BAD_LIST)
    result=app.validate(raw,allow_clip_groups=True,allow_subclips=True)
    kept={c['id']:c for c in result['clips']};fps=result['fps']
    for clip in raw['clips']:
        for key in ('start','duration','sourceIn'):
            value=clip.get(key,0)
            if type(value) not in (int,float) or abs(kept[clip['id']][key]-value)>0.5/fps:raise ValueError(LOST)
    return {'ok':True}


def register(registry):
    threading.Thread(target=record_waiting,name='media-index',daemon=True).start()
    registry.post('media/status',status)
    registry.get('media/project/*',project_folder.readable(project_sources,DAMAGED))
    registry.post('media/remember',remember)
    registry.post('media/scan',scan)
    registry.post('media/take',take)
    registry.post('media/reload',reload)
    registry.post('media/check',project_folder.readable(check,DAMAGED))
    registry.post('media/relink',project_folder.readable(lambda request:relink_saved(registry,request),DAMAGED))
    project_folder.register(registry)
