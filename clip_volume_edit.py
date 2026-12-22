"""Exact saved clip volume: metadata only, no media reads or effect edits."""
import json

from edit_preflight import _REV, _canonical, _id, _index, _number, snapshot_revision

VOLUME_MIN=0
VOLUME_MAX=2
VOLUME_DEFAULT=1
VOLUME_PERCENT_MIN=100*VOLUME_MIN
VOLUME_PERCENT_MAX=100*VOLUME_MAX
_FIELDS={'projectId','clipId','trackId','volumePercent','expectedRevision'}


def _error(code):
    return {'ok':False,'error':{'code':code}}


def _checked_clip(project,request,fields):
    if (type(request) is not dict or set(request)!=fields
        or not all(_id(request[k]) for k in ('projectId','clipId','trackId'))
        or type(request['expectedRevision']) is not str or not _REV.fullmatch(request['expectedRevision'])):
        return None,_error('BAD_CLIP_METADATA_REQUEST')
    try:
        saved=json.loads(_canonical(project))
        revision=snapshot_revision(saved)
    except (ValueError,RecursionError,OverflowError):
        return None,_error('BAD_SNAPSHOT')
    if type(saved.get('version')) is not int or saved['version']!=1 or not _id(saved.get('id')):
        return None,_error('BAD_SNAPSHOT')
    if saved['id']!=request['projectId']:
        return None,_error('PROJECT_MISMATCH')
    if revision!=request['expectedRevision']:
        return None,_error('STALE_REVISION')
    tracks=_index(saved.get('tracks'),16,1)
    clips=_index(saved.get('clips'),180)
    assets=_index(saved.get('assets'),500)
    if tracks is None or clips is None or assets is None:
        return None,_error('BAD_SNAPSHOT')
    clip=clips.get(request['clipId'])
    if clip is None:
        return None,_error('CLIP_UNKNOWN')
    tid=clip.get('trackId')
    track=tracks.get(tid) if _id(tid) else None
    if not track or track.get('type') not in ('audio','visual') or ('locked' in track and type(track['locked']) is not bool):
        return None,_error('BAD_SNAPSHOT')
    if tid!=request['trackId']:
        return None,_error('TRACK_MISMATCH')
    if track.get('locked'):
        return None,_error('TRACK_LOCKED')
    return (saved,revision,clip,track,clips,assets),None


def _preview(project,request):
    if (type(request) is not dict or type(request.get('volumePercent')) is not int
        or not VOLUME_PERCENT_MIN<=request['volumePercent']<=VOLUME_PERCENT_MAX):
        return None,_error('BAD_CLIP_VOLUME_REQUEST')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:
        return None,_error('BAD_CLIP_VOLUME_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error
    saved,revision,clip,track,clips,assets=state
    tid=track['id']
    kind=clip.get('kind')
    if kind not in ('video','audio') or track.get('role')=='caption':
        return None,_error('UNSUPPORTED_KIND')
    if (track['type']=='audio')!=(kind=='audio'):
        return None,_error('BAD_SNAPSHOT')
    if (any(clip.get(k) for k in ('avPeerId','audioFromVideo','audioDetached','avOriginId'))
        or any(p.get('avPeerId')==clip['id'] or p.get('avOriginId')==clip['id'] for p in clips.values())):
        return None,_error('LINKED_MEDIA')
    if (clip.get('speedCurve') or clip.get('reverseVideo') or clip.get('reverseAudio')
        or clip.get('ratePercent',100)!=100 or clip.get('freezeAt') is not None):
        return None,_error('RETIME_UNSUPPORTED')
    aid=clip.get('assetId')
    asset=assets.get(aid) if _id(aid) else None
    if not asset or asset.get('type')!=kind or (kind=='video' and asset.get('hasAudio') is not True):
        return None,_error('CLIP_AUDIO_UNAVAILABLE')
    before=clip.get('volume',VOLUME_DEFAULT)
    if not _number(before) or not VOLUME_MIN<=before<=VOLUME_MAX:
        return None,_error('BAD_SNAPSHOT')
    target=request['volumePercent']
    if before==target/100:
        return None,_error('CLIP_VOLUME_NO_CHANGE')
    return saved,{'ok':True,'kind':'clip_volume_preview','projectId':saved['id'],'revision':revision,
                  'clipId':clip['id'],'trackId':tid,'clipKind':kind,'beforeVolumeScalar':before,
                  'targetVolumePercent':target}


def preview_clip_volume(project,request):
    return _preview(project,request)[1]


def clip_volume_copy(project,request,*,new_project_id):
    saved,check=_preview(project,request)
    if not check['ok']:
        return check
    if not _id(new_project_id):
        return _error('BAD_COPY_IDS')
    from edit_split_copy import _reserved_ids
    if new_project_id in _reserved_ids(saved):
        return _error('ID_COLLISION')
    saved['id']=new_project_id
    clip=next(c for c in saved['clips'] if c['id']==check['clipId'])
    clip['volume']=check['targetVolumePercent']/100
    try:
        revision=snapshot_revision(saved)
    except (ValueError,RecursionError,OverflowError):
        return _error('COPY_TOO_LARGE')
    return check|{'kind':'clip_volume_copy','sourceProjectId':check['projectId'],
                  'sourceRevision':check['revision'],'projectId':new_project_id,
                  'revision':revision,'project':saved}


def clip_fields_copy(saved,check,new_project_id,fields,copy_kind):
    if not _id(new_project_id):
        return _error('BAD_COPY_IDS')
    from edit_split_copy import _reserved_ids
    if new_project_id in _reserved_ids(saved):
        return _error('ID_COLLISION')
    saved['id']=new_project_id
    clip=next(c for c in saved['clips'] if c['id']==check['clipId'])
    clip.update(fields)
    try:
        revision=snapshot_revision(saved)
    except (ValueError,RecursionError,OverflowError):
        return _error('COPY_TOO_LARGE')
    return check|{'kind':copy_kind,'sourceProjectId':check['projectId'],
                  'sourceRevision':check['revision'],'projectId':new_project_id,'revision':revision,'project':saved}
