"""An exact, dependent split → shorten-right transaction; no media access."""
from uuid import uuid4

from edit_split_copy import _reserved_ids, split_copy, trim_copy
from mcp_read_store import FPS, MAX_SECONDS, REVISION, ReadFault, _id, _int
from mcp_split_copy_store import PrivateApprovedCopyPublisher, _validated_result


def _build(project, project_id, clip_id, split, end, revision, ids):
    staged_id, right_id, final_id = ids
    initial, _ = _validated_result(split_copy(project, {
        'projectId': project_id, 'clipId': clip_id, 'atFrame': split,
        'expectedRevision': revision,
    }, new_project_id=staged_id, right_clip_id=right_id))
    right = initial['changes'][1]
    if not split < end < right['sequenceOutFrame']:
        raise ReadFault('SPLIT_TAIL_MUST_SHORTEN')
    final, payload = _validated_result(trim_copy(initial['project'], {
        'projectId': staged_id, 'clipId': right_id, 'startFrame': split,
        'endFrameExclusive': end, 'expectedRevision': initial['revision'],
    }, new_project_id=final_id))

    def span(row):
        return {key: row[key] for key in ('sequenceInFrame', 'sequenceOutFrame',
                                        'sourceInFrame', 'sourceOutFrame')}

    public = {'ok': True, 'sourceProjectId': project_id, 'sourceRevision': revision,
              'clipId': clip_id, 'fps': initial['fps'],
              'steps': [
                  {'operation': 'split', 'before': span(initial['before']),
                   'after': [span(row) for row in initial['changes']]},
                  {'operation': 'shorten_right', 'before': span(right),
                   'after': [span(final['changes'][0])]},
              ]}
    return public, final, payload


class ApprovedSplitTailPlanStore(PrivateApprovedCopyPublisher):
    def __init__(self, data_root, approval):
        project, clip, split, end, revision = approval
        _id(project); _id(clip)
        _int(split, 1, MAX_SECONDS * max(FPS))
        _int(end, 1, MAX_SECONDS * max(FPS))
        if split >= end or not isinstance(revision, str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_SPLIT_TAIL_APPROVAL')
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._used = False
        self._approval = approval

    def _plan(self, project_id, clip_id, split, end, revision, *, apply):
        if (type(split) is not int or type(end) is not int or
            (project_id, clip_id, split, end, revision) != self._approval):
            raise ReadFault('SPLIT_TAIL_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary, _, _, project = self._read(project_id, include_project=True)
            if summary['revision'] != revision:
                raise ReadFault('REVISION_MISMATCH')
            reserved = _reserved_ids(project)
            if apply:
                ids = tuple(uuid4().hex for _ in range(3))
                if len(set(ids)) != 3 or reserved.intersection(ids):
                    raise ReadFault('ID_COLLISION')
            else:
                # Same length as real IDs; never publishes or exposes placeholders.
                choices = (f'{n:032x}' for n in range(len(reserved)+3))
                ids = tuple(candidate for candidate in choices if candidate not in reserved)[:3]
            report, final, payload = _build(project, project_id, clip_id, split, end, revision, ids)
            if not apply:
                return report | {'kind': 'split_tail_preview', 'createdProject': False}
            self._publish(payload, final['projectId'], project_id, revision)
            return report | {'kind': 'split_tail_copy', 'createdProject': True,
                             'projectId': final['projectId'], 'revision': final['revision'],
                             'rightClipId': ids[1]}

    def preview(self, *args):
        return self._plan(*args, apply=False)

    def apply(self, *args):
        return self._plan(*args, apply=True)
