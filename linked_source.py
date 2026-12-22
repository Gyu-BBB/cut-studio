"""Validate an editable still clip's pinned local original and current source."""
INVALID='연결 이미지 원본과 현재 소스는 가로·세로가 같은 프로젝트 이미지여야 해요.'

def normalize(doc, current, assets):
    if (type(doc) is not dict or set(doc)!={'version','originalId'}
        or type(doc['version']) is not int or doc['version']!=1
        or type(doc['originalId']) is not str or doc['originalId'] not in assets
        or type(current) is not str or current not in assets):
        raise ValueError(INVALID)
    original,active=assets[doc['originalId']],assets[current]
    if (original.get('type')!='image' or active.get('type')!='image'
        or any(type(original.get(k)) is not int or not 1<=original[k]<=1920 or original[k]!=active.get(k)
               for k in ('width','height'))):
        raise ValueError(INVALID)
    return {'version':1,'originalId':doc['originalId']}
