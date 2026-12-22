"""MSK-09 add exactly one native compound Bézier intersection to a plain still."""
from uuid import uuid4

import mask_compound
from clip_volume_edit import _checked_clip,_error,clip_fields_copy
from edit_preflight import _number
from mcp_polygon_mask_add import _intersects
from mcp_read_store import REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result
from opacity_keys_edit import isolated_png_still_length

_FIELDS={'projectId','clipId','trackId','paths','expectedRevision'}


def native_mask(paths):
    if (type(paths) is not list or len(paths)!=2
        or any(type(path) is not list or not 3<=len(path)<=6 for path in paths)
        or any(type(point) is not list or len(point)!=6
               or any(type(v) is not int or not 0<=v<=100 for v in point)
               for path in paths for point in path)):
        return None
    shape=mask_compound.normalize({'op':'intersect','paths':[[[v/100 for v in p] for p in path] for path in paths]})
    if not shape or paths[0]==paths[1]:return None
    for contour in shape['paths']:
        polygon=mask_compound.poly(contour)
        edges=list(zip(polygon,polygon[1:]+polygon[:1]))
        # Match the native flattening and accept only useful simple contours.
        if abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in edges))<.02:return None
        if any(_intersects(a,b,c,d) for i,(a,b) in enumerate(edges)
               for j,(c,d) in enumerate(edges) if i+1<j and not (i==0 and j==len(edges)-1)):
            return None
    return shape


def _preview(project,request):
    shape=native_mask(request.get('paths')) if type(request) is dict else None
    if not shape:return None,None,_error('BAD_COMPOUND_MASK_ADD_REQUEST')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:return None,None,error
    saved,revision,clip,track,clips,assets=state
    if (clip.get('maskShape','none')!='none' or clip.get('maskInvert',False) is not False
        or not _number(clip.get('maskFeather',0)) or clip.get('maskFeather',0)!=0
        or any(clip.get(key) is not None for key in
               ('maskPath','maskCompound','maskKeys','maskFrameEdits','maskSimilarity','maskSourceSpan'))):
        return None,None,_error('COMPOUND_MASK_ADD_EXISTING_MASK')
    if not _number(clip.get('scale',1)) or clip.get('scale',1)!=1:
        return None,None,_error('COMPOUND_MASK_ADD_SCOPE')
    _,error=isolated_png_still_length(saved,clip,track,clips,assets,scope_error='COMPOUND_MASK_ADD_SCOPE')
    if error:return None,None,error
    media=assets[clip['assetId']];color=media.get('sourceColor')
    if (media.get('nativeHdr10') or (isinstance(color,dict) and color.get('color_transfer') in ('smpte2084','arib-std-b67'))
        or any(type(saved.get(k)) is not int or not 1<=saved[k]<=limit for k,limit in (('width',1280),('height',720)))):
        return None,None,_error('COMPOUND_MASK_ADD_SCOPE')
    return saved,shape,{'ok':True,'kind':'compound_mask_add_preview','projectId':saved['id'],'revision':revision,
                         'clipId':clip['id'],'trackId':track['id'],'operation':'add_compound_intersection',
                         'pathsPercent':request['paths'],'filesVerified':False}


def preview_compound_add(project,request):
    return _preview(project,request)[2]


def compound_add_copy(project,request,*,new_project_id):
    saved,shape,check=_preview(project,request)
    return clip_fields_copy(saved,check,new_project_id,{'maskCompound':shape},'compound_mask_add_copy') if check['ok'] else check


def checked_request(project_id,clip_id,track_id,paths,expected_revision):
    _id(project_id);_id(clip_id);_id(track_id)
    if not native_mask(paths):raise ReadFault('BAD_COMPOUND_MASK_ADD_REQUEST')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'paths':paths,'expectedRevision':expected_revision}


def preview_saved(store,project_id,clip_id,track_id,paths,expected_revision):
    request=checked_request(project_id,clip_id,track_id,paths,expected_revision)
    with store._lock:
        summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
    check=preview_compound_add(project,request)
    if not check['ok']:raise ReadFault(check['error']['code'])
    return check


class ApprovedCompoundMaskAddCopyStore(PrivateApprovedCopyPublisher):
    """One exact addition of a compound intersection in a private source-preserving copy."""

    def __init__(self,data_root,approval):
        try:checked_request(*approval)
        except ReadFault:raise ReadFault('INVALID_COMPOUND_MASK_ADD_COPY_APPROVAL') from None
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply(self,project_id,clip_id,track_id,paths,expected_revision):
        if (project_id,clip_id,track_id,paths,expected_revision)!=self._approval:
            raise ReadFault('COMPOUND_MASK_ADD_NOT_APPROVED')
        request=checked_request(project_id,clip_id,track_id,paths,expected_revision)
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(compound_add_copy(project,request,new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {k:v for k,v in result.items() if k!='project'}
