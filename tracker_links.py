"""Reusable tracker paths: the optional project field ``trackPaths``.

``[{id, name, assetId, fps, points: [{f, x, y, angle, scale}]}]``.  ``f`` is a source frame of the
asset at ``fps``; ``x`` and ``y`` are fractions of the source picture; ``angle`` is in degrees.
Applying a path writes ordinary keyframes, so the renderer does not read this field.
"""
from __future__ import annotations
import math
import re

MAX_PATHS,MAX_POINTS,MAX_FRAME=32,128,24*3600*60
RATES=(24,25,30,50,60)
ID=re.compile(r'[A-Za-z0-9_-]{1,64}\Z')
CONTROL=re.compile('[\x00-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff]')
RANGES={'x':(0,1),'y':(0,1),'angle':(-360,360),'scale':(.01,100)}
INVALID='저장된 추적 경로가 올바르지 않아요.'


def _need(ok):
    if not ok:raise ValueError(INVALID)


def _point(row,last):
    _need(type(row) is dict and set(row)=={'f',*RANGES} and type(row['f']) is int and last<row['f']<=MAX_FRAME)
    out={'f':row['f']}
    for key,(low,high) in RANGES.items():
        value=row[key]
        _need(type(value) in (int,float) and math.isfinite(value) and low<=value<=high)
        out[key]=round(value,6)
    return out


def normalize(value,context=None):
    """Strict and lossless: a valid list comes back unchanged, an empty one is left out."""
    _need(type(value) is list and len(value)<=MAX_PATHS)
    paths=[];seen=set()
    for item in value:
        _need(type(item) is dict and set(item)=={'id','name','assetId','fps','points'})
        name=item['name']
        _need(all(type(item[key]) is str and ID.match(item[key]) for key in ('id','assetId')) and item['id'] not in seen)
        _need(type(name) is str and 1<=len(name)<=60 and name==name.strip() and not CONTROL.search(name))
        _need(type(item['fps']) is int and item['fps'] in RATES)
        _need(type(item['points']) is list and 2<=len(item['points'])<=MAX_POINTS)
        seen.add(item['id']);points=[];last=-1
        for row in item['points']:
            points.append(_point(row,last));last=row['f']
        paths.append({'id':item['id'],'name':name,'assetId':item['assetId'],'fps':item['fps'],'points':points})
    return paths or None


def remap(project,mapping):
    for path in project.get('trackPaths') or []:path['assetId']=mapping.get(path['assetId'],path['assetId'])


def register(registry):
    registry.root_field('trackPaths',normalize)
    registry.remap_assets(remap)
