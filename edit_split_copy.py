"""Build non-destructive copy payloads; no writer or transport hooks."""
from copy import deepcopy
from hashlib import sha256
import json

from edit_preflight import _canonical, _id, preview_split, preview_trim, preview_move_clip, preview_delete_clip, preview_duplicate_clip, preview_slip_clip

_MAX_COPY_JSON = 2 * 1024 * 1024  # Compact UTF-8 payload for the existing app's project limit.
_COPY_ERRORS = {
    'BAD_SNAPSHOT': 'The supplied Cut Studio project snapshot is malformed or beyond the preview limits.',
    'BAD_COPY_IDS': 'Supply valid copy IDs.',
    'TRACK_MISMATCH': 'The clip is not on the approved track.',
    'ID_COLLISION': 'The new IDs must be distinct and not used or referenced in the source project.',
    'COPY_TOO_LARGE': 'The resulting project exceeds the compact project payload limit.',
}


def _error(code):
    return {'ok': False, 'error': {'code': code, 'message': _COPY_ERRORS[code]}}


def _reserved_ids(project):
    """Reserve original identities and even currently dangling native clip references."""
    reserved = {project['id']}
    for family in ('tracks', 'assets', 'clips', 'markers'):
        rows = project.get(family, [])
        if isinstance(rows, list):
            reserved.update(row['id'] for row in rows
                            if isinstance(row, dict) and _id(row.get('id')))
    for clip in project['clips']:
        for key in ('trackId', 'assetId', 'lutId', 'avPeerId', 'avOriginId'):
            ref = clip.get(key)
            if _id(ref):
                reserved.add(ref)
        for key in ('transition', 'audioCrossfade'):
            relation = clip.get(key)
            if isinstance(relation, dict) and _id(relation.get('fromId')):
                reserved.add(relation['fromId'])
    return reserved


def split_copy(project, request, *, new_project_id=None, right_clip_id=None):
    """Recheck a guarded split and build a changed copy in memory.

    The caller supplies an authorized saved project snapshot and the exact
    reviewed preflight request, plus two fresh IDs. This function neither
    authorizes an action nor calls a filesystem, subprocess, renderer, or
    transport. Results do not alias any nested part of the caller's project.
    """
    try:
        result_project = json.loads(_canonical(project))
    except (ValueError, RecursionError, OverflowError):
        return _error('BAD_SNAPSHOT')
    check = preview_split(result_project, request.copy() if type(request) is dict else request)
    if check['ok'] is not True:
        return check
    if not _id(new_project_id) or not _id(right_clip_id):
        return _error('BAD_COPY_IDS')
    reserved = _reserved_ids(result_project)
    if new_project_id == right_clip_id or new_project_id in reserved or right_clip_id in reserved:
        return _error('ID_COLLISION')

    fps = check['fps']
    left, proposed_right = check['changes']
    right = proposed_right | {'clipId': right_clip_id}
    clips = result_project['clips']
    index = next(i for i, c in enumerate(clips) if c['id'] == check['clipId'])
    original = clips[index]

    def piece(row):
        # Native fields are seconds; derive them once from the approved integer table.
        clip = deepcopy(original)
        clip.update(id=row['clipId'], start=row['sequenceInFrame']/fps,
                    sourceIn=row['sourceInFrame']/fps,
                    duration=(row['sequenceOutFrame']-row['sequenceInFrame'])/fps)
        return clip

    clips[index:index+1] = [piece(left), piece(right)]
    result_project['id'] = new_project_id
    try:
        result_bytes = _canonical(result_project)
    except (ValueError, RecursionError, OverflowError):
        return _error('COPY_TOO_LARGE')
    if len(result_bytes) > _MAX_COPY_JSON:
        return _error('COPY_TOO_LARGE')
    return {
        'ok': True, 'kind': 'split_copy',
        'sourceProjectId': check['projectId'], 'sourceRevision': check['revision'],
        'projectId': new_project_id, 'revision': 'sha256:' + sha256(result_bytes).hexdigest(),
        'clipId': check['clipId'], 'atFrame': check['atFrame'], 'fps': fps,
        'before': check['before'], 'changes': [left, right], 'project': result_project,
    }

def _apply_trim_row(clip,row,fps):
    clip.update(start=row['sequenceInFrame']/fps, sourceIn=row['sourceInFrame']/fps,
                duration=(row['sequenceOutFrame']-row['sequenceInFrame'])/fps)


def trim_copy(project, request, *, new_project_id=None):
    """Build one exact shortening-only trim on an independent project snapshot."""
    try:
        copied = json.loads(_canonical(project))
    except (ValueError, RecursionError, OverflowError):
        return _error('BAD_SNAPSHOT')
    check = preview_trim(copied, request)
    if not check['ok']:
        return check
    if not _id(new_project_id):
        return _error('BAD_COPY_IDS')
    if new_project_id in _reserved_ids(copied):
        return _error('ID_COLLISION')
    row, = check['changes']
    fps = check['fps']
    clip = next(c for c in copied['clips'] if c['id'] == check['clipId'])
    _apply_trim_row(clip,row,fps)
    copied['id'] = new_project_id
    try:
        data = _canonical(copied)
    except (ValueError, RecursionError, OverflowError):
        return _error('COPY_TOO_LARGE')
    if len(data) > _MAX_COPY_JSON:
        return _error('COPY_TOO_LARGE')
    return {'ok': True, 'kind': 'trim_copy', 'sourceProjectId': check['projectId'],
            'sourceRevision': check['revision'], 'projectId': new_project_id,
            'revision': 'sha256:' + sha256(data).hexdigest(), 'clipId': check['clipId'],
            'fps': fps, 'ripple': False, 'before': check['before'], 'changes': [row], 'project': copied}

def move_copy(project, request, *, approved_track_id=None, new_project_id=None):
    """Build one same-track move in a detached copy using the exact shared plan."""
    try:
        copied = json.loads(_canonical(project))
    except (ValueError, RecursionError, OverflowError):
        return _error('BAD_SNAPSHOT')
    check = preview_move_clip(copied, request)
    if not check['ok']:
        return check
    row, = check['changes']
    if (not _id(approved_track_id) or approved_track_id != check['before']['trackId']
        or approved_track_id != row['trackId']):
        return _error('TRACK_MISMATCH')
    if not _id(new_project_id):
        return _error('BAD_COPY_IDS')
    if new_project_id in _reserved_ids(copied):
        return _error('ID_COLLISION')
    fps = check['fps']
    next(c for c in copied['clips'] if c['id'] == check['clipId'])['start'] = row['sequenceInFrame']/fps
    copied['id'] = new_project_id
    try:
        data = _canonical(copied)
    except (ValueError, RecursionError, OverflowError):
        return _error('COPY_TOO_LARGE')
    if len(data) > _MAX_COPY_JSON:
        return _error('COPY_TOO_LARGE')
    return {'ok': True, 'kind': 'move_copy', 'sourceProjectId': check['projectId'],
            'sourceRevision': check['revision'], 'projectId': new_project_id,
            'revision': 'sha256:' + sha256(data).hexdigest(), 'clipId': check['clipId'],
            'fps': fps, 'ripple': False, 'before': check['before'], 'changes': [row], 'project': copied}

def delete_copy(project, request, *, approved_track_id=None, new_project_id=None):
    """Build a detached copy without one approved clip; retain the source inventory."""
    try:
        copied = json.loads(_canonical(project))
    except (ValueError, RecursionError, OverflowError):
        return _error('BAD_SNAPSHOT')
    check = preview_delete_clip(copied, request)
    if not check['ok']:
        return check
    if not _id(approved_track_id) or approved_track_id != check['before']['trackId']:
        return _error('TRACK_MISMATCH')
    if not _id(new_project_id):
        return _error('BAD_COPY_IDS')
    if new_project_id in _reserved_ids(copied):
        return _error('ID_COLLISION')
    clips = copied['clips']
    index = next(i for i, clip in enumerate(clips) if clip['id'] == check['clipId'])
    del clips[index]  # Never alter any existing asset, remaining clip, track or marker.
    copied['id'] = new_project_id
    try:
        data = _canonical(copied)
    except (ValueError, RecursionError, OverflowError):
        return _error('COPY_TOO_LARGE')
    if len(data) > _MAX_COPY_JSON:
        return _error('COPY_TOO_LARGE')
    return {'ok': True, 'kind': 'delete_copy', 'sourceProjectId': check['projectId'],
            'sourceRevision': check['revision'], 'projectId': new_project_id,
            'revision': 'sha256:' + sha256(data).hexdigest(), 'clipId': check['clipId'],
            'fps': check['fps'], 'ripple': False, 'before': check['before'], 'changes': [], 'project': copied}

def duplicate_copy(project, request, *, approved_track_id=None, new_project_id=None, new_clip_id=None):
    """Apply a previewed duplicate into a detached native snapshot only."""
    try:
        copied = json.loads(_canonical(project))
    except (ValueError, RecursionError, OverflowError):
        return _error('BAD_SNAPSHOT')
    check = preview_duplicate_clip(copied, request)
    if not check['ok']:
        return check
    row, = check['changes']
    if (not _id(approved_track_id) or approved_track_id != check['before']['trackId']
        or approved_track_id != row['trackId']):
        return _error('TRACK_MISMATCH')
    if not _id(new_project_id) or not _id(new_clip_id):
        return _error('BAD_COPY_IDS')
    reserved = _reserved_ids(copied)
    if new_project_id == new_clip_id or new_project_id in reserved or new_clip_id in reserved:
        return _error('ID_COLLISION')
    fps = check['fps']
    clips = copied['clips']
    index = next(i for i,c in enumerate(clips) if c['id'] == check['clipId'])
    piece = deepcopy(clips[index])
    piece.update(id=new_clip_id,start=row['sequenceInFrame']/fps)
    clips.insert(index+1,piece)
    copied['id'] = new_project_id
    try:
        data = _canonical(copied)
    except (ValueError, RecursionError, OverflowError):
        return _error('COPY_TOO_LARGE')
    if len(data) > _MAX_COPY_JSON:
        return _error('COPY_TOO_LARGE')
    return {'ok': True, 'kind': 'duplicate_copy', 'sourceProjectId': check['projectId'],
            'sourceRevision': check['revision'], 'projectId': new_project_id,
            'revision': 'sha256:' + sha256(data).hexdigest(), 'clipId': check['clipId'],
            'fps': fps, 'ripple': False, 'before': check['before'],
            'changes': [row|{'clipId':new_clip_id}], 'project': copied}

def slip_copy(project,request,*,approved_track_id,new_project_id):
    """Apply the shared slip preflight to exactly one source offset in a copy."""
    try:
        copied=json.loads(_canonical(project))
    except (ValueError,RecursionError,OverflowError):
        return _error('BAD_SNAPSHOT')
    check=preview_slip_clip(copied,request)
    if not check['ok']:
        return check
    row,=check['changes']
    if not _id(approved_track_id) or not approved_track_id==check['before']['trackId']==row['trackId']:
        return _error('TRACK_MISMATCH')
    if not _id(new_project_id):
        return _error('BAD_COPY_IDS')
    if new_project_id in _reserved_ids(copied):
        return _error('ID_COLLISION')
    clip=next(c for c in copied['clips'] if c['id']==check['clipId'])
    fps=check['fps']
    clip['sourceIn']=row['sourceInFrame']/fps
    copied['id']=new_project_id
    try:
        data=_canonical(copied)
    except (ValueError,RecursionError,OverflowError):
        return _error('COPY_TOO_LARGE')
    if len(data)>_MAX_COPY_JSON:
        return _error('COPY_TOO_LARGE')
    return check|{'kind':'slip_copy','sourceProjectId':check['projectId'],'sourceRevision':check['revision'],
                  'projectId':new_project_id,'revision':'sha256:'+sha256(data).hexdigest(),'project':copied}

def apply_reduce_plans(project,reviewed,*,new_project_id):
    """Apply one trusted in-process preflight result; never accept plans from clients."""
    if not _id(new_project_id):
        return _error('BAD_COPY_IDS')
    if new_project_id in _reserved_ids(project):
        return _error('ID_COLLISION')
    try:
        copied=json.loads(_canonical(project))
    except (ValueError,RecursionError,OverflowError):
        return _error('BAD_SNAPSHOT')
    targets={plan['clipId']:plan for plan in reviewed['plans']}
    retained=[]
    for clip in copied['clips']:
        plan=targets.get(clip['id'])
        if plan is None:
            retained.append(clip)
        elif plan['kind']=='trim_preview':
            _apply_trim_row(clip,plan['changes'][0],reviewed['fps'])
            retained.append(clip)
    copied['clips']=retained
    copied['id']=new_project_id
    data=_canonical(copied)
    if len(data)>_MAX_COPY_JSON:
        return _error('COPY_TOO_LARGE')
    return reviewed|{'kind':'reduce_batch_copy','sourceProjectId':reviewed['projectId'],
            'sourceRevision':reviewed['revision'],'projectId':new_project_id,
            'revision':'sha256:'+sha256(data).hexdigest(),'project':copied}
