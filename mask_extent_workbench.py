"""Separate, deliberately narrow native mask extent workbench schema.

This is not an ordinary timeline clip field or an automatic tracker. A caller
must separately authorize and verify source bytes before rendering. Geometry
and program clocks are validated without opening files.
"""
from __future__ import annotations

import math
import re

SCHEMA='cut-studio.mask-extent.v1'
VERSION=1
FPS=30
MAX_KEYS=15
MAX_FRAMES=60
MAX_SOURCE_FRAMES=120
MAX_WIDTH=640
MAX_HEIGHT=360
MIN_DIMENSION=16
MIN_EXTENT=.01
ID=re.compile(r'[A-Za-z0-9_-]{1,64}\Z',re.ASCII)
DOC_KEYS={'schema','version','id','assetId','width','height','fps','sourceInFrame','durationFrames','shape','keys'}
KEY_KEYS={'t','x','y','width','height'}
FIELDS=('x','y','width','height')
ORDINARY_ERROR='독립 마스크 크기 작업실 프로젝트는 일반 편집 프로젝트로 열 수 없어요.'


class ExtentError(ValueError):
    """Fixed public code; never include identifiers or source paths."""


def is_extent(raw):
    return isinstance(raw,dict) and raw.get('schema')==SCHEMA


def reject_ordinary(raw):
    if is_extent(raw) or (isinstance(raw,dict) and ('maskExtentKeys' in raw or 'extentKeys' in raw
            or isinstance(raw.get('clips'),list) and any(isinstance(c,dict) and
                ('maskExtentKeys' in c or 'extentKeys' in c) for c in raw['clips']))):
        raise ExtentError(ORDINARY_ERROR)


def _identifier(value):
    return type(value) is str and ID.fullmatch(value) is not None


def _integer(value,lo,hi):
    return type(value) is int and lo<=value<=hi


def _real(value,lo,hi):
    return type(value) in (float,int) and lo<=value<=hi and math.isfinite(value)


def validate_document(raw):
    """Validate all workbench fields and return a fresh canonical value."""
    if (type(raw) is not dict or set(raw)!=DOC_KEYS or raw['schema']!=SCHEMA
        or not _integer(raw['version'],VERSION,VERSION) or not _integer(raw['fps'],FPS,FPS)
        or not _identifier(raw['id']) or not _identifier(raw['assetId'])
        or not _integer(raw['width'],MIN_DIMENSION,MAX_WIDTH) or raw['width']%2
        or not _integer(raw['height'],MIN_DIMENSION,MAX_HEIGHT) or raw['height']%2
        or not _integer(raw['sourceInFrame'],0,MAX_SOURCE_FRAMES-1)
        or not _integer(raw['durationFrames'],2,MAX_FRAMES)
        or raw['sourceInFrame']+raw['durationFrames']>MAX_SOURCE_FRAMES
        or raw['shape'] not in ('rectangle','ellipse')
        or type(raw['keys']) is not list or not 2<=len(raw['keys'])<=MAX_KEYS):
        raise ExtentError('INVALID_EXTENT_DOCUMENT')
    result=[];previous=-1
    for row in raw['keys']:
        if (type(row) is not dict or set(row)!=KEY_KEYS
            or not _integer(row['t'],0,raw['durationFrames']-1) or row['t']<=previous
            or not all(_real(row[k],0,1) for k in ('x','y'))
            or not all(_real(row[k],MIN_EXTENT,1) for k in ('width','height'))):
            raise ExtentError('INVALID_EXTENT_KEY')
        x,y,w,h=(float(row[k]) for k in FIELDS)
        if not (w*.5-1e-12<=x<=1-w*.5+1e-12 and h*.5-1e-12<=y<=1-h*.5+1e-12):
            raise ExtentError('EXTENT_OUTSIDE_SOURCE')
        result.append(dict(t=row['t'],x=x,y=y,width=w,height=h))
        previous=row['t']
    if result[0]['t']!=0 or result[-1]['t']!=raw['durationFrames']-1:
        raise ExtentError('EXTENT_ENDPOINT_REQUIRED')
    return {**raw,'keys':result}


def validate(raw,asset):
    """Bind the exact registered source metadata; no path or file is opened."""
    doc=validate_document(raw)
    if (type(asset) is not dict or asset.get('id')!=doc['assetId']
        or asset.get('type') not in ('video','image')
        or type(asset.get('width')) is not int or type(asset.get('height')) is not int
        or (asset['width'],asset['height'])!=(doc['width'],doc['height'])
        or asset.get('hasAudio') is not False
        or any(asset.get(k) for k in ('colorConversion','nativeHdr10','nativeHlg','proxyUrl','previewUrl','previewFilename'))
        or not _real(asset.get('duration'),MIN_EXTENT,10**7)):
        raise ExtentError('EXTENT_SOURCE_SCOPE')
    if asset['type']=='image':
        if doc['sourceInFrame']!=0:raise ExtentError('EXTENT_SOURCE_SCOPE')
    else:
        proof=asset.get('reverseSource')
        if (type(proof) is not dict or set(proof)!={'fps','frames'} or not _integer(proof['fps'],FPS,FPS)
            or not _integer(proof['frames'],2,MAX_SOURCE_FRAMES)
            or abs(asset['duration']*FPS-proof['frames'])>.05
            or doc['sourceInFrame']+doc['durationFrames']>proof['frames']):
            raise ExtentError('EXTENT_SOURCE_SCOPE')
    return doc


def sample(doc,frame):
    """Linear interpolation in integer frame-offset time, shared center/extents."""
    doc=validate_document(doc)
    if not _integer(frame,0,doc['durationFrames']-1):raise ExtentError('INVALID_EXTENT_FRAME')
    rows=doc['keys']
    for row in rows:
        if frame==row['t']:return {k:row[k] for k in FIELDS}
    for left,right in zip(rows,rows[1:]):
        if frame<=right['t']:
            u=(frame-left['t'])/(right['t']-left['t'])
            return {k:left[k]+(right[k]-left[k])*u for k in FIELDS}
    raise ExtentError('INVALID_EXTENT_FRAME')


def expressions(doc,clock='N'):
    """Safe FFmpeg geq scalar expressions, after trim/reset to local frame zero."""
    doc=validate_document(doc)
    if clock!='N':raise ExtentError('INVALID_EXTENT_CLOCK')
    rows=doc['keys']
    def expr(k):
        value=f'{rows[-1][k]:.15g}'
        for a,b in reversed(list(zip(rows,rows[1:]))):
            delta=b[k]-a[k]
            line=f'{a[k]:.15g}'
            if delta:line=f'({line}+({delta:.15g})*clip((N-{a["t"]})/{b["t"]-a["t"]},0,1))'
            value=f'if(lt(N,{b["t"]}),{line},{value})'
        return value
    return {k:expr(k) for k in FIELDS}


def plan(doc):
    """Project-level timing/geometry limits, not a render or source attestation."""
    doc=validate_document(doc)
    return dict(kind='mask_extent_workbench_plan',schema=SCHEMA,basis='validated_geometry_only',
        width=doc['width'],height=doc['height'],fps=FPS,shape=doc['shape'],
        sourceInFrame=doc['sourceInFrame'],durationFrames=doc['durationFrames'],
        keyCount=len(doc['keys']),maxKeys=MAX_KEYS,maxDurationFrames=MAX_FRAMES,
        pixelFrames=doc['width']*doc['height']*doc['durationFrames'],
        automaticTracking=False,sourceFileChecked=False,renderCreated=False)
