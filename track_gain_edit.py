"""Read-only exact saved track mixer preview, and one track gain copy in memory."""
import json

from edit_preflight import _REV, _canonical, _id, _index, _number, snapshot_revision

MIN_GAIN_DB=-36
MAX_GAIN_DB=12
MIN_GAIN_TENTHS=MIN_GAIN_DB*10
MAX_GAIN_TENTHS=MAX_GAIN_DB*10
_FIELDS={'projectId','trackId','gainTenthsDb','expectedRevision'}


def stored_gain_tenths(gain):
    """Read native saved mixer gain (zero by omission). No clamping/rounding bad snapshots."""
    if not _number(gain) or not MIN_GAIN_DB<=gain<=MAX_GAIN_DB or abs(gain-round(gain,1))>1e-8:
        return None
    return round(gain*10)


def _error(code):
    return {'ok':False,'error':{'code':code}}


def _preview(project,request):
    if (type(request) is not dict or set(request)!=_FIELDS
        or not _id(request['projectId']) or not _id(request['trackId'])
        or type(request['gainTenthsDb']) is not int or not MIN_GAIN_TENTHS<=request['gainTenthsDb']<=MAX_GAIN_TENTHS
        or type(request['expectedRevision']) is not str or not _REV.fullmatch(request['expectedRevision'])):
        return None,_error('BAD_TRACK_GAIN_REQUEST')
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
    if tracks is None:
        return None,_error('BAD_SNAPSHOT')
    track=tracks.get(request['trackId'])
    if track is None:
        return None,_error('TRACK_UNAVAILABLE')
    if track.get('type') not in ('visual','audio') or ('locked' in track and type(track['locked']) is not bool):
        return None,_error('BAD_SNAPSHOT')
    if track.get('role')=='caption':
        return None,_error('CAPTION_TRACK_UNSUPPORTED')
    if track.get('locked'):
        return None,_error('TRACK_LOCKED')
    current=stored_gain_tenths(track.get('audioGainDb',0))
    if current is None:
        return None,_error('BAD_SNAPSHOT')
    target=request['gainTenthsDb']
    if target==current:
        return None,_error('TRACK_GAIN_NO_CHANGE')
    return saved,{'ok':True,'kind':'track_gain_preview','projectId':saved['id'],'revision':revision,
                  'trackId':track['id'],'trackKind':track['type'],'beforeGainTenthsDb':current,
                  'targetGainTenthsDb':target}


def preview_track_gain(project,request):
    return _preview(project,request)[1]


def track_gain_copy(project,request,*,new_project_id):
    saved,check=_preview(project,request)
    if not check['ok']:
        return check
    if not _id(new_project_id):
        return _error('BAD_COPY_IDS')
    if _index(saved.get('clips'),180) is None:
        return _error('BAD_SNAPSHOT')
    from edit_split_copy import _reserved_ids
    if new_project_id in _reserved_ids(saved):
        return _error('ID_COLLISION')
    saved['id']=new_project_id
    track=next(row for row in saved['tracks'] if row['id']==check['trackId'])
    target=check['targetGainTenthsDb']
    if target:
        track['audioGainDb']=target/10
    else:
        track.pop('audioGainDb',None)
    try:
        revision=snapshot_revision(saved)
    except (ValueError,RecursionError,OverflowError):
        return _error('COPY_TOO_LARGE')
    return check|{'kind':'track_gain_copy','sourceProjectId':check['projectId'],
                  'sourceRevision':check['revision'],'projectId':new_project_id,
                  'revision':revision,'project':saved}
