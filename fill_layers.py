"""Strict save format for native authored fill layers."""
import math
import re

INVALID='채우기 레이어 정보가 지원 범위를 벗어났어요.'
COLOR=re.compile(r'#[0-9a-fA-F]{6}')

def normalize(doc,asset):
    keys={'version','width','height','mode','first','second','angle','size','opacity'}
    if (type(doc) is not dict or set(doc)!=keys or type(doc['version']) is not int or doc['version']!=1 or
        doc['mode'] not in ('solid','gradient','checker') or not asset or asset.get('type')!='image' or
        any(type(doc[k]) is not int or not 1<=doc[k]<=1920 or doc[k]!=asset.get(k) for k in ('width','height')) or
        any(type(doc[k]) is not str or not COLOR.fullmatch(doc[k]) for k in ('first','second')) or
        type(doc['angle']) is not int or not 0<=doc['angle']<=359 or
        type(doc['size']) is not int or not 6<=doc['size']<=128 or
        type(doc['opacity']) not in (int,float) or not 0<=doc['opacity']<=1 or not math.isfinite(doc['opacity'])):
        raise ValueError(INVALID)
    return doc.copy()
