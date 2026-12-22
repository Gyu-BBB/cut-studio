"""Versioned, data-only packages for existing visual filters; no plugin runtime."""
import hashlib
import json
import re
import threading
import unicodedata

SCHEMA = 'cut-studio.effect-package'
LIMIT = 24 * 1024
REGISTRY_CAP = 20
FILTERS = {
    'photoGray': {},
    'gaussianBlur': {'x': (0, 24), 'y': (0, 24)},
    'posterize': {'levels': (2, 32)},
    'sharpen': {'amount': (0, 200), 'radius': (1, 6), 'threshold': (0, 64)},
}
ID = re.compile(r'[a-z][a-z0-9]*(?:[.-][a-z0-9]+)*')
BAD = '지원하지 않는 효과 패키지 명세예요. 내장 영상 효과와 정수 매개변수만 지원해요.'
LOCK = threading.Lock()


def _keys(item, fields):
    if not isinstance(item, dict) or set(item) != fields:
        raise ValueError(BAD)


def _id(value):
    if not isinstance(value, str) or len(value) > 64 or not ID.fullmatch(value):
        raise ValueError(BAD)
    return value


def _label(value):
    if (not isinstance(value, str) or not 1 <= len(value) <= 60 or value != value.strip()
            or any(unicodedata.category(c)[0] not in 'LMN' and c not in ' -()' for c in value)):
        raise ValueError(BAD)
    return value


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError(BAD)
    return data


def _manifest(text):
    if (not isinstance(text, str) or len(text) > LIMIT or len(text.encode('utf-8')) > LIMIT):
        raise ValueError(BAD)
    try:
        value = json.loads(text, object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        raise ValueError(BAD) from None
    return _verify(value)


def _verify(doc):
    _keys(doc, {'schema','version','id','name','contract','controls','filters'})
    if doc['schema'] != SCHEMA or type(doc['version']) is not int or doc['version'] != 1 or doc['contract'] != 'visual-clip':
        raise ValueError(BAD)
    _id(doc['id']); _label(doc['name'])
    if (not isinstance(doc['controls'], list) or not 1 <= len(doc['controls']) <= 6
            or not isinstance(doc['filters'], list) or not 1 <= len(doc['filters']) <= 3):
        raise ValueError(BAD)
    specs = {}
    for control in doc['controls']:
        _keys(control, {'id','label','type','min','max','default'})
        key = _id(control['id']); _label(control['label'])
        lo, hi, selected = (control[k] for k in ('min','max','default'))
        if (key in specs or control['type'] != 'integer' or any(type(x) is not int for x in (lo,hi,selected))
                or not 0 <= lo < hi <= 200 or not lo <= selected <= hi):
            raise ValueError(BAD)
        specs[key] = (lo,hi)
    used = set()
    for item in doc['filters']:
        _keys(item, {'type','settings'})
        kind = item['type']
        if not isinstance(kind,str) or kind not in FILTERS:
            raise ValueError(BAD)
        allowed = FILTERS[kind]
        _keys(item['settings'], allowed.keys())
        for key,val in item['settings'].items():
            lo,hi = allowed[key]
            if isinstance(val,dict):
                _keys(val, {'control'})
                binding = _id(val['control'])
                if binding not in specs:
                    raise ValueError(BAD)
                low, high = specs[binding]
                if not lo <= low <= high <= hi:
                    raise ValueError(BAD)
                used.add(binding)
            elif type(val) is not int or not lo <= val <= hi:
                raise ValueError(BAD)
    if used != specs.keys():
        raise ValueError(BAD)
    return doc


def _registry(path):
    if path.is_symlink():
        raise ValueError(BAD)
    if not path.exists():
        return {}
    if not path.is_file() or path.stat().st_size > REGISTRY_CAP * LIMIT:
        raise ValueError(BAD)
    items = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=_unique)
    if not isinstance(items,dict) or len(items)>REGISTRY_CAP:
        raise ValueError(BAD)
    for key,item in items.items():
        _keys(item,{'manifest','enabled'})
        if _verify(item['manifest'])['id'] != key or type(item['enabled']) is not bool:
            raise ValueError(BAD)
    return items


def _revision(doc):
    body = json.dumps(doc,sort_keys=True,ensure_ascii=False,separators=(',',':'))
    return hashlib.sha256(body.encode('utf-8')).hexdigest()


def _summary(item):
    doc = item['manifest']
    return {k:doc[k] for k in ('id','name','version','contract','controls')} | {
        'filters':[f['type'] for f in doc['filters']], 'enabled':item['enabled'], 'revision':_revision(doc)}


def handle(request, data, write_json, normalize_effects):
    if not isinstance(request,dict):
        raise ValueError(BAD)
    op = request.get('action')
    fields = {'check':{'manifest'}, 'install':{'manifest'}, 'list':set(),
              'set-enabled':{'id','revision','enabled'}, 'remove':{'id','revision'}, 'apply':{'id','revision','values'}}
    if not isinstance(op,str) or op not in fields:
        raise ValueError(BAD)
    _keys(request, fields[op]|{'action'})
    if op in ('check','install'):
        doc = _manifest(request['manifest'])
        item = {'manifest':doc,'enabled':False}
        if op == 'check':
            return {'item':_summary(item)}
    path = data/'effect-packages-v1.json'
    with LOCK:
        items = _registry(path)
        if op=='list':
            return {'items':[_summary(item) for item in items.values()]}
        if op=='install':
            if doc['id'] in items or len(items)>=REGISTRY_CAP:
                raise ValueError('같은 효과 패키지 ID가 이미 설치됐거나 설치 한도(20개)에 도달했어요.')
            items[doc['id']] = item
            write_json(path,items)
            return {'item':_summary(item)}
        key = _id(request['id'])
        if key not in items:
            raise ValueError('설치된 효과 패키지가 아니에요.')
        item = items[key]
        if request['revision'] != _revision(item['manifest']):
            raise ValueError('효과 패키지가 바뀌었어요. 목록을 다시 열어주세요.')
        if op=='set-enabled':
            if type(request['enabled']) is not bool:
                raise ValueError(BAD)
            item['enabled'] = request['enabled']
            write_json(path,items)
            return {'item':_summary(item)}
        if op=='remove':
            del items[key]
            write_json(path,items)
            return {'removed':True}
        if not item['enabled']:
            raise ValueError('효과 패키지를 먼저 활성화하세요.')
        doc = item['manifest']
        values = request['values']
        _keys(values,{c['id'] for c in doc['controls']})
        for c in doc['controls']:
            v = values[c['id']]
            if type(v) is not int or not c['min'] <= v <= c['max']:
                raise ValueError(BAD)
        filters = [{"type":f["type"],"enabled":True} |
                   {k:values[v['control']] if isinstance(v,dict) else v for k,v in f['settings'].items()}
                   for f in doc['filters']]
        if normalize_effects(filters)!=filters:
            raise ValueError(BAD)
        return {'effects':filters}
