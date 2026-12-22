"""Exact native GFX-02 alignment of a saved ordinary title, without title disclosure."""
from uuid import uuid4

from mcp_read_store import REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result
from title_alignment_edit import preview_title_alignment,title_alignment_copy,valid


def checked_request(project_id,clip_id,track_id,text_align,expected_revision):
    _id(project_id);_id(clip_id);_id(track_id)
    if not valid(text_align):raise ReadFault('BAD_TITLE_ALIGNMENT_REQUEST')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'textAlign':text_align,
            'expectedRevision':expected_revision}


def preview_saved(store,project_id,clip_id,track_id,text_align,expected_revision):
    request=checked_request(project_id,clip_id,track_id,text_align,expected_revision)
    with store._lock:
        summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:
        raise ReadFault('REVISION_MISMATCH')
    result=preview_title_alignment(project,request)
    if not result['ok']:raise ReadFault(result['error']['code'])
    return result


class ApprovedTitleAlignmentCopyStore(PrivateApprovedCopyPublisher):
    """Only an operator's exact saved title alignment can go into a new private copy."""
    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,align,revision=approval
        try:
            checked_request(project_id,clip_id,track_id,align,revision)
        except ReadFault:
            raise ReadFault('INVALID_TITLE_ALIGNMENT_COPY_APPROVAL') from None
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply(self,project_id,clip_id,track_id,text_align,expected_revision):
        if not valid(text_align) or (project_id,clip_id,track_id,text_align,expected_revision)!=self._approval:
            raise ReadFault('TITLE_ALIGNMENT_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            request=checked_request(project_id,clip_id,track_id,text_align,expected_revision)
            result,payload=_validated_result(title_alignment_copy(project,request,new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:val for key,val in result.items() if key!='project'}
