"""Native immutable-raster retouch recipe schema. References are local media IDs."""
INVALID='복제·힐링의 원본, 작업 순서, 반경 또는 대상이 올바르지 않아요.'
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
    base={'version','originalId','rasterId','enabled'}
    operation={'source','target','radius'}
    if (type(doc) is not dict or type(doc.get('version')) is not int or doc['version'] not in (1,2,3)
        or set(doc)!=(base | {'operations'} if doc['version']==3 else base | operation | ({'mode'} if doc['version']==2 else set()))
        or (doc['version']==2 and doc['mode']!='healing') or type(doc['enabled']) is not bool):
        raise ValueError(INVALID)
    if any(type(doc[k]) is not str or doc[k] not in assets for k in REFERENCES) or doc['originalId']==doc['rasterId']:
        raise ValueError(INVALID)
    a,b=(assets[doc[k]] for k in REFERENCES)
    if (clip_asset!=doc['rasterId' if doc['enabled'] else 'originalId']
        or a.get('type')!='image' or b.get('type')!='image'
        or any(type(a.get(k)) is not int or not 1<=a[k]<=1920 or a[k]!=b.get(k) for k in ('width','height'))):
        raise ValueError(INVALID)
    if doc['version']!=3:return _operation(doc,a,doc['version']==2)
    rows=doc['operations']
    if type(rows) is not list or not 1<=len(rows)<=MAX_OPS:raise ValueError(INVALID)
    out=[]
    for row in rows:
        if (type(row) is not dict or set(row)!=(operation | {'mode','enabled'})
            or row['mode'] not in ('clone','healing') or type(row['enabled']) is not bool):
            raise ValueError(INVALID)
        out.append(_operation(row,a,row['mode']=='healing'))
    return {**doc,'operations':out}
