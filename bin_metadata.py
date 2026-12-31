"""Project-local descriptions of the media bin: tags, ratings, notes, dates, columns and subclips.

``binMetadata`` describes assets, ``binSubclips`` names source ranges.  Neither one
changes the picture, the sound or a media file.  A valid value comes back unchanged; rows
of an asset that left the project are dropped, any other irregularity is refused.
"""
import datetime
import re
import unicodedata

COLORS=('red','orange','yellow','green','teal','blue','purple','pink','gray')
RATES=(24,25,30,50,60)
MAX_TAGS=64
MAX_ASSET_TAGS=12
MAX_COLUMNS=12
MAX_SUBCLIPS=500
MAX_NAME=40
MAX_SUBCLIP_NAME=80
MAX_VALUE=120
MAX_TEXT=500
MAX_FRAME=24*3600*60
ID=re.compile(r'[A-Za-z0-9_-]{1,64}\Z',re.ASCII)
DATE=re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}\Z',re.ASCII)
METADATA_ERROR='미디어의 태그·별점·설명 정보가 올바르지 않아요.'
SUBCLIP_ERROR='서브클립의 이름 또는 프레임 구간이 올바르지 않아요.'
CONTROL={'Cc','Cs','Zl','Zp'}
ITEM_FIELDS={'tags','rating','description','date','poster','values'}
SUBCLIP_FIELDS={'id','assetId','name','fps','inFrame','outFrame'}


def need(ok,message=METADATA_ERROR):
    if not ok:raise ValueError(message)


def ident(value):
    return type(value) is str and ID.match(value) is not None


def line(value,limit,extra=''):
    """One trimmed line of text without control characters.

    str.isprintable() is not used: it refuses joined emoji and every character that is newer
    than this Python, and a project with such a tag could then not be saved."""
    return (type(value) is str and 0<len(value)<=limit and value==unicodedata.normalize('NFC',value).strip()
            and all(c in extra or unicodedata.category(c) not in CONTROL for c in value))


def text(value,limit):
    return line(value,limit,'\n')


def day(value):
    if type(value) is not str or not DATE.match(value):return False
    try:datetime.date.fromisoformat(value)
    except ValueError:return False
    return True


def frame(value):
    return type(value) is int and 0<=value<=MAX_FRAME


def named(rows,limit,fields):
    """Rows with an ID and a name that is unique without regard to case."""
    need(type(rows) is list and len(rows)<=limit)
    ids=set();names=set()
    for row in rows:
        need(type(row) is dict and set(row)==fields and ident(row['id']) and line(row['name'],MAX_NAME))
        key=row['name'].lower()
        need(row['id'] not in ids and key not in names)
        ids.add(row['id']);names.add(key)
    return ids


def asset_item(raw,tags,columns):
    need(type(raw) is dict and raw and set(raw)<=ITEM_FIELDS)
    if 'tags' in raw:
        chosen=raw['tags']
        need(type(chosen) is list and 1<=len(chosen)<=MAX_ASSET_TAGS and all(ident(t) and t in tags for t in chosen)
             and len(set(chosen))==len(chosen))
    if 'rating' in raw:need(type(raw['rating']) is int and 1<=raw['rating']<=5)
    if 'description' in raw:need(text(raw['description'],MAX_TEXT))
    if 'date' in raw:need(day(raw['date']))
    if 'poster' in raw:
        poster=raw['poster']
        need(type(poster) is dict and set(poster)=={'frame','fps'} and frame(poster['frame'])
             and type(poster['fps']) is int and poster['fps'] in RATES)
    if 'values' in raw:
        values=raw['values']
        need(type(values) is dict and values and all(k in columns and line(v,MAX_VALUE) for k,v in values.items()))
    return {k:(list(v) if type(v) is list else dict(v) if type(v) is dict else v) for k,v in raw.items()}


def normalize_metadata(raw,asset_ids):
    need(type(raw) is dict and set(raw)=={'tags','columns','items'} and type(raw['items']) is dict)
    tags=named(raw['tags'],MAX_TAGS,{'id','name','color'})
    need(all(t['color'] in COLORS for t in raw['tags']))
    columns=named(raw['columns'],MAX_COLUMNS,{'id','name'})
    items={aid:asset_item(item,tags,columns) for aid,item in raw['items'].items() if aid in asset_ids}
    if not (tags or columns or items):return None
    return {'tags':[dict(t) for t in raw['tags']],'columns':[dict(c) for c in raw['columns']],'items':items}


def normalize_subclips(raw,assets,tags):
    need(type(raw) is list and len(raw)<=MAX_SUBCLIPS,SUBCLIP_ERROR)
    rows=[];seen=set()
    for row in raw:
        need(type(row) is dict and SUBCLIP_FIELDS<=set(row)<=SUBCLIP_FIELDS|{'note','tags'}
             and ident(row['id']) and row['id'] not in seen and ident(row['assetId'])
             and line(row['name'],MAX_SUBCLIP_NAME) and type(row['fps']) is int and row['fps'] in RATES
             and frame(row['inFrame']) and frame(row['outFrame']) and row['inFrame']<row['outFrame'],SUBCLIP_ERROR)
        if 'note' in row:need(text(row['note'],MAX_TEXT),SUBCLIP_ERROR)
        if 'tags' in row:
            chosen=row['tags']
            need(type(chosen) is list and 1<=len(chosen)<=MAX_ASSET_TAGS and all(ident(t) and t in tags for t in chosen)
                 and len(set(chosen))==len(chosen),SUBCLIP_ERROR)
        seen.add(row['id'])
        # The range itself is kept even when a replaced source is now shorter:
        # the bin marks it and refuses the insertion instead of trimming it.
        if row['assetId'] in assets and assets[row['assetId']]['type'] in ('video','audio'):
            rows.append({k:list(v) if type(v) is list else v for k,v in row.items()})
    return rows or None


def remap(project,mapping):
    """Follow assets that received new IDs, for example in an imported package."""
    items=(project.get('binMetadata') or {}).get('items')
    if type(items) is dict:project['binMetadata']['items']={mapping.get(aid,aid):item for aid,item in items.items()}
    rows=project.get('binSubclips')
    if type(rows) is list:
        project['binSubclips']=[{**row,'assetId':mapping.get(row.get('assetId'),row.get('assetId'))} if type(row) is dict else row for row in rows]


def register(registry):
    registry.root_field('binMetadata',lambda value,context:normalize_metadata(value,context.assets))
    registry.root_field('binSubclips',lambda value,context:normalize_subclips(
        value,context.assets,{t['id'] for t in (context.result.get('binMetadata') or {}).get('tags',[])}))
    registry.remap_assets(remap)
