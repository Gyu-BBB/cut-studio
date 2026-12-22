"""Exact COL-03 detach of an existing native clip LUT reference."""
import re
from uuid import uuid4

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip,_error,clip_fields_copy
from mcp_read_store import REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result



def valid(lut_id):
    return type(lut_id) is str and re.fullmatch(r'[0-9a-f]{64}',lut_id) is not None


_FIELDS={'projectId','clipId','trackId','expectedLutId','expectedRevision'}
_COMPANIONS={'mirrorHorizontal','mirrorVertical','photoGray'}


def _preview(project,request):
    if type(request) is not dict or not valid(request.get('expectedLutId')):
        return None,_error('BAD_LUT_DETACH_REQUEST'),None
    state,error=_checked_clip(project,request,_FIELDS)
    if error:
        return None,_error('BAD_LUT_DETACH_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error,None
    saved,revision,clip,track,clips,assets=state
    if clip.get('lutId')!=request['expectedLutId']:
        return None,_error('LUT_DETACH_REFERENCE_MISMATCH'),None
    if type(clip.get('lutName')) is not str:
        return None,_error('BAD_SNAPSHOT'),None
    fx=clip.get('effects',[])
    if type(fx) is not list or len(fx)>8 or any(
        type(row) is not dict or set(row)!={'type','enabled'} or type(row['type']) is not str
        or row['type'] not in _COMPANIONS or type(row['enabled']) is not bool for row in fx):
        return None,_error('LUT_DETACH_STACK_UNSUPPORTED'),None
    projected={**clip,'effects':[],'lutId':None}
    if error:=ordinary_visual_error(saved,projected,track,{**clips,clip['id']:projected},assets):
        if error['error']['code']=='OPACITY_COMPOSITE_UNSUPPORTED':
            error=_error('LUT_DETACH_COMPOSITE_UNSUPPORTED')
        return None,error,None
    source=assets[clip['assetId']]
    color=source.get('sourceColor')
    if source.get('nativeHdr10') or (isinstance(color,dict) and color.get('color_transfer') in ('smpte2084','arib-std-b67')):
        return None,_error('LUT_DETACH_SOURCE_UNSUPPORTED'),None
    return saved,{'ok':True,'kind':'lut_detach_preview','projectId':saved['id'],'revision':revision,
                   'clipId':clip['id'],'trackId':track['id'],'operation':'detach',
                   'filesVerified':False},clip


def preview_detach(project,request):
    return _preview(project,request)[1]


def detach_copy(project,request,*,new_project_id):
    saved,result,clip=_preview(project,request)
    if not result['ok']:return result
    del clip['lutId'],clip['lutName']
    return clip_fields_copy(saved,result,new_project_id,{},'lut_detach_copy')


def checked_request(project_id,clip_id,track_id,expected_lut_id,expected_revision):
    _id(project_id);_id(clip_id);_id(track_id)
    if not valid(expected_lut_id):raise ReadFault('BAD_LUT_DETACH_REQUEST')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'expectedLutId':expected_lut_id,
            'expectedRevision':expected_revision}


def preview_saved(store,project_id,clip_id,track_id,expected_lut_id,expected_revision):
    request=checked_request(project_id,clip_id,track_id,expected_lut_id,expected_revision)
    with store._lock:
        summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
    result=preview_detach(project,request)
    if not result['ok']:raise ReadFault(result['error']['code'])
    return result


class ApprovedLutDetachCopyStore(PrivateApprovedCopyPublisher):
    """One operator-approved LUT detachment, new private immutable-source copy."""
    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,expected_lut_id,revision=approval
        try:checked_request(project_id,clip_id,track_id,expected_lut_id,revision)
        except ReadFault:raise ReadFault('INVALID_LUT_DETACH_COPY_APPROVAL') from None
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply(self,project_id,clip_id,track_id,expected_lut_id,expected_revision):
        if not valid(expected_lut_id) or (project_id,clip_id,track_id,expected_lut_id,expected_revision)!=self._approval:
            raise ReadFault('LUT_DETACH_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            request=checked_request(project_id,clip_id,track_id,expected_lut_id,expected_revision)
            result,payload=_validated_result(detach_copy(project,request,new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:val for key,val in result.items() if key!='project'}
