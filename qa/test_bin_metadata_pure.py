"""Bin metadata and subclip fields: valid values unchanged, everything else refused."""
import copy
import pathlib
import sys

sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import bin_metadata as bin_

ASSETS={'v':{'id':'v','type':'video'},'s':{'id':'s','type':'audio'},'p':{'id':'p','type':'image'}}
META={'tags':[{'id':'t1','name':'인터뷰','color':'blue'},{'id':'t2','name':'가족 👨‍👩‍👧','color':'red'}],
      'columns':[{'id':'c1','name':'장소'}],
      'items':{'v':{'tags':['t2','t1'],'rating':5,'description':'첫 줄\n둘째 줄','date':'2024-02-29',
                    'poster':{'frame':42,'fps':30},'values':{'c1':'서울'}},'p':{'rating':1}}}
ROW={'id':'r1','assetId':'v','name':'장면 1','fps':30,'inFrame':0,'outFrame':90}


def refused(fn,*args):
    try:fn(*args)
    except ValueError as error:
        assert any('가'<=c<='힣' for c in str(error)),error
        return
    raise AssertionError(('accepted',args))


def changed(value,path,new):
    value=copy.deepcopy(value);target=value
    for key in path[:-1]:target=target[key]
    target[path[-1]]=new
    return value


before=copy.deepcopy(META)
once=bin_.normalize_metadata(META,ASSETS)
assert once==META==before and bin_.normalize_metadata(once,ASSETS)==once
assert bin_.normalize_metadata({'tags':[],'columns':[],'items':{}},ASSETS) is None
gone=bin_.normalize_metadata(META,{'p':ASSETS['p']})
assert gone['items']=={'p':{'rating':1}} and gone['tags']==META['tags']
for path,new in ((('tags',0,'color'),'#fff'),(('tags',0,'name'),' x'),(('tags',0,'name'),'a\nb'),(('tags',1,'name'),'인터뷰'),(('tags',1,'id'),'t1'),
                 (('tags',0,'id'),'../x'),(('items','v','tags'),['none']),(('items','v','tags'),['t1','t1']),(('items','v','tags'),[]),
                 (('items','v','rating'),0),(('items','v','rating'),6),(('items','v','rating'),True),(('items','v','date'),'2023-02-29'),
                 (('items','v','date'),'2023-2-9'),(('items','v','description'),''),(('items','v','description'),'x'*501),
                 (('items','v','poster'),{'frame':-1,'fps':30}),(('items','v','poster'),{'frame':1,'fps':29}),(('items','v','values'),{'none':'x'}),
                 (('items','v'),{}),(('items','v'),{'path':'/etc'}),(('columns',0,'name'),''),(('items',),[]),(('tags',),{}),(('extra',),1)):
    refused(bin_.normalize_metadata,changed(META,path,new),ASSETS)
refused(bin_.normalize_metadata,{**META,'tags':[{'id':f't{i}','name':f'n{i}','color':'red'} for i in range(65)]},ASSETS)

rows=[ROW,{**ROW,'id':'r2','assetId':'s','name':'장면 1','inFrame':90,'outFrame':91,'note':'메모\n둘','tags':['t1']}]
assert bin_.normalize_subclips(rows,ASSETS,{'t1'})==rows
assert bin_.normalize_subclips([],ASSETS,set()) is None
assert bin_.normalize_subclips([{**ROW,'assetId':'p'},{**ROW,'id':'r3','assetId':'gone'}],ASSETS,set()) is None
for bad in ({'inFrame':90},{'inFrame':-1},{'inFrame':1.0},{'outFrame':True},{'fps':29},{'name':''},{'name':'x'*81},{'id':'a b'},{'tags':['none']},{'note':''},{'path':'x'}):
    refused(bin_.normalize_subclips,[{**ROW,**bad}],ASSETS,{'t1'})
refused(bin_.normalize_subclips,[ROW,ROW],ASSETS,set())
refused(bin_.normalize_subclips,[{**ROW,'id':f'r{i}'} for i in range(501)],ASSETS,set())

project={'binMetadata':copy.deepcopy(META),'binSubclips':copy.deepcopy(rows)}
bin_.remap(project,{'v':'n'})
assert set(project['binMetadata']['items'])=={'n','p'} and [r['assetId'] for r in project['binSubclips']]==['n','s']
bin_.remap({'binMetadata':None,'binSubclips':'x'},{'v':'n'})
print('BIN_METADATA_PASS')
