"""Exact MSK-07 feather in an existing native rectangular compositing mask."""
from uuid import uuid4

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip,_error,clip_fields_copy
from edit_preflight import _number
from mcp_read_store import REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result



def valid(value):
    return type(value) is int and 0<=value<=120


_FIELDS={'projectId','clipId','trackId','featherPx','expectedRevision'}


def _preview(project,request):
    if type(request) is not dict or not valid(request.get('featherPx')):
        return None,_error('BAD_MASK_FEATHER_REQUEST')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:
        return None,_error('BAD_MASK_FEATHER_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error
    saved,revision,clip,track,clips,assets=state
    if clip.get('maskShape')!='rectangle' or clip.get('maskInvert',False) is not False:
        return None,_error('MASK_FEATHER_RECTANGLE_REQUIRED')
    for key,lo,default in (('maskX',0,.5),('maskY',0,.5),('maskWidth',.05,.7),('maskHeight',.05,.7)):
        value=clip.get(key,default)
        if not _number(value) or not lo<=value<=1:
            return None,_error('BAD_SNAPSHOT')
    projected={**clip,'maskShape':'none'}
    if error:=ordinary_visual_error(saved,projected,track,{**clips,clip['id']:projected},assets,kinds=('image',)):
        if error['error']['code']=='OPACITY_COMPOSITE_UNSUPPORTED':
            error=_error('MASK_FEATHER_COMPOSITE_UNSUPPORTED')
        return None,error
    source=assets[clip['assetId']]
    color=source.get('sourceColor')
    if source.get('nativeHdr10') or (isinstance(color,dict) and color.get('color_transfer') in ('smpte2084','arib-std-b67')):
        return None,_error('MASK_FEATHER_SOURCE_UNSUPPORTED')
    old=clip.get('maskFeather',0)
    if not _number(old) or not 0<=old<=120 or old!=int(old):
        return None,_error('BAD_SNAPSHOT')
    old=int(old)
    target=request['featherPx']
    if target==old:return None,_error('MASK_FEATHER_NO_CHANGE')
    return saved,{'ok':True,'kind':'mask_feather_preview','projectId':saved['id'],'revision':revision,
                   'clipId':clip['id'],'trackId':track['id'],'beforeFeatherPx':old,
                   'targetFeatherPx':target,'filesVerified':False}


def preview_feather(project,request):
    return _preview(project,request)[1]


def feather_copy(project,request,*,new_project_id):
    saved,result=_preview(project,request)
    if not result['ok']:return result
    return clip_fields_copy(saved,result,new_project_id,{'maskFeather':result['targetFeatherPx']},'mask_feather_copy')


def checked_request(project_id,clip_id,track_id,amount,expected_revision):
    _id(project_id);_id(clip_id);_id(track_id)
    if not valid(amount):raise ReadFault('BAD_MASK_FEATHER_REQUEST')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'featherPx':amount,
            'expectedRevision':expected_revision}


def preview_saved(store,project_id,clip_id,track_id,amount,expected_revision):
    request=checked_request(project_id,clip_id,track_id,amount,expected_revision)
    with store._lock:
        summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
    result=preview_feather(project,request)
    if not result['ok']:raise ReadFault(result['error']['code'])
    return result


class ApprovedMaskFeatherCopyStore(PrivateApprovedCopyPublisher):
    """One operator-approved mask feather, new private immutable-source copy."""
    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,amount,revision=approval
        try:checked_request(project_id,clip_id,track_id,amount,revision)
        except ReadFault:raise ReadFault('INVALID_MASK_FEATHER_COPY_APPROVAL') from None
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply(self,project_id,clip_id,track_id,amount,expected_revision):
        if not valid(amount) or (project_id,clip_id,track_id,amount,expected_revision)!=self._approval:
            raise ReadFault('MASK_FEATHER_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            request=checked_request(project_id,clip_id,track_id,amount,expected_revision)
            result,payload=_validated_result(feather_copy(project,request,new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:val for key,val in result.items() if key!='project'}
