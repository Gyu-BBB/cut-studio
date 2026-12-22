"""One native same-kind up/down swap of an empty track in a private copy."""
from uuid import uuid4

from edit_preflight import snapshot_revision
from edit_split_copy import _reserved_ids
from mcp_read_store import REVISION, ProjectStore, ReadFault, _id
from mcp_split_copy_store import PrivateApprovedCopyPublisher, _validated_result


def _validate(project_id, track_id, neighbor_id, direction, expected_revision):
    for item in (project_id, track_id, neighbor_id):
        _id(item)
    if track_id == neighbor_id or direction not in ('up', 'down'):
        raise ReadFault('INVALID_TRACK_ORDER')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')


class TrackOrderStore(ProjectStore):
    def _plan_track_order(self, project_id, track_id, neighbor_id, direction, expected_revision):
        _validate(project_id, track_id, neighbor_id, direction, expected_revision)
        summary, tracks, _, project = self._read(project_id, include_project=True)
        if summary['revision'] != expected_revision:
            raise ReadFault('REVISION_MISMATCH')
        if len(tracks) < 2:
            raise ReadFault('TRACK_ORDER_BOUNDARY')
        indices = {track['trackId']:i for i, track in enumerate(tracks)}
        if track_id not in indices or neighbor_id not in indices:
            raise ReadFault('TRACK_NOT_FOUND')
        old, peer = indices[track_id], indices[neighbor_id]
        track_type = tracks[old]['type']
        # The settings list reverses native stacking order. Up therefore
        # means a higher saved array position, skipping the other kind.
        candidates = range(old+1,len(tracks)) if direction == 'up' else range(old-1,-1,-1)
        target = next((i for i in candidates if tracks[i]['type'] == track_type), None)
        if target is None:
            raise ReadFault('TRACK_ORDER_BOUNDARY')
        if peer != target:
            raise ReadFault('TRACK_ORDER_NEIGHBOR_MISMATCH')
        if any(tracks[i]['locked'] for i in (old, peer)):
            raise ReadFault('TRACK_LOCKED')
        if any(project['tracks'][i].get('role') for i in (old, peer)):
            raise ReadFault('TRACK_ORDER_SPECIAL_ROLE')
        if any(c['trackId'] == track_id for c in project['clips']):
            raise ReadFault('TRACK_NOT_EMPTY')
        for clip in project['clips']:
            matte = clip.get('trackMatte')
            if matte and (type(matte) is not dict or matte.get('track') in (track_id, neighbor_id)):
                raise ReadFault('TRACK_ORDER_MATTE_DEPENDENCY')
        return {'ok':True, 'kind':'track_order_preview', 'projectId':project_id,
                'revision':expected_revision, 'trackId':track_id, 'neighborId':neighbor_id,
                'trackType':track_type,'direction':direction,'fromIndex':old,'toIndex':peer,
                'trackCount':len(tracks),'sourceUnchanged':True}, project

    def preview_track_order(self, project_id, track_id, neighbor_id, direction, expected_revision):
        with self._lock:
            plan, _ = self._plan_track_order(project_id, track_id, neighbor_id, direction, expected_revision)
            return plan


class ApprovedTrackOrderStore(PrivateApprovedCopyPublisher, TrackOrderStore):
    def __init__(self, data_root, approval):
        _validate(*approval)
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval = approval
        self._used = False

    def apply_approved_track_order_copy(self, project_id, track_id, neighbor_id, direction, expected_revision):
        args = project_id, track_id, neighbor_id, direction, expected_revision
        _validate(*args)
        if args != self._approval:
            raise ReadFault('TRACK_ORDER_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            plan, project = self._plan_track_order(*args)
            pid = uuid4().hex
            if pid in _reserved_ids(project):
                raise ReadFault('ID_COLLISION')
            project['id'] = pid
            tracks = project['tracks']
            i, j = plan['fromIndex'], plan['toIndex']
            tracks[i], tracks[j] = tracks[j], tracks[i]
            result, payload = _validated_result(plan | {'kind':'track_order_copy',
                'sourceProjectId':project_id,'sourceRevision':expected_revision,'projectId':pid,
                'revision':snapshot_revision(project),'project':project})
            self._publish(payload,pid,project_id,expected_revision)
            return {key:value for key,value in result.items() if key != 'project'}
