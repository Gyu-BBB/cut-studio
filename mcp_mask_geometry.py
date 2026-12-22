"""Exact MSK-02 geometry in an existing native static compositing mask."""
from uuid import uuid4

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip,_error,clip_fields_copy
from edit_preflight import _number
from mcp_read_store import REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result



def valid(center_x,center_y,width,height):
    return all(type(value) is int and minimum<=value<=100
               for value,minimum in zip((center_x,center_y,width,height),(0,0,5,5)))


_NATIVE=('maskX','maskY','maskWidth','maskHeight')
_KEYS=('centerX','centerY','width','height')
_FIELDS={'projectId','clipId','trackId',*_KEYS,'expectedRevision'}


def _preview(project,request):
    if type(request) is not dict or not valid(*(request.get(key) for key in _KEYS)):
        return None,_error('BAD_MASK_GEOMETRY_REQUEST'),None
    state,error=_checked_clip(project,request,_FIELDS)
    if error:
        return None,_error('BAD_MASK_GEOMETRY_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error,None
    saved,revision,clip,track,clips,assets=state
    if clip.get('maskShape') not in ('rectangle','ellipse') or clip.get('maskInvert',False) is not False:
        return None,_error('MASK_GEOMETRY_STATIC_SHAPE_REQUIRED'),None
    for key,lo,default in (('maskX',0,.5),('maskY',0,.5),('maskWidth',.05,.7),('maskHeight',.05,.7)):
        value=clip.get(key,default)
        if not _number(value) or not lo<=value<=1:
            return None,_error('BAD_SNAPSHOT'),None
    projected={**clip,'maskShape':'none'}
    if error:=ordinary_visual_error(saved,projected,track,{**clips,clip['id']:projected},assets,kinds=('image',)):
        if error['error']['code']=='OPACITY_COMPOSITE_UNSUPPORTED':
            error=_error('MASK_GEOMETRY_COMPOSITE_UNSUPPORTED')
        return None,error,None
    source=assets[clip['assetId']]
    color=source.get('sourceColor')
    if source.get('nativeHdr10') or (isinstance(color,dict) and color.get('color_transfer') in ('smpte2084','arib-std-b67')):
        return None,_error('MASK_GEOMETRY_SOURCE_UNSUPPORTED'),None
    feather=clip.get('maskFeather',0)
    if not _number(feather) or not 0<=feather<=120:
        return None,_error('BAD_SNAPSHOT'),None
    before=dict(zip(_KEYS,(clip.get(key,default) for key,default in zip(_NATIVE,(.5,.5,.7,.7)))))
    target={key:request[key] for key in _KEYS}
    patch={n:target[k]/100 for n,k in zip(_NATIVE,_KEYS)}
    if all(before[k]==patch[n] for k,n in zip(_KEYS,_NATIVE)):
        return None,_error('MASK_GEOMETRY_NO_CHANGE'),None
    return saved,{'ok':True,'kind':'mask_geometry_preview','projectId':saved['id'],'revision':revision,
                   'clipId':clip['id'],'trackId':track['id'],'shape':clip['maskShape'],
                   'beforeScalars':before,'targetPercent':target,'filesVerified':False},patch


def preview_geometry(project,request):
    return _preview(project,request)[1]


def geometry_copy(project,request,*,new_project_id):
    saved,result,patch=_preview(project,request)
    if not result['ok']:return result
    return clip_fields_copy(saved,result,new_project_id,patch,'mask_geometry_copy')


def checked_request(project_id,clip_id,track_id,center_x,center_y,width,height,expected_revision):
    _id(project_id);_id(clip_id);_id(track_id)
    if not valid(center_x,center_y,width,height):raise ReadFault('BAD_MASK_GEOMETRY_REQUEST')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'centerX':center_x,'centerY':center_y,'width':width,'height':height,
            'expectedRevision':expected_revision}


def preview_saved(store,project_id,clip_id,track_id,center_x,center_y,width,height,expected_revision):
    request=checked_request(project_id,clip_id,track_id,center_x,center_y,width,height,expected_revision)
    with store._lock:
        summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
    result=preview_geometry(project,request)
    if not result['ok']:raise ReadFault(result['error']['code'])
    return result


class ApprovedMaskGeometryCopyStore(PrivateApprovedCopyPublisher):
    """One operator-approved mask geometry, new private immutable-source copy."""
    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,center_x,center_y,width,height,revision=approval
        try:checked_request(project_id,clip_id,track_id,center_x,center_y,width,height,revision)
        except ReadFault:raise ReadFault('INVALID_MASK_GEOMETRY_COPY_APPROVAL') from None
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply(self,project_id,clip_id,track_id,center_x,center_y,width,height,expected_revision):
        if not valid(center_x,center_y,width,height) or (project_id,clip_id,track_id,center_x,center_y,width,height,expected_revision)!=self._approval:
            raise ReadFault('MASK_GEOMETRY_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            request=checked_request(project_id,clip_id,track_id,center_x,center_y,width,height,expected_revision)
            result,payload=_validated_result(geometry_copy(project,request,new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:val for key,val in result.items() if key!='project'}
