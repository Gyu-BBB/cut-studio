"""Exact, literal GFX-01 ordinary title replacement; no source text disclosure."""
from hashlib import sha256
from hmac import compare_digest
import re
import unicodedata
from uuid import uuid4

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip,_error,clip_fields_copy
from mcp_read_store import REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result
from title_typography import MAX_LINES

MAX_UTF16_UNITS=240  # Match the native textarea and JavaScript slice limit.
MAX_UTF8_BYTES=720
DIGEST=re.compile(r'^sha256:[0-9a-f]{64}$')
_FIELDS={'projectId','clipId','trackId','replacementText','expectedRevision'}


def valid(value):
    if type(value) is not str or not 1<=len(value)<=MAX_UTF16_UNITS or not value.strip():
        return False
    if value.count('\n')>=MAX_LINES:
        return False
    # Literal text only: no CR/tab auto-normalization, control/format/surrogate
    # characters, or invisible separators other than ordinary spaces/newlines.
    if any(c not in ' \n' and unicodedata.category(c)[0] not in 'LMNPS' for c in value):
        return False
    return len(value.encode('utf-16-le'))//2<=MAX_UTF16_UNITS and len(value.encode('utf-8'))<=MAX_UTF8_BYTES


def _preview(project,request):
    if type(request) is not dict or not valid(request.get('replacementText')):
        return None,_error('BAD_TITLE_TEXT_REQUEST')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:return None,_error('BAD_TITLE_TEXT_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error
    saved,revision,clip,track,clips,assets=state
    if error:=ordinary_visual_error(saved,clip,track,clips,assets,kinds=('text',)):
        if error['error']['code']=='OPACITY_COMPOSITE_UNSUPPORTED':error=_error('TITLE_COMPOSITE_UNSUPPORTED')
        return None,error
    text=request['replacementText']
    # Never compare proposed text with the saved text, even for a no-op.
    return saved,{'ok':True,'kind':'title_text_preview','projectId':saved['id'],'revision':revision,
                  'clipId':clip['id'],'trackId':track['id'],'targetUtf16Units':len(text.encode('utf-16-le'))//2,
                  'targetLineCount':text.count('\n')+1}


def title_text_copy(project,request,*,new_project_id):
    saved,result=_preview(project,request)
    if not result['ok']:return result
    return clip_fields_copy(saved,result,new_project_id,{'text':request['replacementText']},'title_text_copy')


def _scope(project_id,clip_id,track_id,expected_revision):
    _id(project_id);_id(clip_id);_id(track_id)
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')


def checked_request(project_id,clip_id,track_id,replacement_text,expected_revision):
    _scope(project_id,clip_id,track_id,expected_revision)
    if not valid(replacement_text):raise ReadFault('BAD_TITLE_TEXT_REQUEST')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'replacementText':replacement_text,
            'expectedRevision':expected_revision}


def preview_saved(store,project_id,clip_id,track_id,replacement_text,expected_revision):
    request=checked_request(project_id,clip_id,track_id,replacement_text,expected_revision)
    with store._lock:
        summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
    _,result=_preview(project,request)
    if not result['ok']:raise ReadFault(result['error']['code'])
    return result


def replacement_digest(text):
    return 'sha256:'+sha256(text.encode('utf-8')).hexdigest()


class ApprovedTitleTextCopyStore(PrivateApprovedCopyPublisher):
    """Approval holds only the digest of the exact operator-provided UTF-8 replacement."""
    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,digest,revision=approval
        try:
            _scope(project_id,clip_id,track_id,revision)
            if type(digest) is not str or not DIGEST.fullmatch(digest):
                raise ReadFault('INVALID_DIGEST')
        except ReadFault:
            raise ReadFault('INVALID_TITLE_TEXT_COPY_APPROVAL') from None
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply(self,project_id,clip_id,track_id,replacement_text,expected_revision):
        request=checked_request(project_id,clip_id,track_id,replacement_text,expected_revision)
        pid,cid,tid,digest,rev=self._approval
        if (project_id,clip_id,track_id,expected_revision)!=(pid,cid,tid,rev) or not compare_digest(
            digest,replacement_digest(replacement_text)):
            raise ReadFault('TITLE_TEXT_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(title_text_copy(project,request,new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:val for key,val in result.items() if key!='project'}
