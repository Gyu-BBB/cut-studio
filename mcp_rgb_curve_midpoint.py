"""Exact COL-07 one-channel midpoint in an existing native RGB curves row."""
from uuid import uuid4

from color_curves import PARAMS,TYPE

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip,_error,clip_fields_copy
from mcp_read_store import REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result



CHANNELS={'red':'curveRed','green':'curveGreen','blue':'curveBlue'}


def valid(channel,midpoint):
    return type(channel) is str and channel in CHANNELS and type(midpoint) is int and 5<=midpoint<=95


_FIELDS={'projectId','clipId','trackId','channel','midpoint','expectedRevision'}


def _preview(project,request):
    if type(request) is not dict or not valid(request.get('channel'),request.get('midpoint')):
        return None,_error('BAD_RGB_CURVE_MIDPOINT_REQUEST'),None
    state,error=_checked_clip(project,request,_FIELDS)
    if error:
        return None,_error('BAD_RGB_CURVE_MIDPOINT_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error,None
    saved,revision,clip,track,clips,assets=state
    projected={**clip,'effects':[]}
    if error:=ordinary_visual_error(saved,projected,track,{**clips,clip['id']:projected},assets):
        if error['error']['code']=='OPACITY_COMPOSITE_UNSUPPORTED':
            error=_error('RGB_CURVE_MIDPOINT_COMPOSITE_UNSUPPORTED')
        return None,error,None
    source=assets[clip['assetId']]
    color=source.get('sourceColor')
    if source.get('nativeHdr10') or (isinstance(color,dict) and color.get('color_transfer') in ('smpte2084','arib-std-b67')):
        return None,_error('RGB_CURVE_MIDPOINT_SOURCE_UNSUPPORTED'),None
    fx=clip.get('effects')
    if type(fx) is not list or len(fx)!=1 or type(fx[0]) is not dict:
        return None,_error('RGB_CURVE_MIDPOINT_STACK_UNSUPPORTED'),None
    row=fx[0]
    if (row.keys()!=PARAMS.keys()|{'type','enabled'} or row['type']!=TYPE or row['enabled'] is not True
        or any(type(row[key]) is not int or not lo<=row[key]<=hi for key,(lo,hi,_) in PARAMS.items())):
        return None,_error('RGB_CURVE_MIDPOINT_STACK_UNSUPPORTED'),None
    channel=request['channel'];key=CHANNELS[channel]
    old=row[key];target=request['midpoint']
    if old==target:return None,_error('RGB_CURVE_MIDPOINT_NO_CHANGE'),None
    return saved,{'ok':True,'kind':'rgb_curve_midpoint_preview','projectId':saved['id'],'revision':revision,
                   'clipId':clip['id'],'trackId':track['id'],'channel':channel,'beforeMidpoint':old,
                   'targetMidpoint':target,'filesVerified':False},[{**row,key:target}]


def preview_midpoint(project,request):
    return _preview(project,request)[1]


def midpoint_copy(project,request,*,new_project_id):
    saved,result,fx=_preview(project,request)
    if not result['ok']:return result
    return clip_fields_copy(saved,result,new_project_id,{'effects':fx},'rgb_curve_midpoint_copy')


def checked_request(project_id,clip_id,track_id,channel,midpoint,expected_revision):
    _id(project_id);_id(clip_id);_id(track_id)
    if not valid(channel,midpoint):raise ReadFault('BAD_RGB_CURVE_MIDPOINT_REQUEST')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'channel':channel,'midpoint':midpoint,
            'expectedRevision':expected_revision}


def preview_saved(store,project_id,clip_id,track_id,channel,midpoint,expected_revision):
    request=checked_request(project_id,clip_id,track_id,channel,midpoint,expected_revision)
    with store._lock:
        summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
    result=preview_midpoint(project,request)
    if not result['ok']:raise ReadFault(result['error']['code'])
    return result


class ApprovedRgbCurveMidpointCopyStore(PrivateApprovedCopyPublisher):
    """One approved midpoint on a fixed-endpoint native SDR curve, in a private copy."""
    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,channel,midpoint,revision=approval
        try:checked_request(project_id,clip_id,track_id,channel,midpoint,revision)
        except ReadFault:raise ReadFault('INVALID_RGB_CURVE_MIDPOINT_COPY_APPROVAL') from None
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply(self,project_id,clip_id,track_id,channel,midpoint,expected_revision):
        if not valid(channel,midpoint) or (project_id,clip_id,track_id,channel,midpoint,expected_revision)!=self._approval:
            raise ReadFault('RGB_CURVE_MIDPOINT_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            request=checked_request(project_id,clip_id,track_id,channel,midpoint,expected_revision)
            result,payload=_validated_result(midpoint_copy(project,request,new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:val for key,val in result.items() if key!='project'}
