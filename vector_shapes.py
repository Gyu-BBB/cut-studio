"""Structured vector authoring commands; never accepts imported SVG or scripts."""
import math
import re

INVALID='벡터 도형 정보가 지원 범위를 벗어났어요.'
COLOR=re.compile(r'#[0-9a-fA-F]{6}')

def _num(v,low,high):
    return type(v) in (int,float) and low<=v<=high and math.isfinite(v)

def normalize(v, asset):
    keys={'version','width','height','kind','fill','stroke','strokeWidth','closed','bounds','nodes'}
    if (type(v) is not dict or set(v)!=keys or type(v['version']) is not int or v['version']!=1
        or asset is None or asset.get('type')!='image'
        or v['kind'] not in ('rectangle','ellipse','pen') or type(v['closed']) is not bool):
        raise ValueError(INVALID)
    if (any(type(v[k]) is not int or not 1<=v[k]<=3840 or v[k]!=asset.get(k) for k in ('width','height'))
        or v['width']*v['height']>10_000_000):
        raise ValueError(INVALID)
    if (not _num(v['strokeWidth'],.001,.1) or (v['fill'] is None and v['stroke'] is None)
        or (v['kind']=='pen' and not v['closed'] and v['stroke'] is None)
        or any(v[k] is not None and (type(v[k]) is not str or not COLOR.fullmatch(v[k])) for k in ('fill','stroke'))):
        raise ValueError(INVALID)
    b,n=v['bounds'],v['nodes']
    if (type(b) is not list or len(b)!=4 or not all(_num(x,0,1) for x in b)
        or b[2]<.01 or b[3]<.01 or b[0]+b[2]>1.000000001 or b[1]+b[3]>1.000000001
        or type(n) is not list or not (0<=len(n)<=12) or (v['kind']=='pen' and len(n)<2)):
        raise ValueError(INVALID)
    for i,node in enumerate(n):
        if (type(node) is not list or len(node)!=7 or type(node[6]) is not bool or (i==0 and node[6])
            or not all(_num(x,0,1) for x in node[:6])):
            raise ValueError(INVALID)
    return {**v,'bounds':b.copy(),'nodes':[node.copy() for node in n]}
