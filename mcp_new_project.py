"""Exactly one local operator-approved empty native project, no media access."""
import json
import os
from uuid import uuid4

from mcp_read_store import ProjectStore, ReadFault, SUFFIX, _snapshot
from mcp_split_copy_store import PrivateApprovedCopyPublisher

PROFILE = '720p30'


class ApprovedNewProjectStore(PrivateApprovedCopyPublisher):
    def __init__(self, data_root, profile):
        if profile != PROFILE:
            raise ReadFault('INVALID_NEW_PROJECT_APPROVAL')
        ProjectStore.__init__(self, data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._used = False

    def apply_approved_new_project(self, profile):
        if profile != PROFILE:
            raise ReadFault('NEW_PROJECT_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            project_id = uuid4().hex
            project = {
                'id': project_id, 'version': 1, 'name': '새 프로젝트',
                'width': 1280, 'height': 720, 'fps': 30, 'assets': [], 'clips': [],
                'tracks': [
                    {'id': 'a1', 'name': '오디오 1', 'type': 'audio', 'muted': False},
                    {'id': 'v1', 'name': '영상 1', 'type': 'visual', 'muted': False},
                    {'id': 'v2', 'name': '그래픽 1', 'type': 'visual', 'muted': False},
                ],
            }
            raw = json.dumps(project, ensure_ascii=False, sort_keys=True, separators=(',', ':'),
                             allow_nan=False).encode('utf-8')
            summary, _, _ = _snapshot(raw, project_id)
            self._publish_blank(raw, project_id)
            return {'ok': True, 'kind': 'new_native_project', 'profile': PROFILE,
                    **{k: summary[k] for k in ('projectId', 'revision', 'width', 'height', 'fps', 'trackCount', 'clipCount')}}

    def _publish_blank(self, raw, project_id, *, check_inputs=None):
        temp = '.cutstudio-new-' + uuid4().hex + '.pending'
        staged = False
        try:
            fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                         0o600, dir_fd=self._fd)
            staged = True
            with os.fdopen(fd, 'wb') as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            self._ensure_publisher_private()
            if check_inputs is not None:check_inputs()
            os.link(temp, project_id + SUFFIX, src_dir_fd=self._fd, dst_dir_fd=self._fd,
                    follow_symlinks=False)
            self._used = True
        except FileExistsError:
            raise ReadFault('NEW_PROJECT_NAME_CONFLICT') from None
        except OSError:
            raise ReadFault('NEW_PROJECT_WRITE_FAILED') from None
        finally:
            if staged:
                try:
                    os.unlink(temp, dir_fd=self._fd)
                except OSError:
                    pass  # A published operation is never retried or rolled back here.
