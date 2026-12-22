"""Exact native timeline In/Out marks, preview or immutable-source approved copy."""
from uuid import uuid4

import track_matte
from edit_preflight import snapshot_revision
from edit_split_copy import _reserved_ids
from mcp_read_store import FPS, MAX_SECONDS, REVISION, ProjectStore, ReadFault, _id, _int, saved_export_bounds
from mcp_split_copy_store import PrivateApprovedCopyPublisher, _validated_result


def _validate(project_id,start_frame,end_frame_exclusive,expected_revision):
    _id(project_id)
    for value in (start_frame,end_frame_exclusive):
        _int(value,0,MAX_SECONDS*max(FPS),'INVALID_EXPORT_RANGE_MARKS')
    if not 0<=start_frame<end_frame_exclusive:raise ReadFault('INVALID_EXPORT_RANGE_MARKS')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')


class ExportRangeMarksStore(ProjectStore):
    """No source or renderer handles, only the exact saved project JSON."""

    def _preflight_export_marks(self,project_id,start_frame,end_frame_exclusive,expected_revision):
        _validate(project_id,start_frame,end_frame_exclusive,expected_revision)
        summary,tracks,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
        fps=summary['fps']
        known={t['trackId'] for t in tracks}
        for clip in project['clips']:
            matte=clip.get('trackMatte')
            if matte and (type(matte) is not dict or type(matte.get('track')) is not str or matte['track'] not in known):
                raise ReadFault('INVALID_PROJECT')
        # This is the actual HTTP range-render end (consumed matte tracks do
        # not extend the program), not the general timeline/guide duration.
        duration=round(track_matte.end_time(project)*fps)
        if end_frame_exclusive>duration:raise ReadFault('EXPORT_RANGE_OUTSIDE_PROGRAM')
        previous=saved_export_bounds(project.get('exportRange',{}),fps,duration)
        if (previous['startFrame'],previous['endFrameExclusive'])==(start_frame,end_frame_exclusive):
            raise ReadFault('EXPORT_RANGE_NO_CHANGE')
        return {'ok':True,'kind':'export_range_marks_preview','projectId':project_id,
                'revision':expected_revision,'fps':fps,'programDurationFrames':duration,
                'previousRange':previous,'targetRange':{'startFrame':start_frame,
                'endFrameExclusive':end_frame_exclusive,'status':'ready'},'sourceUnchanged':True},project

    def preview_export_range_marks(self,project_id,start_frame,end_frame_exclusive,expected_revision):
        with self._lock:
            plan,_=self._preflight_export_marks(project_id,start_frame,end_frame_exclusive,expected_revision)
        return plan


class ApprovedExportRangeMarksStore(PrivateApprovedCopyPublisher,ExportRangeMarksStore):
    """Publish one exact set of two marks into a distinct private project."""

    def __init__(self,data_root,approval):
        _validate(*approval)
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_export_range_marks_copy(self,project_id,start_frame,end_frame_exclusive,expected_revision):
        args=(project_id,start_frame,end_frame_exclusive,expected_revision)
        _validate(*args)
        if args!=self._approval:raise ReadFault('EXPORT_RANGE_MARKS_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            plan,project=self._preflight_export_marks(*args)
            pid=uuid4().hex
            if pid in _reserved_ids(project):raise ReadFault('ID_COLLISION')
            project['id']=pid
            project['exportRange']={'in':start_frame/plan['fps'],'out':end_frame_exclusive/plan['fps']}
            result,payload=_validated_result(plan|{'kind':'export_range_marks_copy','sourceProjectId':project_id,
                'sourceRevision':expected_revision,'projectId':pid,'revision':snapshot_revision(project),'project':project})
            self._publish(payload,pid,project_id,expected_revision)
            return {k:v for k,v in result.items() if k!='project'}
