"""Exact operator-supplied native track label; never disclose the saved label."""
from unicodedata import category
from uuid import uuid4

from mcp_read_store import REVISION, ProjectStore, ReadFault, _id
from mcp_split_copy_store import PrivateApprovedCopyPublisher, _validated_result
from track_gain_edit import _mixer_snapshot, _publishable_copy

MAX_TRACK_LABEL_UNITS=80
_FIELDS={'projectId','trackId','label','expectedRevision'}


def valid_track_label(label):
    # Match the UI maxlength on UTF-16 code units. Require already-trimmed
    # single-line text and reject invisible formatting/control/surrogate chars.
    return (type(label) is str and 1<=len(label)<=MAX_TRACK_LABEL_UNITS and label==label.strip()
        and not any(category(c) in {'Cc','Cf','Cs','Zl','Zp'} for c in label)
        and sum(2 if ord(c)>0xFFFF else 1 for c in label)<=MAX_TRACK_LABEL_UNITS)


def _validate(project_id,track_id,label,expected_revision):
    _id(project_id);_id(track_id)
    if not valid_track_label(label):raise ReadFault('INVALID_TRACK_RENAME_LABEL')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')


class TrackRenameStore(ProjectStore):
    def _plan_track_rename(self,project_id,track_id,label,expected_revision):
        _validate(project_id,track_id,label,expected_revision)
        summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
        # Native track settings allow renaming locked and caption tracks
        # without opening their contents or bypassing ordinary clip locks.
        state,error=_mixer_snapshot(project,{'projectId':project_id,'trackId':track_id,
            'label':label,'expectedRevision':expected_revision},_FIELDS,allow_caption=True,allow_locked=True)
        if error:raise ReadFault(error['error']['code'])
        saved,revision,track=state
        return {'ok':True,'kind':'track_rename_preview','projectId':project_id,'revision':revision,
                'trackId':track_id,'trackKind':track['type'],'sourceUnchanged':True},saved

    def preview_track_rename(self,project_id,track_id,label,expected_revision):
        with self._lock:
            preview,_=self._plan_track_rename(project_id,track_id,label,expected_revision)
            return preview


class ApprovedTrackRenameStore(PrivateApprovedCopyPublisher,TrackRenameStore):
    def __init__(self,data_root,approval):
        _validate(*approval)
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_track_rename_copy(self,project_id,track_id,label,expected_revision):
        args=(project_id,track_id,label,expected_revision)
        _validate(*args)
        if args!=self._approval:raise ReadFault('TRACK_RENAME_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            plan,project=self._plan_track_rename(*args)
            # Only the exact operator-approved actual write may discover a
            # no-op. Preview must not serve as a saved-label guessing oracle.
            track=next(row for row in project['tracks'] if row['id']==track_id)
            if label==track.get('name'):raise ReadFault('TRACK_RENAME_NO_CHANGE')
            result,payload=_validated_result(_publishable_copy(
                project,plan,uuid4().hex,'name',label,'track_rename_copy'))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:value for key,value in result.items() if key!='project'}
