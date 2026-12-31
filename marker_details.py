"""Marker details: category, memo, range and ripple mode, plus markers that belong to a source.

A marker keeps the ``id``, ``name`` and ``time`` it always had.  The optional fields are ``category``
(ID of a category), ``note``, ``end`` (seconds, for a range) and ``ripple`` (moves with ripple edits).
``markerCategories`` replaces the built-in categories; ``sourceMarkers`` maps an asset ID to markers in
source time, which every clip of that source shows.
"""
import math
import re
import unicodedata

MAX_TIME=1800
MAX_SOURCE_TIME=86400
MAX_NOTE=500
MAX_NAME=80
MAX_CATEGORIES=24
MAX_SOURCES=500
MAX_PER_SOURCE=100
MAX_SOURCE_MARKERS=1000
SYMBOLS=('circle','triangle','square','diamond','star','check','alert','question')
ID=re.compile(r'[A-Za-z0-9_-]{1,64}\Z')
COLOR=re.compile(r'#[0-9a-f]{6}\Z')
BAD='마커의 분류, 메모 또는 구간이 올바르지 않아요.'
BAD_CATEGORY='마커 분류의 이름, 색 또는 기호가 올바르지 않아요.'
BAD_SOURCE='원본 마커 정보가 올바르지 않아요.'


def need(ok,error=BAD):
    if not ok:raise ValueError(error)


def ident(value):
    return type(value) is str and ID.match(value) is not None


def text_ok(value,limit,*,lines=False):
    # Not str.isprintable(): it refuses joined emoji and characters newer than this Python.
    return (type(value) is str and 1<=len(value)<=limit and value.strip()!=''
            and all(unicodedata.category(c) not in ('Cc','Cs','Zl','Zp') or lines and c=='\n' for c in value))


def aligned(value,fps,limit,error=BAD):
    """A time on the project's frame grid, written the same way as every other project time."""
    need(type(value) in (int,float) and math.isfinite(value) and 0<=value<=limit,error)
    return round(value*fps)/fps


def category(value,marker,context):
    need(ident(value));return value


def note(value,marker,context):
    need(text_ok(value,MAX_NOTE,lines=True));return value


def end(value,marker,context):
    at=aligned(value,context.fps,MAX_TIME);need(at>marker['time']);return at


def ripple(value,marker,context):
    need(type(value) is bool);return True if value else None


def categories(value,context=None):
    need(type(value) is list and 1<=len(value)<=MAX_CATEGORIES,BAD_CATEGORY)
    seen=set()
    for row in value:
        need(type(row) is dict and set(row)=={'id','name','color','symbol'} and ident(row['id']) and row['id'] not in seen,BAD_CATEGORY)
        need(text_ok(row['name'],40) and row['name']==row['name'].strip(),BAD_CATEGORY)
        need(type(row['color']) is str and COLOR.match(row['color']) and row['symbol'] in SYMBOLS,BAD_CATEGORY)
        seen.add(row['id'])
    return [{k:row[k] for k in ('id','name','color','symbol')} for row in value]


def source_markers(value,context):
    need(type(value) is dict and len(value)<=MAX_SOURCES,BAD_SOURCE)
    result={};total=0
    for asset,rows in value.items():
        need(ident(asset) and type(rows) is list and 1<=len(rows)<=MAX_PER_SOURCE,BAD_SOURCE)
        total+=len(rows);need(total<=MAX_SOURCE_MARKERS,BAD_SOURCE)
        seen=set();out=[]
        for row in rows:
            need(type(row) is dict and {'id','name','time'}<=set(row)<={'id','name','time','end','category','note'},BAD_SOURCE)
            need(ident(row['id']) and row['id'] not in seen and text_ok(row['name'],MAX_NAME) and row['name']==row['name'].strip(),BAD_SOURCE)
            seen.add(row['id'])
            item={'id':row['id'],'name':row['name'],'time':aligned(row['time'],context.fps,MAX_SOURCE_TIME,BAD_SOURCE)}
            if 'end' in row:
                item['end']=aligned(row['end'],context.fps,MAX_SOURCE_TIME,BAD_SOURCE);need(item['end']>item['time'],BAD_SOURCE)
            if 'category' in row:need(ident(row['category']),BAD_SOURCE);item['category']=row['category']
            if 'note' in row:need(text_ok(row['note'],MAX_NOTE,lines=True),BAD_SOURCE);item['note']=row['note']
            out.append(item)
        result[asset]=out
    return result or None


def remap(project,mapping):
    """Markers follow their source when it is linked to another file."""
    held=project.get('sourceMarkers')
    if not held:return
    moved={}
    for asset,rows in held.items():
        target=moved.setdefault(mapping.get(asset,asset),[]);known={row['id'] for row in target}
        target.extend(row for row in rows if row['id'] not in known)
    project['sourceMarkers']={asset:rows[:MAX_PER_SOURCE] for asset,rows in moved.items()}


def register(registry):
    for key,fn in (('category',category),('note',note),('end',end),('ripple',ripple)):registry.marker_field(key,fn)
    registry.root_field('markerCategories',categories)
    registry.root_field('sourceMarkers',source_markers)
    registry.remap_assets(remap)
