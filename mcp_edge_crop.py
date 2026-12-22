"""Exact MSK-01 four-edge crop on an ordinary native visual clip."""
from uuid import uuid4

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip,_error,clip_fields_copy
from edit_preflight import _number
from mcp_read_store import REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result



def valid(left,right,top,bottom):
    return (all(type(value) is int and 0<=value<=45 for value in (left,right,top,bottom))
            and left+right<100 and top+bottom<100)


_NATIVE=('cropLeft','cropRight','cropTop','cropBottom')
_KEYS=('left','right','top','bottom')
_FIELDS={'projectId','clipId','trackId',*_KEYS,'expectedRevision'}
_COMPANIONS={'mirrorHorizontal','mirrorVertical','photoGray'}
def _preview(project,request):
    if type(request) is not dict or not valid(*(request.get(key) for key in _KEYS)):
        return None,_error('BAD_EDGE_CROP_REQUEST'),None
    state,error=_checked_clip(project,request,_FIELDS)
    if error:
        return None,_error('BAD_EDGE_CROP_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error,None
    saved,revision,clip,track,clips,assets=state
    fx=clip.get('effects',[])
    if type(fx) is not list or len(fx)>8 or any(
        type(row) is not dict or set(row)!={'type','enabled'} or type(row['type']) is not str
        or row['type'] not in _COMPANIONS or type(row['enabled']) is not bool for row in fx):
        return None,_error('EDGE_CROP_STACK_UNSUPPORTED'),None
    projected={**clip,'effects':[]}
    if error:=ordinary_visual_error(saved,projected,track,{**clips,clip['id']:projected},assets):
        if error['error']['code']=='OPACITY_COMPOSITE_UNSUPPORTED':
            error=_error('EDGE_CROP_COMPOSITE_UNSUPPORTED')
        return None,error,None
    source=assets[clip['assetId']]
    color=source.get('sourceColor')
    if source.get('nativeHdr10') or (isinstance(color,dict) and color.get('color_transfer') in ('smpte2084','arib-std-b67')):
        return None,_error('EDGE_CROP_SOURCE_UNSUPPORTED'),None
    before={k:clip.get(n,0) for k,n in zip(_KEYS,_NATIVE)}
    if (any(not _number(value) or not 0<=value<=.45 for value in before.values())
        or before['left']+before['right']>=1 or before['top']+before['bottom']>=1):
        return None,_error('BAD_SNAPSHOT'),None
    target={key:request[key] for key in _KEYS}
    patch={n:target[k]/100 for n,k in zip(_NATIVE,_KEYS)}
    if all(before[k]==patch[n] for k,n in zip(_KEYS,_NATIVE)):
        return None,_error('EDGE_CROP_NO_CHANGE'),None
    return saved,{'ok':True,'kind':'edge_crop_preview','projectId':saved['id'],'revision':revision,
                   'clipId':clip['id'],'trackId':track['id'],
                   'beforeScalars':before,'targetPercent':target,'filesVerified':False},patch


def preview_crop(project,request):
    return _preview(project,request)[1]


def crop_copy(project,request,*,new_project_id):
    saved,result,patch=_preview(project,request)
    if not result['ok']:return result
    return clip_fields_copy(saved,result,new_project_id,patch,'edge_crop_copy')


def checked_request(project_id,clip_id,track_id,left,right,top,bottom,expected_revision):
    _id(project_id);_id(clip_id);_id(track_id)
    if not valid(left,right,top,bottom):raise ReadFault('BAD_EDGE_CROP_REQUEST')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'left':left,'right':right,'top':top,'bottom':bottom,
            'expectedRevision':expected_revision}


def preview_saved(store,project_id,clip_id,track_id,left,right,top,bottom,expected_revision):
    request=checked_request(project_id,clip_id,track_id,left,right,top,bottom,expected_revision)
    with store._lock:
        summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
    result=preview_crop(project,request)
    if not result['ok']:raise ReadFault(result['error']['code'])
    return result


class ApprovedEdgeCropCopyStore(PrivateApprovedCopyPublisher):
    """One operator-approved edge crop, new private immutable-source copy."""
    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,left,right,top,bottom,revision=approval
        try:checked_request(project_id,clip_id,track_id,left,right,top,bottom,revision)
        except ReadFault:raise ReadFault('INVALID_EDGE_CROP_COPY_APPROVAL') from None
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply(self,project_id,clip_id,track_id,left,right,top,bottom,expected_revision):
        if not valid(left,right,top,bottom) or (project_id,clip_id,track_id,left,right,top,bottom,expected_revision)!=self._approval:
            raise ReadFault('EDGE_CROP_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            request=checked_request(project_id,clip_id,track_id,left,right,top,bottom,expected_revision)
            result,payload=_validated_result(crop_copy(project,request,new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:val for key,val in result.items() if key!='project'}
