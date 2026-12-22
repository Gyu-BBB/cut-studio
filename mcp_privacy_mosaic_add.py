"""FX-12 add one fixed privacy pixelation to an ordinary still image."""
from uuid import uuid4

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip,_error,clip_fields_copy
from edit_preflight import _number
from mosaic_effect import PARAMS,TYPE
from mcp_read_store import REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result



_KEYS=('left','top','width','height','size')
_NATIVE=('mosaicLeft','mosaicTop','mosaicWidth','mosaicHeight','mosaicSize')
_FIELDS={'projectId','clipId','trackId',*_KEYS,'expectedRevision'}


def valid(left,top,width,height,size):
    return (all(type(v) is int and PARAMS[field][0]<=v<=PARAMS[field][1]
                for field,v in zip(_NATIVE,(left,top,width,height,size)))
            and left+width<=100 and top+height<=100)


def _preview(project,request):
    if type(request) is not dict or not valid(*(request.get(key) for key in _KEYS)):
        return None,_error('BAD_PRIVACY_MOSAIC_ADD_REQUEST'),None
    state,error=_checked_clip(project,request,_FIELDS)
    if error:
        return None,_error('BAD_PRIVACY_MOSAIC_ADD_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error,None
    saved,revision,clip,track,clips,assets=state
    fx=clip.get('effects',[])
    if type(fx) is not list or fx:
        return None,_error('PRIVACY_MOSAIC_ADD_STACK_UNSUPPORTED'),None
    neutral={'x':.5,'y':.5,'scale':1,'rotation':0,'opacity':1,
             'cropLeft':0,'cropRight':0,'cropTop':0,'cropBottom':0}
    if any(not _number(clip.get(k,v)) or clip.get(k,v)!=v for k,v in neutral.items()):
        return None,_error('PRIVACY_MOSAIC_ADD_TRANSFORM_UNSUPPORTED'),None
    if error:=ordinary_visual_error(saved,clip,track,clips,assets,kinds=('image',)):
        if error['error']['code']=='OPACITY_COMPOSITE_UNSUPPORTED':
            error=_error('PRIVACY_MOSAIC_ADD_COMPOSITE_UNSUPPORTED')
        return None,error,None
    source=assets[clip['assetId']]
    color=source.get('sourceColor')
    if source.get('nativeHdr10') or (isinstance(color,dict) and color.get('color_transfer') in ('smpte2084','arib-std-b67')):
        return None,_error('PRIVACY_MOSAIC_ADD_SOURCE_UNSUPPORTED'),None
    target={key:request[key] for key in _KEYS}
    row={'type':TYPE,'enabled':True}|{n:target[k] for n,k in zip(_NATIVE,_KEYS)}
    return saved,{'ok':True,'kind':'privacy_mosaic_add_preview','projectId':saved['id'],'revision':revision,
                   'clipId':clip['id'],'trackId':track['id'],'operation':'add_enabled_privacy_mosaic',
                   'targetPercent':target,'filesVerified':False}, {'effects':[row]}


def preview_mosaic_add(project,request):
    return _preview(project,request)[1]


def mosaic_add_copy(project,request,*,new_project_id):
    saved,result,patch=_preview(project,request)
    if not result['ok']:return result
    return clip_fields_copy(saved,result,new_project_id,patch,'privacy_mosaic_add_copy')


def checked_request(project_id,clip_id,track_id,left,top,width,height,size,expected_revision):
    _id(project_id);_id(clip_id);_id(track_id)
    if not valid(left,top,width,height,size):raise ReadFault('BAD_PRIVACY_MOSAIC_ADD_REQUEST')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'left':left,'top':top,'width':width,'height':height,'size':size,
            'expectedRevision':expected_revision}


def preview_saved(store,project_id,clip_id,track_id,left,top,width,height,size,expected_revision):
    request=checked_request(project_id,clip_id,track_id,left,top,width,height,size,expected_revision)
    with store._lock:
        summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
    result=preview_mosaic_add(project,request)
    if not result['ok']:raise ReadFault(result['error']['code'])
    return result


class ApprovedPrivacyMosaicAddCopyStore(PrivateApprovedCopyPublisher):
    """One operator-approved privacy mosaic addition, new private immutable-source copy."""
    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,left,top,width,height,size,revision=approval
        try:checked_request(project_id,clip_id,track_id,left,top,width,height,size,revision)
        except ReadFault:raise ReadFault('INVALID_PRIVACY_MOSAIC_ADD_COPY_APPROVAL') from None
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply(self,project_id,clip_id,track_id,left,top,width,height,size,expected_revision):
        if not valid(left,top,width,height,size) or (project_id,clip_id,track_id,left,top,width,height,size,expected_revision)!=self._approval:
            raise ReadFault('PRIVACY_MOSAIC_ADD_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            request=checked_request(project_id,clip_id,track_id,left,top,width,height,size,expected_revision)
            result,payload=_validated_result(mosaic_add_copy(project,request,new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:val for key,val in result.items() if key!='project'}
