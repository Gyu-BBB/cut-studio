"""Version history: five saves, restore as a copy, retention, deduplication, damage and recovery-copy expiry."""
import hashlib
import json
import os
import re
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import project_versions as V


def write_json(path,payload,*,sync_before_publish=False):
    path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def make_app(root):
    data=Path(root)
    app=SimpleNamespace(DATA=data,PROJECTS=data/'projects',RECOVERY=data/'recovery',DRAFT_LOCK=threading.Lock(),write_json=write_json,
        load=lambda p:json.loads(p.read_text('utf-8')),slug=lambda s:re.sub(r'[\x00-\x1f\x7f/\\:]','_',str(s).strip()[:80]))
    app.draft_meta=lambda p:{'id':p.stem,'name':app.load(p)['project']['name'],'updated':p.stat().st_mtime}
    for d in (app.PROJECTS,app.RECOVERY):d.mkdir(parents=True)
    return app


def project(clips,version=1,**more):
    rows=[{'id':f'c{i}','trackId':'v1','kind':'text','text':f'제목 {i}','start':i*2,'duration':2,'effects':[{'type':'blur'}]} for i in range(clips)]
    return {'version':version,'id':'p-1','name':'편집','width':1920,'height':1080,'fps':30,
            'tracks':[{'id':'v1','name':'영상 1','type':'visual'}],'assets':[],'clips':rows,'markers':[],**more}


def refused(fn,text):
    try:fn()
    except ValueError as error:assert text in str(error),error
    else:raise AssertionError('expected a refusal: '+text)


class Request:
    def __init__(self,app,body=None,**query):self.app,self.value,self.query=app,body,query
    def arg(self,name,default=None):return self.query.get(name,default)
    def json(self,limit,*,keys=None,optional=()):
        assert set(keys)<=set(self.value)<=set(keys)|set(optional);return self.value


digest=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
with tempfile.TemporaryDirectory() as root:
    app=make_app(root);path=app.PROJECTS/'p-1.cutstudio.json'
    for version,extra in ((1,{}),(2,{'clipGroups':[]}),(3,{'subclips':[]})):
        for n in range(1,6):
            saved=project(n,version,**extra);write_json(path,saved);V.record(app,saved,saved=version*100+n)
    rows=V.read_rows(app.DATA/'versions'/'p-1','p-1');assert len(rows)==15
    third=rows[2];assert third['summary']=={'clips':3,'tracks':1,'fps':30,'frames':180,'effects':3,'markers':0,'assets':0}
    assert third['change']=={'added':1,'removed':0,'changed':0,'tracks':0,'frames':60,'effects':1,'markers':0,'settings':[],'total':1}
    assert rows[0]['change'] is None and rows[5]['change']['settings']==['clipGroups','version'] and rows[5]['change']['removed']==4
    # Restoring the third of five saves writes a new file and changes nothing else.
    kept={p:digest(p) for p in (app.DATA/'versions'/'p-1').iterdir()};current=digest(path)
    made=V.restore(app,'p-1',third['id'],'편집 (버전 3)');copy=app.PROJECTS/(made['id']+'.cutstudio.json')
    assert copy.is_file() and made['id']!='p-1' and digest(path)==current and kept=={p:digest(p) for p in (app.DATA/'versions'/'p-1').iterdir()}
    assert {**app.load(copy),'id':'p-1','name':'편집'}==project(3)
    for index,version in ((7,2),(12,3)):assert app.load(app.PROJECTS/(V.restore(app,'p-1',rows[index]['id'],'x')['id']+'.cutstudio.json'))['version']==version
    refused(lambda:V.restore(app,'p-1','0'*32,'x'),V.GONE);refused(lambda:V.folder(app,'../x'),V.BAD);refused(lambda:V.content(app,'p-1','../x'),V.BAD)
    # The same content is stored once; saving it twice in a row is one row.
    last=V.record(app,project(5,3,subclips=[]),saved=900)
    assert len(last)==15 and last[-1]['saved']==305 and last[-1]['last']==900
    again=V.record(app,project(1),saved=901);assert len(again)==16 and again[-1]['hash']==rows[0]['hash']
    assert len(list((app.DATA/'versions'/'p-1').glob('*.gz')))==15
    # Deleting one version keeps shared content and compares the next save with its new neighbour.
    left=V.remove(app,'p-1',rows[1]['id']);assert len(left)==15 and left[1]['id']==third['id'] and left[1]['change']['added']==2
    V.remove(app,'p-1',rows[0]['id']);assert V.content(app,'p-1',again[-1]['id'])[1]==project(1)
    # A lost list is rebuilt from the contents; damaged content is refused, not returned.
    where=app.DATA/'versions'/'p-1';(where/'index.json').write_text('{',encoding='utf-8')
    rebuilt=V.read_rows(where,'p-1');assert len(rebuilt)==14 and all(V._row_ok(r) for r in rebuilt)
    broken=where/(rebuilt[0]['hash']+V.SUFFIX);broken.write_bytes(b'damaged');refused(lambda:V.load_content(where,rebuilt[0]['hash']),V.DAMAGED)

    # Retention: at most KEEP saves and MAX_BYTES, never fewer than the newest MINIMUM.
    row=lambda i,size:{'hash':str(i),'bytes':size}
    assert V.MINIMUM>=20 and V.surplus([row(i,1) for i in range(61)])==1 and V.surplus([row(i,1) for i in range(60)])==0
    assert V.surplus([row(i,8*1024**2) for i in range(30)])==10,'the size limit never removes the newest twenty'
    assert V.surplus([row(i,2*1024**2) for i in range(40)])==8 and V.surplus([row(0,8*1024**2)]*40)==0
    many=make_app(Path(root)/'many')
    for n in range(65):V.record(many,project(1,name=f'이름 {n}'),saved=n)
    kept=V.read_rows(many.DATA/'versions'/'p-1','p-1');assert len(kept)==60 and kept[0]['name']=='이름 5' and kept[0]['change'] is None
    assert len(list((many.DATA/'versions'/'p-1').glob('*.gz')))==60 and not [p for p in (many.DATA/'versions'/'p-1').iterdir() if p.name.startswith('.')]

    # A project saved before the history existed keeps its file as the first version.
    old=make_app(Path(root)/'old');write_json(old.PROJECTS/'p-1.cutstudio.json',project(2))
    assert V.post_adopt(Request(old,{'project':'p-1'}))['saved']>0 and V.post_adopt(Request(old,{'project':'p-1'}))['saved']>0
    V.record(old,project(3));listed=V.get_list(Request(old,project='p-1'))
    assert [r['summary']['clips'] for r in listed['versions']]==[3,2] and listed['policy']['minimum']==20
    assert V.post_adopt(Request(old,{'project':'none'}))=={'saved':None}
    (old.PROJECTS/'p-1.cutstudio.json').unlink();assert V.get_projects(Request(old))['projects'][0]['exists'] is False
    now=project(3);now['clips'][0]['opacity']=.5;now['clips'].pop();now['name']='새 이름'
    result=V.post_compare(Request(old,{'project':'p-1','version':listed['versions'][0]['id'],'current':now}))
    assert [(i['kind'],i['action'],i.get('fields')) for i in result['items']]==[('clip','changed',['opacity']),('clip','removed',None),('project','changed',None)]
    assert result['items'][0]['at']==0 and result['items'][0]['track']=='영상 1' and result['items'][2]['name']=='name'

    # Recovery copies: the chosen period removes only old copies, and 0 keeps all of them.
    writer=uuid.uuid4().hex
    for name,age in (('new',1),('p-1',40)):
        draft=app.RECOVERY/f'{writer}-{name}.json';write_json(draft,{'project':{'name':name}});os.utime(draft,(time.time()-age*86400,)*2)
    state=V.drafts(app);assert [d['project'] for d in state['drafts']]==['new','p-1'] and state['keepDays']==0
    assert state['drafts'][0]['saved'] is None and state['drafts'][1]['saved']>state['drafts'][1]['updated']
    refused(lambda:V.post_policy(Request(app,{'keepDays':1})),V.POLICY);refused(lambda:V.post_policy(Request(app,{'keepDays':True})),V.POLICY)
    assert [d['project'] for d in V.post_policy(Request(app,{'keepDays':30}))['drafts']]==['new'] and digest(path)==current

    # A failing history never turns a finished save into an error.
    hooks={};registry=SimpleNamespace(app=app,after_save=lambda fn:hooks.update(save=fn),get=lambda n,f:None,post=lambda n,f:None)
    V.register(registry);assert hooks['save'](project(4)) is None
    assert V.NOT_KEPT in hooks['save']({'id':'p-1'})['versionError']
print('PASS project versions: 5-save restore, formats 1-3, dedup, retention, damage, recovery policy')
