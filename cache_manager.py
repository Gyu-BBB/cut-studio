"""Derived-file storage: sizes per kind, a list before deletion, safe deletion and storage limits.

Safety rests on one rule: a file can only be deleted when it lies directly in an
allow-listed folder AND its name matches that kind's strict pattern AND it is a
regular file that did not change since the user saw the list.  Originals, projects,
exports and recovery copies match no pattern, so no request can reach them.
"""
from __future__ import annotations
import contextlib
import hashlib
import json
import os
import re
import shutil
import stat
import threading
import time
from collections import OrderedDict

from proxy_queue_state import cancel_queued_proxies

ID='[A-Za-z0-9_-]{1,64}'
HEX=lambda size:f'[0-9a-f]{{{size}}}'
# kind: (folder below DATA, name pattern).  Group "id" names the media a file belongs to.
PLACES={
    'proxies':(('media',rf'(?P<id>{ID})\.proxy\.mp4'),
               ('media/.hardware-proxy-v1',rf'(?P<id>{ID})\.{HEX(64)}\.(?:mp4|json)')),
    'previews':(('preview-cache',rf'(?P<id>{HEX(40)})\.(?:mp4|json)'),),
    'temporary':(('media',rf'\.(?P<id>{ID})\.{HEX(32)}\.mp4'),
                 ('preview-cache',rf'\.(?P<id>{HEX(40)})\.{HEX(32)}\.mp4')),
}
THUMBNAIL_FOLDER=re.compile(r'\.?(?:[a-z0-9]+[-_])*thumb(?:nail)?s?(?:[-_][a-z0-9]+)*\Z')
THUMBNAIL_FILE=re.compile(rf'(?P<id>{ID})(?:\.[A-Za-z0-9_-]{{1,80}}){{0,3}}\.(?:jpg|jpeg|png|webp|json)\Z')
KINDS=('proxies','previews','thumbnails','waveforms','temporary')
LIMITED=('proxies','previews','thumbnails')
PROTECTED=('originals','importPreviews','projects','recovery','exports')
GIB=1024**3
DEFAULTS={'limits':{'proxies':20*GIB,'previews':5*GIB,'thumbnails':1*GIB},
          'policy':{'auto':False,'side':2560,'codecs':['hevc','prores','mpeg2video'],'seconds':3}}
SIDES=(0,1280,1920,2560,3840)
CODECS=('h264','hevc','prores','mpeg2video','unknown')
TEMPORARY_AGE=24*3600
PLAN_SECONDS=600
MAX_PLANS=8
MAX_LISTED=400
LOCK=threading.Lock()
PLANS=OrderedDict()

INVALID='캐시 정리 요청이 올바르지 않아요.'
EXPIRED='목록이 오래됐어요. 목록을 다시 만든 뒤 정리하세요.'
IN_USE='만드는 중이라 남겨 뒀어요.'
CHANGED='목록을 만든 뒤 바뀌어서 남겨 뒀어요.'


def preview_folder(app):
    folder=app.DATA/'preview-cache'
    if folder.is_symlink():raise ValueError('미리보기 캐시 폴더가 링크라서 사용할 수 없어요.')
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    return folder


def places(app,kind):
    """Allow-listed (folder, compiled pattern) pairs of one kind."""
    if kind=='thumbnails':
        for folder in sorted(app.DATA.iterdir()) if app.DATA.is_dir() else ():
            if THUMBNAIL_FOLDER.match(folder.name) and folder.is_dir() and not folder.is_symlink():
                yield folder,THUMBNAIL_FILE
                for inner in sorted(folder.iterdir()):
                    if re.fullmatch(ID,inner.name) and inner.is_dir() and not inner.is_symlink():yield inner,THUMBNAIL_FILE
        return
    for name,pattern in PLACES[kind]:
        base,_,inner=name.partition('/')
        folder=(app.MEDIA if base=='media' else app.DATA/base)/inner
        if folder.is_dir() and not folder.is_symlink():yield folder,re.compile(pattern+r'\Z')


def files(app,kind):
    """Every deletable file of a kind: {path: (id, size, mtime_ns)}.  Never follows a link."""
    found={}
    for folder,pattern in places(app,kind):
        with os.scandir(folder) as rows:
            for row in rows:
                match=pattern.match(row.name)
                if not match:continue
                with contextlib.suppress(OSError):
                    info=row.stat(follow_symlinks=False)
                    if not stat.S_ISREG(info.st_mode):continue
                    if kind=='temporary' and time.time()-info.st_mtime<TEMPORARY_AGE:continue
                    found[folder/row.name]=(match['id'],info.st_size,info.st_mtime_ns)
    return found


def usage(app,kind):
    """(count, bytes).  A preview or hardware proxy and its small note count as one item."""
    if kind=='waveforms':
        with app.audio_wave._LOCK:rows=list(app.audio_wave._CACHE.values())
        return len(rows),sum(len(json.dumps(row)) for row in rows)
    rows=files(app,kind)
    return sum(path.suffix!='.json' for path in rows),sum(row[1] for row in rows.values())


def protected(app):
    """Totals of files that this module can never delete."""
    totals={name:[0,0] for name in PROTECTED}
    derived=set()
    for kind in ('proxies','temporary'):derived.update(files(app,kind))
    def add(name,path):
        with contextlib.suppress(OSError):
            info=path.lstat()
            if stat.S_ISREG(info.st_mode):totals[name][0]+=1;totals[name][1]+=info.st_size
    if app.MEDIA.is_dir():
        for path in app.MEDIA.iterdir():
            if path in derived or path.suffix=='.json' or path.name.startswith('.'):continue
            add('importPreviews' if re.search(r'-preview\.(?:png|mp4|m4a)\Z',path.name) else 'originals',path)
    for name,folder in (('projects',app.PROJECTS),('recovery',app.RECOVERY),('exports',app.EXPORTS)):
        if folder.is_dir():
            for path in folder.iterdir():
                if not path.name.startswith('.'):add(name,path)
    return {name:{'count':count,'bytes':size} for name,(count,size) in totals.items()}


# -- Settings ----------------------------------------------------------------
def settings_path(app):
    return app.DATA/'cache-settings.json'


def checked_settings(raw):
    if type(raw) is not dict or set(raw)!={'limits','policy'}:raise ValueError(INVALID)
    limits,policy=raw['limits'],raw['policy']
    if type(limits) is not dict or set(limits)!=set(LIMITED) or type(policy) is not dict or set(policy)!=set(DEFAULTS['policy']):raise ValueError(INVALID)
    # Null means "no limit".
    if any(v is not None and (type(v) is not int or not 0<v<=1024*GIB) for v in limits.values()):raise ValueError(INVALID)
    codecs=policy['codecs']
    if (type(policy['auto']) is not bool or policy['side'] not in SIDES or type(policy['side']) is not int
        or type(codecs) is not list or len(set(map(str,codecs)))!=len(codecs) or any(c not in CODECS for c in codecs)
        or type(policy['seconds']) is not int or not 0<=policy['seconds']<=3600):raise ValueError(INVALID)
    return {'limits':dict(limits),'policy':{**policy,'codecs':sorted(codecs)}}


def settings(app):
    path=settings_path(app)
    with contextlib.suppress(OSError,ValueError,RecursionError):
        if path.stat().st_size<64*1024:return checked_settings(app.load(path))
    return checked_settings(DEFAULTS)


# -- Lists and deletion ------------------------------------------------------
def busy_proxies(app):
    with app.LOCK:return set(app.PROXY_TASKS)


def plan(app,kind,ids=None):
    """List what a deletion would remove.  Nothing is deleted here."""
    if kind not in KINDS:raise ValueError(INVALID)
    if ids is not None and (type(ids) is not list or len(ids)>2000 or any(type(i) is not str or not re.fullmatch(ID,i) for i in ids)):raise ValueError(INVALID)
    if kind=='waveforms':
        count,size=usage(app,kind)
        rows={}
    else:
        wanted=None if ids is None else set(ids)
        rows={path:row for path,row in files(app,kind).items() if wanted is None or row[0] in wanted}
        count,size=sum(path.suffix!='.json' for path in rows),sum(row[1] for row in rows.values())
    digest=hashlib.sha256(json.dumps([kind,count,sorted((str(p),*row) for p,row in rows.items()),time.time_ns()]).encode()).hexdigest()
    with LOCK:
        PLANS[digest]=(time.monotonic(),kind,rows)
        while len(PLANS)>MAX_PLANS:PLANS.popitem(last=False)
    listed=sorted(((path.name,*row) for path,row in rows.items() if path.suffix!='.json'),key=lambda row:-row[2])
    return {'digest':digest,'kind':kind,'count':count,'bytes':size,
            'items':[{'name':name,'id':ident,'bytes':size,'used':used//10**6} for name,ident,size,used in listed[:MAX_LISTED]]}


def remove(app,kind,rows,keep=()):
    """Delete listed files again checked against the allow-list.  Returns the result per reason."""
    present=files(app,kind);busy=busy_proxies(app) if kind in ('proxies','temporary') else set()
    count=size=0;kept=[]
    for path,(ident,length,changed) in rows.items():
        if path not in present:continue
        if ident in busy or ident in keep:kept.append({'name':path.name,'reason':IN_USE});continue
        if present[path]!=(ident,length,changed):kept.append({'name':path.name,'reason':CHANGED});continue
        try:path.unlink()
        except OSError as error:kept.append({'name':path.name,'reason':str(error.strerror or error)[:200]});continue
        count+=path.suffix!='.json';size+=length
    return {'kind':kind,'deleted':count,'bytes':size,'kept':kept[:MAX_LISTED]}


def execute(app,digest):
    """Delete exactly the approved list, once."""
    with LOCK:row=PLANS.pop(digest,None) if type(digest) is str else None
    if row is None or time.monotonic()-row[0]>PLAN_SECONDS:raise ValueError(EXPIRED)
    _,kind,rows=row
    if kind!='waveforms':return remove(app,kind,rows)
    count,size=usage(app,kind)
    with app.audio_wave._LOCK:app.audio_wave._CACHE.clear()
    return {'kind':kind,'deleted':count,'bytes':size,'kept':[]}


def remove_previews(app,keys):
    wanted=set(keys)
    return remove(app,'previews',{path:row for path,row in files(app,'previews').items() if row[0] in wanted})


def enforce(app,kind,keep=()):
    """Delete the least recently used items until the kind fits its limit; ``keep`` stays."""
    limit=settings(app)['limits'].get(kind)
    rows=files(app,kind);total=sum(row[1] for row in rows.values())
    if limit is None or total<=limit:return {'kind':kind,'deleted':0,'bytes':0,'kept':[],'over':0}
    items={}
    for path,row in rows.items():items.setdefault(row[0],{})[path]=row
    oldest=sorted((max(row[2] for row in group.values()),ident) for ident,group in items.items() if ident not in keep)
    chosen={};left=total
    for _,ident in oldest:
        if left<=limit:break
        chosen.update(items[ident]);left-=sum(row[1] for row in items[ident].values())
    return {**remove(app,kind,chosen),'over':max(0,left-limit)}


def sweep(app):
    """Remove the work folders of preview renders that a crash left behind."""
    folder=preview_folder(app)
    for path in folder.glob('cut-export-*'):
        with contextlib.suppress(OSError):
            if path.is_dir() and not path.is_symlink() and time.time()-path.stat().st_mtime>3600:shutil.rmtree(path)


# -- Proxy jobs --------------------------------------------------------------
def cancel_proxy(app,asset_id):
    """A waiting job leaves the queue at once.  A running one finishes: the encoder cannot be
    stopped halfway, the original is only read, and the result can be deleted afterwards."""
    if not app.cleanid(asset_id):raise ValueError(INVALID)
    with app.LOCK:
        row=app.PROXY_TASKS.get(asset_id)
        if row is None:return {'assetId':asset_id,'state':'absent'}
        if row['state']!='queued':return {'assetId':asset_id,'state':'running'}
        cancel_queued_proxies([row],app.PROXY_PENDING,app.PROXY_TASKS)
    return {'assetId':asset_id,'state':'cancelled'}


def queue_view(app):
    with app.LOCK:
        jobs=[{'assetId':row['assetId'],'state':row['state']} for row in app.PROXY_TASKS.values()]
        failures={ident:row.get('error') for ident,row in app.PROXY_FAILURES.items()}
        limit=app.PROXY_QUEUE_LIMIT
    sizes={}
    for path,(ident,size,used) in files(app,'proxies').items():
        if path.name.endswith('.proxy.mp4'):sizes[ident]={'bytes':size,'used':used//10**6}
    return {'jobs':jobs,'failures':failures,'proxies':sizes,'capacity':limit-len(jobs)}


def register(registry):
    app=registry.app

    def ids_of(value):
        if type(value) is not list or len(value)>500 or any(not app.cleanid(i) for i in value):raise ValueError(INVALID)
        return set(value)

    def overview(request):
        current=settings(app)
        return {'kinds':[{'kind':kind,'count':count,'bytes':size,'limit':current['limits'].get(kind)}
                         for kind in KINDS for count,size in (usage(app,kind),)],
                'protected':protected(app),'settings':current,'free':shutil.disk_usage(app.DATA).free}

    def make_plan(request):
        body=request.json(256*1024,keys=('kind',),optional=('ids',))
        return plan(app,body['kind'],body.get('ids'))

    def delete(request):
        return execute(app,request.json(1024,keys=('digest',))['digest'])

    def save_settings(request):
        value=checked_settings(request.json(16*1024))
        app.write_json(settings_path(app),value)
        return value

    def limit(request):
        body=request.json(64*1024,keys=('kind','keep'))
        if body['kind'] not in LIMITED:raise ValueError(INVALID)
        return enforce(app,body['kind'],ids_of(body['keep']))

    def used(request):
        """Remember that these proxies were used, so that the limit removes others first."""
        wanted=ids_of(request.json(64*1024,keys=('assetIds',))['assetIds'])
        for path,row in files(app,'proxies').items():
            if row[0] in wanted:
                with contextlib.suppress(OSError):os.utime(path)
        return {'ok':True}

    registry.get('cache/status',overview)
    registry.post('cache/plan',make_plan)
    registry.post('cache/delete',delete)
    registry.post('cache/settings',save_settings)
    registry.post('cache/enforce',limit)
    registry.post('cache/used',used)
    registry.get('proxies/queue',lambda request:queue_view(app))
    registry.post('proxies/cancel',lambda request:cancel_proxy(app,request.json(1024,keys=('assetId',))['assetId']))
