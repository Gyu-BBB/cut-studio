"""MSK-03 add a static polygon compositing mask to an ordinary still image."""
from uuid import uuid4

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip,_error,clip_fields_copy
from edit_preflight import _number
from mcp_read_store import REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result



_FIELDS={'projectId','clipId','trackId','points','expectedRevision'}


def _turn(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def _intersects(a,b,c,d):
    if any(max(a[k],b[k])<min(c[k],d[k]) or max(c[k],d[k])<min(a[k],b[k])
           for k in (0,1)):
        return False
    return _turn(a,b,c)*_turn(a,b,d)<=0 and _turn(c,d,a)*_turn(c,d,b)<=0


def valid(points):
    if (type(points) is not list or not 3<=len(points)<=6
        or any(type(point) is not list or len(point)!=2
               or any(type(v) is not int or not 1<=v<=99 for v in point) for point in points)):
        return False
    n=len(points)
    if len({tuple(p) for p in points})!=n:
        return False
    if any(not _turn(points[i-1],points[i],points[(i+1)%n]) for i in range(n)):
        return False
    edges=list(zip(points,points[1:]+points[:1]))
    if any(_intersects(a,b,c,d) for i,(a,b) in enumerate(edges)
           for j,(c,d) in enumerate(edges) if i+1<j and not (i==0 and j==n-1)):
        return False
    return abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in edges))>=100


def _preview(project,request):
    if type(request) is not dict or not valid(request.get('points')):
        return None,_error('BAD_POLYGON_MASK_ADD_REQUEST'),None
    state,error=_checked_clip(project,request,_FIELDS)
    if error:
        return None,_error('BAD_POLYGON_MASK_ADD_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error,None
    saved,revision,clip,track,clips,assets=state
    if (clip.get('maskShape','none')!='none' or clip.get('maskInvert',False) is not False
        or not _number(clip.get('maskFeather',0)) or clip.get('maskFeather',0)!=0
        or any(clip.get(key) is not None for key in
               ('maskPath','maskCompound','maskKeys','maskFrameEdits','maskSimilarity','maskSourceSpan'))):
        return None,_error('POLYGON_MASK_ADD_EXISTING_MASK'),None
    fx=clip.get('effects',[])
    if type(fx) is not list or fx:
        return None,_error('POLYGON_MASK_ADD_STACK_UNSUPPORTED'),None
    neutral={'x':.5,'y':.5,'scale':1,'rotation':0,'opacity':1,
             'cropLeft':0,'cropRight':0,'cropTop':0,'cropBottom':0}
    if any(not _number(clip.get(k,v)) or clip.get(k,v)!=v for k,v in neutral.items()):
        return None,_error('POLYGON_MASK_ADD_TRANSFORM_UNSUPPORTED'),None
    if error:=ordinary_visual_error(saved,clip,track,clips,assets,kinds=('image',)):
        if error['error']['code']=='OPACITY_COMPOSITE_UNSUPPORTED':
            error=_error('POLYGON_MASK_ADD_COMPOSITE_UNSUPPORTED')
        return None,error,None
    source=assets[clip['assetId']]
    color=source.get('sourceColor')
    if source.get('nativeHdr10') or (isinstance(color,dict) and color.get('color_transfer') in ('smpte2084','arib-std-b67')):
        return None,_error('POLYGON_MASK_ADD_SOURCE_UNSUPPORTED'),None
    points=request['points']
    patch={'maskShape':'polygon','maskPath':[[x/100,y/100] for x,y in points]}
    return saved,{'ok':True,'kind':'polygon_mask_add_preview','projectId':saved['id'],'revision':revision,
                   'clipId':clip['id'],'trackId':track['id'],'operation':'add_static_polygon_mask',
                   'pointsPercent':points,'filesVerified':False},patch


def preview_polygon_add(project,request):
    return _preview(project,request)[1]


def polygon_add_copy(project,request,*,new_project_id):
    saved,result,patch=_preview(project,request)
    if not result['ok']:return result
    return clip_fields_copy(saved,result,new_project_id,patch,'polygon_mask_add_copy')


def checked_request(project_id,clip_id,track_id,points,expected_revision):
    _id(project_id);_id(clip_id);_id(track_id)
    if not valid(points):raise ReadFault('BAD_POLYGON_MASK_ADD_REQUEST')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'points':points,
            'expectedRevision':expected_revision}


def preview_saved(store,project_id,clip_id,track_id,points,expected_revision):
    request=checked_request(project_id,clip_id,track_id,points,expected_revision)
    with store._lock:
        summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
    result=preview_polygon_add(project,request)
    if not result['ok']:raise ReadFault(result['error']['code'])
    return result


class ApprovedPolygonMaskAddCopyStore(PrivateApprovedCopyPublisher):
    """One operator-approved static polygon mask addition, new private immutable-source copy."""
    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,points,revision=approval
        try:checked_request(project_id,clip_id,track_id,points,revision)
        except ReadFault:raise ReadFault('INVALID_POLYGON_MASK_ADD_COPY_APPROVAL') from None
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply(self,project_id,clip_id,track_id,points,expected_revision):
        if not valid(points) or (project_id,clip_id,track_id,points,expected_revision)!=self._approval:
            raise ReadFault('POLYGON_MASK_ADD_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            request=checked_request(project_id,clip_id,track_id,points,expected_revision)
            result,payload=_validated_result(polygon_add_copy(project,request,new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:val for key,val in result.items() if key!='project'}
