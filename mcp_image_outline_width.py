"""Exact native GFX-17 editable width of a saved ordinary still-image outline."""
from uuid import uuid4

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip,_error,clip_fields_copy
from mcp_read_store import REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result
from layer_shadow import active, normalize_outline


def valid(value):
    return type(value) is int and 1 <= value <= 16


_FIELDS={'projectId','clipId','trackId','outlineWidthPx','expectedRevision'}


def _preview(project,request):
    if type(request) is not dict or not valid(request.get('outlineWidthPx')):
        return None,_error('BAD_IMAGE_OUTLINE_WIDTH_REQUEST')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:
        return None,_error('BAD_IMAGE_OUTLINE_WIDTH_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error
    saved,revision,clip,track,clips,assets=state
    original=clip.get('layerOutline')
    projected={key:val for key,val in clip.items() if key!='layerOutline'}
    if error:=ordinary_visual_error(saved,projected,track,{**clips,clip['id']:projected},assets,kinds=('image',)):
        if error['error']['code']=='OPACITY_COMPOSITE_UNSUPPORTED':
            error=_error('IMAGE_OUTLINE_COMPOSITE_UNSUPPORTED')
        return None,error
    if (track.get('muted') or clip.get('opacity',1)!=1 or
        any(clip.get(k,0)!=0 for k in ('cropLeft','cropRight','cropTop','cropBottom','rotation','brightness')) or
        any(clip.get(k,1)!=1 for k in ('contrast','saturation'))):
        return None,_error('IMAGE_OUTLINE_COMPOSITE_UNSUPPORTED')
    try:
        outline=normalize_outline(original)
    except ValueError:
        return None,_error('IMAGE_OUTLINE_WIDTH_UNAVAILABLE')
    if outline!=original or not active(clip,'layerOutline'):
        return None,_error('IMAGE_OUTLINE_WIDTH_UNAVAILABLE')
    before=outline['width']
    target=request['outlineWidthPx']
    if before==target:
        return None,_error('IMAGE_OUTLINE_WIDTH_NO_CHANGE')
    return saved,{'ok':True,'kind':'image_outline_width_preview','projectId':saved['id'],'revision':revision,
                  'clipId':clip['id'],'trackId':track['id'],'beforeOutlineWidthPx':before,'targetOutlineWidthPx':target,'filesVerified':False}


def preview_image_outline_width(project,request):
    return _preview(project,request)[1]


def image_outline_width_copy(project,request,*,new_project_id):
    saved,result=_preview(project,request)
    if not result['ok']:
        return result
    clip=next(c for c in saved['clips'] if c['id']==result['clipId'])
    outline={**clip['layerOutline'],'width':result['targetOutlineWidthPx']}
    return clip_fields_copy(saved,result,new_project_id,{'layerOutline':outline},'image_outline_width_copy')


def checked_request(project_id,clip_id,track_id,width_px,expected_revision):
    _id(project_id);_id(clip_id);_id(track_id)
    if not valid(width_px):raise ReadFault('BAD_IMAGE_OUTLINE_WIDTH_REQUEST')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'outlineWidthPx':width_px,
            'expectedRevision':expected_revision}


def preview_saved(store,project_id,clip_id,track_id,width_px,expected_revision):
    request=checked_request(project_id,clip_id,track_id,width_px,expected_revision)
    with store._lock:
        summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:
        raise ReadFault('REVISION_MISMATCH')
    result=preview_image_outline_width(project,request)
    if not result['ok']:raise ReadFault(result['error']['code'])
    return result


class ApprovedImageOutlineWidthCopyStore(PrivateApprovedCopyPublisher):
    """Only an operator's exact saved image outline width can go into a new private copy."""
    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,width,revision=approval
        try:
            checked_request(project_id,clip_id,track_id,width,revision)
        except ReadFault:
            raise ReadFault('INVALID_IMAGE_OUTLINE_WIDTH_COPY_APPROVAL') from None
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply(self,project_id,clip_id,track_id,width_px,expected_revision):
        if not valid(width_px) or (project_id,clip_id,track_id,width_px,expected_revision)!=self._approval:
            raise ReadFault('IMAGE_OUTLINE_WIDTH_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            request=checked_request(project_id,clip_id,track_id,width_px,expected_revision)
            result,payload=_validated_result(image_outline_width_copy(project,request,new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:val for key,val in result.items() if key!='project'}
