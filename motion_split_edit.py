"""One native whole-frame split of a simple existing position-animation still."""
from copy import deepcopy

from clip_volume_edit import _checked_clip, _error
from edit_preflight import _frame, _id, _MAX_SECONDS, snapshot_revision
from edit_split_copy import _reserved_ids
from motion import split_linear_endpoints
from position_keys_edit import _neutral_still_length

_FIELDS={'projectId','clipId','trackId','atFrame','expectedRevision'}


def _preview(project,request):
    if type(request) is not dict or type(request.get('atFrame')) is not int:
        return None,None,_error('BAD_MOTION_SPLIT_REQUEST')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:return None,None,error
    saved,revision,clip,track,clips,assets=state
    neutral={k:v for k,v in clip.items() if k!='motionKeys'}
    length,error=_neutral_still_length(saved,neutral,track,clips|{clip['id']:neutral},assets)
    if error:return None,None,error
    fps=saved['fps']; start=_frame(clip['start'],fps);at=request['atFrame'];end=start+length
    if not start<at<end or end>_MAX_SECONDS*fps:
        return None,None,_error('MOTION_SPLIT_FRAME_NOT_INTERIOR')
    left,right=at-start,end-at
    split=split_linear_endpoints(clip.get('motionKeys'),left/length)
    if split is None or clip.get('transition') is not None:
        return None,None,_error('MOTION_SPLIT_SCOPE')
    return saved,split,{'ok':True,'kind':'motion_split_preview','projectId':saved['id'],'revision':revision,
                        'clipId':clip['id'],'trackId':track['id'],'fps':fps,'atFrame':at,
                        'leftFrames':left,'rightFrames':right}


def preview_motion_split(project,request):
    return _preview(project,request)[2]


def motion_split_copy(project,request,*,new_project_id,right_clip_id):
    saved,split,check=_preview(project,request)
    if not check['ok']:return check
    if not _id(new_project_id) or not _id(right_clip_id):
        return _error('BAD_COPY_IDS')
    reserved=_reserved_ids(saved)
    if new_project_id==right_clip_id or new_project_id in reserved or right_clip_id in reserved:
        return _error('ID_COLLISION')
    fps=check['fps'];clips=saved['clips']
    index=next(i for i,c in enumerate(clips) if c['id']==check['clipId'])
    right=deepcopy(clips[index])
    clips[index].update(duration=check['leftFrames']/fps,motionKeys=split[0])
    right.update(id=right_clip_id,start=check['atFrame']/fps,duration=check['rightFrames']/fps,
                 sourceIn=0,motionKeys=split[1])
    clips.insert(index+1,right)
    saved['id']=new_project_id
    try:revision=snapshot_revision(saved)
    except (ValueError,RecursionError,OverflowError):return _error('COPY_TOO_LARGE')
    return check|{'kind':'motion_split_copy','projectId':new_project_id,'revision':revision,
                  'sourceProjectId':check['projectId'],'sourceRevision':check['revision'],
                  'rightClipId':right_clip_id,'project':saved}
