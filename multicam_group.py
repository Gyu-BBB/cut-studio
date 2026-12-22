"""Native bounded angle metadata. Media/timing remain ordinary timeline fields."""
import math
import re

INVALID='멀티캠 그룹 또는 원본 앵글 정보가 올바르지 않아요.'
ID=re.compile(r'[A-Za-z0-9_-]{1,64}')

def normalize(doc, current, assets, fps):
    if (type(doc) is not dict or set(doc)!={'version','groupId','fps','angles'}
        or type(doc['version']) is not int or doc['version']!=1
        or type(doc['groupId']) is not str or not ID.fullmatch(doc['groupId'])
        or type(doc['fps']) is not int or doc['fps']!=fps
        or type(doc['angles']) is not list or not 2<=len(doc['angles'])<=4):
        raise ValueError(INVALID)
    seen=set()
    for row in doc['angles']:
        if (type(row) is not dict or set(row)!={'assetId','offsetFrame'}
            or type(row['assetId']) is not str or row['assetId'] in seen
            or type(row['offsetFrame']) is not int):
            raise ValueError(INVALID)
        a=assets.get(row['assetId'])
        if not a or a.get('type')!='video' or not 0<=row['offsetFrame']<math.floor(a['duration']*fps+1e-7):
            raise ValueError(INVALID)
        seen.add(row['assetId'])
    if current not in seen:raise ValueError(INVALID)
    return {**doc,'angles':[r.copy() for r in doc['angles']]}
