"""Pure checks of sequences.py: graph rules, content keys and asset remapping. No FFmpeg, no server."""
import copy
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
import sequences as q


def refuses(fn,message):
    try:fn()
    except ValueError as error:assert message in str(error),error
    else:raise AssertionError('accepted')


def content(*clips):
    return {'version':1,'width':1280,'height':720,'fps':30,'tracks':[{'id':'v1','name':'V','type':'visual','muted':False}],
            'clips':list(clips),'markers':[],'exportRange':{}}


def clip(id_,**more):
    return {'id':id_,'trackId':'v1','kind':'video','assetId':'m1','start':0,'duration':1,'sourceIn':0,**more}


q.check_graph({'a':{'b','c'},'b':{'c'},'c':set()})
refuses(lambda:q.check_graph({'a':{'a'}}),'순환')
refuses(lambda:q.check_graph({'a':{'b'},'b':{'c'},'c':{'a'}}),'순환')
refuses(lambda:q.check_graph({str(i):{str(i+1)} for i in range(12)}),'단계')

child,inner=content(clip('n',sequenceId='inner')),content(clip('x'))
project={**content(clip('one',sequenceId='child')),'id':'p','name':'P','assets':[{'id':'m1'},{'id':'m2'}],
         'sequences':{'active':'main','list':[{'id':'main','name':'M'},{'id':'child','name':'C','data':child},{'id':'inner','name':'I','data':inner}]}}
stamp=lambda id_:(10,20)
items=q.plan(project,stamp)
assert list(items)==['inner','child'],'innermost first'
assert items['child'].child['clips'][0]['assetId']==items['inner'].asset_id
assert all(q.is_derived(item.asset_id) for item in items.values())
ids=lambda p,s=stamp:{k:v.asset_id for k,v in q.plan(p,s).items()}
first=ids(project)

quiet=copy.deepcopy(project)
quiet['sequences']['list'][2].update(name='renamed');quiet['sequences']['list'][2]['data']['markers']=[{'id':'m','name':'m','time':0}]
quiet['sequences']['list'][2]['data']['tracks'][0].update(name='other',locked=True);quiet['assets'].append({'id':'m3'})
assert ids(quiet)==first,'names, markers and locks do not change the picture'
edited=copy.deepcopy(project);edited['sequences']['list'][2]['data']['clips'][0]['x']=.2
assert all(ids(edited)[k]!=first[k] for k in first),'an inner edit outdates every sequence around it'
assert ids(project,lambda id_:(11,20))!=first,'a replaced source file outdates the picture'
opened={**inner,**{k:project[k] for k in ('id','name','assets')},'sequences':{'active':'inner','list':[
    {'id':'main','name':'M','data':content(clip('one',sequenceId='child'))},{'id':'child','name':'C','data':child},{'id':'inner','name':'I'}]}}
assert ids(opened)==first,'the open sequence does not change a key'
assert q.plan({**project,'clips':[],'sequences':{**project['sequences'],'list':[project['sequences']['list'][0],{'id':'inner','name':'I','data':inner}]}},stamp)=={}
assert list(q.plan(project,stamp,['main']))==['inner','child','main']
loop=copy.deepcopy(project);loop['sequences']['list'][2]['data']['clips'][0]['sequenceId']='child'
refuses(lambda:q.plan(loop,stamp),'순환')

moved=copy.deepcopy(project);moved['sequences']['list'][2]['data']['clips'][0]['text']='m1'
q.remap(moved,{'m1':'m9'})
assert moved['sequences']['list'][2]['data']['clips'][0]['assetId']=='m9' and moved['sequences']['list'][2]['data']['clips'][0]['text']=='m1'

derived='sequence-'+'a'*40
assert q.media_root(derived,Path('m'),Path('d'))==Path('d')/q.FOLDER and q.media_root('m1',Path('m'),Path('d'))==Path('m')
assert q.stand_in({'id':'m1','duration':1,'width':1280,'height':720}) is None
assert q.stand_in({'id':derived,'duration':0,'width':1280,'height':720}) is None
stand=q.stand_in({'id':derived,'duration':2.5,'width':1280,'height':720,'sequenceId':'../x'})
assert stand['type']=='video' and 'sequenceId' not in stand and stand==q.stand_in(stand)

found={'child':{'duration':.5}}
clips=q.relink([clip('one',sequenceId='child',duration=1),clip('two')],{'child':SimpleNamespace(asset_id=derived)},found,{'child'},{},30)
assert clips[0]['assetId']==derived and clips[0]['duration']==.5 and clips[1]==clip('two')
job={};row=q.Progress(state='queued').follow(job,49,49);row.update({'percent':50})
assert job=={'percent':round(49+24.5)}
import pathlib as _path,re as _re
_text=(_path.Path(__file__).resolve().parents[1]/'static'/'sequences.js').read_text(encoding='utf-8')
_shared=set(_re.findall(r"'([A-Za-z]+)'",_re.search(r'const SHARED=new Set\(\[(.*?)\]\)',_text)[1]))
assert _shared==set(q.PROJECT_FIELDS),'the browser and the server disagree about project fields: '+str(_shared^set(q.PROJECT_FIELDS))
print('PASS sequences pure')
