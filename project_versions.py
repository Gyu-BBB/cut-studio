"""Version history of saved projects, and how long recovery copies are kept.

Every ordinary save leaves a snapshot in ``DATA/versions/<project id>/``: ``<sha256>.json.gz`` holds
one distinct content and ``index.json`` lists the saves, oldest first.  Project files are never
changed here; restoring a version writes a new project next to the original.
"""
import gzip
import hashlib
import io
import json
import os
import re
import threading
import time
import uuid

FORMAT=1
KEEP=60
MINIMUM=20
MAX_BYTES=64*1024**2
MAX_CONTENT=16*1024**2
MAX_ITEMS=200
MAX_PROJECTS=500
RETENTION_DAYS=(0,7,30,90)
DRAFT_LIMIT=100
ID=re.compile(r'[A-Za-z0-9_-]{1,64}\Z')
VERSION_ID=re.compile(r'[0-9a-f]{32}\Z')
HASH=re.compile(r'[0-9a-f]{64}\Z')
DRAFT=re.compile(r'[0-9a-f]{32}-([A-Za-z0-9_-]{1,64})\Z')
SUFFIX='.json.gz'
BAD='버전 기록 요청이 올바르지 않아요.'
GONE='이 버전을 찾지 못했어요. 목록을 새로 고쳐 주세요.'
DAMAGED='이 버전 파일이 손상돼 읽을 수 없어요. 다른 버전을 선택하세요.'
NOT_KEPT='프로젝트는 저장했지만 버전 기록을 남기지 못했어요.'
POLICY='복구 사본 보존 기간이 올바르지 않아요.'
LOCK=threading.Lock()
LISTS=(('track','tracks'),('clip','clips'),('marker','markers'),('note','projectNotes'),('asset','assets'))


def need(ok,error=BAD):
    if not ok:raise ValueError(error)


# -- What a version contains and how two of them differ ---------------------

def canonical(project):
    """One byte string per content, whatever the key order or file formatting."""
    return json.dumps(project,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')


def summary(project):
    fps,clips=project['fps'],project['clips']
    return {'clips':len(clips),'tracks':len(project['tracks']),'fps':fps,
            'frames':max((round((c['start']+c['duration'])*fps) for c in clips),default=0),
            'effects':sum(len(c.get('effects') or []) for c in clips),
            'markers':len(project.get('markers') or []),'assets':len(project['assets'])}


def _label(kind,row,project):
    names={a['id']:a.get('name') for a in project['assets']}
    if kind=='clip':
        tracks={t['id']:t.get('name') for t in project['tracks']}
        text=row.get('text') if row.get('kind')=='text' else names.get(row.get('assetId'))
        return {'name':str(text or row.get('kind') or '')[:80],'at':row.get('start'),'track':str(tracks.get(row.get('trackId')) or '')[:80]}
    if kind=='marker':return {'name':str(row.get('name') or '')[:80],'at':row.get('time')}
    if kind=='note':return {'name':str(row.get('text') or '')[:80],'at':row.get('frame',0)/project['fps']}
    return {'name':str(row.get('name') or '')[:80]}


def _items(before,after):
    items=[]
    for kind,key in LISTS:
        old={row['id']:row for row in before.get(key) or []}
        new={row['id']:row for row in after.get(key) or []}
        for id_,row in new.items():
            if id_ not in old:items.append({'kind':kind,'action':'added',**_label(kind,row,after)})
            elif kind!='asset' and old[id_]!=row:
                fields=sorted(k for k in old[id_].keys()|row.keys() if old[id_].get(k)!=row.get(k))
                items.append({'kind':kind,'action':'changed',**_label(kind,row,after),'fields':fields[:12]})
        for id_,row in old.items():
            if id_ not in new:items.append({'kind':kind,'action':'removed',**_label(kind,row,before)})
        if kind=='track' and [i for i in old if i in new]!=[i for i in new if i in old]:
            items.append({'kind':'track','action':'reordered','name':''})
    lists={key for _,key in LISTS}
    for key in sorted((before.keys()|after.keys())-lists-{'id'}):
        if before.get(key)!=after.get(key):items.append({'kind':'project','action':'changed','name':key})
    return items


def difference(before,after):
    """What has to be added, removed or changed to get from ``before`` to ``after``."""
    items=_items(before,after)
    return {'before':summary(before),'after':summary(after),'total':len(items),'items':items[:MAX_ITEMS]}


def change(before,after):
    """The short form of ``difference`` that is stored with each version."""
    if before is None:return None
    items=_items(before,after);old,new=summary(before),summary(after)
    count=lambda action:sum(i['kind']=='clip' and i['action']==action for i in items)
    return {'added':count('added'),'removed':count('removed'),'changed':count('changed'),
            **{key:new[key]-old[key] for key in ('tracks','frames','effects','markers')},
            'settings':[i['name'] for i in items if i['kind']=='project'][:8],'total':len(items)}


# -- Storage ----------------------------------------------------------------

def folder(app,id_):
    need(type(id_) is str and ID.match(id_))
    return app.DATA/'versions'/id_


def write_content(where,digest,raw):
    path=where/(digest+SUFFIX)
    if path.is_file():
        try:
            load_content(where,digest)
            return path.stat().st_size
        except ValueError:pass  # Replace a damaged file with the good content.
    where.mkdir(parents=True,exist_ok=True)
    packed=gzip.compress(raw,6,mtime=0)
    staged=where/('.'+digest+'.'+uuid.uuid4().hex)
    try:
        with staged.open('xb') as f:
            f.write(packed);f.flush();os.fsync(f.fileno())
        os.replace(staged,path)
    finally:staged.unlink(missing_ok=True)
    return len(packed)


def load_content(where,digest):
    need(type(digest) is str and HASH.match(digest))
    path=where/(digest+SUFFIX)
    if path.is_symlink() or not path.is_file():raise ValueError(GONE)
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(path.read_bytes())) as f:raw=f.read(MAX_CONTENT+1)
        if len(raw)>MAX_CONTENT or hashlib.sha256(raw).hexdigest()!=digest:raise ValueError(DAMAGED)
        project=json.loads(raw)
        summary(project)
    except (OSError,EOFError,ValueError,KeyError,TypeError,RecursionError):raise ValueError(DAMAGED) from None
    return project


def _row(id_,saved,project,digest,size):
    return {'id':id_,'saved':saved,'last':saved,'name':str(project.get('name') or '')[:80],'hash':digest,'bytes':size,
            'summary':summary(project),'change':None,'against':None}


def _row_ok(row):
    return (type(row) is dict and type(row.get('id')) is str and VERSION_ID.match(row['id']) is not None
            and type(row.get('hash')) is str and HASH.match(row['hash']) is not None
            and all(type(row.get(k)) in (int,float) for k in ('saved','last')) and type(row.get('bytes')) is int
            and type(row.get('name')) is str and type(row.get('summary')) is dict
            and (row.get('change') is None or type(row['change']) is dict) and 'against' in row)


def read_rows(where,id_):
    """The listed saves, oldest first, limited to those whose content still exists."""
    rows=[];path=where/'index.json'
    if path.is_file() and not path.is_symlink():
        try:data=json.loads(path.read_text('utf-8'))
        except (OSError,ValueError,RecursionError):data=None
        if type(data) is dict and data.get('format')==FORMAT and type(data.get('rows')) is list:
            need(data.get('project')==id_,DAMAGED)
            rows=[row for row in data['rows'] if _row_ok(row)]
    files={p.name.removesuffix(SUFFIX):p for p in where.glob('*'+SUFFIX) if p.is_file() and not p.is_symlink()} if where.is_dir() else {}
    rows=[row for row in rows if row['hash'] in files]
    # A crash between the content and the list, or a lost list, leaves files that are not listed.
    for digest in sorted(files.keys()-{row['hash'] for row in rows}):
        try:project=load_content(where,digest)
        except ValueError:continue
        info=files[digest].stat();rows.append(_row(uuid.uuid4().hex,info.st_mtime,project,digest,info.st_size))
    rows.sort(key=lambda row:row['saved'])
    return rows


def surplus(rows):
    """How many of the oldest saves to drop.  The newest MINIMUM saves always stay."""
    size=lambda kept:sum({row['hash']:row['bytes'] for row in kept}.values())
    drop=0
    while len(rows)-drop>MINIMUM and (len(rows)-drop>KEEP or size(rows[drop:])>MAX_BYTES):drop+=1
    return drop


def publish(app,where,id_,rows,kept):
    """Remove unused contents first: a listed save without content is ignored when reading."""
    used={row['hash'] for row in kept}
    for row in rows:
        if row['hash'] not in used:(where/(row['hash']+SUFFIX)).unlink(missing_ok=True)
    result=[]
    for row in kept:
        before=result[-1] if result else None
        if row['against']!=(before and before['id']):
            try:text=change(load_content(where,before['hash']),load_content(where,row['hash'])) if before else None
            except ValueError:text=None
            row={**row,'against':before and before['id'],'change':text}
        result.append(row)
    app.write_json(where/'index.json',{'format':FORMAT,'project':id_,'rows':result},sync_before_publish=True)
    return result


def record(app,project,*,saved=None):
    """Keep one save.  Saving the same content again only moves the time of the last save."""
    id_=project['id'];where=folder(app,id_);raw=canonical(project)
    need(len(raw)<=MAX_CONTENT)
    digest=hashlib.sha256(raw).hexdigest();at=time.time() if saved is None else saved
    with LOCK:
        rows=read_rows(where,id_)
        if rows and rows[-1]['hash']==digest:kept=rows[:-1]+[{**rows[-1],'last':at}]
        else:
            size=write_content(where,digest,raw)
            rows.append(_row(uuid.uuid4().hex,at,project,digest,size))
            kept=rows[surplus(rows):]
        return publish(app,where,id_,rows,kept)


def find(rows,version):
    need(type(version) is str and VERSION_ID.match(version))
    row=next((row for row in rows if row['id']==version),None)
    if row is None:raise ValueError(GONE)
    return row


def content(app,id_,version):
    where=folder(app,id_)
    with LOCK:
        row=find(read_rows(where,id_),version)
        return row,load_content(where,row['hash'])


def remove(app,id_,version):
    where=folder(app,id_)
    with LOCK:
        rows=read_rows(where,id_);find(rows,version)
        return publish(app,where,id_,rows,[row for row in rows if row['id']!=version])


def restore(app,id_,version,name):
    """Write a version as a new project.  The original and the version stay as they are."""
    _,project=content(app,id_,version)
    result={**project,'id':uuid.uuid4().hex,'name':app.slug(name)}
    target=app.PROJECTS/(result['id']+'.cutstudio.json')
    need(not os.path.lexists(target))
    app.write_json(target,result,sync_before_publish=True)
    return result


# -- Recovery copies --------------------------------------------------------

def policy(app):
    try:days=json.loads((app.DATA/'autosave.json').read_text('utf-8'))['keepDays']
    except (OSError,ValueError,KeyError,TypeError):return 0
    return days if type(days) is int and days in RETENTION_DAYS else 0


def expire(app,days,now):
    """Delete recovery copies older than the period the user chose.  0 keeps them all."""
    if not days:return
    for path in app.RECOVERY.glob('*.json'):
        if DRAFT.match(path.stem) and path.is_file() and not path.is_symlink() and path.stat().st_mtime<now-days*86400:
            path.unlink(missing_ok=True)


def modified(path):
    try:return path.stat().st_mtime if not path.is_symlink() else None
    except OSError:return None


def drafts(app):
    """Recovery copies, newest first, each with the time of the ordinary save of the same project."""
    days=policy(app);rows=[]
    with app.DRAFT_LOCK:
        expire(app,days,time.time())
        for path in app.RECOVERY.glob('*.json'):
            owner=DRAFT.match(path.stem)
            if not owner or path.is_symlink():continue
            try:meta=app.draft_meta(path)
            except (OSError,ValueError,KeyError):continue
            rows.append({**meta,'project':owner[1],'saved':modified(app.PROJECTS/(owner[1]+'.cutstudio.json'))})
    rows.sort(key=lambda row:-row['updated'])
    return {'keepDays':days,'limit':DRAFT_LIMIT,'drafts':rows[:DRAFT_LIMIT]}


# -- Routes -----------------------------------------------------------------

def listing(id_,rows):
    return {'project':id_,'versions':rows[::-1],'bytes':sum({row['hash']:row['bytes'] for row in rows}.values()),
            'policy':{'keep':KEEP,'minimum':MINIMUM,'maxBytes':MAX_BYTES}}


def get_list(request):
    id_=request.arg('project');where=folder(request.app,id_)
    with LOCK:return listing(id_,read_rows(where,id_))


def get_projects(request):
    """Projects that have a history, also those whose project file is gone."""
    root=request.app.DATA/'versions';result=[]
    for path in sorted(root.glob('*/index.json'),key=lambda p:p.stat().st_mtime,reverse=True)[:MAX_PROJECTS] if root.is_dir() else []:
        try:
            data=json.loads(path.read_text('utf-8'));rows=[row for row in data['rows'] if _row_ok(row)]
            if data['project']!=path.parent.name or not rows:continue
        except (OSError,ValueError,KeyError,TypeError):continue
        result.append({'project':data['project'],'name':rows[-1]['name'],'count':len(rows),'saved':rows[-1]['last'],
                       'exists':modified(request.app.PROJECTS/(data['project']+'.cutstudio.json')) is not None})
    return {'projects':result}


def post_adopt(request):
    """Keep the file of a project saved before it had a history, so the next save cannot lose it."""
    app=request.app;id_=request.json(4096,keys=('project',))['project'];where=folder(app,id_)
    path=app.PROJECTS/(id_+'.cutstudio.json');saved=modified(path)
    if saved is None:return {'saved':None}
    with LOCK:known=bool(read_rows(where,id_))
    if not known:
        project=app.load(path)
        try:
            need(type(project) is dict and project.get('id')==id_);summary(project)
        except (KeyError,TypeError):raise ValueError(BAD) from None
        record(app,project,saved=saved)
    return {'saved':saved}


def post_compare(request):
    body=request.json(3*1024**2,keys=('project','version'),optional=('other','current'))
    need(('other' in body)!=('current' in body))
    row,before=content(request.app,body['project'],body['version']);against=None
    if 'other' in body:against,after=content(request.app,body['project'],body['other'])
    else:
        after=body['current']
        need(type(after) is dict)
    try:result=difference(before,after)
    except (KeyError,TypeError,AttributeError,ValueError):raise ValueError(BAD) from None
    return {'version':row,'other':against,**result}


def post_restore(request):
    body=request.json(4096,keys=('project','version','name'))
    need(type(body['name']) is str and 0<len(body['name'])<=80)
    project=restore(request.app,body['project'],body['version'],body['name'])
    return 201,{'id':project['id'],'name':project['name']}


def post_delete(request):
    body=request.json(4096,keys=('project','version'))
    return listing(body['project'],remove(request.app,body['project'],body['version']))


def get_drafts(request):
    return drafts(request.app)


def post_policy(request):
    days=request.json(1024,keys=('keepDays',))['keepDays']
    need(type(days) is int and days in RETENTION_DAYS,POLICY)
    request.app.write_json(request.app.DATA/'autosave.json',{'keepDays':days})
    return drafts(request.app)


def register(registry):
    app=registry.app

    def keep(project):
        try:record(app,project)
        except (OSError,ValueError,KeyError,TypeError) as error:return {'versionError':NOT_KEPT+' '+str(error)}

    registry.after_save(keep)
    registry.get('versions/list',get_list)
    registry.get('versions/projects',get_projects)
    registry.post('versions/adopt',post_adopt)
    registry.post('versions/compare',post_compare)
    registry.post('versions/restore',post_restore)
    registry.post('versions/delete',post_delete)
    registry.get('autosave/state',get_drafts)
    registry.post('autosave/policy',post_policy)
