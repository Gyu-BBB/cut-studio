"""Bounded native single-track ripple deletion in a fresh private project."""
from uuid import uuid4

from edit_preflight import _frame, preview_delete_clip, snapshot_revision
from edit_split_copy import _reserved_ids
from mcp_read_store import REVISION, ProjectStore, ReadFault, _id
from mcp_split_copy_store import PrivateApprovedCopyPublisher, _validated_result

MAX_SHIFTED_CLIPS=8


def _validate(project_id,clip_id,track_id,expected_revision):
    for ident in (project_id,clip_id,track_id):_id(ident)
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')


def ordinary_ripple_clip(project,project_id,ident,expected_revision):
    check=preview_delete_clip(project,{'projectId':project_id,'clipId':ident,
                                        'expectedRevision':expected_revision})
    if not check['ok']:raise ReadFault(check['error']['code'])
    return check['before']


def ripple_shifts(project,project_id,clip_id,track_id,expected_revision,fps,removed,left,pivot,delta,*,prefix,sync_tracks=None):
    if removed['trackId']!=track_id:raise ReadFault(f'{prefix}_TRACK_MISMATCH')
    scope={track_id}
    if sync_tracks is not None:
        scope.update(sync_tracks)
        flagged=[]
        for track in project['tracks']:
            flag=track.get('syncRipple',False)
            if type(flag) is not bool:raise ReadFault('SYNC_RIPPLE_TRACK_STATE_INVALID')
            if flag and track['id']!=track_id:flagged.append(track['id'])
        if tuple(sorted(flagged))!=sync_tracks:raise ReadFault('SYNC_RIPPLE_TRACK_SET_MISMATCH')
    for t in project['tracks']:
        if sync_tracks is not None and t['id'] in scope and t.get('locked'):
            raise ReadFault('TRACK_LOCKED')
        if t['id'] in scope and t.get('role'):raise ReadFault(f'{prefix}_SPECIAL_ROLE')
        if sync_tracks is None and t['id']!=track_id and t.get('syncRipple'):raise ReadFault(f'{prefix}_SYNC_TRACK')
    shifted=[]
    for c in project['clips']:
        matte=c.get('trackMatte')
        if matte and (type(matte) is not dict or c['trackId'] in scope or any(matte.get('track')==tid for tid in scope)):
            raise ReadFault(f'{prefix}_MATTE')
        if c['id']==clip_id or c['trackId'] not in scope:continue
        at,length=(_frame(c.get(k),fps) for k in ('start','duration'))
        if at is None or length is None or length<1:raise ReadFault('BAD_SNAPSHOT')
        guard=left if c['trackId']==track_id else pivot-delta
        if at<pivot and at+length>guard:raise ReadFault(f'{prefix}_OVERLAP')
        if at>=pivot:shifted.append((at,at+length,c['id'],c['trackId']))
    if len(shifted)>MAX_SHIFTED_CLIPS:raise ReadFault(f'{prefix}_LIMIT')
    shifted.sort()
    last_end={}
    for at,end,_,tid in shifted:
        if at<last_end.get(tid,0):raise ReadFault(f'{prefix}_OVERLAP')
        last_end[tid]=end
    if sync_tracks is not None and not any(tid!=track_id for _,_,_,tid in shifted):
        raise ReadFault('SYNC_RIPPLE_NO_PEER_SHIFT')
    changes=[]
    for at,end,ident,tid in shifted:
        before=ordinary_ripple_clip(project,project_id,ident,expected_revision)
        changes.append({'clipId':ident,'fromFrame':at,'toFrame':at-delta,
            'endFrameExclusive':end-delta,'sourceInFrame':before['sourceInFrame'],
            'sourceOutFrameExclusive':before['sourceOutFrame']})
        if sync_tracks is not None:changes[-1]['trackId']=tid
    return changes


class RippleDeleteStore(ProjectStore):
    def _plan_ripple_delete(self,project_id,clip_id,track_id,expected_revision):
        _validate(project_id,clip_id,track_id,expected_revision)
        summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
        removed=ordinary_ripple_clip(project,project_id,clip_id,expected_revision)
        fps=summary['fps']
        left,pivot=removed['sequenceInFrame'],removed['sequenceOutFrame']
        delta=pivot-left
        changes=ripple_shifts(project,project_id,clip_id,track_id,expected_revision,fps,
                              removed,left,pivot,delta,prefix='RIPPLE_DELETE')
        return {'ok':True,'kind':'ripple_delete_preview','projectId':project_id,'revision':expected_revision,
            'clipId':clip_id,'trackId':track_id,'fps':fps,'removeStartFrame':left,
            'removeEndFrameExclusive':pivot,'shiftByFrames':-delta,'shifted':changes,
            'sourceUnchanged':True},project

    def preview_ripple_delete(self,project_id,clip_id,track_id,expected_revision):
        with self._lock:
            plan,_=self._plan_ripple_delete(project_id,clip_id,track_id,expected_revision)
            return plan


class ApprovedRippleDeleteStore(PrivateApprovedCopyPublisher,RippleDeleteStore):
    def __init__(self,data_root,approval):
        _validate(*approval)
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_ripple_delete_copy(self,project_id,clip_id,track_id,expected_revision):
        args=(project_id,clip_id,track_id,expected_revision)
        _validate(*args)
        if args!=self._approval:raise ReadFault('RIPPLE_DELETE_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            plan,project=self._plan_ripple_delete(*args)
            pid=uuid4().hex
            if pid in _reserved_ids(project):raise ReadFault('ID_COLLISION')
            moves={row['clipId']:row['toFrame']/plan['fps'] for row in plan['shifted']}
            project['id']=pid
            project['clips']=[c|{'start':moves[c['id']]} if c['id'] in moves else c
                              for c in project['clips'] if c['id']!=clip_id]
            result,payload=_validated_result(plan|{'kind':'ripple_delete_copy','sourceProjectId':project_id,
                'sourceRevision':expected_revision,'projectId':pid,'revision':snapshot_revision(project),'project':project})
            self._publish(payload,pid,project_id,expected_revision)
            return {k:v for k,v in result.items() if k!='project'}
