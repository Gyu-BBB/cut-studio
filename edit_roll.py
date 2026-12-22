"""Exact saved-revision roll between two ordinary adjacent timed clips."""
import json
import math

from edit_preflight import (_FPS, _MAX_SECONDS, _REV, _canonical, _frame, _id,
                            _preview_media_edit, snapshot_revision)

_FIELDS={'projectId','leftClipId','rightClipId','trackId','deltaFrames','expectedRevision'}


def _error(code):
    return {'ok':False,'error':{'code':code}}


def ordered_boundary_group(saved,revision,ordered_clip_ids,track_id,family):
    """Validate every timed leg, adjacency and external overlap on one saved track."""
    before=[]
    for cid in ordered_clip_ids:
        leg=_preview_media_edit(saved,{'projectId':saved['id'],'clipId':cid,
                               'expectedRevision':revision},mode='roll_leg')
        if not leg['ok']:
            return None,leg
        before.append(leg['before'])
    if any(row['trackId']!=track_id or row['kind']!=before[0]['kind'] for row in before):
        return None,_error(f'{family}_TRACK_MISMATCH')
    fps=saved['fps']
    if any(a['sequenceOutFrame']!=b['sequenceInFrame'] for a,b in zip(before,before[1:])):
        return None,_error(f'{family}_NOT_ADJACENT')
    low,high=before[0]['sequenceInFrame'],before[-1]['sequenceOutFrame']
    ids=set(ordered_clip_ids)
    for clip in saved['clips']:
        if clip['id'] in ids or clip.get('trackId')!=track_id:
            continue
        start,length=(_frame(clip.get(key),fps) for key in ('start','duration'))
        if start is None or length is None or length<1 or start+length>_MAX_SECONDS*fps:
            return None,_error('BAD_SNAPSHOT')
        if start<high and low<start+length:
            return None,_error(f'{family}_OVERLAP')
    return before,None


def _preview(project,request):
    if (type(request) is not dict or set(request)!=_FIELDS
        or not all(_id(request[k]) for k in ('projectId','leftClipId','rightClipId','trackId'))
        or request['leftClipId']==request['rightClipId']
        or type(request['deltaFrames']) is not int
        or not abs(request['deltaFrames'])<=_MAX_SECONDS*max(_FPS)
        or type(request['expectedRevision']) is not str or not _REV.fullmatch(request['expectedRevision'])):
        return None,_error('BAD_ROLL_REQUEST')
    try:
        saved=json.loads(_canonical(project))
        revision=snapshot_revision(saved)
    except (ValueError,RecursionError,OverflowError):
        return None,_error('BAD_SNAPSHOT')
    if saved.get('id')!=request['projectId']:
        return None,_error('PROJECT_MISMATCH')
    if revision!=request['expectedRevision']:
        return None,_error('STALE_REVISION')
    tid=request['trackId']
    before,error=ordered_boundary_group(saved,revision,(request['leftClipId'],request['rightClipId']),tid,'ROLL')
    if error:
        return None,error
    lhs,rhs=before
    low,cut,high=lhs['sequenceInFrame'],lhs['sequenceOutFrame'],rhs['sequenceOutFrame']
    fps=saved['fps']
    delta=request['deltaFrames']
    if not delta:
        return None,_error('ROLL_NO_CHANGE')
    target=cut+delta
    if not low<target<high:
        return None,_error('ROLL_SEQUENCE_RANGE_INVALID')
    assets={asset['id']:asset for asset in saved['assets']}
    earlier_out=lhs['sourceOutFrame']+delta
    later_in=rhs['sourceInFrame']+delta
    earlier_available=math.floor(assets[lhs['assetId']]['duration']*fps+1e-6)
    if earlier_out>earlier_available or later_in<0:
        return None,_error('ROLL_SOURCE_RANGE_INVALID')
    # Verify both source-length invariants explicitly. No duration/source clock
    # is inferred from filenames or from an unsaved browser state.
    if earlier_out-lhs['sourceInFrame']!=target-low or rhs['sourceOutFrame']-later_in!=high-target:
        return None,_error('ROLL_INVALID')
    changes=[lhs|{'role':'rolled_left','sequenceOutFrame':target,'sourceOutFrame':earlier_out},
             rhs|{'role':'rolled_right','sequenceInFrame':target,'sourceInFrame':later_in}]
    return saved,{'ok':True,'kind':'roll_cut_preview','projectId':saved['id'],'revision':revision,
                  'trackId':tid,'fps':fps,'deltaFrames':delta,'beforeCutFrame':cut,'targetCutFrame':target,
                  'before':before,'changes':changes}


def preview_roll_cut(project,request):
    return _preview(project,request)[1]


def roll_copy(project,request,*,new_project_id):
    saved,check=_preview(project,request)
    if not check['ok']:
        return check
    if not _id(new_project_id):
        return _error('BAD_COPY_IDS')
    from edit_split_copy import _reserved_ids
    if new_project_id in _reserved_ids(saved):
        return _error('ID_COLLISION')
    lhs,rhs=check['changes']; fps=check['fps']
    clips={clip['id']:clip for clip in saved['clips']}
    clips[lhs['clipId']]['duration']=(lhs['sequenceOutFrame']-lhs['sequenceInFrame'])/fps
    clips[rhs['clipId']].update(start=rhs['sequenceInFrame']/fps,
        duration=(rhs['sequenceOutFrame']-rhs['sequenceInFrame'])/fps,sourceIn=rhs['sourceInFrame']/fps)
    saved['id']=new_project_id
    try:
        revision=snapshot_revision(saved)
    except (ValueError,RecursionError,OverflowError):
        return _error('COPY_TOO_LARGE')
    return check|{'kind':'roll_copy','sourceProjectId':check['projectId'],'sourceRevision':check['revision'],
                  'projectId':new_project_id,'revision':revision,'project':saved}

def public_roll(result):
    """Geometry and identities only; exclude asset IDs, paths, and project data."""
    fields=('role','clipId','kind','trackId','sequenceInFrame','sequenceOutFrame','sourceInFrame','sourceOutFrame')
    return {k:v for k,v in result.items() if k not in ('project','before','changes')} | {
        key:[{field:row[field] for field in fields} for row in result[key]] for key in ('before','changes')
    }
