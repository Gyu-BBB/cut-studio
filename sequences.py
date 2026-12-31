"""Several sequences in one project, and nested sequences rendered to derived media.

The active sequence lives in the ordinary project fields.  ``project['sequences']``
names every sequence in tab order and holds the content of the others.  A nested
sequence is an ordinary clip that carries ``sequenceId``; its picture and sound come
from a derived file.  The ID of that file contains a hash of everything that changes
the picture or the sound, so an edited sequence can never be shown by an old file.
"""
from __future__ import annotations
import contextlib
import hashlib
import json
import os
import re
import shutil
import uuid
from types import SimpleNamespace

KEY='sequences'
FOLDER='sequence-media'
FORMAT='prores4444Alpha'
RENDERER=1                      # raise when the same project would be rendered differently
MAX_SEQUENCES=24
MAX_DEPTH=8
MAX_BODY=2*1024**2+8192
MAX_STORE=30*1024**3
MAX_DURATION=1800
DERIVED=re.compile(r'sequence-[0-9a-f]{40}\Z')
# Fields that belong to the whole project.  Every other field belongs to one sequence.
# trackPaths and sourceMarkers describe media and markerCategories names markers everywhere; masterEffects,
# markers, notes and the export range belong to one timeline.  static/sequences.js SHARED is the same list.
PROJECT_FIELDS=frozenset(('id','name','assets','mediaBin','projectMetadata','subclips','captionStyles',
                          'trackPaths','sourceMarkers','markerCategories',KEY))
# Fields of a sequence that never change its picture or its sound.
SILENT_FIELDS=frozenset(('id','name','assets','markers','exportRange','projectNotes','projectMetadata','mediaBin',
                         'edlExchange','aafTimecode','aafReferenceBinding','binMetadata','binSubclips','subclips',
                         'trackPaths','sourceMarkers','markerCategories',KEY))
SILENT_TRACK=frozenset(('name','locked','syncRipple','editOff','insertTarget'))
INVALID='시퀀스 목록이 올바르지 않아요.'
LIMIT=f'시퀀스는 최대 {MAX_SEQUENCES}개까지 만들 수 있어요.'
CYCLE='시퀀스가 자기 자신을 포함하게 돼요. 순환하는 중첩은 만들 수 없어요.'
DEPTH=f'중첩은 {MAX_DEPTH}단계까지 지원해요.'
EMPTY='중첩한 시퀀스 “{}”에 클립이 없어요. 클립을 추가하거나 중첩 클립을 지우세요.'
DISK='중첩 시퀀스를 렌더할 저장 공간이 부족해요.'
BUSY='다른 렌더 작업이 끝난 뒤 다시 시도하세요.'
PREVIEW='중첩 시퀀스의 미리보기 파일을 만들지 못했어요.'


def shared(field):
    return field in PROJECT_FIELDS or field.startswith('bin')


def strings(value):
    """Every string in a JSON value, including keys."""
    stack=[value]
    while stack:
        item=stack.pop()
        if type(item) is str:yield item
        elif type(item) is dict:stack.extend(item);stack.extend(item.values())
        elif type(item) is list:stack.extend(item)


def sequence_of(clip,known,assets):
    """The nested sequence of a clip.  A detached or copied clip is recognised by its derived asset."""
    for id_ in (clip.get('sequenceId'),assets.get(clip.get('assetId'),{}).get('sequenceId')):
        if id_ in known:return id_
    return None


def check_graph(edges):
    """``edges`` maps a sequence to the sequences it contains.  Refuses cycles and deep nesting."""
    depth={}
    def visit(id_,path):
        if id_ in path:raise ValueError(CYCLE)
        if id_ not in depth:
            if len(path)>=MAX_SEQUENCES:raise ValueError(DEPTH)
            depth[id_]=1+max((visit(child,path|{id_}) for child in sorted(edges.get(id_,()))),default=0)
        return depth[id_]
    for id_ in edges:
        if visit(id_,frozenset())>MAX_DEPTH+1:raise ValueError(DEPTH)


# -- Project fields -----------------------------------------------------------
def clip_field(value,clip,context):
    if not context.app.cleanid(value):raise ValueError(INVALID)
    return value if clip['kind']=='video' or clip.get('audioFromVideo') else None


def stored_content(row,context):
    """Validate one inactive sequence with the ordinary project validator."""
    app,data=context.app,row.get('data')
    if type(data) is not dict or any(shared(k) for k in data):raise ValueError(INVALID)
    used=dict.fromkeys(s for s in strings(data) if s in context.assets)
    request={**data,'id':row['id'],'name':'sequence','assets':[context.assets[i] for i in used]}
    try:child=app.validate(request,allow_clip_groups=True)
    except ValueError:
        # During a package import the media is not in the library yet.
        if all(readable(app,i) for i in used):raise
        child=app.validate(request,allow_clip_groups=True,isolated_assets={i:(context.assets[i],None) for i in used})
    return {k:v for k,v in child.items() if not shared(k)}


def readable(app,id_):
    try:app.read_asset(id_)
    except (OSError,ValueError):return False
    return True


def normalize(raw,context):
    app,result=context.app,context.result
    if type(raw) is not dict or set(raw)!={'active','list'} or type(raw['list']) is not list or not raw['list']:
        raise ValueError(INVALID)
    if len(raw['list'])>MAX_SEQUENCES:raise ValueError(LIMIT)
    rows=[];known=set()
    for row in raw['list']:
        if type(row) is not dict or set(row)-{'id','name','closed','data'} or not app.cleanid(row.get('id')) or row['id'] in known:
            raise ValueError(INVALID)
        known.add(row['id'])
    if raw['active'] not in known:raise ValueError(INVALID)
    clips={}
    for row in raw['list']:
        active=row['id']==raw['active']
        out={'id':row['id'],'name':app.slug(row.get('name'),'시퀀스')}
        if row.get('closed') is True and not active:out['closed']=True
        if active and 'data' in row:raise ValueError(INVALID)
        if not active:out['data']=stored_content(row,context)
        clips[row['id']]=result['clips'] if active else out['data']['clips']
        rows.append(out)
    edges={}
    for id_,items in clips.items():
        edges[id_]=set()
        for clip in items:
            target=sequence_of(clip,known,context.assets)
            if target:clip['sequenceId']=target;edges[id_].add(target)
            else:clip.pop('sequenceId',None)
    check_graph(edges)
    names={row['id']:row['name'] for row in rows}
    for asset in result['assets']:
        if asset.get('sequenceId') in names:asset['name']=names[asset['sequenceId']]
    return {'active':raw['active'],'list':rows}


def remap(project,mapping):
    """Replace asset IDs inside the stored sequences, for relinking and package import."""
    state=project.get(KEY)
    if type(state) is not dict or type(state.get('list')) is not list:return
    def walk(value,field=None):
        if type(value) is dict:
            return {(mapping.get(k,k) if field=='assignments' else k):walk(v,k) for k,v in value.items()}
        if type(value) is list:return [walk(v,field) for v in value]
        if type(value) is str and field not in ('name','text'):return mapping.get(value,value)
        return value
    for row in state['list']:
        if type(row) is dict and type(row.get('data')) is dict:row['data']=walk(row['data'])


# -- Derived media ------------------------------------------------------------
def folder(app):
    return app.DATA/FOLDER


def is_derived(id_):
    return type(id_) is str and DERIVED.match(id_) is not None


def media_root(id_,media,data):
    """Derived files are kept apart from the user's media library."""
    return data/FOLDER if is_derived(id_) else media


def stand_in(asset):
    """Metadata for a derived file that is missing on this computer.

    The project holds everything needed to render it again, so a missing derived
    file is outdated, not lost.  Returns None for ordinary media.
    """
    if type(asset) is not dict or not is_derived(asset.get('id')):return None
    length,width,height=asset.get('duration'),asset.get('width'),asset.get('height')
    if type(length) not in (int,float) or not 0<length<=MAX_DURATION or any(type(v) is not int or not 16<=v<=3840 for v in (width,height)):
        return None
    id_=asset['id'];name=asset.get('name')
    row={'id':id_,'name':name[:80] if type(name) is str else '','type':'video','duration':length,'width':width,'height':height,
         'hasAudio':True,'url':'/media/'+id_,'previewUrl':'/preview/'+id_}
    if type(asset.get('sequenceId')) is str and re.fullmatch(r'[A-Za-z0-9_-]{1,64}',asset['sequenceId']):row['sequenceId']=asset['sequenceId']
    return row


def content_key(child,stamp):
    """Hash of everything in ``child`` that changes its picture or sound."""
    known={a['id'] for a in child['assets']}
    # Track and master effects can name a matte as well.
    used=sorted(known.intersection(strings([child['clips'],child['tracks'],child.get('masterEffects')])))
    unused=known-set(used)
    body={}
    for key,value in child.items():
        if key in SILENT_FIELDS:continue
        if key=='tracks':value=[{k:v for k,v in t.items() if k not in SILENT_TRACK} for t in value]
        elif key.startswith('bin') and type(value) is dict:value={k:v for k,v in value.items() if k not in unused}
        body[key]=value
    raw=json.dumps({'renderer':RENDERER,'body':body,'media':[[i,*stamp(i)] for i in used if not is_derived(i)]},
                   sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def carry_effects(project,before):
    """Source effects of a nested clip follow the clip to its present derived file."""
    moved={old['assetId']:new['assetId'] for old,new in zip(before,project['clips']) if 'assetId' in old}
    if project.get('binEffects'):project['binEffects']={moved.get(k,k):v for k,v in project['binEffects'].items()}


def plan(project,stamp,want=()):
    """Nested sequences needed by ``project``, innermost first.

    Returns ``{sequence ID: item}``.  ``item.asset_id`` names the only derived file
    that shows the present content; ``item.child`` is the project that renders it.
    """
    state=project.get(KEY)
    if not state:return {}
    rows={row['id']:row for row in state['list']}
    assets={a['id']:a for a in project['assets']}
    own={k:v for k,v in project.items() if not shared(k)}
    common={k:v for k,v in project.items() if k=='assets' or shared(k) and k not in SILENT_FIELDS}
    items={}
    def visit(id_,path):
        if id_ in path:raise ValueError(CYCLE)
        if id_ in items:return items[id_]
        data=own if id_==state['active'] else rows[id_]['data']
        clips=[]
        for clip in data['clips']:
            target=sequence_of(clip,rows,assets)
            clips.append({**clip,'assetId':visit(target,path|{id_}).asset_id} if target else clip)
        child={**common,**data,'clips':clips,'id':id_,'name':rows[id_]['name'],'markers':[],'exportRange':{}}
        carry_effects(child,data['clips'])
        key=content_key(child,stamp)
        items[id_]=SimpleNamespace(id=id_,name=rows[id_]['name'],child=child,
            asset_id='sequence-'+hashlib.sha256(f'{id_}\n{key}'.encode()).hexdigest()[:40])
        return items[id_]
    for data in [own,*(row['data'] for row in rows.values() if 'data' in row)]:
        for clip in data['clips']:
            target=sequence_of(clip,rows,assets)
            if target:visit(target,frozenset())
    for id_ in want:
        if id_ not in rows:raise ValueError(INVALID)
        visit(id_,frozenset())
    return items


def plan_for(app,project,want=()):
    def stamp(id_):
        stat=app.read_asset(id_)[1].stat()
        return stat.st_size,stat.st_mtime_ns
    return plan(project,stamp,want)


def record(app,asset_id):
    """The finished derived asset, or None."""
    try:asset,path=app.read_asset(asset_id)
    except (OSError,ValueError):return None
    if not (path.parent/asset.get('previewFilename','')).is_file():return None
    with contextlib.suppress(OSError):os.utime(path)
    return asset


# -- Rendering ----------------------------------------------------------------
class NestedRender:
    """Stands for the FFmpeg process of a job while one of its nested sequences renders."""
    def __init__(self,app,token):self.app,self.token=app,token
    def terminate(self):self.app.cancel_render({'id':self.token})
    kill=terminate
    def poll(self):return 0


class Progress(dict):
    """Task row of one nested render that also moves the progress of its refresh job."""
    def follow(self,job,first,span):
        self.job,self.first,self.span=job,first,span
        return self
    def update(self,*args,**values):
        super().update(*args,**values)
        self.job['percent']=round(self.first+self.span*self.get('percent',0)/100)


def preview_args(app,source,target):
    """A small file Chrome can play.  VP9 keeps the transparency."""
    encoders=app.hardware_diagnostics.build_encoders(app.FFMPEG) or ()
    size=r"scale=w='min(1280,iw)':h='min(1280,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2"
    head=[app.FFMPEG,'-hide_banner','-loglevel','error','-nostdin','-y','-i',str(source),'-map','0:v:0','-map','0:a:0']
    if 'libvpx-vp9' in encoders:
        return head+['-vf',size+',format=yuva420p','-c:v','libvpx-vp9','-deadline','realtime','-cpu-used','8','-row-mt','1',
                     '-b:v','0','-crf','30','-g','15','-c:a','libopus','-b:a','160k','-ac','2','-f','webm',str(target)]
    return head+['-vf',size+',format=yuv420p','-c:v','libx264','-preset','ultrafast','-g','15',
                 '-c:a','aac','-ac','2','-movflags','+faststart','-f','mp4',str(target)]


def render_item(app,item,token,progress=None):
    """Render one nested sequence and publish its derived files."""
    child=item.child
    if not child['clips']:raise ValueError(EMPTY.format(item.name))
    frames=round(app.track_matte.end_time(child)*child['fps'])
    store=folder(app);store.mkdir(parents=True,exist_ok=True)
    # ProRes 4444 with alpha needs about one byte per pixel; keep room for the copy in work.
    if shutil.disk_usage(store).free<2*child['width']*child['height']*frames+512*1024**2:raise ValueError(DISK)
    derived=[record(app,c['assetId']) for c in child['clips'] if is_derived(c.get('assetId'))]
    known={a['id']:a for a in child['assets'] if not is_derived(a['id'])}|{a['id']:app.asset_public(a) for a in derived if a}
    child={**child,'assets':list(known.values()),'name':item.asset_id,'nestedSource':True}
    step=uuid.uuid4().hex
    with app.LOCK:
        job=app.TASKS[token]
        if job['state']=='cancelled':raise InterruptedError
        row=Progress(state='queued',percent=0,renderFormat=FORMAT).follow(job,*progress) if progress else {'state':'queued','percent':0,'renderFormat':FORMAT}
        app.TASKS[step]=row;app.ACTIVE_RENDER[token]=NestedRender(app,step)
        job.update(phase='nestedSequence',sequenceName=item.name)
    try:app.render(child,step,None,FORMAT)
    finally:
        with app.LOCK:
            app.ACTIVE_RENDER.pop(token,None);done=dict(app.TASKS.pop(step))
    if done['state']=='cancelled':raise InterruptedError
    if done['state']!='complete':raise ValueError(f"중첩 시퀀스 “{item.name}”: {done.get('error','렌더하지 못했어요.')}")
    source=app.EXPORTS/done['filename'];stage=store/('.'+step);stage.mkdir()
    try:
        picture=stage/'picture.mov';shutil.move(source,picture)
        small=stage/'preview'
        args=preview_args(app,picture,small)
        if app.run_staged_reader(token,args,app.ORDINARY_RENDER_WALL_SECONDS,False,PREVIEW) is None:raise InterruptedError
        suffix='.webm' if '-f' in args and args[args.index('-f')+1]=='webm' else '.mp4'
        id_=item.asset_id
        asset={'id':id_,'name':app.slug(item.name,'시퀀스'),'type':'video','duration':frames/child['fps'],
               'width':child['width'],'height':child['height'],'hasAudio':True,'url':'/media/'+id_,'filename':id_+'.mov',
               'previewFilename':id_+'-preview'+suffix,'previewUrl':'/preview/'+id_,'sequenceId':item.id}
        if suffix=='.mp4':asset['previewOpaque']=True
        os.replace(picture,store/asset['filename']);os.replace(small,store/asset['previewFilename'])
        app.write_json(store/(id_+'.json'),asset)
        return asset
    finally:
        source.unlink(missing_ok=True);shutil.rmtree(stage,ignore_errors=True)


def ensure(app,items,token,progress=False):
    """Every derived asset of ``items``, rendering the missing ones innermost first."""
    found={id_:record(app,item.asset_id) for id_,item in items.items()}
    missing=[item for id_,item in items.items() if found[id_] is None]
    for n,item in enumerate(missing):
        found[item.id]=render_item(app,item,token,(98*n/len(missing),98/len(missing)) if progress else None)
    if missing:prune(app,{item.asset_id for item in items.values()})
    return found


def prune(app,keep):
    """Bound the derived files.  Every one of them can be rendered again from its project."""
    rows=[]
    for path in folder(app).glob('sequence-*.mov'):
        with contextlib.suppress(OSError):
            stat=path.stat();rows.append((stat.st_mtime,stat.st_size,path))
    total=sum(size for _,size,_ in rows)
    for _,size,path in sorted(rows,key=lambda row:row[0]):
        if total<=MAX_STORE:return
        if path.stem in keep:continue
        for old in (path.with_suffix('.json'),path,path.with_name(path.stem+'-preview.webm'),path.with_name(path.stem+'-preview.mp4')):
            with contextlib.suppress(OSError):old.unlink()
        total-=size


def relink(clips,items,found,known,assets,fps):
    """Point every nested clip at the present derived file and keep it inside that file."""
    out=[]
    for clip in clips:
        target=sequence_of(clip,known,assets)
        if target in items:
            length=round(found[target]['duration']*fps)
            start=min(round(clip['sourceIn']*fps),length-1)
            clip={**clip,'assetId':items[target].asset_id,'sourceIn':start/fps}
            if not any(clip.get(k) for k in ('ratePercent','speedCurve')):
                clip['duration']=min(round(clip['duration']*fps),length-start)/fps
        out.append(clip)
    return out


def register(registry):
    app=registry.app

    def prepare(project,options):
        """An export never uses an outdated nested picture: refresh it first."""
        if options.isolated or not project.get(KEY):return project
        state=project[KEY];rows={row['id']:row for row in state['list']}
        name=f"{project['name']} - {rows[state['active']]['name']}" if len(rows)>1 else project['name']
        project={k:v for k,v in project.items() if k!=KEY}|{'name':name}
        assets={a['id']:a for a in project['assets']}
        needed={sequence_of(c,rows,assets) for c in project['clips']}-{None}
        if not needed:return project
        items=plan_for(app,{**project,KEY:state})
        try:found=ensure(app,{k:v for k,v in items.items() if k in reachable(items,needed)},options.token)
        except InterruptedError:raise ValueError('내보내기를 취소했어요.') from None
        ordinary=[a for a in project['assets'] if not is_derived(a['id'])]
        fresh={**project,'clips':relink(project['clips'],items,found,rows,assets,project['fps']),
               'assets':ordinary+[app.asset_public(found[id_]) for id_ in needed]}
        carry_effects(fresh,project['clips'])
        return fresh

    def reachable(items,start):
        by_asset={item.asset_id:id_ for id_,item in items.items()};out=set();stack=list(start)
        while stack:
            id_=stack.pop()
            if id_ in out:continue
            out.add(id_)
            stack.extend(by_asset[c['assetId']] for c in items[id_].child['clips'] if c.get('assetId') in by_asset)
        return out

    def run(token,items):
        try:
            if not app.update_task(token,state='rendering',percent=0):return
            found=ensure(app,items,token,progress=True)
            app.update_task(token,state='complete',percent=100,
                            sequenceAssets={id_:app.asset_public(asset) for id_,asset in found.items()})
        except InterruptedError:pass
        except Exception as error:app.update_task(token,state='failed',error=str(error)[:1900])

    def refresh(request):
        """Which derived file shows each nested sequence now; renders the missing ones when asked."""
        body=request.json(MAX_BODY,keys=('project',),optional=('want','render'))
        want=body.get('want',[])
        if type(want) is not list or len(want)>MAX_SEQUENCES or any(not app.cleanid(i) for i in want):raise ValueError(INVALID)
        project=app.validate(body['project'],allow_clip_groups=True,allow_subclips=True)
        items=plan_for(app,project,want)
        found={id_:record(app,item.asset_id) for id_,item in items.items()}
        reply={'wanted':{id_:item.asset_id for id_,item in items.items()},
               'assets':{id_:app.asset_public(a) for id_,a in found.items() if a}}
        if body.get('render') is not True or all(found.values()):return reply
        for item in items.values():
            if not item.child['clips']:raise ValueError(EMPTY.format(item.name))
        with app.LOCK:
            if sum(row['state'] in ('queued','rendering') for row in app.TASKS.values())>=2:raise ValueError(BUSY)
            token=uuid.uuid4().hex
            app.TASKS[token]={'state':'queued','percent':0,'renderFormat':'sequence'}
        app.POOL.submit(run,token,items)
        return 202,{**reply,'id':token}

    registry.root_field(KEY,normalize)
    registry.clip_field('sequenceId',clip_field)
    registry.remap_assets(remap)
    registry.prepare(prepare,order=10)
    # The programme limiter raises its output by 1/.97.  Undo that inside a nested file, so
    # that its sound passes through the limiter of the outer sequence unchanged.
    registry.audio_tail(lambda project:'volume=.97' if project.get('nestedSource') else None,order=900)
    registry.in_use(lambda project:'중첩 시퀀스' if any(c.get('sequenceId') for c in project['clips']) else None)
    registry.post('sequences/refresh',refresh)
