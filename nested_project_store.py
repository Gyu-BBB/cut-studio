"""Bounded native nested project storage and ordinary renderer adapter."""
from hashlib import sha256
import json
import re
from threading import Lock

import nested_preview
import nested_timeline

KEY = nested_timeline.KEY
LOCK = Lock()
BAD = '중첩 프로젝트 또는 형식이 올바르지 않아요.'
STALE = '프로젝트가 바뀌었어요. 다시 열어 최신 버전을 확인하세요.'
UNSUPPORTED = '중첩 프로젝트는 전용 저장·열기와 전체 H.264 출력만 지원해요.'
OWNED = re.compile(r'nest-native-[A-Za-z0-9_-]{1,42}')


def nested(project):
    return isinstance(project,dict) and KEY in project


def reject(project):
    if nested(project):
        raise ValueError(UNSUPPORTED)
    return project


def target(directory,id_):
    if type(id_) is not str or not OWNED.fullmatch(id_):raise ValueError(BAD)
    return directory/(id_+'.cutstudio.json')


def read_file(target_):
    if target_.is_symlink() or not target_.is_file():raise ValueError(BAD)
    with target_.open('rb') as f:
        raw=f.read(nested_preview.nested_sequences.MAX_BYTES+1)
    return nested_preview.read_request(raw)


def revision(project):
    try:
        data=json.dumps(project,sort_keys=True,ensure_ascii=True,allow_nan=False,separators=(',',':')).encode()
    except (ValueError,TypeError,RecursionError,OverflowError) as error:
        raise ValueError(BAD) from error
    if len(data)>nested_preview.nested_sequences.MAX_BYTES:raise ValueError(BAD)
    return sha256(data).hexdigest()


def materialize(project,validate,read_asset):
    if not nested(project) or type(project.get('id')) is not str or not OWNED.fullmatch(project['id']):
        raise ValueError(BAD)
    if (type(project.get('version')) is not int or project['version']!=1
            or (project.get('width'),project.get('height'),project.get('fps'))!=(1280,720,30)):
        raise ValueError(UNSUPPORTED)
    core={k:v for k,v in project.items() if k!=KEY}
    # First rollout refuses effects/routing, moving visuals and alternate
    # output settings. Legacy extra fields stay intact in the stored copy.
    if any(core.get(k) for k in ('trackAdjustment','trackColorAdjustment','trackGroups','audioCrossfades','transitions')):
        raise ValueError(UNSUPPORTED)
    native=validate(core)
    if len(native['assets'])>32 or any(c['start']+c['duration']>60+1e-8 for c in native['clips']):
        raise ValueError(UNSUPPORTED)
    for row in native['clips']:
        if row['kind'] not in ('image','audio'):
            raise ValueError(UNSUPPORTED)
        if row['kind']=='image' and any(row.get(k) for k in
                ('stampDocument','linkedSource','layerShadow','layerOutline','layerGloss','trackMatte',
                 'effects','transformKeys','motionKeys','sampledBlur','lutId','brushStrokes','vectorDocument',
                 'regionFill','maskCompound','maskKeys','maskFrameEdits','styleShadow')):
            raise ValueError(UNSUPPORTED)
    cap=set()
    for row in native['assets']:
        if row['type']!='image':continue
        asset,path=read_asset(row['id'])
        if (asset.get('hasAudio') is False and 1<=asset.get('width',0)<=4096
                and 1<=asset.get('height',0)<=4096 and nested_preview.static_png(path)):
            cap.add(row['id'])
    if any(c['kind']=='image' and c['assetId'] not in cap for c in native['clips']):
        raise ValueError(UNSUPPORTED)
    timeline=nested_timeline.parse(native,project[KEY],cap)
    if any(t['id']==timeline.track_id and t.get('role') for t in native['tracks']):
        raise ValueError(UNSUPPORTED)
    return timeline,validate(nested_timeline.project_for_render(native,timeline,cap)),sorted(cap)


def save(directory,request,validate,read_asset,write_json):
    if type(request) is not dict or set(request)!={'project','expectedRevision'} or not nested(request['project']):
        raise ValueError(BAD)
    project=request['project'];expected=request['expectedRevision'];id_=project.get('id')
    path=target(directory,id_)
    revision_=revision(project)
    timeline,_,still_ids=materialize(project,validate,read_asset)
    with LOCK:
        if path.exists() or path.is_symlink():
            previous=read_file(path)
            if not nested(previous) or previous.get('id')!=id_ or expected!=revision(previous):raise ValueError(STALE)
        elif expected is not None:
            raise ValueError(STALE)
        # Ensure no reopen failure due to the app writer's formatting.
        if len(json.dumps(project,ensure_ascii=False,indent=2).encode())+1>nested_preview.nested_sequences.MAX_BYTES:
            raise ValueError(BAD)
        write_json(path,project)
    return {'project':project,'revision':revision_,'graphRevision':timeline.revision,'stillAssetIds':still_ids}


def open_project(directory,id_,validate,read_asset):
    with LOCK:
        project=read_file(target(directory,id_))
    if not nested(project) or project.get('id')!=id_:raise ValueError(BAD)
    timeline,output,still_ids=materialize(project,validate,read_asset)
    return {'project':project,'revision':revision(project),'graphRevision':timeline.revision,'stillAssetIds':still_ids},output
