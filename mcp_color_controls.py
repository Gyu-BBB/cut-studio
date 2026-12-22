"""Exact COL-02 native clip contrast and saturation."""
from uuid import uuid4

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip,_error,clip_fields_copy
from edit_preflight import _number
from mcp_read_store import REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result



def valid(contrast_percent,saturation_percent):
    return type(contrast_percent) is int and 50<=contrast_percent<=150 and type(saturation_percent) is int and 0<=saturation_percent<=200


_FIELDS={'projectId','clipId','trackId','contrastPercent','saturationPercent','expectedRevision'}
_INTEGER_FIELDS={'posterize':{'levels':(2,32)},
                 'mirrorHorizontal':{},'mirrorVertical':{},'photoGray':{}}


def _preview(project,request):
    if type(request) is not dict or not valid(request.get('contrastPercent'),request.get('saturationPercent')):
        return None,_error('BAD_COLOR_CONTROLS_REQUEST'),None
    state,error=_checked_clip(project,request,_FIELDS)
    if error:
        return None,_error('BAD_COLOR_CONTROLS_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error,None
    saved,revision,clip,track,clips,assets=state
    projected={**clip,'effects':[]}
    if error:=ordinary_visual_error(saved,projected,track,{**clips,clip['id']:projected},assets):
        if error['error']['code']=='OPACITY_COMPOSITE_UNSUPPORTED':
            error=_error('COLOR_CONTROLS_COMPOSITE_UNSUPPORTED')
        return None,error,None
    source=assets[clip['assetId']]
    color=source.get('sourceColor')
    if source.get('nativeHdr10') or (isinstance(color,dict) and color.get('color_transfer') in ('smpte2084','arib-std-b67')):
        return None,_error('COLOR_CONTROLS_SOURCE_UNSUPPORTED'),None
    fx=clip.get('effects',[])
    if type(fx) is not list or len(fx)>8:
        return None,_error('COLOR_CONTROLS_STACK_UNSUPPORTED'),None
    for row in fx:
        if type(row) is not dict or type(row.get('type')) is not str or type(row.get('enabled')) is not bool:
            return None,_error('COLOR_CONTROLS_STACK_UNSUPPORTED'),None
        keys=_INTEGER_FIELDS.get(row['type'])
        if (keys is None or set(row)!=(set(keys)|{'type','enabled'})
            or any(type(row[key]) is not int or not lo<=row[key]<=hi for key,(lo,hi) in keys.items())):
            return None,_error('COLOR_CONTROLS_STACK_UNSUPPORTED'),None
    old={'contrast':clip.get('contrast',1),'saturation':clip.get('saturation',1)}
    if (not _number(old['contrast']) or not .5<=old['contrast']<=1.5
        or not _number(old['saturation']) or not 0<=old['saturation']<=2):
        return None,_error('BAD_SNAPSHOT'),None
    target={'contrast':request['contrastPercent']/100,'saturation':request['saturationPercent']/100}
    if old==target:return None,_error('COLOR_CONTROLS_NO_CHANGE'),None
    return saved,{'ok':True,'kind':'color_controls_preview','projectId':saved['id'],'revision':revision,
                   'clipId':clip['id'],'trackId':track['id'],'beforeScalars':old,
                   'targetPercent':{key:request[key+'Percent'] for key in target},
                   'filesVerified':False},target


def preview_controls(project,request):
    return _preview(project,request)[1]


def controls_copy(project,request,*,new_project_id):
    saved,result,patch=_preview(project,request)
    if not result['ok']:return result
    return clip_fields_copy(saved,result,new_project_id,patch,'color_controls_copy')


def checked_request(project_id,clip_id,track_id,contrast_percent,saturation_percent,expected_revision):
    _id(project_id);_id(clip_id);_id(track_id)
    if not valid(contrast_percent,saturation_percent):raise ReadFault('BAD_COLOR_CONTROLS_REQUEST')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'contrastPercent':contrast_percent,'saturationPercent':saturation_percent,
            'expectedRevision':expected_revision}


def preview_saved(store,project_id,clip_id,track_id,contrast_percent,saturation_percent,expected_revision):
    request=checked_request(project_id,clip_id,track_id,contrast_percent,saturation_percent,expected_revision)
    with store._lock:
        summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
    result=preview_controls(project,request)
    if not result['ok']:raise ReadFault(result['error']['code'])
    return result


class ApprovedColorControlsCopyStore(PrivateApprovedCopyPublisher):
    """One operator-approved contrast and saturation pair, new private immutable-source copy."""
    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,contrast_percent,saturation_percent,revision=approval
        try:checked_request(project_id,clip_id,track_id,contrast_percent,saturation_percent,revision)
        except ReadFault:raise ReadFault('INVALID_COLOR_CONTROLS_COPY_APPROVAL') from None
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply(self,project_id,clip_id,track_id,contrast_percent,saturation_percent,expected_revision):
        if not valid(contrast_percent,saturation_percent) or (project_id,clip_id,track_id,contrast_percent,saturation_percent,expected_revision)!=self._approval:
            raise ReadFault('COLOR_CONTROLS_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            request=checked_request(project_id,clip_id,track_id,contrast_percent,saturation_percent,expected_revision)
            result,payload=_validated_result(controls_copy(project,request,new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:val for key,val in result.items() if key!='project'}
