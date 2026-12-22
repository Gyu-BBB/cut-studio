"""Plan one empty native track and publish it only in an explicitly approved copy."""
from uuid import uuid4

from edit_preflight import snapshot_revision
from edit_split_copy import _reserved_ids
from mcp_read_store import REVISION, ProjectStore, ReadFault, _id
from mcp_split_copy_store import PrivateApprovedCopyPublisher, _validated_result

TRACK_LABELS={'audio':'오디오','visual':'영상'}


def _validate(project_id, track_type, expected_revision):
    _id(project_id)
    if type(track_type) is not str or track_type not in TRACK_LABELS:
        raise ReadFault('INVALID_TRACK_TYPE')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')


class TrackInsertStore(ProjectStore):
    def _plan_track_insert(self, project_id, track_type, expected_revision):
        _validate(project_id, track_type, expected_revision)
        summary, tracks, _, project = self._read(project_id, include_project=True)
        if summary['revision'] != expected_revision:
            raise ReadFault('REVISION_MISMATCH')
        if len(tracks) >= 16:
            raise ReadFault('TRACK_LIMIT_REACHED')
        # Match static/editor.js addTrack, including the audio-only fallback.
        index = (next((i for i, t in enumerate(tracks) if t['type'] == 'visual'), 0)
                 if track_type == 'audio' else len(tracks))
        ordinal = 1 + sum(t['type'] == track_type for t in tracks)
        return {'ok': True, 'kind': 'track_insert_preview', 'projectId': project_id,
                'revision': expected_revision, 'trackType': track_type,
                'insertIndex': index, 'trackOrdinal': ordinal, 'trackCountBefore': len(tracks),
                'trackCountAfter': len(tracks)+1, 'sourceUnchanged': True}, project

    def preview_track_insert(self, project_id, track_type, expected_revision):
        with self._lock:
            plan, _ = self._plan_track_insert(project_id, track_type, expected_revision)
            return plan


class ApprovedTrackInsertStore(PrivateApprovedCopyPublisher, TrackInsertStore):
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

    def apply_approved_track_insert_copy(self, project_id, track_type, expected_revision):
        args = project_id, track_type, expected_revision
        _validate(*args)
        if args != self._approval:
            raise ReadFault('TRACK_INSERT_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            plan, project = self._plan_track_insert(*args)
            pid, tid = uuid4().hex, uuid4().hex
            reserved = _reserved_ids(project)
            for clip in project['clips']:
                matte = clip.get('trackMatte')
                if isinstance(matte, dict) and isinstance(matte.get('track'), str):
                    reserved.add(matte['track'])
            if pid == tid or {pid, tid} & reserved:
                raise ReadFault('ID_COLLISION')
            project['id'] = pid
            project['tracks'].insert(plan['insertIndex'], {'id': tid, 'type': track_type,
                'name': f"{TRACK_LABELS[track_type]} {plan['trackOrdinal']}", 'muted': False})
            result, payload = _validated_result(plan | {'kind': 'track_insert_copy',
                'sourceProjectId': project_id, 'sourceRevision': expected_revision, 'projectId': pid,
                'revision': snapshot_revision(project), 'trackId': tid, 'project': project})
            self._publish(payload, pid, project_id, expected_revision)
            return {key: value for key, value in result.items() if key != 'project'}
