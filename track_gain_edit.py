"""Read-only exact saved track mixer previews and pure track-copy builders."""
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


def _mixer_snapshot(project,request,fields,*,allow_caption=False,allow_locked=False):
    if (type(request) is not dict or set(request)!=fields
        or not _id(request['projectId']) or not _id(request['trackId'])
        or type(request['expectedRevision']) is not str or not _REV.fullmatch(request['expectedRevision'])):
        return None,_error('BAD_TRACK_MIX_REQUEST')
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
    if track.get('role')=='caption' and not allow_caption:
        return None,_error('CAPTION_TRACK_UNSUPPORTED')
    if track.get('locked') and not allow_locked:
        return None,_error('TRACK_LOCKED')
    return (saved,revision,track),None


def _preview(project,request):
    if (type(request) is not dict or type(request.get('gainTenthsDb')) is not int
       or not MIN_GAIN_TENTHS<=request['gainTenthsDb']<=MAX_GAIN_TENTHS):
        return None,_error('BAD_TRACK_GAIN_REQUEST')
    state,error=_mixer_snapshot(project,request,_FIELDS)
    if error:
        return None,_error('BAD_TRACK_GAIN_REQUEST') if error['error']['code']=='BAD_TRACK_MIX_REQUEST' else error
    saved,revision,track=state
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
    target=check['targetGainTenthsDb']
    return _publishable_copy(saved,check,new_project_id,'audioGainDb',target/10 if target else None,'track_gain_copy')


def _publishable_copy(saved,check,new_project_id,field,value,kind):
    if not _id(new_project_id):
        return _error('BAD_COPY_IDS')
    if _index(saved.get('clips'),180) is None:
        return _error('BAD_SNAPSHOT')
    from edit_split_copy import _reserved_ids
    if new_project_id in _reserved_ids(saved):
        return _error('ID_COLLISION')
    saved['id']=new_project_id
    track=next(row for row in saved['tracks'] if row['id']==check['trackId'])
    if value is None:
        track.pop(field,None)
    else:
        track[field]=value
    try:
        revision=snapshot_revision(saved)
    except (ValueError,RecursionError,OverflowError):
        return _error('COPY_TOO_LARGE')
    return check|{'kind':kind,'sourceProjectId':check['projectId'],
                  'sourceRevision':check['revision'],'projectId':new_project_id,
                  'revision':revision,'project':saved}


_SOLO_FIELDS={'projectId','trackId','audioSolo','expectedRevision'}


def _solo_preview(project,request):
    if type(request) is not dict or type(request.get('audioSolo')) is not bool:
        return None,_error('BAD_TRACK_SOLO_REQUEST')
    state,error=_mixer_snapshot(project,request,_SOLO_FIELDS)
    if error:
        return None,_error('BAD_TRACK_SOLO_REQUEST') if error['error']['code']=='BAD_TRACK_MIX_REQUEST' else error
    saved,revision,track=state
    before=track.get('audioSolo',False)
    if type(before) is not bool:
        return None,_error('BAD_SNAPSHOT')
    target=request['audioSolo']
    if target==before:
        return None,_error('TRACK_SOLO_NO_CHANGE')
    return saved,{'ok':True,'kind':'track_solo_preview','projectId':saved['id'],'revision':revision,
                  'trackId':track['id'],'trackKind':track['type'],'beforeAudioSolo':before,
                  'targetAudioSolo':target}


def preview_track_solo(project,request):
    return _solo_preview(project,request)[1]


def track_solo_copy(project,request,*,new_project_id):
    saved,check=_solo_preview(project,request)
    if not check['ok']:
        return check
    return _publishable_copy(saved,check,new_project_id,'audioSolo',
                             True if check['targetAudioSolo'] else None,'track_solo_copy')

_MUTE_FIELDS={'projectId','trackId','muted','expectedRevision'}


def _mute_preview(project,request):
    if type(request) is not dict or type(request.get('muted')) is not bool:
        return None,_error('BAD_TRACK_MUTE_REQUEST')
    state,error=_mixer_snapshot(project,request,_MUTE_FIELDS,allow_caption=True)
    if error:
        return None,_error('BAD_TRACK_MUTE_REQUEST') if error['error']['code']=='BAD_TRACK_MIX_REQUEST' else error
    saved,revision,track=state
    before=track.get('muted',False)
    if type(before) is not bool:
        return None,_error('BAD_SNAPSHOT')
    target=request['muted']
    if target==before:
        return None,_error('TRACK_MUTE_NO_CHANGE')
    kind='caption' if track['type']=='visual' and track.get('role')=='caption' else track['type']
    return saved,{'ok':True,'kind':'track_mute_preview','projectId':saved['id'],'revision':revision,
                  'trackId':track['id'],'trackKind':kind,'beforeMuted':before,'targetMuted':target}


def preview_track_mute(project,request):
    return _mute_preview(project,request)[1]


def track_mute_copy(project,request,*,new_project_id):
    saved,check=_mute_preview(project,request)
    if not check['ok']:
        return check
    return _publishable_copy(saved,check,new_project_id,'muted',check['targetMuted'],'track_mute_copy')
