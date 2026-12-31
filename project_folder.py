"""The working folder, movable project folders in it, and the contents of a project package.

A project folder holds ``project.cutstudio.json`` and a ``media`` folder beside it.  The manifest
names its media only by relative path, so the folder still opens after it was moved: choose the
new place as working folder.  Nothing outside the working folder is read, and links are refused.
"""
import contextlib
import hashlib
import json
import os
import shutil
import stat
import tempfile
import uuid
from pathlib import Path

import media_bin
import project_package
import title_typography
from asset_references import needed_seconds, refusal, remap_project, source_uses, used_assets
from media_index import record, state_of

MANIFEST='project.cutstudio.json'
KIND='cut-studio-project-folder'
MAX_MANIFEST=2*1024**2
MAX_FOLDERS=200
MAX_ENTRIES=5000
MAX_DEPTH=6
ROW_FIELDS={'id','name','file','type','duration','width','height','hasAudio','bytes','sha256'}

UNSET='작업 폴더를 먼저 정하세요.'
GONE='작업 폴더를 찾지 못했어요. 폴더를 옮겼다면 새 위치를 지정하세요.'
NOT_FOLDER='작업 폴더는 이 맥에 있는 폴더의 전체 경로로 지정하세요.'
TOO_WIDE='디스크 전체나 앱 데이터 폴더는 작업 폴더로 쓸 수 없어요.'
ESCAPE='작업 폴더 밖을 가리키는 경로는 열지 않아요.'
LINK='링크 파일은 읽지 않아요.'
BAD='지원하지 않거나 손상된 프로젝트 폴더예요.'
SPACE='작업 폴더에 남은 공간이 부족해요.'
STALE='확인한 뒤 프로젝트나 원본 파일이 바뀌었어요. 다시 확인하세요.'
BUSY='다른 패키지 작업이 진행 중이에요.'


# -- Working folder -----------------------------------------------------------
def setting_path(app):
    return app.DATA/'working-folder.json'


def chosen(app):
    """The configured folder as a path, whether it still exists or not; None when it was never set."""
    path=setting_path(app)
    if not path.is_file() or path.is_symlink():return None
    try:value=app.load(path)
    except (OSError,ValueError):return None
    text=value.get('path') if type(value) is dict else None
    return Path(text) if type(text) is str and text and Path(text).is_absolute() else None


def require(app):
    root=chosen(app)
    if root is None:raise ValueError(UNSET)
    if root.is_symlink() or not root.is_dir():raise ValueError(GONE)
    return root


def choose(app,text):
    if type(text) is not str or not 0<len(text)<=1024 or any(ord(c)<32 for c in text):raise ValueError(NOT_FOLDER)
    path=Path(text.strip()).expanduser()
    if not path.is_absolute() or path.is_symlink() or not path.is_dir():raise ValueError(NOT_FOLDER)
    path=path.resolve()
    if path==Path(path.anchor) or path==app.DATA or app.DATA in path.parents:raise ValueError(TOO_WIDE)
    app.write_json(setting_path(app),{'version':1,'path':str(path)})
    return path


def inside(root,relative):
    """The regular file that a relative path names below ``root``.

    Every part is checked by itself, so neither ``..`` nor a link can lead out of the folder.
    A missing file raises FileNotFoundError, anything else that is not allowed ValueError.
    """
    if type(relative) is not str or not 0<len(relative)<=1024 or '\\' in relative or any(ord(c)<32 for c in relative):raise ValueError(ESCAPE)
    parts=relative.split('/')
    if any(part in ('','.','..') for part in parts) or Path(relative).is_absolute() or Path(relative).drive:raise ValueError(ESCAPE)
    current=root
    for part in parts:
        current=current/part
        if stat.S_ISLNK(os.lstat(current).st_mode):raise ValueError(LINK)
    if not stat.S_ISREG(os.lstat(current).st_mode):raise ValueError(BAD)
    return current


def media_files(root,extensions,library=None):
    """Regular media files below ``root``: no links, no hidden entries, not the app's own library."""
    stack=[(root,0)];seen=0
    while stack:
        folder,depth=stack.pop()
        try:entries=sorted(os.scandir(folder),key=lambda e:e.name)
        except OSError:continue
        for entry in entries:
            seen+=1
            if seen>MAX_ENTRIES:return
            if entry.name.startswith('.') or entry.is_symlink():continue
            if entry.is_dir(follow_symlinks=False):
                if depth<MAX_DEPTH and Path(entry.path)!=library:stack.append((Path(entry.path),depth+1))
            elif entry.is_file(follow_symlinks=False) and Path(entry.name).suffix.lower() in extensions:
                yield Path(entry.path),entry.stat(follow_symlinks=False)


# -- Project folders ----------------------------------------------------------
def unique(rows):
    value=dict(rows)
    if len(value)!=len(rows):raise ValueError(BAD)
    return value


def constant(_):
    raise ValueError(BAD)


def read_manifest(root,folder):
    """The checked manifest of one project folder; ``folder`` is '.' for the working folder itself."""
    path=inside(root,MANIFEST if folder=='.' else folder+'/'+MANIFEST)
    if path.stat().st_size>MAX_MANIFEST:raise ValueError(BAD)
    try:document=json.loads(path.read_text(encoding='utf-8'),object_pairs_hook=unique,parse_constant=constant)
    except (UnicodeDecodeError,RecursionError,json.JSONDecodeError):raise ValueError(BAD) from None
    if (type(document) is not dict or set(document)!={'kind','version','project','media'} or document['kind']!=KIND
            or type(document['version']) is not int or document['version']!=1 or type(document['project']) is not dict
            or type(document['media']) is not list or len(document['media'])>500):raise ValueError(BAD)
    for row in document['media']:
        if (type(row) is not dict or set(row)!=ROW_FIELDS or any(type(row[k]) is not str for k in ('id','name','file','type','sha256'))
                or not project_package.ID.fullmatch(row['id']) or not 1<=len(row['name'])<=100
                or type(row['bytes']) is not int or row['bytes']<=0 or len(row['sha256'])!=64):raise ValueError(BAD)
    ids=[row['id'] for row in document['media']]
    if len(set(ids))!=len(ids) or document['project'].get('assets')!=[{'id':i} for i in ids]:raise ValueError(BAD)
    return document


def media_state(base,row):
    """'ok', 'missing', 'changed' or 'refused' for one manifest row, judged by its size only."""
    try:path=inside(base,row['file'])
    except (FileNotFoundError,NotADirectoryError):return 'missing'
    except (OSError,ValueError):return 'refused'
    return 'ok' if path.stat().st_size==row['bytes'] else 'changed'


def file_digest(path):
    digest=hashlib.sha256()
    with path.open('rb') as stream:
        while part:=stream.read(1024**2):digest.update(part)
    return digest.hexdigest()


def locate(root,folder,row):
    """The media file of a row: at its place, or moved and renamed below the project folder.

    A file found elsewhere counts only when its whole content is the recorded one.  A path that
    leaves the folder, or a link, raises instead of being treated as missing.
    """
    base=root if folder=='.' else root/folder
    with contextlib.suppress(FileNotFoundError,NotADirectoryError):
        path=inside(base,row['file'])
        if path.stat().st_size==row['bytes'] and file_digest(path)==row['sha256']:return path
    for path,info in media_files(base,{Path(row['file']).suffix.lower()}):
        if info.st_size==row['bytes'] and file_digest(path)==row['sha256']:return path
    return None


def list_folders(root):
    names=['.'] if (root/MANIFEST).is_file() else []
    for count,entry in enumerate(sorted(os.scandir(root),key=lambda e:e.name)):
        if count>=MAX_ENTRIES or len(names)>=MAX_FOLDERS:break
        if entry.is_dir(follow_symlinks=False) and not entry.name.startswith('.') and (Path(entry.path)/MANIFEST).is_file():names.append(entry.name)
    rows=[]
    for name in names:
        row={'folder':name,'name':name,'media':0,'missing':[],'error':None}
        try:
            document=read_manifest(root,name)
            row['name']=str(document['project'].get('name') or name)[:80];row['media']=len(document['media'])
            states=[(media_state(root if name=='.' else root/name,item),item['name']) for item in document['media']]
            row['missing']=[label for state,label in states if state in ('missing','changed')]
            if any(state=='refused' for state,_ in states):row['error']=ESCAPE
        except (OSError,ValueError) as error:row['error']=str(error) if type(error) is ValueError else BAD
        rows.append(row)
    return rows


def reduced(app,project,scope):
    """The project with only the assets that ``scope`` keeps, and the assets it leaves out."""
    if scope not in ('all','used'):raise ValueError(BAD)
    keep=set(used_assets(project)) if scope=='used' else {a['id'] for a in project['assets']}
    left=[a for a in project['assets'] if a['id'] not in keep]
    if not left:return project,[]
    smaller={**project,'assets':[a for a in project['assets'] if a['id'] in keep]}
    if 'mediaBin' in smaller:smaller['mediaBin']=media_bin.normalize(smaller['mediaBin'],[a['id'] for a in smaller['assets']])
    return app.validate(smaller,allow_clip_groups=True,allow_subclips=True),left


def folder_name(root,name):
    base=name.lstrip('.') or 'project'
    for number in range(1,1000):
        candidate=base if number==1 else f'{base} {number}'
        if not os.path.lexists(root/candidate):return candidate
    raise ValueError(BAD)


def save_folder(request):
    """Write a new project folder: copy, compare each copy with its source, then publish by rename."""
    app=request.app;query=request.json(MAX_MANIFEST+4096,keys=('project','scope'))
    root=require(app)
    project,left=reduced(app,app.validate(query['project'],allow_clip_groups=True,allow_subclips=True),query['scope'])
    sources=[(asset,app.read_asset(asset['id'])[1]) for asset in project['assets']]
    if sum(path.stat().st_size for _,path in sources)+64*1024**2>shutil.disk_usage(root).free:raise ValueError(SPACE)
    stage=root/('.cutstudio-'+uuid.uuid4().hex);rows=[]
    try:
        (stage/'media').mkdir(parents=True)
        for index,(asset,source) in enumerate(sources):
            stem=app.slug(Path(asset['name']).stem[:60],'media');target=stage/'media'/f'{index:03d} {stem}{source.suffix.lower()}'
            digest=hashlib.sha256()
            with source.open('rb') as original,target.open('xb') as copy:
                while part:=original.read(1024**2):copy.write(part);digest.update(part)
            if file_digest(target)!=digest.hexdigest():raise ValueError(project_package.COPY)
            rows.append({**{k:asset[k] for k in ('id','name','type','duration','width','height','hasAudio')},
                         'file':'media/'+target.name,'bytes':target.stat().st_size,'sha256':digest.hexdigest()})
        app.write_json(stage/MANIFEST,{'kind':KIND,'version':1,'project':{**project,'assets':[{'id':r['id']} for r in rows]},'media':rows})
        name=folder_name(root,app.slug(project['name']))
        os.rename(stage,root/name)
    except BaseException:
        shutil.rmtree(stage,ignore_errors=True)
        raise
    return 201,{'folder':name,'media':len(rows),'bytes':sum(r['bytes'] for r in rows),'omitted':len(left),
                'verified':len(rows),'notes':outside_parts(project)}


def outside_parts(project):
    """Parts of the project that live on this Mac and are not in the folder."""
    notes=[]
    if any(c.get('lutId') for c in project['clips']):notes.append('LUT')
    if any(c.get('kind')=='text' and c.get('fontFamily',title_typography.DEFAULT_FONT)!=title_typography.DEFAULT_FONT for c in project['clips']):notes.append('font')
    return notes


def open_folder(registry,request):
    """Open a project folder as a new project.  Files that are not there are listed, never guessed."""
    app=request.app;query=request.json(128*1024,keys=('folder',),optional=('mapping',))
    root=require(app);folder=query['folder'];given=query.get('mapping') or {}
    if type(folder) is not str or folder!='.' and '/' in folder:raise ValueError(ESCAPE)
    if type(given) is not dict or any(app.cleanid(k) is None or app.cleanid(v) is None for k,v in given.items()):raise ValueError(BAD)
    try:document=read_manifest(root,folder)
    except FileNotFoundError:raise ValueError(BAD) from None
    project=document['project'];uses=source_uses(project);found={};missing=[]
    for row in document['media']:
        if row['id'] in given:continue
        path=locate(root,folder,row)
        if path is None:missing.append({**{k:row[k] for k in ('id','name','type','duration','width','height','hasAudio')},'size':row['bytes'],'uses':uses[row['id']]})
        else:found[row['id']]=path
    if missing:return {'project':None,'name':app.slug(project.get('name')),'fps':project['fps'],'missing':missing}
    mapping={};created=[]
    try:
        for row in document['media']:
            if row['id'] in given:
                asset,_=app.read_asset(given[row['id']])
                reason=refusal(row,asset,needed_seconds(project,row['id']),project.get('fps') or 30)
                if reason:raise ValueError(f"{row['name']}: {reason}")
                mapping[row['id']]=asset['id'];continue
            # The library already has exactly this file: use it instead of storing a second copy.
            state,known,_=state_of(app,row['id'])
            if state=='ok' and known and known['sha256']==row['sha256']:mapping[row['id']]=row['id'];continue
            fresh=uuid.uuid4().hex;created.append(fresh);path=found[row['id']]
            app.store_media(path,fresh,row['name'],source_ext=path.suffix.lower());record(app,fresh)
            mapping[row['id']]=fresh
        moved=remap_project(registry,project,mapping);moved['id']=uuid.uuid4().hex
        result=app.validate(moved,allow_clip_groups=True,allow_subclips=True)
        # Only a clip's LUT may be absent on this Mac; any other difference means a damaged manifest.
        lost=[key for key in moved if key!='assets' and moved[key]!=result.get(key)]
        if lost and lost!=['clips']:raise ValueError(BAD)
    except BaseException:
        for asset_id in created:
            for path in [*app.MEDIA.glob(asset_id+'*'),app.DATA/'media-index'/(asset_id+'.json')]:path.unlink(missing_ok=True)
        raise
    return 201,{'project':result,'missing':[],'changed':bool(lost)}


# -- Package contents ---------------------------------------------------------
def package_plan(registry,app,raw):
    """What a package would hold with all media and with only the used media, by real file size."""
    if type(raw) is dict and raw.get('version')!=1:raise ValueError('패키지는 일반 프로젝트 사본을 저장한 뒤 내보내세요.')
    effects={*app.SUPPORTED_EFFECTS,*registry.effects}
    check=lambda p:project_package.dependencies(app.nested_project_store.reject(p),title_typography.DEFAULT_FONT,title_typography.available_fonts(),effects)
    check(raw)
    project=app.validate(raw);sizes={}
    for asset in project['assets']:
        real,path=app.read_asset(asset['id'])
        check({'assets':[real],'clips':[]})
        info=path.stat();sizes[asset['id']]=(info.st_size,info.st_mtime_ns)
    smaller,left=reduced(app,project,'used')
    total=lambda assets:{'count':len(assets),'bytes':sum(sizes[a['id']][0] for a in assets)}
    fits=lambda row:row['count']<=project_package.MAX_COUNT and row['bytes']<=project_package.MAX_MEDIA
    rows=[{**{k:a[k] for k in ('id','name','type','duration','width','height','hasAudio')},'bytes':sizes[a['id']][0]} for a in left]
    everything,used=total(project['assets']),total(smaller['assets'])
    revision=hashlib.sha256(json.dumps([project,sorted(sizes.items())],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    return project,smaller,rows,{'all':{**everything,'fits':fits(everything)},'used':{**used,'fits':fits(used)},'omitted':rows,'revision':revision,
                                 'limit':{'count':project_package.MAX_COUNT,'bytes':project_package.MAX_MEDIA}}


def plan_package(registry,request):
    return package_plan(registry,request.app,request.json(MAX_MANIFEST,keys=('project',))['project'])[3]


def export_package(registry,request):
    """Write, verify and send the package that was shown in the plan."""
    app=request.app;query=request.json(MAX_MANIFEST+4096,keys=('project','scope','revision'))
    if query['scope'] not in ('all','used'):raise ValueError(BAD)
    if not app.PACKAGE_LOCK.acquire(blocking=False):raise ValueError(BUSY)
    try:
        project,smaller,rows,plan=package_plan(registry,app,query['project'])
        if plan['revision']!=query['revision']:raise ValueError(STALE)
        if not plan[query['scope']]['fits']:raise ValueError(project_package.LIMIT)
        used=query['scope']=='used'
        with tempfile.TemporaryDirectory(prefix='.package-',dir=app.DATA) as temp:
            target=Path(temp)/('Cut Studio 사용 미디어.zip' if used else 'Cut Studio 프로젝트.zip')
            project_package.export(target,smaller if used else project,app.read_asset,app.SAFE_EXT,omitted=rows if used else None)
            project_package.verify(target,app.read_asset,app.SAFE_EXT)
            request.file(target,download=True)
    finally:app.PACKAGE_LOCK.release()


# -- Routes -------------------------------------------------------------------
def readable(fn,message=BAD):
    """A route that answers a malformed project or manifest with ``message`` instead of failing."""
    def run(request):
        try:return fn(request)
        except (KeyError,TypeError,AttributeError,IndexError,RecursionError) as error:raise ValueError(message) from error
    return run


def describe(app):
    root=chosen(app)
    ready=root is not None and root.is_dir() and not root.is_symlink()
    return {'path':str(root) if root else None,'ready':ready,'folders':list_folders(root) if ready else []}


def set_folder(request):
    choose(request.app,request.json(8192,keys=('path',))['path'])
    return describe(request.app)


def register(registry):
    registry.get('workfolder',lambda request:describe(request.app))
    registry.post('workfolder',set_folder)
    registry.post('workfolder/save',readable(save_folder))
    registry.post('workfolder/open',readable(lambda request:open_folder(registry,request)))
    registry.post('package/plan',readable(lambda request:plan_package(registry,request)))
    registry.post('package/export',readable(lambda request:export_package(registry,request)))
