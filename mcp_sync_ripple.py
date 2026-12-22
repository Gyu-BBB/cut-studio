"""One exact native end shortening with existing opt-in sync-ripple peers."""
from mcp_read_store import ReadFault, _id
from mcp_ripple_trim import RippleTrimStore, _validate as _validate_trim, _publish_trim
from mcp_split_copy_store import PrivateApprovedCopyPublisher

MAX_SYNC_TRACKS=3


def _validate(project_id,clip_id,track_id,end_frame_exclusive,sync_track_ids,expected_revision):
    _validate_trim(project_id,clip_id,track_id,end_frame_exclusive,expected_revision)
    if type(sync_track_ids) is not list or not 1<=len(sync_track_ids)<=MAX_SYNC_TRACKS:
        raise ReadFault('INVALID_SYNC_RIPPLE_TRACK_SET')
    for tid in sync_track_ids:_id(tid)
    if sorted(set(sync_track_ids))!=sync_track_ids or track_id in sync_track_ids:
        raise ReadFault('INVALID_SYNC_RIPPLE_TRACK_SET')
    return tuple(sync_track_ids)


class SyncRippleTrimStore(RippleTrimStore):
    def _plan_sync_ripple_trim(self,project_id,clip_id,track_id,end_frame_exclusive,sync_track_ids,expected_revision):
        peer_ids=_validate(project_id,clip_id,track_id,end_frame_exclusive,sync_track_ids,expected_revision)
        plan,project=super()._plan_ripple_trim(project_id,clip_id,track_id,end_frame_exclusive,expected_revision,
                                               _sync_tracks=peer_ids)
        return plan|{'kind':'sync_ripple_trim_preview','syncTrackIds':list(peer_ids)},project

    def preview_sync_ripple_trim(self,project_id,clip_id,track_id,end_frame_exclusive,sync_track_ids,expected_revision):
        with self._lock:
            plan,_=self._plan_sync_ripple_trim(project_id,clip_id,track_id,end_frame_exclusive,
                                               sync_track_ids,expected_revision)
            return plan


class ApprovedSyncRippleTrimStore(PrivateApprovedCopyPublisher,SyncRippleTrimStore):
    def __init__(self,data_root,approval):
        ids=_validate(*approval)
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval[:4]+(ids,approval[-1])
        self._used=False

    def apply_approved_sync_ripple_trim_copy(self,project_id,clip_id,track_id,end_frame_exclusive,
                                             sync_track_ids,expected_revision):
        args=(project_id,clip_id,track_id,end_frame_exclusive,sync_track_ids,expected_revision)
        ids=_validate(*args)
        if args[:4]+(ids,expected_revision)!=self._approval:raise ReadFault('SYNC_RIPPLE_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            plan,project=self._plan_sync_ripple_trim(*args)
            return _publish_trim(self,plan,project,project_id,clip_id,expected_revision,'sync_ripple_trim_copy')
