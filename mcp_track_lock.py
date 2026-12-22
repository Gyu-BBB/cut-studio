"""An explicit native track edit lock in a separate private saved project."""
from uuid import uuid4

from mcp_read_store import REVISION, ProjectStore, ReadFault, _id
from mcp_split_copy_store import PrivateApprovedCopyPublisher, _validated_result
from track_gain_edit import _mixer_snapshot, _publishable_copy

_FIELDS={'projectId','trackId','locked','expectedRevision'}


def _validate(project_id,track_id,locked,expected_revision):
    _id(project_id);_id(track_id)
    if type(locked) is not bool:raise ReadFault('INVALID_TRACK_LOCK_ARGUMENTS')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')


class TrackLockStore(ProjectStore):
    def _plan_track_lock(self,project_id,track_id,locked,expected_revision):
        _validate(project_id,track_id,locked,expected_revision)
        summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
        state,error=_mixer_snapshot(project,{'projectId':project_id,'trackId':track_id,
            'locked':locked,'expectedRevision':expected_revision},_FIELDS,allow_caption=True,allow_locked=True)
        if error:raise ReadFault(error['error']['code'])
        saved,revision,track=state
        before=track.get('locked',False)
        if before==locked:raise ReadFault('TRACK_LOCK_NO_CHANGE')
        return {'ok':True,'kind':'track_lock_preview','projectId':project_id,'revision':revision,
                'trackId':track_id,'trackKind':track['type'],'beforeLocked':before,
                'targetLocked':locked,'sourceUnchanged':True},saved

    def preview_track_lock(self,project_id,track_id,locked,expected_revision):
        with self._lock:
            preview,_=self._plan_track_lock(project_id,track_id,locked,expected_revision)
            return preview


class ApprovedTrackLockStore(PrivateApprovedCopyPublisher,TrackLockStore):
    def __init__(self,data_root,approval):
        _validate(*approval)
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_track_lock_copy(self,project_id,track_id,locked,expected_revision):
        args=(project_id,track_id,locked,expected_revision)
        _validate(*args)
        if args!=self._approval:raise ReadFault('TRACK_LOCK_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            plan,project=self._plan_track_lock(*args)
            result,payload=_validated_result(_publishable_copy(
                project,plan,uuid4().hex,'locked',locked,'track_lock_copy'))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:value for key,value in result.items() if key!='project'}
