"""Native static clone stamp metadata. Only locally registered images are referenced."""
INVALID='복제 스탬프의 원본, 반경 또는 대상이 올바르지 않아요.'
REFERENCES=('originalId','rasterId')

def normalize(doc, clip_asset, assets):
    if (type(doc) is not dict or set(doc)!={'version','originalId','rasterId','source','target','radius','enabled'}
        or type(doc['version']) is not int or doc['version']!=1 or type(doc['enabled']) is not bool
        or type(doc['radius']) is not int or not 1<=doc['radius']<=128):
        raise ValueError(INVALID)
    if any(type(doc[k]) is not str or doc[k] not in assets for k in REFERENCES) or doc['originalId']==doc['rasterId']:
        raise ValueError(INVALID)
    a,b=(assets[doc[k]] for k in REFERENCES)
    if (clip_asset!=doc['rasterId' if doc['enabled'] else 'originalId']
        or a.get('type')!='image' or b.get('type')!='image'
        or any(type(a.get(k)) is not int or not 1<=a[k]<=1920 or a[k]!=b.get(k) for k in ('width','height'))):
        raise ValueError(INVALID)
    r=doc['radius']
    for point in (doc['source'],doc['target']):
        if type(point) is not list or len(point)!=2 or any(type(v) is not int or not r<=v<a[k]-r for v,k in zip(point,('width','height'))):
            raise ValueError(INVALID)
    if doc['source']==doc['target']:raise ValueError(INVALID)
    return {**doc,'source':doc['source'].copy(),'target':doc['target'].copy()}
