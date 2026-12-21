"""One local, explicitly approved MCP split copy; no HTTP or rendering."""
import json
import os
import stat
from uuid import uuid4

from edit_split_copy import split_copy
from mcp_read_store import MAX_BYTES, MAX_SECONDS, FPS, REVISION, SUFFIX, ProjectStore, ReadFault, _id, _int, _snapshot


class ApprovedSplitCopyStore(ProjectStore):
    """Allow one exact request, independently of the existing read-only tools."""

    def __init__(self, data_root, approval):
        project_id, clip_id, at_frame, revision = approval
        _id(project_id)
        _id(clip_id)
        _int(at_frame, 0, MAX_SECONDS * max(FPS))
        if not isinstance(revision, str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_APPROVAL')
        super().__init__(data_root)
        try:
            directory = os.fstat(self._fd)
            if directory.st_uid != os.geteuid() or directory.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
                raise ReadFault('COPY_ROOT_NOT_PRIVATE')
        except (OSError, ReadFault):
            self.close()
            raise ReadFault('COPY_ROOT_NOT_PRIVATE') from None
        self._approval = project_id, clip_id, at_frame, revision
        self._used = False

    def apply_approved_split_copy(self, project_id, clip_id, at_frame, expected_revision):
        # Match the human's exact CLI approval, never a client-provided approval token.
        if type(at_frame) is not int or (project_id, clip_id, at_frame, expected_revision) != self._approval:
            raise ReadFault('SPLIT_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            summary, _, _, project = self._read(project_id, include_project=True)
            if summary['revision'] != expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result = split_copy(project, {
                'projectId': project_id, 'clipId': clip_id, 'atFrame': at_frame,
                'expectedRevision': expected_revision,
            }, new_project_id=uuid4().hex, right_clip_id=uuid4().hex)
            if not result['ok']:
                raise ReadFault(result['error']['code'])
            native = result['project']
            payload = json.dumps(native, ensure_ascii=False, sort_keys=True,
                                 separators=(',', ':'), allow_nan=False).encode('utf-8')
            if len(payload) > MAX_BYTES:
                raise ReadFault('COPY_TOO_LARGE')
            # Enforce saved-project structural bounds, including the new clip count.
            summary, _, _ = _snapshot(payload, result['projectId'])
            if summary['revision'] != result['revision']:
                raise ReadFault('COPY_INVALID')
            public_fields = ('role', 'clipId', 'kind', 'trackId', 'sequenceInFrame',
                             'sequenceOutFrame', 'sourceInFrame', 'sourceOutFrame')
            response = {key: result[key] for key in ('ok', 'kind', 'sourceProjectId', 'sourceRevision',
                        'projectId', 'revision', 'clipId', 'atFrame', 'fps')}
            response['before'] = {key: result['before'][key] for key in public_fields}
            response['changes'] = [{key: row[key] for key in public_fields} for row in result['changes']]
            self._publish(payload, result['projectId'], project_id, expected_revision)
            return response

    def _publish(self, payload, new_id, source_id, revision):
        """Stage fully, reread the approved source, then publish without replacement."""
        temp = '.cutstudio-split-' + uuid4().hex + '.pending'
        fd = self._fd
        staging = False
        try:
            temp_fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                              0o600, dir_fd=fd)
            staging = True
            with os.fdopen(temp_fd, 'wb') as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())

            source_name = source_id + SUFFIX
            observed = os.stat(source_name, dir_fd=fd, follow_symlinks=False)
            current, _, _ = self._read(source_id)
            latest = os.stat(source_name, dir_fd=fd, follow_symlinks=False)
            signature = lambda info: (info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
                                      info.st_size, info.st_mtime_ns, info.st_ctime_ns)
            if current['revision'] != revision or signature(observed) != signature(latest):
                raise ReadFault('REVISION_MISMATCH')

            # link() does not replace existing files, symlinks or other entries.
            # Both paths are simple host-generated basenames under a pinned fd.
            os.link(temp, new_id + SUFFIX, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
            self._used = True
        except FileExistsError:
            raise ReadFault('COPY_NAME_CONFLICT') from None
        except OSError:
            raise ReadFault('COPY_WRITE_FAILED') from None
        finally:
            if staging:
                try:
                    os.unlink(temp, dir_fd=fd)
                except OSError:
                    # Never retry a published action, or delete its completed result.
                    pass
