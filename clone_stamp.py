"""Native immutable-raster retouch recipe schema. References are local media IDs."""
INVALID='복제·힐링의 원본, 작업 순서, 반경 또는 대상이 올바르지 않아요.'
import re

_LAYER_ID=re.compile(r'[A-Za-z0-9_-]{1,64}')
REFERENCES=('originalId','rasterId')
MAX_OPS=6

def _operation(doc, source, healing):
    r=doc.get('radius')
    if type(r) is not int or not (4 if healing else 1)<=r<=128:raise ValueError(INVALID)
    for point in (doc.get('source'),doc.get('target')):
        if type(point) is not list or len(point)!=2 or any(type(v) is not int or not r<=v<source[k]-r for v,k in zip(point,('width','height'))):
            raise ValueError(INVALID)
    if doc['source']==doc['target']:raise ValueError(INVALID)
    return {**doc,'source':doc['source'].copy(),'target':doc['target'].copy()}

def normalize(doc, clip_asset, assets):
    base={'version','originalId','rasterId'}
    operation={'source','target','radius'}
    if type(doc) is not dict or type(doc.get('version')) is not int or doc['version'] not in (1,2,3,4):
        raise ValueError(INVALID)
    v=doc['version']
    extra=({'layer','operations'} if v==4 else {'enabled','operations'} if v==3
           else {'enabled'} | operation | ({'mode'} if v==2 else set()))
    if set(doc)!=base|extra or (v==2 and doc['mode']!='healing'):raise ValueError(INVALID)
    layer=doc.get('layer')
    if v==4:
        if (type(layer) is not dict or set(layer)!={'id','name','visible'} or type(layer['id']) is not str
            or not _LAYER_ID.fullmatch(layer['id']) or type(layer['visible']) is not bool
            or type(layer['name']) is not str or not 1<=len(layer['name'])<=80 or layer['name'].strip()!=layer['name']
            or any(ord(c)<32 or ord(c)==127 for c in layer['name'])):
            raise ValueError(INVALID)
        visible=layer['visible']
    else:
        if type(doc['enabled']) is not bool:raise ValueError(INVALID)
        visible=doc['enabled']
    if any(type(doc[k]) is not str or doc[k] not in assets for k in REFERENCES) or doc['originalId']==doc['rasterId']:
        raise ValueError(INVALID)
    a,b=(assets[doc[k]] for k in REFERENCES)
    if (clip_asset!=doc['rasterId' if visible else 'originalId']
        or a.get('type')!='image' or b.get('type')!='image'
        or any(type(a.get(k)) is not int or not 1<=a[k]<=1920 or a[k]!=b.get(k) for k in ('width','height'))):
        raise ValueError(INVALID)
    if v in (1,2):return _operation(doc,a,v==2)
    rows=doc['operations']
    if type(rows) is not list or not 1<=len(rows)<=MAX_OPS:raise ValueError(INVALID)
    out=[]
    for row in rows:
        if (type(row) is not dict or set(row)!=(operation | {'mode','enabled'})
            or row['mode'] not in ('clone','healing') or type(row['enabled']) is not bool):
            raise ValueError(INVALID)
        out.append(_operation(row,a,row['mode']=='healing'))
    return {**doc,'operations':out,**({'layer':layer.copy()} if v==4 else {})}
