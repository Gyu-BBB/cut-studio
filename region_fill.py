"""Bounded native source-image selection data (no external paths or executable content)."""
import math
import re

INVALID='선택 영역 정보가 지원 범위를 벗어났어요.'
COLOR=re.compile(r'#[0-9a-fA-F]{6}')
ID=re.compile(r'[A-Za-z0-9_-]{1,64}')

def _unit(v):
    return type(v) in (int,float) and 0<=v<=1 and math.isfinite(v)

def _has_area(points):
    a=points[0]
    return any(abs((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]))>1e-8
               for i,b in enumerate(points[1:],1) for c in points[i+1:])

def normalize(doc,raster,assets):
    keys={'version','originalId','mode','bounds','vertices','invert','color'}
    if (type(doc) is not dict or set(doc)!=keys or type(doc['version']) is not int or doc['version']!=1
        or type(doc['originalId']) is not str or not ID.fullmatch(doc['originalId'])
        or type(doc['invert']) is not bool or doc['mode'] not in ('rectangle','lasso')
        or type(doc['color']) is not str or not COLOR.fullmatch(doc['color'])):
        raise ValueError(INVALID)
    orig=assets.get(doc['originalId'])
    if (orig is None or not raster or orig.get('type')!='image' or raster.get('type')!='image'
        or raster.get('id')==orig.get('id')
        or any(type(orig.get(k)) is not int or not 1<=orig[k]<=1920 or orig[k]!=raster.get(k) for k in ('width','height'))):
        raise ValueError(INVALID)
    b,pts=doc['bounds'],doc['vertices']
    if (type(b) is not list or len(b)!=4 or not all(_unit(x) for x in b) or b[2]<.004 or b[3]<.004
        or b[0]+b[2]>1.00000001 or b[1]+b[3]>1.00000001 or type(pts) is not list or len(pts)>20
        or any(type(p) is not list or len(p)!=2 or not all(_unit(x) for x in p) for p in pts)
        or (doc['mode']=='lasso' and (len(pts)<3 or not _has_area(pts)))):
        raise ValueError(INVALID)
    return {**doc,'bounds':b.copy(),'vertices':[p.copy() for p in pts]}
