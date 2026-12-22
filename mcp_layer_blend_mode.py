"""Exact native GFX-06 blend mode of an ordinary image clip."""
from uuid import uuid4

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip,_error,clip_fields_copy
from mcp_read_store import REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result
from graphic_blend import MODES


def valid(value):
    return type(value) is str and value in MODES


_FIELDS={'projectId','clipId','trackId','blendMode','expectedRevision'}


def _preview(project,request):
    if type(request) is not dict or not valid(request.get('blendMode')):
        return None,_error('BAD_LAYER_BLEND_MODE_REQUEST')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:
        return None,_error('BAD_LAYER_BLEND_MODE_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error
    saved,revision,clip,track,clips,assets=state
    before=clip.get('blendMode','normal')
    if not valid(before):
        return None,_error('LAYER_BLEND_MODE_UNAVAILABLE')
    projected={key:val for key,val in clip.items() if key!='blendMode'}
    if error:=ordinary_visual_error(saved,projected,track,{**clips,clip['id']:projected},assets,kinds=('image',)):
        if error['error']['code']=='OPACITY_COMPOSITE_UNSUPPORTED':
            error=_error('LAYER_BLEND_COMPOSITE_UNSUPPORTED')
        return None,error
    if track.get('muted') or any(clip.get(k,0) for k in ('cropLeft','cropRight','cropTop','cropBottom','rotation')):
        return None,_error('LAYER_BLEND_COMPOSITE_UNSUPPORTED')
    target=request['blendMode']
    if before==target:
        return None,_error('LAYER_BLEND_MODE_NO_CHANGE')
    return saved,{'ok':True,'kind':'layer_blend_mode_preview','projectId':saved['id'],'revision':revision,
                  'clipId':clip['id'],'trackId':track['id'],'beforeBlendMode':before,'targetBlendMode':target,'filesVerified':False}


def preview_layer_blend_mode(project,request):
    return _preview(project,request)[1]


def layer_blend_mode_copy(project,request,*,new_project_id):
    saved,result=_preview(project,request)
    if not result['ok']:
        return result
    target=result['targetBlendMode']
    fields={'blendMode':target}
    if target=='normal':
        # Native saves omit the default, rather than serializing normal.
        clip=next(c for c in saved['clips'] if c['id']==result['clipId'])
        clip.pop('blendMode',None)
        fields={}
    return clip_fields_copy(saved,result,new_project_id,fields,'layer_blend_mode_copy')


def checked_request(project_id,clip_id,track_id,blend_mode,expected_revision):
    _id(project_id);_id(clip_id);_id(track_id)
    if not valid(blend_mode):raise ReadFault('BAD_LAYER_BLEND_MODE_REQUEST')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'blendMode':blend_mode,
            'expectedRevision':expected_revision}


def preview_saved(store,project_id,clip_id,track_id,blend_mode,expected_revision):
    request=checked_request(project_id,clip_id,track_id,blend_mode,expected_revision)
    with store._lock:
        summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:
        raise ReadFault('REVISION_MISMATCH')
    result=preview_layer_blend_mode(project,request)
    if not result['ok']:raise ReadFault(result['error']['code'])
    return result


class ApprovedLayerBlendModeCopyStore(PrivateApprovedCopyPublisher):
    """Only an operator's exact saved image layer blend mode can go into a new private copy."""
    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,mode,revision=approval
        try:
            checked_request(project_id,clip_id,track_id,mode,revision)
        except ReadFault:
            raise ReadFault('INVALID_LAYER_BLEND_MODE_COPY_APPROVAL') from None
        super().__init__(data_root)
        try:
            self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply(self,project_id,clip_id,track_id,blend_mode,expected_revision):
        if not valid(blend_mode) or (project_id,clip_id,track_id,blend_mode,expected_revision)!=self._approval:
            raise ReadFault('LAYER_BLEND_MODE_NOT_APPROVED')
        with self._lock:
            if self._used:
                raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            request=checked_request(project_id,clip_id,track_id,blend_mode,expected_revision)
            result,payload=_validated_result(layer_blend_mode_copy(project,request,new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:val for key,val in result.items() if key!='project'}
