"""Strict bounded project-local bin tags. Never reads media or registry paths."""
import json,re,unicodedata
MAX_TAGS=32;MAX_ASSETS=500;MAX_PER_ASSET=8;MAX_NAME=40
COLORS=('red','orange','yellow','green','blue','purple')
ERROR='미디어 태그 데이터 또는 편집 요청이 올바르지 않아요.'
EXCHANGE='미디어 태그를 이 교환 형식으로 보존할 수 없어요. 컷 스튜디오 프로젝트 또는 패키지를 사용하세요.'
ID=re.compile(r'[A-Za-z0-9_-]{1,64}\Z')

def need(ok):
    if not ok:raise ValueError(ERROR)
def ident(v):return type(v) is str and ID.fullmatch(v) is not None
def name(v):return type(v) is str and 0<len(v)<=MAX_NAME and v==unicodedata.normalize('NFC',v).strip() and all(c.isprintable() for c in v)
def normalize(raw,asset_ids):
    ids=list(asset_ids);need(len(ids)<=MAX_ASSETS and all(ident(i) for i in ids) and len(set(ids))==len(ids));ids=set(ids)
    need(type(raw)is dict and set(raw)=={'tags','assignments'})
    declared=raw['tags'];mapping=raw['assignments'];need(type(declared)is list and len(declared)<=MAX_TAGS and type(mapping)is dict and len(mapping)<=MAX_ASSETS)
    tags=[];seen=set();names=set()
    for t in declared:
        need(type(t)is dict and set(t)=={'id','name','color'} and ident(t['id']) and name(t['name']) and t['color'] in COLORS)
        k=t['name'].casefold();need(t['id'] not in seen and k not in names);seen.add(t['id']);names.add(k);tags.append(dict(t))
    out={}
    for aid,values in mapping.items():
        need(aid in ids and type(values)is list and 1<=len(values)<=MAX_PER_ASSET and all(ident(v) and v in seen for v in values) and len(set(values))==len(values))
        out[aid]=list(values)
    return {'tags':tags,'assignments':out}

def plan(request):
    need(type(request)is dict and set(request)=={'metadata','assetIds','edit'} and type(request['assetIds'])is list)
    ids=request['assetIds'];d=normalize(request['metadata'],ids);edit=request['edit'];need(type(edit)is dict)
    action=edit.get('action');tags=d['tags'];assign=d['assignments']
    if action in ('create','update'):
        need(set(edit)=={'action','tag'} and type(edit['tag'])is dict)
        t=edit['tag'];i=t.get('id');idx=next((j for j,v in enumerate(tags) if v['id']==i),None)
        if action=='create':need(idx is None and len(tags)<MAX_TAGS);tags.append(t)
        else:need(idx is not None);tags[idx]=t
    elif action=='delete':
        need(set(edit)=={'action','tagId'} and any(t['id']==edit['tagId'] for t in tags));i=edit['tagId'];d['tags']=[t for t in tags if t['id']!=i]
        d['assignments']={a:[v for v in vs if v!=i] for a,vs in assign.items() if any(v!=i for v in vs)}
    elif action in ('add','remove'):
        need(set(edit)=={'action','tagId','assetIds'} and any(t['id']==edit['tagId'] for t in tags));i=edit['tagId'];chosen=edit['assetIds']
        need(type(chosen)is list and 1<=len(chosen)<=MAX_ASSETS and all(ident(a) and a in ids for a in chosen) and len(set(chosen))==len(chosen))
        for a in chosen:
            vs=assign.get(a,[])
            if action=='add' and i not in vs:need(len(vs)<MAX_PER_ASSET);assign[a]=vs+[i]
            elif action=='remove' and i in vs:
                left=[v for v in vs if v!=i]
                if left:assign[a]=left
                else:assign.pop(a)
    else:need(False)
    out=normalize(d,ids);return {'metadata':out,'changed':out!=request['metadata']}

def remap(raw,mapping):
    """One-to-one reference substitution; fail on collision, never drop tags."""
    need(type(raw)is dict and type(raw.get('assignments'))is dict)
    result={}
    for aid,vs in raw['assignments'].items():
        dest=mapping.get(aid,aid);need(ident(dest) and dest not in result);result[dest]=vs
    return {'tags':raw.get('tags'),'assignments':result}


def decode(raw):
    need(type(raw)is bytes and 0<len(raw)<=512*1024)
    def pairs(values):
        d=dict(values);need(len(d)==len(values));return d
    try:return json.loads(raw.decode('utf8','strict'),object_pairs_hook=pairs)
    except (ValueError,UnicodeError,RecursionError):raise ValueError(ERROR) from None
