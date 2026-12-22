"""Strict save format for native authored fill layers."""
import math
import re

INVALID='채우기 레이어 정보가 지원 범위를 벗어났어요.'
COLOR=re.compile(r'#[0-9a-fA-F]{6}')

def _gradient(gradient):
    if type(gradient) is not dict or set(gradient)!={'name','colors','alphas'} or not isinstance(gradient['name'],str) or len(gradient['name'])>120:
        raise ValueError(INVALID)
    if any(ord(c)<32 or '\u007f'<=c<='\u009f' or '\u202a'<=c<='\u202e' or '\u2066'<=c<='\u2069' for c in gradient['name']):
        raise ValueError(INVALID)
    result={'name':gradient['name']}
    for key in ('colors','alphas'):
        rows=gradient[key]
        if not isinstance(rows,list) or not 2<=len(rows)<=16:raise ValueError(INVALID)
        last=-1
        for row in rows:
            if type(row) is not dict or set(row)!={'at','value'} or type(row['at']) is not int or not last<row['at']<=4096:
                raise ValueError(INVALID)
            value=row['value'];last=row['at']
            valid=bool(isinstance(value,str) and COLOR.fullmatch(value)) if key=='colors' else type(value) in (int,float) and 0<=value<=100 and math.isfinite(value)
            if not valid:raise ValueError(INVALID)
        if rows[0]['at']!=0 or last!=4096:raise ValueError(INVALID)
        result[key]=[r.copy() for r in rows]
    return result


def normalize(doc,asset):
    keys={'version','width','height','mode','first','second','angle','size','opacity'}
    if isinstance(doc,dict) and doc.get('mode')=='grd':keys.add('grd')
    if (type(doc) is not dict or set(doc)!=keys or type(doc['version']) is not int or doc['version']!=1 or
        doc['mode'] not in ('solid','gradient','checker','grd') or not asset or asset.get('type')!='image' or
        any(type(doc[k]) is not int or not 1<=doc[k]<=1920 or doc[k]!=asset.get(k) for k in ('width','height')) or
        any(type(doc[k]) is not str or not COLOR.fullmatch(doc[k]) for k in ('first','second')) or
        type(doc['angle']) is not int or not 0<=doc['angle']<=359 or
        type(doc['size']) is not int or not 6<=doc['size']<=128 or
        type(doc['opacity']) not in (int,float) or not 0<=doc['opacity']<=1 or not math.isfinite(doc['opacity'])):
        raise ValueError(INVALID)
    return (doc|{'grd':_gradient(doc['grd'])}) if doc['mode']=='grd' else doc.copy()
