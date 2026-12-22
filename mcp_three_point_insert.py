"""Exact native three-point marks backed by the bounded CUT-18 insert planner."""
from mcp_read_store import FPS, MAX_SECONDS, ReadFault, _int
from mcp_shot_assembly import MAX_SEQUENCE_FRAMES, _validate as validate_shot
from mcp_source_insert import SourceInsertStore, publish_insert
from mcp_split_copy_store import PrivateApprovedCopyPublisher, _canonical_edits

MARK_NAMES=('source_in_frame','source_out_frame_exclusive',
            'sequence_in_frame','sequence_out_frame_exclusive')


def solve_marks(marks):
    if type(marks) is not dict or set(marks)!=set(MARK_NAMES):
        raise ReadFault('THREE_POINT_MARKS_INVALID')
    missing=[key for key in MARK_NAMES if marks[key] is None]
    if len(missing)!=1:raise ReadFault('THREE_POINT_NEEDS_EXACTLY_THREE')
    seq_max=MAX_SECONDS*max(FPS)
    for key in MARK_NAMES:
        if marks[key] is not None:
            _int(marks[key],0,seq_max if key.startswith('sequence') else 999_999_999,
                 'THREE_POINT_MARKS_INVALID')
    src_in,src_out,seq_in,seq_out=(marks[k] for k in MARK_NAMES)
    # Same equal-length solve as static/range-edit.js threePoint.
    if src_in is None:src_in=src_out-(seq_out-seq_in)
    elif src_out is None:src_out=src_in+(seq_out-seq_in)
    elif seq_in is None:seq_in=seq_out-(src_out-src_in)
    elif seq_out is None:seq_out=seq_in+(src_out-src_in)
    if not (0<=src_in<src_out<=999_999_999 and 0<=seq_in<seq_out<=seq_max
            and src_out-src_in==seq_out-seq_in and src_out-src_in<=MAX_SEQUENCE_FRAMES):
        raise ReadFault('THREE_POINT_WINDOW_INVALID')
    return missing[0],src_in,src_out,seq_in,seq_out


def resolve_request(project_id,track_id,source_slot,marks,expected_revision):
    missing,src_in,src_out,seq_in,seq_out=solve_marks(marks)
    shot={'source_slot':source_slot,'source_in_frame':src_in,'source_out_frame_exclusive':src_out}
    validate_shot(project_id,track_id,seq_in,[shot],expected_revision)
    return missing,seq_in,seq_out,shot


class ThreePointInsertStore(SourceInsertStore):
    def _plan_three_point_insert(self,project_id,track_id,source_slot,marks,expected_revision):
        missing,seq_in,seq_out,shot=resolve_request(project_id,track_id,source_slot,marks,expected_revision)
        plan,project,assets=super()._plan_source_insert(project_id,track_id,seq_in,shot,expected_revision)
        if plan['inserted']['timelineOutFrameExclusive']!=seq_out:
            raise ReadFault('THREE_POINT_PLAN_CHANGED')
        return plan|{'kind':'three_point_insert_preview','computedMark':missing},project,assets

    def preview_three_point_insert(self,project_id,track_id,source_slot,marks,expected_revision):
        with self._lock:
            plan,_,_=self._plan_three_point_insert(project_id,track_id,source_slot,marks,expected_revision)
            return plan


class ApprovedThreePointInsertStore(PrivateApprovedCopyPublisher,ThreePointInsertStore):
    def __init__(self,data_root,approval):
        resolve_request(*approval)
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        project_id,track_id,slot,marks,revision=approval
        self._approval=(project_id,track_id,slot,_canonical_edits(marks),revision)
        self._used=False

    def apply_approved_three_point_insert_copy(self,project_id,track_id,source_slot,marks,expected_revision):
        args=(project_id,track_id,source_slot,marks,expected_revision)
        if args[:3]+(_canonical_edits(marks),expected_revision)!=self._approval:
            raise ReadFault('THREE_POINT_INSERT_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            plan,project,assets=self._plan_three_point_insert(*args)
            return publish_insert(self,plan,project,assets,project_id,expected_revision,'three_point_insert_copy')
