"""Exact FX-06 adjacent swap of the existing native sharpen/posterize pair."""
from uuid import uuid4

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip,_error,clip_fields_copy
from mcp_read_store import REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result



def valid(value):
    return type(value) is str and value=='swap_adjacent_pair'


_FIELDS={'projectId','clipId','trackId','operation','expectedRevision'}
_PARAMETERS={'sharpen':{'amount','radius','threshold'},'posterize':{'levels'}}


def _preview(project,request):
    if type(request) is not dict or not valid(request.get('operation')):
        return None,_error('BAD_EFFECT_ORDER_REQUEST'),None
    state,error=_checked_clip(project,request,_FIELDS)
    if error:
        return None,_error('BAD_EFFECT_ORDER_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error,None
    saved,revision,clip,track,clips,assets=state
    projected={**clip,'effects':[]}
    if error:=ordinary_visual_error(saved,projected,track,{**clips,clip['id']:projected},assets):
        if error['error']['code']=='OPACITY_COMPOSITE_UNSUPPORTED':
            error=_error('EFFECT_ORDER_COMPOSITE_UNSUPPORTED')
        return None,error,None
    source=assets[clip['assetId']]
    color=source.get('sourceColor')
    if source.get('nativeHdr10') or (isinstance(color,dict) and color.get('color_transfer') in ('smpte2084','arib-std-b67')):
        return None,_error('EFFECT_ORDER_SOURCE_UNSUPPORTED'),None
    fx=clip.get('effects')
    if type(fx) is not list or len(fx)!=2:
        return None,_error('EFFECT_ORDER_STACK_UNSUPPORTED'),None
    names=[]
    for row in fx:
        if type(row) is not dict or type(row.get('type')) is not str:
            return None,_error('EFFECT_ORDER_STACK_UNSUPPORTED'),None
        kind=row['type'];params=_PARAMETERS.get(kind)
        if (params is None or set(row)!=(params|{'type','enabled'}) or row['enabled'] is not True
            or any(type(row[k]) is not int for k in params)):
            return None,_error('EFFECT_ORDER_STACK_UNSUPPORTED'),None
        names.append(kind)
    from server import normalize_effects
    if set(names)!=set(_PARAMETERS) or normalize_effects(fx)!=fx:
        return None,_error('EFFECT_ORDER_STACK_UNSUPPORTED'),None
    return saved,{'ok':True,'kind':'effect_order_preview','projectId':saved['id'],'revision':revision,
                   'clipId':clip['id'],'trackId':track['id'],'beforeOrder':names,
                   'targetOrder':names[::-1],'filesVerified':False},fx[::-1]


def preview_order(project,request):
    return _preview(project,request)[1]


def order_copy(project,request,*,new_project_id):
    saved,result,fx=_preview(project,request)
    if not result['ok']:return result
    return clip_fields_copy(saved,result,new_project_id,{'effects':fx},'effect_order_copy')


def checked_request(project_id,clip_id,track_id,operation,expected_revision):
    _id(project_id);_id(clip_id);_id(track_id)
    if not valid(operation):raise ReadFault('BAD_EFFECT_ORDER_REQUEST')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'operation':operation,
            'expectedRevision':expected_revision}


def preview_saved(store,project_id,clip_id,track_id,operation,expected_revision):
    request=checked_request(project_id,clip_id,track_id,operation,expected_revision)
    with store._lock:
        summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
    result=preview_order(project,request)
    if not result['ok']:raise ReadFault(result['error']['code'])
    return result


class ApprovedEffectOrderCopyStore(PrivateApprovedCopyPublisher):
    """One approved adjacent swap, in a new private copy."""
    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,operation,revision=approval
        try:checked_request(project_id,clip_id,track_id,operation,revision)
        except ReadFault:raise ReadFault('INVALID_EFFECT_ORDER_COPY_APPROVAL') from None
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply(self,project_id,clip_id,track_id,operation,expected_revision):
        if not valid(operation) or (project_id,clip_id,track_id,operation,expected_revision)!=self._approval:
            raise ReadFault('EFFECT_ORDER_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            request=checked_request(project_id,clip_id,track_id,operation,expected_revision)
            result,payload=_validated_result(order_copy(project,request,new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:val for key,val in result.items() if key!='project'}
