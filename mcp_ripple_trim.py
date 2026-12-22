"""Exact native single-track ripple end shortening in a private saved copy."""
from uuid import uuid4

from edit_preflight import preview_trim, snapshot_revision
from edit_split_copy import _reserved_ids
from mcp_read_store import MAX_SECONDS, FPS, ProjectStore, ReadFault, _int
from mcp_ripple_delete import _validate as _validate_source, ordinary_ripple_clip, ripple_shifts
from mcp_split_copy_store import PrivateApprovedCopyPublisher, _validated_result


def _validate(project_id,clip_id,track_id,end_frame_exclusive,expected_revision):
    _validate_source(project_id,clip_id,track_id,expected_revision)
    _int(end_frame_exclusive,1,MAX_SECONDS*max(FPS),'RIPPLE_TRIM_RANGE_INVALID')


class RippleTrimStore(ProjectStore):
    def _plan_ripple_trim(self,project_id,clip_id,track_id,end_frame_exclusive,expected_revision,*,_sync_tracks=None):
        _validate(project_id,clip_id,track_id,end_frame_exclusive,expected_revision)
        summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
        before=ordinary_ripple_clip(project,project_id,clip_id,expected_revision)
        left,pivot=before['sequenceInFrame'],before['sequenceOutFrame']
        if not left<end_frame_exclusive<pivot:raise ReadFault('RIPPLE_TRIM_RANGE_INVALID')
        check=preview_trim(project,{'projectId':project_id,'clipId':clip_id,'startFrame':left,
            'endFrameExclusive':end_frame_exclusive,'expectedRevision':expected_revision})
        if not check['ok']:raise ReadFault(check['error']['code'])
        delta=pivot-end_frame_exclusive
        fps=summary['fps']
        changes=ripple_shifts(project,project_id,clip_id,track_id,expected_revision,fps,
                              before,left,pivot,delta,prefix='RIPPLE_TRIM' if _sync_tracks is None else 'SYNC_RIPPLE',
                              sync_tracks=_sync_tracks)
        retained=check['changes'][0]
        return {'ok':True,'kind':'ripple_trim_preview','projectId':project_id,'revision':expected_revision,
                'clipId':clip_id,'trackId':track_id,'fps':fps,'startFrame':left,
                'previousEndFrameExclusive':pivot,'targetEndFrameExclusive':end_frame_exclusive,
                'sourceInFrame':retained['sourceInFrame'],'sourceOutFrameExclusive':retained['sourceOutFrame'],
                'shiftByFrames':-delta,'shifted':changes,'sourceUnchanged':True},project

    def preview_ripple_trim(self,project_id,clip_id,track_id,end_frame_exclusive,expected_revision):
        with self._lock:
            plan,_=self._plan_ripple_trim(project_id,clip_id,track_id,end_frame_exclusive,expected_revision)
            return plan


class ApprovedRippleTrimStore(PrivateApprovedCopyPublisher,RippleTrimStore):
    def __init__(self,data_root,approval):
        _validate(*approval)
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_ripple_trim_copy(self,project_id,clip_id,track_id,end_frame_exclusive,expected_revision):
        args=(project_id,clip_id,track_id,end_frame_exclusive,expected_revision)
        _validate(*args)
        if args!=self._approval:raise ReadFault('RIPPLE_TRIM_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            plan,project=self._plan_ripple_trim(*args)
            return _publish_trim(self,plan,project,project_id,clip_id,expected_revision,'ripple_trim_copy')


def _publish_trim(store,plan,project,project_id,clip_id,expected_revision,kind):
    pid=uuid4().hex
    if pid in _reserved_ids(project):raise ReadFault('ID_COLLISION')
    fps=plan['fps']
    moves={row['clipId']:row['toFrame']/fps for row in plan['shifted']}
    project['id']=pid
    for clip in project['clips']:
        if clip['id']==clip_id:clip['duration']=(plan['targetEndFrameExclusive']-plan['startFrame'])/fps
        if clip['id'] in moves:clip['start']=moves[clip['id']]
    result,payload=_validated_result(plan|{'kind':kind,'sourceProjectId':project_id,
        'sourceRevision':expected_revision,'projectId':pid,'revision':snapshot_revision(project),'project':project})
    store._publish(payload,pid,project_id,expected_revision)
    return {k:v for k,v in result.items() if k!='project'}
