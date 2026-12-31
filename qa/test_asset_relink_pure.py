"""Relinking and movable project folders with a small stand-in for the server: no FFmpeg, no HTTP."""
import copy
import io
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import asset_references as refs
import asset_relink
import media_index
import project_folder
import project_package
import studio_features

temp=tempfile.TemporaryDirectory();T=Path(temp.name).resolve()
DATA,MEDIA,PROJECTS,WORK=(T/n for n in ('data','data/media','data/projects','work'))
for folder in (MEDIA,PROJECTS,WORK):folder.mkdir(parents=True)


def refused(fn,part):
    try:fn()
    except ValueError as error:assert part in str(error),str(error)
    else:raise AssertionError(f'not refused: {part}')


# -- Stand-in server.  A "media file" is a line of JSON facts followed by filling. --
def source(path,filling=b'',**facts):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(json.dumps({'type':'video','duration':4.0,'width':1920,'height':1080,'hasAudio':True,**facts}).encode()+b'\n'+filling)
    return path
def write_json(path,value):
    path.parent.mkdir(exist_ok=True);part=path.with_name(path.name+'.part')
    part.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8');os.replace(part,path)
def load(path):return json.loads(path.read_text(encoding='utf-8'))
def read_asset(asset_id):
    row=load(MEDIA/(asset_id+'.json'));path=MEDIA/row['filename']
    if not path.is_file():raise FileNotFoundError(path)
    return row,path
def asset_public(row):return {k:v for k,v in row.items() if k!='filename'}
def store_media(path,asset_id,name,source_ext=None):
    extension=source_ext or Path(name).suffix.lower()
    row={'id':asset_id,'name':name,**json.loads(path.read_bytes().split(b'\n')[0]),'url':'/media/'+asset_id,'filename':asset_id+extension}
    shutil.copy(path,MEDIA/row['filename']);write_json(MEDIA/(asset_id+'.json'),row)
    return asset_public(row)
def validate(raw,isolated_assets=None,**_):
    project=copy.deepcopy(raw);known=isolated_assets or {}
    project['assets']=[known[a['id']][0] if a['id'] in known else asset_public(read_asset(a['id'])[0]) for a in raw['assets']]
    ids={a['id'] for a in project['assets']}
    if any(c['assetId'] not in ids for c in project['clips']):raise ValueError('clip')
    return project
def inspect_project(project):
    missing=[a for a in project['assets'] if media_index.state_of(app,a['id'])[0]=='missing']
    return {'missing':missing,'issues':[]}
app=SimpleNamespace(DATA=DATA,MEDIA=MEDIA,PROJECTS=PROJECTS,SAFE_EXT={'.mp4','.png'},IMG_EXT={'.png'},AUD_EXT=set(),MAX_FILE=4*1024**3,
  cleanid=lambda v:v if isinstance(v,str) and re.fullmatch(r'[A-Za-z0-9_-]{1,80}',v) else None,slug=lambda v,fallback='x':str(v)[:80] or fallback,
  load=load,write_json=write_json,read_asset=read_asset,asset_public=asset_public,store_media=store_media,validate=validate,inspect_project=inspect_project,
  project_for_relink=lambda i:load(PROJECTS/(i+'.cutstudio.json')),read_relink_asset_metadata=lambda i:load(MEDIA/(i+'.json')) if (MEDIA/(i+'.json')).exists() else None)
registry=SimpleNamespace(app=app,effects={},apply_remap=lambda p,m:p)
def call(fn,**value):
    result=fn(SimpleNamespace(app=app,json=lambda limit,keys=(),optional=():value))
    return result[1] if type(result) is tuple else result
relink=lambda **v:call(lambda r:asset_relink.relink_saved(registry,r),**v)
open_folder=lambda **v:call(lambda r:project_folder.open_folder(registry,r),**v)

# -- Digest: the same values as in qa/test_relink_review_pure.cjs --
pattern=bytes((i*31+7)&255 for i in range(256));data=lambda n:(pattern*(n//256+1))[:n]
assert media_index.quick_digest(io.BytesIO(data(1000)),1000)=='c24cbbb37a4586faf06c46ef767c22f8a9850365a6a087cfff571933d5a5aebb'
assert media_index.quick_digest(io.BytesIO(data(3500000)),3500000)=='ad912167e309ac718f88dc681e92f7a23db6985f06da88d8d433ddf9ebc6e975'

# -- 10 sources; "clip.mp4" is the name of two of them --
names=['clip.mp4','clip.mp4',*(f'{n}.mp4' for n in 'cdefghi'),'logo.png'];ids=[f'{i:032x}' for i in range(10)];assets=[]
for i,name in enumerate(names):
    file=source(T/'originals'/str(i)/name,bytes([i])*200,**({'type':'image','width':64,'height':48,'duration':5.0,'hasAudio':False} if name.endswith('png') else {}))
    assets.append(store_media(file,ids[i],name));media_index.record(app,ids[i])
project={'version':1,'id':'p1','name':'Ten','width':1920,'height':1080,'fps':25,'assets':assets,'tracks':[{'id':'v','name':'V','type':'visual'}],
  'clips':[{'id':'a','assetId':ids[0],'kind':'video','trackId':'v','start':0,'duration':2,'sourceIn':.4,'effects':[{'type':'blur'}]},
           {'id':'b','assetId':ids[1],'kind':'video','trackId':'v','start':2,'duration':1,'sourceIn':3},{'id':'c','assetId':ids[9],'kind':'image','trackId':'v','start':3,'duration':2,'sourceIn':0}],
  'mediaBin':{'folders':[{'id':'f','name':'F'}],'assignments':{ids[0]:'f',ids[5]:'f'}},
  'mattes':[{'assetId':ids[2]}],'sequences':[{'id':'s','name':ids[8],'clips':[{'assetId':ids[3],'sourceIn':1,'duration':2.4}]}],'binEffects':{ids[4]:[{'lutAsset':ids[5]}]}}
write_json(PROJECTS/'p1.cutstudio.json',project);saved=(PROJECTS/'p1.cutstudio.json').read_bytes()

# -- References: features count, the bin, free text and source-effect keys do not --
assert refs.used_assets(project)==[ids[i] for i in (0,1,2,3,5,9)]
assert abs(refs.needed_seconds(project,ids[3])-3.4)<1e-9 and refs.needed_seconds(project,ids[7])==0
moved=refs.remap_project(registry,project,{ids[8]:'n',ids[0]:'m'})
assert moved['sequences'][0]['name']==ids[8] and moved['clips'][0]['assetId']=='m' and moved['mediaBin']['assignments']=={'m':'f',ids[5]:'f'}

# -- Three files are missing; only correct files may be linked --
for i in (0,1,9):next(p for p in MEDIA.glob(ids[i]+'.*') if p.suffix!='.json').unlink()
good={i:store_media(T/'originals'/str(i)/names[i],uuid.uuid4().hex,'found '+names[i]) for i in (0,1,9)}
wrong={'long':dict(duration=9.0),'small':dict(width=1280,height=720),'silent':dict(hasAudio=False),'still':dict(type='image')}
for (label,facts),text in zip(wrong.items(),('길이','크기','오디오','유형')):
    bad=store_media(source(T/(label+'.mp4'),**facts),uuid.uuid4().hex,'clip.mp4')
    refused(lambda:relink(id='p1',mapping={ids[0]:bad['id'],ids[1]:good[1]['id']}),text)
refused(lambda:relink(id='p1',mapping={}),'승인');refused(lambda:relink(id='p1',mapping={ids[4]:good[0]['id']}),'승인')
assert [p.name for p in PROJECTS.iterdir()]==['p1.cutstudio.json']
mapping={ids[i]:good[i]['id'] for i in (0,1,9)};linked=relink(id='p1',mapping=mapping)
same=lambda p,m:json.loads(json.dumps(p['clips']))==[{**c,'assetId':m.get(c['assetId'],c['assetId'])} for c in project['clips']]
assert linked['project']['id']!='p1' and same(linked['project'],mapping) and not linked['remaining']
# A skipped file: the linked part is kept as its own project, and the rest can follow later.
first={ids[0]:mapping[ids[0]]};partial=relink(id='p1',mapping=first)
assert partial['project'] is None and {r['id'] for r in partial['remaining']}=={ids[1],ids[9]} and same(load(PROJECTS/(partial['saved']['id']+'.cutstudio.json')),first)
assert same(relink(id=partial['saved']['id'],mapping={k:v for k,v in mapping.items() if k!=ids[0]})['project'],mapping)
assert (PROJECTS/'p1.cutstudio.json').read_bytes()==saved

# -- A library file that changed after its import --
target=MEDIA/(ids[4]+'.mp4');source(target,b'new',duration=6.0)
assert [r['state'] for r in call(asset_relink.status,assetIds=[ids[0],ids[4],ids[5]])['assets']]==['missing','changed','ok']
fresh=call(asset_relink.reload,assetId=ids[4]);assert fresh['asset']['id']!=ids[4] and fresh['asset']['duration']==6.0
assert call(asset_relink.reload,assetId=ids[5])=={'state':'ok','asset':None}

# -- A project folder with relative paths survives a move --
whole=linked['project'];refused(lambda:project_folder.require(app),'먼저')
for bad in ('relative',str(DATA),str(MEDIA),str(Path(T.anchor)),str(T/'none')):refused(lambda:project_folder.choose(app,bad),'작업 폴더')
project_folder.choose(app,str(WORK));made=call(project_folder.save_folder,project=whole,scope='all')
document=load(WORK/made['folder']/'project.cutstudio.json');text=json.dumps(document,ensure_ascii=False)
assert made['verified']==10 and all(not Path(r['file']).is_absolute() for r in document['media']) and str(T) not in text
used=call(project_folder.save_folder,project=whole,scope='used');assert used['omitted']==4 and used['bytes']<made['bytes'] and used['folder']!=made['folder']
new=T/'another disk'/'moved';new.parent.mkdir();shutil.move(WORK,new);refused(lambda:open_folder(folder=made['folder']),'옮겼다면')
project_folder.choose(app,str(new));base=new/made['folder'];shutil.rmtree(DATA/'media-index')
opened=open_folder(folder=made['folder'])['project']
plain=lambda p:[{k:v for k,v in c.items() if k!='assetId'} for c in p['clips']]
assert plain(opened)==plain(whole) and opened['id']!=whole['id'] and len(opened['assets'])==10
# Moved or renamed inside the folder: found by content.  Really missing: listed, nothing imported.
first=base/document['media'][0]['file'];first.rename(base/'renamed.mp4');assert open_folder(folder=made['folder'])['project']
(base/'renamed.mp4').write_bytes(b'other');count=len(list(MEDIA.iterdir()));answer=open_folder(folder=made['folder'])
assert answer['project'] is None and [m['id'] for m in answer['missing']]==[whole['assets'][0]['id']] and len(list(MEDIA.iterdir()))==count
assert project_folder.list_folders(new)[0]['missing']==[whole['assets'][0]['name']]
assert open_folder(folder=made['folder'],mapping={whole['assets'][0]['id']:good[0]['id']})['project']
count=len(list(MEDIA.iterdir()))
def broken(change):
    d=copy.deepcopy(document);change(d);write_json(base/'project.cutstudio.json',d)
for bad in ('../../../originals/2/c.mp4','/etc/hosts','C:/x.mp4','media/../../x.mp4','media\\x.mp4','','media//x.mp4'):
    broken(lambda d:d['media'][2].update(file=bad));refused(lambda:open_folder(folder=made['folder']),'밖')
    assert project_folder.list_folders(new)[0]['error']
for change in (lambda d:d.update(version=2),lambda d:d['media'].pop(),lambda d:d['media'][0].update(extra=1),lambda d:d['media'][0].update(bytes=0)):
    broken(change);refused(lambda:open_folder(folder=made['folder']),'손상')
for bad in ('..','a/b','','/etc'):refused(lambda:open_folder(folder=bad),'밖')
# Links: a real one where the system allows it, otherwise one that only looks like a link.
broken(lambda d:d['media'][2].update(file='media/link.mp4'));link=base/'media/link.mp4'
try:link.symlink_to(T/'originals'/'2'/'c.mp4')
except OSError:
    link.write_bytes(b'x');lstat=os.lstat
    os.lstat=lambda p,**k:os.stat_result((0o120777,*lstat(p,**k)[1:])) if Path(p)==link else lstat(p,**k)
refused(lambda:open_folder(folder=made['folder']),'링크');refused(lambda:project_folder.inside(new,made['folder']+'/media/link.mp4'),'링크')
assert len(list(MEDIA.iterdir()))==count

# -- Fingerprints are recorded in the background, one after the other --
for path in (DATA/'media-index').glob('*.json'):path.unlink()
threading.Thread(target=asset_relink.record_waiting,daemon=True).start()
assert call(asset_relink.remember,assetIds=[ids[5],ids[6],ids[0]])['queued']==3
end=time.monotonic()+10
while asset_relink._queued and time.monotonic()<end:time.sleep(.01)
assert media_index.recorded(app,ids[5])['size'] and media_index.recorded(app,ids[6]) and media_index.recorded(app,ids[0]) is None and not asset_relink._queued

# -- Package: what was left out is named, and altered copies are found --
rows=[{**{k:a[k] for k in ('id','name','type','duration','width','height','hasAudio')},'bytes':9} for a in whole['assets'][-2:]]
assert project_package.omitted_rows(rows)==rows
for bad in ([{**rows[0],'file':'x'}],[rows[0],rows[0]],[{**rows[0],'bytes':-1}]):refused(lambda:project_package.omitted_rows(bad),'')
temp.cleanup()
print('PASS asset relink, references and project folders')
