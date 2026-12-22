"""Shared saved-project preflight and pure native plain-marker copy builder."""
import json

from edit_preflight import _FPS, _MAX_SECONDS, _REV, _canonical, _frame, _id, _index, snapshot_revision

MAX_MARKERS=100
MARKER_KIND='plain'
DEFAULT_NAME='마커'
_FIELDS={'projectId','expectedRevision','frame','markerKind'}


def _bounds(count,fps,frame,kind):
    """Match the native authoring contract, independent of any project/UI/label."""
    if kind!=MARKER_KIND:
        return 'MARKER_KIND_UNSUPPORTED'
    if type(fps) is not int or fps not in _FPS or type(count) is not int or not 0<=count<=MAX_MARKERS:
        return 'BAD_SNAPSHOT'
    if type(frame) is not int or not 0<=frame<=fps*_MAX_SECONDS:
        return 'MARKER_FRAME_INVALID'
    return None


def frame_bounds(count,fps,frame,kind):
    return _bounds(count,fps,frame,kind) or ('MARKER_LIMIT' if count>=MAX_MARKERS else None)


def move_bounds(count,fps,before,target):
    if code:=_bounds(count,fps,target,MARKER_KIND):
        return code
    if not count or _bounds(count,fps,before,MARKER_KIND):
        return 'BAD_SNAPSHOT'
    return 'MARKER_MOVE_NO_CHANGE' if before==target else None


def _error(code):
    return {'ok':False,'error':{'code':code}}


def _saved_snapshot(project,request,fields):
    if (type(request) is not dict or set(request)!=fields or not _id(request['projectId'])
        or type(request['expectedRevision']) is not str or not _REV.fullmatch(request['expectedRevision'])):
        return None,_error('BAD_MARKER_REQUEST')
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
    markers=saved.get('markers',[])
    fps=saved.get('fps')
    if type(fps) is not int or fps not in _FPS or _index(markers,MAX_MARKERS) is None:
        return None,_error('BAD_SNAPSHOT')
    frames=[_frame(row.get('time'),fps) for row in markers]
    if any(frame is None for frame in frames):
        return None,_error('BAD_SNAPSHOT')
    return (saved,revision,markers,fps,frames),None


def _project_and_preview(project,request):
    state,error=_saved_snapshot(project,request,_FIELDS)
    if error:
        return None,error
    saved,revision,markers,fps,frames=state
    frame,kind=request['frame'],request['markerKind']
    if code:=frame_bounds(len(markers),fps,frame,kind):
        return None,_error(code)
    return saved,{'ok':True,'kind':'marker_placement_preview','projectId':saved['id'],'revision':revision,
                  'fps':fps,'frame':frame,'markerKind':kind,'markerCountBefore':len(markers),
                  'plannedMarkerCount':len(markers)+1,'sameFrameMarkerCount':frames.count(frame)}


def preview_marker_placement(project,request):
    return _project_and_preview(project,request)[1]


def marker_copy(project,request,*,new_project_id,new_marker_id):
    """Reuse the exact preflight. Managed IDs and a fixed native label only."""
    saved,check=_project_and_preview(project,request)
    if not check['ok']:
        return check
    if not _id(new_project_id) or not _id(new_marker_id):
        return _error('BAD_COPY_IDS')
    if _index(saved.get('clips'),180) is None:
        return _error('BAD_SNAPSHOT')
    from edit_split_copy import _reserved_ids
    reserved=_reserved_ids(saved)
    if new_project_id==new_marker_id or new_project_id in reserved or new_marker_id in reserved:
        return _error('ID_COLLISION')
    saved['id']=new_project_id
    saved.setdefault('markers',[]).append({'id':new_marker_id,'name':DEFAULT_NAME,'time':check['frame']/check['fps']})
    try:
        revision=snapshot_revision(saved)
    except (ValueError,RecursionError,OverflowError):
        return _error('COPY_TOO_LARGE')
    return {'ok':True,'kind':'marker_copy','sourceProjectId':check['projectId'],'sourceRevision':check['revision'],
            'projectId':new_project_id,'revision':revision,'project':saved,'markerId':new_marker_id,
            **{k:check[k] for k in ('fps','frame','markerKind','markerCountBefore','plannedMarkerCount','sameFrameMarkerCount')}}

_MOVE_FIELDS={'projectId','expectedRevision','markerId','targetFrame'}


def _move_preview(project,request):
    state,error=_saved_snapshot(project,request,_MOVE_FIELDS)
    if error:
        return None,error
    saved,revision,markers,fps,frames=state
    marker_id,target=request['markerId'],request['targetFrame']
    if not _id(marker_id):
        return None,_error('BAD_MARKER_REQUEST')
    index=next((i for i,m in enumerate(markers) if m['id']==marker_id),None)
    if index is None:
        return None,_error('MARKER_UNAVAILABLE')
    before=frames[index]
    if code:=move_bounds(len(markers),fps,before,target):
        return None,_error(code)
    return saved,{'ok':True,'kind':'marker_move_preview','projectId':saved['id'],'revision':revision,
                  'markerId':marker_id,'fps':fps,'fromFrame':before,'targetFrame':target,
                  'markerCount':len(markers),'targetPeerCount':frames.count(target)}


def preview_marker_move(project, request):
    return _move_preview(project,request)[1]


def marker_move_copy(project, request, *, new_project_id):
    saved,check=_move_preview(project,request)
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
    marker=next(m for m in saved['markers'] if m['id']==check['markerId'])
    marker['time']=check['targetFrame']/check['fps']
    try:
        revision=snapshot_revision(saved)
    except (ValueError,RecursionError,OverflowError):
        return _error('COPY_TOO_LARGE')
    return check|{'kind':'marker_move_copy','sourceProjectId':check['projectId'],
                  'sourceRevision':check['revision'],'projectId':new_project_id,
                  'revision':revision,'project':saved}

_OMIT_FIELDS={'projectId','expectedRevision','markerId'}


def _omit_preview(project,request):
    state,error=_saved_snapshot(project,request,_OMIT_FIELDS)
    if error:
        return None,error
    saved,revision,markers,fps,frames=state
    marker_id=request['markerId']
    if not _id(marker_id):
        return None,_error('BAD_MARKER_REQUEST')
    index=next((i for i,m in enumerate(markers) if m['id']==marker_id),None)
    if index is None:
        return None,_error('MARKER_UNAVAILABLE')
    frame=frames[index]
    return (saved,index),{'ok':True,'kind':'marker_omission_preview','projectId':saved['id'],
                          'revision':revision,'markerId':marker_id,'fps':fps,'frame':frame,
                          'markerCountBefore':len(markers),'plannedMarkerCount':len(markers)-1,
                          'remainingSameFrameMarkerCount':frames.count(frame)-1}


def preview_marker_omission(project,request):
    return _omit_preview(project,request)[1]


def marker_omit_copy(project,request,*,approved_frame,new_project_id):
    state,check=_omit_preview(project,request)
    if not check['ok']:
        return check
    if type(approved_frame) is not int or check['frame']!=approved_frame:
        return _error('MARKER_FRAME_MISMATCH')
    if not _id(new_project_id):
        return _error('BAD_COPY_IDS')
    saved,index=state
    if _index(saved.get('clips'),180) is None:
        return _error('BAD_SNAPSHOT')
    from edit_split_copy import _reserved_ids
    if new_project_id in _reserved_ids(saved):
        return _error('ID_COLLISION')
    saved['id']=new_project_id
    del saved['markers'][index]
    try:
        revision=snapshot_revision(saved)
    except (ValueError,RecursionError,OverflowError):
        return _error('COPY_TOO_LARGE')
    return check|{'kind':'marker_omit_copy','sourceProjectId':check['projectId'],
                  'sourceRevision':check['revision'],'projectId':new_project_id,
                  'revision':revision,'project':saved}
