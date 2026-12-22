"""Exact native three-clip slide for ordinary adjacent timed clips."""
import json
import math

from edit_preflight import _FPS, _MAX_SECONDS, _REV, _canonical, _id, snapshot_revision
from edit_roll import ordered_boundary_group, public_roll

_FIELDS={'projectId','leftClipId','centerClipId','rightClipId','trackId','deltaFrames','expectedRevision'}


def _error(code):
    return {'ok':False,'error':{'code':code}}


def _preview(project,request):
    if (type(request) is not dict or set(request)!=_FIELDS
        or not all(_id(request[k]) for k in ('projectId','leftClipId','centerClipId','rightClipId','trackId'))
        or type(request['deltaFrames']) is not int or abs(request['deltaFrames'])>_MAX_SECONDS*max(_FPS)
        or type(request['expectedRevision']) is not str or not _REV.fullmatch(request['expectedRevision'])):
        return None,_error('BAD_SLIDE_REQUEST')
    ids=(request['leftClipId'],request['centerClipId'],request['rightClipId'])
    if len(set(ids))!=3:
        return None,_error('BAD_SLIDE_REQUEST')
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
    before,error=ordered_boundary_group(saved,revision,ids,tid,'SLIDE')
    if error:
        return None,error
    left,center,right=before
    fps=saved['fps']
    delta=request['deltaFrames']
    if delta==0:
        return None,_error('SLIDE_NO_CHANGE')
    start,end=center['sequenceInFrame'],center['sequenceOutFrame']
    low,high=left['sequenceInFrame'],right['sequenceOutFrame']
    new_start,new_end=start+delta,end+delta
    if not low<new_start<new_end<high:
        return None,_error('SLIDE_SEQUENCE_RANGE_INVALID')
    assets={row['id']:row for row in saved['assets']}
    left_out,right_in=left['sourceOutFrame']+delta,right['sourceInFrame']+delta
    if left_out>math.floor(assets[left['assetId']]['duration']*fps+1e-6) or right_in<0:
        return None,_error('SLIDE_SOURCE_RANGE_INVALID')
    if (left_out-left['sourceInFrame']!=new_start-low or right['sourceOutFrame']-right_in!=high-new_end
        or new_end-new_start!=end-start):
        return None,_error('SLIDE_INVALID')
    after=[left|{'role':'slide_left','sequenceOutFrame':new_start,'sourceOutFrame':left_out},
           center|{'role':'slide_center','sequenceInFrame':new_start,'sequenceOutFrame':new_end},
           right|{'role':'slide_right','sequenceInFrame':new_end,'sourceInFrame':right_in}]
    return saved,{'ok':True,'kind':'slide_clip_preview','projectId':saved['id'],'revision':revision,
                  'trackId':tid,'fps':fps,'deltaFrames':delta,'before':before,'changes':after}


def preview_slide_clip(project,request):
    return _preview(project,request)[1]


def slide_copy(project,request,*,new_project_id):
    saved,check=_preview(project,request)
    if not check['ok']:
        return check
    if not _id(new_project_id):
        return _error('BAD_COPY_IDS')
    from edit_split_copy import _reserved_ids
    if new_project_id in _reserved_ids(saved):
        return _error('ID_COLLISION')
    left,center,right=check['changes']
    fps=check['fps']
    clips={clip['id']:clip for clip in saved['clips']}
    clips[left['clipId']]['duration']=(left['sequenceOutFrame']-left['sequenceInFrame'])/fps
    clips[center['clipId']]['start']=center['sequenceInFrame']/fps
    clips[right['clipId']].update(start=right['sequenceInFrame']/fps,
        duration=(right['sequenceOutFrame']-right['sequenceInFrame'])/fps,sourceIn=right['sourceInFrame']/fps)
    saved['id']=new_project_id
    try:
        revision=snapshot_revision(saved)
    except (ValueError,RecursionError,OverflowError):
        return _error('COPY_TOO_LARGE')
    return check|{'kind':'slide_copy','sourceProjectId':check['projectId'],'sourceRevision':check['revision'],
                  'projectId':new_project_id,'revision':revision,'project':saved}


public_slide=public_roll  # Same redacted geometry row shape; never include asset IDs.
