"""Read-only native project review and revision-pinned migration to a new copy."""
import hashlib
import json
from audio_copy_provenance import same_recipe
import re
import uuid

MAX_BYTES=2*1024**2
MAX_DETAILS=100
FIELDS=('version','id','name','width','height','fps','tracks','assets','clips')
ARRAYS={'tracks':16,'assets':500,'clips':180,'markers':100}
SRC_FIELDS=('name','type','width','height','duration','hasAudio')
INVALID='지원하는 컷 스튜디오 프로젝트 JSON을 선택하세요.'
STALE='검수한 원본과 달라요. 다시 검수하세요.'
BLOCKED='누락 또는 비호환 항목 때문에 사본을 만들지 않았어요.'
REVISION=re.compile(r'[0-9a-f]{64}')

def _disallow(_):
    raise ValueError(INVALID)

def _unique(pairs):
    result=dict(pairs)
    if len(result)!=len(pairs):raise ValueError(INVALID)
    return result

def parse(data):
    if not 0<len(data)<=MAX_BYTES:raise ValueError(INVALID)
    try:
        document=json.loads(data.decode('utf-8-sig'),object_pairs_hook=_unique,parse_constant=_disallow)
    except (ValueError,UnicodeError,RecursionError) as exc:
        raise ValueError(INVALID) from exc
    if not isinstance(document,dict):raise ValueError(INVALID)
    return document

def _compare(a,b,where,issues,depth=0):
    """Only existing authored values are binding. Missing newer defaults may be added."""
    if len(issues)>MAX_DETAILS:return
    if isinstance(a,dict) and isinstance(b,dict) and depth<12:
        for i,(key,value) in enumerate(a.items(),1):
            if len(issues)>MAX_DETAILS:break
            name=key if re.fullmatch(r'[A-Za-z][A-Za-z0-9]{0,45}',key) else f'field{i}'
            target=f'{where}.{name}' if where else name
            if key in b:_compare(value,b[key],target,issues,depth+1)
            else:issues.append({'kind':'field','name':target,'reason':'omitted','block':True})
    elif isinstance(a,list) and isinstance(b,list) and len(a)==len(b) and depth<12:
        for i,(first,second) in enumerate(zip(a,b),1):
            if len(issues)>MAX_DETAILS:break
            _compare(first,second,f'{where}[{i}]',issues,depth+1)
    elif a!=b or type(a) is not type(b) and (type(a) not in (int,float) or type(b) not in (int,float)):
        issues.append({'kind':'field','name':where,'reason':'changed','block':True})

def review(data,inspect_project,validate):
    src=parse(data)
    issues=[];missing=[];ready=None
    report={'revision':hashlib.sha256(data).hexdigest(),'sourceVersion':None,
            'targetVersion':1,'comparison':'not-run','missing':missing,'issues':issues,'addedDefaults':[],'canCopy':False}
    if isinstance(src.get('version'),int) and not isinstance(src['version'],bool) and abs(src['version'])<=10000:report['sourceVersion']=src['version']
    if report['sourceVersion']!=1:
        issues.append({'kind':'format','block':True});return report,None
    if (any(k not in src for k in FIELDS) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',str(src.get('id',''))) or not isinstance(src.get('id'),str)
        or any(k in src and (not isinstance(src[k],list) or len(src[k])>limit or any(not isinstance(t,dict) for t in src[k])) for k,limit in ARRAYS.items())):
        issues.append({'kind':'invalid','block':True});return report,None
    source_report=inspect_project(src)
    missing.extend(source_report['missing'])
    issues.extend({**item,'block':True} for item in source_report['issues'])
    if missing or issues:return report,None
    try:ready=validate(src)
    except (ValueError,KeyError,TypeError,RecursionError,OverflowError):
        issues.append({'kind':'invalid','block':True});return report,None
    for i,(old,new) in enumerate(zip(src['assets'],ready['assets']),1):
        if any(k in old and old[k]!=new.get(k) for k in SRC_FIELDS) or not same_recipe(old,new):
            issues.append({'kind':'asset','name':old.get('id',f'#{i}'),'block':True})
    if len(src['assets'])!=len(ready['assets']):issues.append({'kind':'invalid','block':True})
    _compare({k:v for k,v in src.items() if k!='assets'},{k:v for k,v in ready.items() if k!='assets'},'',issues)
    report['comparison']='limited' if len(issues)>MAX_DETAILS else 'complete'
    del issues[MAX_DETAILS:]
    report['addedDefaults']=[k for k in ('markers','exportRange') if k not in src]
    report['canCopy']=not issues
    return report,ready if report['canCopy'] else None

def make_copy(ready, project_dir, write_json):
    result={**ready,'id':uuid.uuid4().hex}
    # The temp and destination share a filesystem. No replacement of an existing file.
    tmp=project_dir/('.migration-'+uuid.uuid4().hex)
    try:
        write_json(tmp,result)
        (project_dir/(result['id']+'.cutstudio.json')).hardlink_to(tmp)
    finally:
        tmp.unlink(missing_ok=True)
    return result
