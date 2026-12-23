"""Versioned, data-only packages for existing visual and audio filters; no plugin runtime."""
import hashlib
import json
import re
import threading
import unicodedata

import audio_fx

SCHEMA = 'cut-studio.effect-package'
LIMIT = 24 * 1024
REGISTRY_CAP = 20
FILTERS = {
    'photoGray': {},
    'gaussianBlur': {'x': (0, 24), 'y': (0, 24)},
    'posterize': {'levels': (2, 32)},
    'sharpen': {'amount': (0, 200), 'radius': (1, 6), 'threshold': (0, 64)},
}
AUDIO_FILTERS = {
    'eq': {f'{band}{param}': bound for band in ('low','mid','high')
           for param,bound in {'Hz':(30,16000),'Q':(1,10),'Gain':(-18,18)}.items()},
    'compressor': {'threshold':(-48,0),'ratio':(1,20),'attack':(1,100),'release':(20,1000)},
    'limiter': {'ceiling':(-18,0)},
}
CONTRACTS = {'visual-clip': FILTERS, 'audio-clip': AUDIO_FILTERS}
ID = re.compile(r'[a-z][a-z0-9]*(?:[.-][a-z0-9]+)*')
BAD = '지원하지 않는 효과 패키지 명세예요. 내장 영상·오디오 효과와 정수 매개변수만 지원해요.'
LOCK = threading.Lock()


FILTER_NAME = re.compile(r'[A-Za-z][A-Za-z0-9]{0,47}')


class MissingBuiltinFilters(ValueError):
    def __init__(self, contract, filters):
        super().__init__(BAD)
        self.contract = contract
        self.filters = filters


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
    fields={'schema','version','id','name','contract','controls','filters'}
    if not isinstance(doc,dict) or doc.keys()-fields-{'release'} or not fields<=doc.keys():
        raise ValueError(BAD)
    if 'release' in doc and (type(doc['release']) is not int or not 1<=doc['release']<=9999):
        raise ValueError(BAD)
    if doc['schema'] != SCHEMA or type(doc['version']) is not int or doc['version'] != 1 or not isinstance(doc['contract'],str) or doc['contract'] not in CONTRACTS:
        raise ValueError(BAD)
    _id(doc['id']); _label(doc['name'])
    if (not isinstance(doc['controls'], list) or not 1 <= len(doc['controls']) <= 6
            or not isinstance(doc['filters'], list) or not 1 <= len(doc['filters']) <= 3):
        raise ValueError(BAD)
    audio = doc['contract']=='audio-clip'
    filters = CONTRACTS[doc['contract']]
    minimum, maximum = (-48,16000) if audio else (0,200)
    specs = {}
    for control in doc['controls']:
        _keys(control, {'id','label','type','min','max','default'})
        key = _id(control['id']); _label(control['label'])
        lo, hi, selected = (control[k] for k in ('min','max','default'))
        if (key in specs or control['type'] != 'integer' or any(type(x) is not int for x in (lo,hi,selected))
                or not minimum <= lo < hi <= maximum or not lo <= selected <= hi):
            raise ValueError(BAD)
        specs[key] = (lo,hi)
    # This diagnostic does not expand the allowlist or resolve anything
    # externally. Validate the shape and display only short ASCII identifiers,
    # never arbitrary manifest values, settings, paths, or URLs.
    names = []
    for item in doc['filters']:
        _keys(item, {'type','settings'})
        kind = item['type']
        if not isinstance(kind,str) or not FILTER_NAME.fullmatch(kind) or not isinstance(item['settings'],dict):
            raise ValueError(BAD)
        names.append(kind)
    missing = sorted(set(names) - filters.keys())
    if missing:
        raise MissingBuiltinFilters(doc['contract'], missing)
    used = set()
    types = set()
    for item in doc['filters']:
        _keys(item, {'type','settings'})
        kind = item['type']
        if not isinstance(kind,str) or kind not in filters or (audio and kind in types):
            raise ValueError(BAD)
        types.add(kind)
        allowed = filters[kind]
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


def permission_preflight(text):
    """Classify a data-only recipe before installation; no registry or runtime access."""
    reason = 'invalid-manifest'
    if type(text) is str and len(text) <= LIMIT:
        try:
            if len(text.encode('utf-8')) > LIMIT:raise ValueError(BAD)
            doc = json.loads(text, object_pairs_hook=_unique)
            if type(doc) is dict:
                # Only classify the presence of known top-level claims. Values,
                # identities, endpoints and script bodies are never returned.
                if doc.keys() & {'permission', 'permissions', 'capabilities', 'entitlements'}:
                    reason = 'permission-declaration'
                elif doc.keys() & {'script', 'scripts', 'code', 'main', 'entrypoint', 'binary', 'runtime'}:
                    reason = 'execution-declaration'
                elif doc.keys() & {'file', 'path', 'url', 'resources', 'dependencies'}:
                    reason = 'external-reference-declaration'
                else:
                    _verify(doc)
                    reason = 'accepted'
        except MissingBuiltinFilters:
            reason = 'missing-builtin'
        except (ValueError, TypeError, RecursionError, OverflowError, UnicodeError):
            pass
    return {'kind': 'native_effect_package_permission_preflight', 'schemaVersion': 1,
            'accepted': reason == 'accepted', 'reason': reason,
            'grantsPermissions': False, 'supportsExecutablePlugins': False,
            'requiresExplicitInstallApproval': True, 'installsPackage': False, 'executesCode': False,
            'checksSandboxEnforcement': False}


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
        'filters':[f['type'] for f in doc['filters']], 'enabled':item['enabled'], 'revision':_revision(doc), 'release':doc.get('release')}


def handle(request, data, write_json, normalize_effects):
    if not isinstance(request,dict):
        raise ValueError(BAD)
    op = request.get('action')
    fields = {'preflight':{'manifest'}, 'check':{'manifest'}, 'install':{'manifest'}, 'list':set(),
              'export':{'id','revision'}, 'set-enabled':{'id','revision','enabled'}, 'remove':{'id','revision'}, 'apply':{'id','revision','values'}}
    if not isinstance(op,str) or op not in fields:
        raise ValueError(BAD)
    _keys(request, fields[op]|{'action'})
    if op=='preflight':
        return {'report':permission_preflight(request['manifest'])}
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
        if op=='export':
            manifest=json.dumps(item['manifest'],ensure_ascii=False,indent=2,sort_keys=True)+'\n'
            if len(manifest.encode('utf-8'))>LIMIT:
                raise ValueError(BAD)
            return {'manifest':manifest,'revision':request['revision'],'filename':key+'.cutfx.json'}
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
        if doc['contract']=='audio-clip':
            nodes = {}
            for f in doc['filters']:
                params = {k:values[v['control']] if isinstance(v,dict) else v for k,v in f['settings'].items()}
                if f['type']=='eq':
                    params={'bands':[{key:params[band+suffix] for key,suffix in
                                      (('frequency','Hz'),('q','Q'),('gain','Gain'))}
                                     for band in ('low','mid','high')]}
                nodes[f['type']]={'enabled':True,**params}
            normalized=audio_fx.normalize(nodes)
            if any(normalized[k]!=v for k,v in nodes.items()):
                raise ValueError(BAD)
            return {'audioFX':nodes}
        filters = [{"type":f["type"],"enabled":True} |
                   {k:values[v['control']] if isinstance(v,dict) else v for k,v in f['settings'].items()}
                   for f in doc['filters']]
        if normalize_effects(filters)!=filters:
            raise ValueError(BAD)
        return {'effects':filters}

BATCH_CAP = 8
BATCH_BODY = BATCH_CAP * LIMIT * 6 + 8192
STALE = '설치 목록이 달라졌거나 ID가 겹쳐요. 변경 없이 중단했어요. 다시 검사하세요.'


def _batch_rows(manifests, items):
    rows = []
    for text in manifests:
        try:
            doc = _manifest(text)
        except MissingBuiltinFilters as e:
            rows.append({'action':'missing','contract':e.contract,'filters':e.filters})
            continue
        except ValueError:
            rows.append({'action':'invalid'})
            continue
        installed = items.get(doc['id'])
        revision = _revision(installed['manifest']) if installed else None
        summary = _summary({'manifest':doc,'enabled':False})
        previous = _summary(installed) if installed else None
        release = summary['release']
        previous_release = previous['release'] if previous else None
        action = 'install' if not installed else 'unchanged' if revision==summary['revision'] else 'update'
        if action=='update':
            if previous['contract']!=summary['contract'] or previous_release is not None and previous_release==release:
                action='release-conflict'
            elif previous_release is not None and (release is None or release<previous_release):
                action='rollback'
        rows.append({'action':action,'item':summary,'expectedRevision':revision,
                     'expectedEnabled':installed['enabled'] if installed else None,
                     **({'installedFilters':previous['filters'],'installedRelease':previous_release} if previous else {})})
    counts = {}
    for row in rows:
        if 'item' in row:
            key = row['item']['id']
            counts[key] = counts.get(key,0)+1
    for row in rows:
        if 'item' in row and counts[row['item']['id']]>1:
            row['action']='collision'
    return rows


def batch(request, data, write_json):
    _keys(request,{'action','entries'})
    action, entries = request['action'],request['entries']
    if action not in ('inspect','commit') or not isinstance(entries,list) or not 1<=len(entries)<=BATCH_CAP:
        raise ValueError(BAD)
    if action=='inspect':
        texts = entries
    else:
        texts = []
        for entry in entries:
            normal={'manifest','expectedRevision','expectedEnabled','candidateRevision'}
            if not isinstance(entry,dict) or not normal<=entry.keys() or entry.keys()-normal-{'allowRollback'}:
                raise ValueError(BAD)
            if 'allowRollback' in entry and entry['allowRollback'] is not True:
                raise ValueError(BAD)
            if (not _valid_revision(entry['candidateRevision'])
                    or entry['expectedRevision'] is not None and not _valid_revision(entry['expectedRevision'])
                    or entry['expectedEnabled'] is not None and type(entry['expectedEnabled']) is not bool):
                raise ValueError(BAD)
            texts.append(entry['manifest'])
    if any(not isinstance(text,str) or len(text)>LIMIT*2 for text in texts):
        raise ValueError(BAD)
    path = data/'effect-packages-v1.json'
    with LOCK:
        items = _registry(path)
        rows = _batch_rows(texts,items)
        incoming = sum(row['action']=='install' for row in rows)
        if action=='inspect':
            return {'rows':rows,'availableSlots':REGISTRY_CAP-len(items)}
        if len(items)+incoming>REGISTRY_CAP:
            raise ValueError('효과 패키지 설치 한도(20개)를 넘어서 아무것도 변경하지 않았어요.')
        for entry,row in zip(entries,rows,strict=True):
            if (row['action'] not in ('install','update','rollback') or (entry.get('allowRollback') is True)!=(row['action']=='rollback') or entry['expectedRevision']!=row['expectedRevision']
                    or entry['candidateRevision']!=row['item']['revision']
                    or entry['expectedEnabled'] is not row['expectedEnabled']):
                raise ValueError(STALE)
        for row,text in zip(rows,texts,strict=True):
            items[row['item']['id']]={'manifest':_manifest(text),'enabled':False}
        write_json(path,items)
        return {'installed':incoming,'updated':len(rows)-incoming}


def _valid_revision(value):
    return isinstance(value,str) and re.fullmatch(r'[a-f0-9]{64}',value) is not None
