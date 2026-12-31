"""Where a project names its media assets, and how to point those names at other assets.

Mattes, nested sequences, source effects and similar features keep asset IDs in their own fields.
Every string in the project is therefore looked at, instead of a list of known fields that a new
feature would have to extend.  static/asset-usage.js applies the same rules in the browser.
"""
import json
import math
import re

import clip_retime

# Free text.  A title that happens to equal an asset ID is not a reference to it.
PLAIN=frozenset(('name','text','title','note','label','comment','description'))
# Root fields that describe the media bin.  An entry there is about an asset, not a use of it.
BIN=re.compile(r'(?:mediaBin|bin(?!Effects)[A-Z][A-Za-z0-9]*)\Z')
SCALARS=frozenset(('id','version','name','width','height','fps'))
KINDS={'video':'영상','audio':'오디오','image':'이미지'}


def strings(value):
    """Every string below ``value`` as (text, is_key), free text left out."""
    if type(value) is str:yield value,False
    elif type(value) is list:
        for item in value:yield from strings(item)
    elif type(value) is dict:
        for key,item in value.items():
            yield key,True
            if key not in PLAIN:yield from strings(item)


def used_assets(project):
    """IDs of the assets that a clip or any feature's data names, in asset order."""
    known={a['id'] for a in project['assets']};used=set()
    for field,value in project.items():
        if field in SCALARS or field=='assets' or BIN.match(field):continue
        # Source effects are stored under the asset they belong to: that key alone is no use of it.
        about=field.startswith('bin')
        used.update(text for text,is_key in strings(value) if text in known and not (about and is_key))
    # A processed copy records the asset it was made from.
    grown=True
    while grown:
        before=len(used)
        for asset in project['assets']:
            if asset['id'] in used:used.update(text for text,_ in strings(asset) if text in known)
        grown=len(used)>before
    return [a['id'] for a in project['assets'] if a['id'] in used]


def remap(value,mapping):
    """A copy of ``value`` in which every reference to a mapped asset ID names its new ID."""
    if type(value) is str:return mapping.get(value,value)
    if type(value) is list:return [remap(item,mapping) for item in value]
    if type(value) is dict:
        return {mapping.get(key,key):item if key in PLAIN else remap(item,mapping) for key,item in value.items()}
    return value


def remap_project(registry,project,mapping):
    """Move every asset reference of a project: the features' own rules first, then all other fields."""
    project=registry.apply_remap(json.loads(json.dumps(project)),mapping)
    return {key:value if key in SCALARS else remap(value,mapping) for key,value in project.items()}


def source_uses(project):
    """For every asset the timeline clips that use it, in time order, as the review table shows them."""
    tracks={t['id']:f"{number} · {t.get('name','')}" for number,t in enumerate(project['tracks'],1)}
    uses={a['id']:[] for a in project['assets']}
    for clip in sorted(project['clips'],key=lambda c:c['start']):
        if clip.get('assetId') in uses:
            uses[clip['assetId']].append({'start':clip['start'],'duration':clip['duration'],'track':tracks.get(clip['trackId'],'')})
    return uses


def needed_seconds(project,asset_id):
    """The latest source time any clip needs from this asset, nested sequences included."""
    fps=project['fps'];latest=0.0
    def look(value):
        nonlocal latest
        if type(value) is dict:
            if value.get('assetId')==asset_id and all(type(value.get(k)) in (int,float) for k in ('sourceIn','duration')):
                latest=max(latest,clip_retime.source_end(value,fps))
            for item in value.values():look(item)
        elif type(value) is list:
            for item in value:look(item)
    look({k:v for k,v in project.items() if k!='assets'})
    return latest


def refusal(old,new,needed,fps):
    """Why ``new`` may not stand in for the missing ``old``, or None.  Unknown old facts are skipped."""
    if old.get('type') and new['type']!=old['type']:
        return f"유형이 달라요 ({KINDS.get(old['type'],'?')} → {KINDS[new['type']]})."
    if new['type']!='audio' and old.get('width') and (old['width'],old.get('height'))!=(new['width'],new['height']):
        return f"크기가 달라요 ({old['width']}×{old.get('height')} → {new['width']}×{new['height']})."
    if type(old.get('hasAudio')) is bool and old['hasAudio']!=new['hasAudio']:
        return '원본에는 있던 오디오가 없어요.' if old['hasAudio'] else '원본에 없던 오디오가 있어요.'
    if new['type']=='image':return None
    if type(old.get('duration')) in (int,float) and abs(old['duration']-new['duration'])>0.49/fps:
        return f"길이가 달라요 ({old['duration']:.2f}초 → {new['duration']:.2f}초)."
    if math.floor(new['duration']*fps+1e-6)<math.floor(needed*fps+.5+1e-8):return '타임라인에서 쓰는 구간보다 짧아요.'
    return None
