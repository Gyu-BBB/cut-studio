"""Exact COL-06 exposure scalar in an existing native SDR grade."""
from uuid import uuid4

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip,_error,clip_fields_copy
from mcp_read_store import REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result
from sdr_grade import TYPE


def valid(value):
    return type(value) is int and -30<=value<=30


_FIELDS={'projectId','clipId','trackId','exposureTenths','expectedRevision'}
_GRADE_KEYS={'type','enabled','exposure','temperature','tint','highlights'}


def grade_state(project,request,fields,tag):
    """Existing single canonical enabled grade, for bounded metadata edits only."""
    state,error=_checked_clip(project,request,fields)
    if error:
        return None,_error('BAD_'+tag+'_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error
    saved,revision,clip,track,clips,assets=state
    projected={**clip,'effects':[]}
    if error:=ordinary_visual_error(saved,projected,track,{**clips,clip['id']:projected},assets):
        if error['error']['code']=='OPACITY_COMPOSITE_UNSUPPORTED':
            error=_error(tag+'_COMPOSITE_UNSUPPORTED')
        return None,error
    source=assets[clip['assetId']]
    source_color=source.get('sourceColor')
    if (source.get('nativeHdr10') or (isinstance(source_color,dict) and
            source_color.get('color_transfer') in ('smpte2084','arib-std-b67'))):
        return None,_error(tag+'_SOURCE_UNSUPPORTED')
    fx=clip.get('effects')
    if type(fx) is not list or len(fx)!=1 or type(fx[0]) is not dict:
        return None,_error(tag+'_STACK_UNSUPPORTED')
    grade=fx[0]
    if set(grade)!=_GRADE_KEYS or grade['type']!=TYPE or grade['enabled'] is not True:
        return None,_error(tag+'_STACK_UNSUPPORTED')
    before=grade['exposure']
    if (type(before) not in (int,float) or not -3<=before<=3 or before!=round(before,1)
        or any(type(grade[k]) is not int or not -100<=grade[k]<=100 for k in ('temperature','tint','highlights'))):
        return None,_error(tag+'_STACK_UNSUPPORTED')
    return (saved,revision,clip,track,grade),None


def _preview(project,request):
    if type(request) is not dict or not valid(request.get('exposureTenths')):
        return None,_error('BAD_SDR_EXPOSURE_REQUEST'),None
    state,error=grade_state(project,request,_FIELDS,'SDR_EXPOSURE')
    if error:return None,error,None
    saved,revision,clip,track,grade=state
    before=grade['exposure']
    old=round(before*10)
    target=request['exposureTenths']
    if old==target:return None,_error('SDR_EXPOSURE_NO_CHANGE'),None
    return saved,{'ok':True,'kind':'sdr_exposure_preview','projectId':saved['id'],'revision':revision,
                  'clipId':clip['id'],'trackId':track['id'],'beforeExposureTenths':old,
                  'targetExposureTenths':target,'filesVerified':False},[{**grade,'exposure':target/10}]


def preview_exposure(project,request):
    return _preview(project,request)[1]


def exposure_copy(project,request,*,new_project_id):
    saved,result,fx=_preview(project,request)
    if not result['ok']:return result
    return clip_fields_copy(saved,result,new_project_id,{'effects':fx},'sdr_exposure_copy')


def checked_request(project_id,clip_id,track_id,exposure_tenths,expected_revision):
    _id(project_id);_id(clip_id);_id(track_id)
    if not valid(exposure_tenths):raise ReadFault('BAD_SDR_EXPOSURE_REQUEST')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'exposureTenths':exposure_tenths,
            'expectedRevision':expected_revision}


def preview_saved(store,project_id,clip_id,track_id,exposure_tenths,expected_revision):
    request=checked_request(project_id,clip_id,track_id,exposure_tenths,expected_revision)
    with store._lock:
        summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
    result=preview_exposure(project,request)
    if not result['ok']:raise ReadFault(result['error']['code'])
    return result


class ApprovedSdrExposureCopyStore(PrivateApprovedCopyPublisher):
    """One operator-approved exposure value, new private immutable-source copy."""
    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,ev,revision=approval
        try:checked_request(project_id,clip_id,track_id,ev,revision)
        except ReadFault:raise ReadFault('INVALID_SDR_EXPOSURE_COPY_APPROVAL') from None
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply(self,project_id,clip_id,track_id,exposure_tenths,expected_revision):
        if not valid(exposure_tenths) or (project_id,clip_id,track_id,exposure_tenths,expected_revision)!=self._approval:
            raise ReadFault('SDR_EXPOSURE_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            request=checked_request(project_id,clip_id,track_id,exposure_tenths,expected_revision)
            result,payload=_validated_result(exposure_copy(project,request,new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:val for key,val in result.items() if key!='project'}
