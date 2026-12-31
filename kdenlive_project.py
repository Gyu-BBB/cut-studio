"""Kdenlive project exchange: routes, media matching and the hand-over to the project validator.

Export reads registered media paths and returns the file as text.  Import never opens a path
found in the file: a source is matched to registered media by path, content hash or name, or
chosen by the user.  Nothing is saved here; the browser saves the returned new projects.
"""
from __future__ import annotations
import hashlib
import json
import math
import re
import uuid

import effect_catalog
import kdenlive_read
import kdenlive_write
import nested_project_store
from kdenlive_format import MAX_XML,Losses

MAX_REQUEST=2*MAX_XML+256*1024      # JSON escapes quotes and line breaks of the document.
MAX_SEQUENCES=24
MAX_LIBRARY=3000
CONFIRM='빠지거나 바뀌는 항목을 확인한 뒤 다시 시도하세요. 목록이 달라졌을 수 있어요.'


def digest(rows):
    return hashlib.sha256(json.dumps(rows,ensure_ascii=False,sort_keys=True).encode()).hexdigest()


def file_hash(path):
    """Kdenlive's own media fingerprint: MD5 of a small file, or of its first and last megabyte."""
    with open(path,'rb') as source:
        size=source.seek(0,2);source.seek(0)
        if size<=2_000_000:data=source.read()
        else:
            data=source.read(1_000_000);source.seek(size-1_000_000);data+=source.read(1_000_000)
    return hashlib.md5(data,usedforsecurity=False).hexdigest(),size


# -- Export -----------------------------------------------------------------
def load_project(app,value):
    ident=app.cleanid(value)
    if not ident:raise ValueError('잘못된 프로젝트 ID예요.')
    try:raw=nested_project_store.reject(app.load(app.PROJECTS/(ident+'.cutstudio.json')))
    except FileNotFoundError:raise ValueError('함께 넣을 프로젝트를 찾지 못했어요.') from None
    return app.validate(raw,allow_clip_groups=True,allow_subclips=True)


def timelines(project):
    """The open timeline, then the other sequences stored in the project field ``sequences``.

    A clip that shows another sequence gets ``nested``, so its rendered stand-in is not used.
    """
    state=project.get('sequences')
    if not state:return [project]
    rows={row['id']:row for row in state['list']};active=state['active'];out=[]
    for ident in [active,*(i for i in rows if i!=active)]:
        own={k:v for k,v in project.items() if k!='sequences'} if ident==active else {**rows[ident]['data'],'assets':[]}
        clips=[{**{k:v for k,v in c.items() if k!='sequenceId'},'nested':f'{project["id"]}:{c["sequenceId"]}'}
               if c.get('sequenceId') in rows else c for c in own['clips']]
        out.append({**own,'id':f'{project["id"]}:{ident}','name':rows[ident]['name'],'clips':clips})
    return out


def gather(app,request):
    """The file name and every timeline to write, the open one first."""
    others=request.get('others',[]);full=f'한 파일에는 시퀀스를 {MAX_SEQUENCES}개까지 넣을 수 있어요.'
    if type(others) is not list or len(others)>=MAX_SEQUENCES or len(set(map(str,others)))!=len(others):raise ValueError(full)
    current=app.validate(request['project'],allow_clip_groups=True,allow_subclips=True);rows=timelines(current)
    for value in others:
        project=load_project(app,value)
        if project['id']==current['id']:raise ValueError('현재 프로젝트는 이미 들어 있어요.')
        rows+=timelines(project)
    if len(rows)>MAX_SEQUENCES:raise ValueError(full)
    shape=lambda row:(row['width'],row['height'],row['fps'])
    for row in rows:
        if shape(row)!=shape(rows[0]):
            raise ValueError(f'‘{row["name"]}’은 화면 크기나 프레임 속도가 달라 한 Kdenlive 파일에 넣을 수 없어요.')
    return current['name'],rows


def write(registry,request):
    app=registry.app;name,projects=gather(app,request)
    used={c['assetId'] for p in projects for c in p['clips'] if c.get('assetId') and not c.get('nested')};sources={}
    for row in {a['id']:a for p in projects for a in p['assets']}.values():
        if row.get('sequenceId') and row['id'] not in used:continue      # A rendered stand-in for a nested sequence.
        asset,path=app.read_asset(row['id'])
        stamp,size=file_hash(path) if row['id'] in used else ('',0)
        sources[row['id']]={'path':str(path),'name':asset['name'],'type':asset['type'],'duration':asset['duration'],
                            'hasAudio':asset['hasAudio'],'hash':stamp,'size':size}
    names={**{kind:row[1] for kind,row in effect_catalog.VIDEO.items()},**{kind:spec.label for kind,spec in registry.effects.items()}}
    xml,losses,captions=kdenlive_write.export(projects,sources,str(app.MEDIA),names)
    named={*names.values(),*(label[0] for _,label in losses.rows if label)}
    for project in projects:
        for label in registry.used(project):
            if label not in named:losses.add('root',project['name'],label=(label,label))
    rows=losses.report()
    return xml,{'losses':rows,'digest':digest(rows),'name':name,
        'sequences':[{'name':p['name'],'tracks':len(p['tracks']),'clips':len(p['clips']),'markers':len(p['markers'])} for p in projects]},captions


# -- Import -----------------------------------------------------------------
def library(app):
    rows=[]
    for index,path in enumerate(sorted(app.MEDIA.glob('*.json'))):
        if index>=MAX_LIBRARY:break
        try:
            asset,file=app.read_asset(path.stem)
            rows.append((asset,file,file.stat().st_size))
        except (OSError,ValueError,KeyError,TypeError):continue
    return rows


def fits(source,asset):
    return asset['type']=='image' if source['kind']=='image' else asset['type'] in ('video','audio')


def match(app,document,rows):
    """``{source key: (asset id, how)}`` for every source that one registered file clearly fits."""
    plain=lambda path:str(path).replace('\\','/')
    paths={plain(file):asset for asset,file,_ in rows};hashes={};found={}
    for source in document.sources.values():
        asset=paths.get(plain(source['path']))
        if asset and fits(source,asset):found[source['key']]=(asset['id'],'path');continue
        if source['hash'] and source['size']:
            for asset,file,size in rows:
                if size!=source['size'] or not fits(source,asset):continue
                try:stamp=hashes.get(asset['id']) or file_hash(file)[0]
                except OSError:continue
                hashes[asset['id']]=stamp
                if stamp==source['hash']:found[source['key']]=(asset['id'],'content');break
        if source['key'] in found:continue
        names={app.slug(source['name']),app.slug(source['file'])}
        same=[asset for asset,_,_ in rows if fits(source,asset) and asset['name'] in names
              and (asset['type']=='image' or not source['frames'] or abs(math.floor(asset['duration']*document.fps+1e-6)-source['frames'])<=2)]
        if len(same)==1:found[source['key']]=(same[0]['id'],'name')
    return found


def stand_in(document,source):
    """Lets the report be complete before every source is connected."""
    return {'id':source['key'],'type':'image' if source['kind']=='image' else 'video','width':document.width,'height':document.height,
            'duration':86400,'hasAudio':True,'name':source['name']}


def chosen(document,request):
    wanted=request.get('sequences')
    if wanted is None:return document.sequences[:MAX_SEQUENCES]
    if type(wanted) is not list or not all(type(v) is str for v in wanted):raise ValueError('가져올 시퀀스를 다시 선택하세요.')
    rows=[row for row in document.sequences if row['id'] in wanted]
    if not rows or len(rows)>MAX_SEQUENCES or len(rows)!=len(set(wanted)):raise ValueError('가져올 시퀀스를 다시 선택하세요.')
    return rows


def title(sequence,stem):
    name=sequence['name']
    return f'{stem} · {name}' if stem and re.fullmatch(r'(?:Sequence|시퀀스)(?: \d+)?',name) else name


def nested_assets(document,sequences):
    """One stand-in asset per sequence, for projects that hold several sequences.

    The sequences module renders the real file; until then it knows a stand-in by its ID.
    """
    out={}
    for row in sequences:
        if row['frames']<1:continue
        ident='sequence-'+hashlib.sha1(uuid.uuid4().bytes,usedforsecurity=False).hexdigest()
        out[row['id']]={'id':ident,'name':row['name'],'type':'video','duration':row['frames']/document.fps,'width':document.width,'height':document.height,
                        'hasAudio':True,'url':'/media/'+ident,'previewUrl':'/preview/'+ident,'sequenceId':uuid.uuid4().hex[:20]}
    return out


def combine(projects,sequences,nested,name):
    """One project that holds every timeline; the first one is open."""
    rows=[]
    for index,(sequence,project) in enumerate(zip(sequences,projects)):
        ident=nested[sequence['id']]['sequenceId'] if sequence['id'] in nested else uuid.uuid4().hex[:20]
        rows.append({'id':ident,'name':sequence['name'],
                     **({'data':{k:v for k,v in project.items() if k not in ('id','name','assets')}} if index else {})})
    assets=list({a['id']:a for project in projects for a in project['assets']}.values())
    return {**projects[0],'name':name,'assets':assets,'sequences':{'active':rows[0]['id'],'list':rows}}


def convert(app,document,sequences,mapping,stem,*,strict,together=False):
    """Build every chosen sequence; returns the projects, the report and unconnected sources.

    With ``together`` the sequences share one project and may contain each other.
    """
    losses=Losses();projects=[];missing={};connected={};nested=nested_assets(document,sequences) if together else {}
    for source in document.sources.values():
        value=mapping.get(source['key'])
        if value is None:
            if not source['used']:losses.add('unused',source['name'])
            continue
        asset,_=app.read_asset(value)
        if not fits(source,asset):raise ValueError(f'‘{source["name"]}’에 종류가 다른 미디어가 연결됐어요.')
        connected[source['key']]=asset
    for index,sequence in enumerate(sequences):
        rows=[row for track in sequence['tracks'] for row in track['rows']]
        assets={row['ref']:nested[row['ref']] for row in rows if row['type']=='nested' and row['ref'] in nested}
        for key in dict.fromkeys(row['source'] for row in rows if row['type']=='file'):
            source=document.by_key(key)
            if key not in connected:missing[key]=source['name']
            assets[key]=connected.get(key) or stand_in(document,source)
        if index==0:
            for key,asset in connected.items():
                if not document.by_key(key)['used']:assets[key]=asset
        losses.merge(sequence['losses'])
        projects.append(kdenlive_read.Builder(document,sequence,assets,losses,lambda:uuid.uuid4().hex[:20]).project(title(sequence,stem),uuid.uuid4().hex))
    losses.merge(document.losses)
    if missing and strict:raise ValueError('연결하지 않은 미디어가 있어요: '+', '.join(list(missing.values())[:4]))
    if together and len(projects)>1:projects=[combine(projects,sequences,nested,stem or sequences[0]['name'])]
    return projects,losses.report(),list(missing)


def same(left,right):
    if type(left) in (int,float) and type(right) in (int,float):return abs(left-right)<1e-5
    if type(left) is dict and type(right) is dict:return all(same(value,right.get(key)) for key,value in left.items())
    if type(left) is list and type(right) is list:return len(left)==len(right) and all(map(same,left,right))
    return left==right


def contents(project):
    """The open timeline and the stored ones."""
    return [project]+[row['data'] for row in (project.get('sequences') or {'list':[]})['list'] if 'data' in row]


def accept(app,project):
    """Run the ordinary validator and make sure it kept every clip exactly as it was read."""
    checked=app.validate(project)
    for before,after in zip(contents(project),contents(checked),strict=True):
        clips={c['id']:c for c in after['clips']}
        for clip in before['clips']:
            for key,value in clip.items():
                if not same(value,clips.get(clip['id'],{}).get(key)):
                    raise ValueError(f'‘{project["name"]}’의 {clip["start"]:.2f}초 클립을 그대로 옮길 수 없어요 ({key}).')
    return checked


def read(app,request):
    source=request['xml'];stem=request.get('name','')
    if type(source) is not str or type(stem) is not str:raise ValueError('요청 형식이 올바르지 않아요.')
    return kdenlive_read.Document(source),app.slug(stem.rsplit('.',1)[0],'')[:60] if stem else ''


def mapping_of(document,request):
    value=request.get('mapping')
    keys={source['key'] for source in document.sources.values()}
    if type(value) is not dict or not set(value)<=keys or not all(type(v) is str for v in value.values()):
        raise ValueError('미디어 연결 정보가 올바르지 않아요.')
    return {key:asset_id for key,asset_id in value.items() if asset_id}


def register(registry):
    app=registry.app
    # With the project field ``sequences`` one project can hold the whole file.
    together=lambda:'sequences' in registry.root

    def plan(request):
        return write(registry,request.json(2*1024*1024,keys=('project','others')))[1]

    def export(request):
        body=request.json(2*1024*1024,keys=('project','others','accept'))
        xml,report,captions=write(registry,body)
        if report['losses'] and body['accept']!=report['digest']:raise ValueError(CONFIRM)
        return {'xml':xml,'captions':captions,**report}

    def inspect(request):
        body=request.json(MAX_REQUEST,keys=('xml','name'),optional=('mapping','sequences'))
        document,stem=read(app,body);sequences=chosen(document,body);rows=library(app)
        found=match(app,document,rows)
        # The user's choices win over automatic matches; an empty choice disconnects a source.
        own=body.get('mapping') or {}
        mapping={**{key:value[0] for key,value in found.items() if key not in own},**mapping_of(document,{'mapping':own})}
        _,losses,missing=convert(app,document,sequences,mapping,stem,strict=False,together=together())
        return {'width':document.width,'height':document.height,'fps':document.fps,'losses':losses,'digest':digest(losses),'missing':missing,'together':together(),
            'version':app.slug(document.settings.get('kdenlive:docproperties.kdenliveversion',''),''),
            'sequences':[{'id':s['id'],'name':s['name'],'tracks':len(s['tracks']),'clips':s['clips'],'markers':len(s['markers']),
                          'seconds':s['frames']/document.fps} for s in document.sequences],
            'sources':[{'key':s['key'],'name':s['name'],'file':s['file'],'kind':s['kind'],'used':s['used'],
                        'assetId':mapping.get(s['key']),'how':found.get(s['key'],(None,None))[1] if mapping.get(s['key'])==found.get(s['key'],(None,))[0] else 'chosen'}
                       for s in document.sources.values()],
            'library':[{'id':a['id'],'name':a['name'],'type':a['type'],'duration':a['duration']} for a,_,_ in sorted(rows,key=lambda r:r[0]['name'])]}

    def bring(request):
        body=request.json(MAX_REQUEST,keys=('xml','name','mapping','sequences','accept'))
        document,stem=read(app,body);sequences=chosen(document,body);mapping=mapping_of(document,body)
        projects,losses,_=convert(app,document,sequences,mapping,stem,strict=True,together=together())
        if losses and body['accept']!=digest(losses):raise ValueError(CONFIRM)
        return {'projects':[accept(app,project) for project in projects]}

    registry.post('kdenlive/plan',plan)
    registry.post('kdenlive/export',export)
    registry.post('kdenlive/inspect',inspect)
    registry.post('kdenlive/import',bring)
