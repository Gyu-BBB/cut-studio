"""Read-only OpenTimelineIO handoff preview, resolving only registered media."""
import json
import re

from otio_export import MEDIA, ORIGIN, _origin, _source

FORMAT = 'OTIO 가져오기는 효과·마커·전환이 없는 단일 무음 영상 트랙만 지원해요.'
MATCH = 'OTIO 원본을 현재 프로젝트의 미디어에서 찾을 수 없어요. 같은 컴퓨터의 동일한 원본을 선택하세요.'
RANGE = 'OTIO는 프로젝트와 동일한 24·25·30 FPS의 정수 프레임과 30분 이하 범위만 지원해요.'
ID = re.compile(r'[A-Za-z0-9_-]{1,64}')
ITEM = {'metadata','name','source_range','effects','markers','enabled','color'}


def _unique(pairs):
    result = {}
    for key, val in pairs:
        if key in result:
            raise ValueError(FORMAT)
        result[key] = val
    return result


def _object(node, schema, keys):
    if (not isinstance(node, dict) or node.get('OTIO_SCHEMA') != schema
            or set(node)-keys-{'OTIO_SCHEMA'}):
        raise ValueError(FORMAT)
    return node


def _descriptive(node):
    if node.get('metadata', {}) != {} or not isinstance(node.get('name',''),str):
        raise ValueError(FORMAT)


def _item(node,schema,extra=()):
    node = _object(node,schema,ITEM|set(extra))
    _descriptive(node)
    if (node.get('effects', []) != [] or node.get('markers', []) != []
            or node.get('enabled', True) is not True or node.get('color') is not None):
        raise ValueError(FORMAT)
    return node


def _frame(node, fps):
    obj = _object(node,'RationalTime.1',{'rate','value'})
    rate, value = obj.get('rate'), obj.get('value')
    if (type(rate) not in (int,float) or rate != fps
            or type(value) not in (int,float) or not 0 <= value <= 99_999_999 or int(value) != value):
        raise ValueError(RANGE)
    return int(value)


def _range(node,fps):
    obj = _object(node,'TimeRange.1',{'start_time','duration'})
    begin, length = (_frame(obj.get(k),fps) for k in ('start_time','duration'))
    if length < 1:
        raise ValueError(RANGE)
    return begin,length


def preview(payload, read_asset, probe, validate):
    if (not isinstance(payload,dict) or set(payload)!={'otio','assetIds','fps','width','height'}
            or not isinstance(payload['otio'],str) or len(payload['otio'])>1_000_000
            or len(payload['otio'].encode('utf-8'))>1_000_000):
        raise ValueError(FORMAT)
    fps,w,h = payload['fps'],payload['width'],payload['height']
    if type(fps) is not int or fps not in (24,25,30):
        raise ValueError(RANGE)
    if any(type(n) is not int for n in (w,h)):
        raise ValueError(MEDIA)
    ids = payload['assetIds']
    if (not isinstance(ids,list) or len(ids)>500
            or any(not isinstance(a,str) or not ID.fullmatch(a) for a in ids)
            or len(set(ids))!=len(ids)):
        raise ValueError(MATCH)
    try:
        timeline = json.loads(payload['otio'],object_pairs_hook=_unique)
    except (ValueError,RecursionError):
        raise ValueError(FORMAT) from None
    _object(timeline,'Timeline.1',{'metadata','name','global_start_time','tracks'})
    _descriptive(timeline)
    start_time=timeline.get('global_start_time')
    origin=_frame(start_time,fps) if start_time is not None else 0
    if origin>=86400*fps:raise ValueError(ORIGIN)
    clock={'aafTimecode':{'fps':fps,'startFrame':origin}} if origin else {}
    stack = _item(timeline.get('tracks'),'Stack.1',{'children'})
    children = stack.get('children')
    if stack.get('source_range') is not None or not isinstance(children,list) or len(children)!=1:
        raise ValueError(FORMAT)
    track = _item(children[0],'Track.1',{'kind','children'})
    children = track.get('children')
    if (track.get('kind')!='Video' or track.get('source_range') is not None
            or not isinstance(children,list) or not 1<=len(children)<=360):
        raise ValueError(FORMAT)
    cursor = gaps = 0
    cuts, urls = [], set()
    for item in children:
        if isinstance(item,dict) and item.get('OTIO_SCHEMA')=='Gap.1':
            _item(item,'Gap.1')
            start,length = _range(item.get('source_range'),fps)
            if start!=0:raise ValueError(RANGE)
            gaps+=1
        else:
            clip = _item(item,'Clip.2',{'media_references','active_media_reference_key'})
            start,length = _range(clip.get('source_range'),fps)
            refs,key = clip.get('media_references'),clip.get('active_media_reference_key')
            if not isinstance(key,str) or not isinstance(refs,dict) or set(refs)!={key}:
                raise ValueError(FORMAT)
            ref = _object(refs[key],'ExternalReference.1',{'metadata','name','available_range','available_image_bounds','target_url'})
            _descriptive(ref)
            if ref.get('available_image_bounds') is not None:
                raise ValueError(FORMAT)
            url = ref.get('target_url')
            # The URL is an opaque match key. Do not decode, resolve, or open it.
            if not isinstance(url,str) or not url.startswith('file:///') or len(url)>4096:
                raise ValueError(MATCH)
            cap = _range(ref['available_range'],fps) if ref.get('available_range') is not None else None
            if cap is not None and (cap[0]!=0 or start+length>cap[1]):
                raise ValueError(RANGE)
            urls.add(url)
            cuts.append((cursor,start,length,url,cap))
        cursor += length
        if cursor>30*60*fps:raise ValueError(RANGE)
    # A trailing gap would not survive Cut Studio's project-duration calculation.
    if not 1<=len(cuts)<=180 or len(urls)>24 or cuts[-1][0]+cuts[-1][2]!=cursor:
        raise ValueError(FORMAT)
    # Do not read registered media before verifying the entire same-day clock.
    _origin({'fps':fps,**clock},cursor)
    assets = {}
    for aid in ids:
        try:
            asset,path = read_asset(aid)
        except FileNotFoundError:
            continue
        key = path.as_uri()
        if key in urls:
            if key in assets:raise ValueError(MATCH)
            assets[key]=(aid,asset,path)
    if assets.keys()!=urls:
        raise ValueError(MATCH)
    sources = {}
    for key,(aid,asset,path) in assets.items():
        try:
            _,cap = _source(asset,path,probe,fps,w,h)
        except (OSError, ValueError):
            raise ValueError(MEDIA) from None
        sources[key]=(aid,cap)
    clips = []
    for i,(record,source,length,key,specified) in enumerate(cuts):
        aid,cap=sources[key]
        if source+length>cap or (specified is not None and specified[1]>cap):
            raise ValueError(RANGE)
        clips.append(dict(id=f'otio-{i+1}',trackId='v1',kind='video',assetId=aid,
                          start=record/fps,sourceIn=source/fps,duration=length/fps))
    project = validate(dict(version=1,name=timeline.get('name'),width=w,height=h,fps=fps,
        tracks=[dict(id='v1',name=track.get('name','V1'),type='visual')],clips=clips,
        assets=[dict(id=aid) for aid,_,_ in assets.values()],**clock))
    if _origin(project,cursor)!=origin:
        raise ValueError(ORIGIN)
    if ((project['width'],project['height'],project['fps'])!=(w,h,fps)
            or any(any(after[k]!=before[k] for k in ('start','sourceIn','duration','assetId'))
                   for before,after in zip(clips,project['clips'],strict=True))):
        raise ValueError(RANGE)
    return dict(project=project,cuts=len(cuts),gaps=gaps,frames=cursor)
