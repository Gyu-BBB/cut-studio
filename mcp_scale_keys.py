"""Two native linear scale endpoint keys on one otherwise neutral still."""
from clip_opacity_edit import ordinary_visual_error, visual_fields_copy
from clip_volume_edit import _checked_clip, _error
from edit_preflight import _frame, _number
from transform_keys import normalize_transform_keys
from mcp_read_store import REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result
from uuid import uuid4

_COORDS=('startScalePercent','endScalePercent')
_FIELDS={'projectId','clipId','trackId','expectedRevision',*_COORDS}
_MAX_FRAMES=60
_NEUTRAL={'x':.5,'y':.5,'rotation':0,'opacity':1,'brightness':0,'saturation':1,'contrast':1,
          'cropLeft':0,'cropRight':0,'cropTop':0,'cropBottom':0}


def short_neutral_still_scope(state,prefix):
    """Shared guard for adding endpoint-only keys to a short ordinary still."""
    saved,revision,clip,track,clips,assets=state
    if error:=ordinary_visual_error(saved,clip,track,clips,assets,kinds=('image',)):
        return None,error
    asset=assets[clip['assetId']]
    color=asset.get('sourceColor')
    if asset.get('nativeHdr10') or (isinstance(color,dict) and color.get('color_transfer') in ('smpte2084','arib-std-b67')):
        return None,_error(prefix+'_SOURCE_UNSUPPORTED')
    if (track.get('muted') or track.get('hidden') or any(clip.get(k,v)!=v for k,v in _NEUTRAL.items())
        or clip.get('frameInterpolation') or clip.get('sourceIn',0)!=0
        or not _number(clip.get('scale',1)) or not .05<=clip.get('scale',1)<=1
        or any(c is not clip and c.get('kind')!='audio' for c in clips.values())):
        return None,_error(prefix+'_SCOPE')
    fps=saved['fps']
    length=_frame(clip.get('duration'),fps)
    if not 2<=length<=_MAX_FRAMES:return None,_error(prefix+'_LENGTH')
    return length,None


def _preview(project,request):
    if (type(request) is not dict or any(type(request.get(k)) is not int
                                         or not 5<=request[k]<=100 for k in _COORDS)):
        return None,_error('BAD_SCALE_KEYS_REQUEST')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:return None,error
    length,error=short_neutral_still_scope(state,'SCALE_KEYS')
    if error:return None,error
    saved,revision,clip,track,_,_=state
    first,last=(request[k] for k in _COORDS)
    if first==last:return None,_error('SCALE_KEYS_NO_MOTION')
    return saved,{'ok':True,'kind':'scale_keys_preview','projectId':saved['id'],'revision':revision,
                  'clipId':clip['id'],'trackId':track['id'],'durationFrames':length,
                  'interpolation':'linear',**{k:request[k] for k in _COORDS}}


def preview_scale_keys(project,request):
    return _preview(project,request)[1]


def scale_keys_copy(project,request,*,new_project_id):
    saved,check=_preview(project,request)
    if not check['ok']:return check
    first,last=(check[k]/100 for k in _COORDS)
    keys=normalize_transform_keys({'scale':[{'t':0,'v':first,'ease':'linear'},{'t':1,'v':last,'ease':'linear'}]})
    return visual_fields_copy(saved,check,new_project_id,{'transformKeys':keys},'scale_keys_copy')


def valid(first,last):
    return all(type(value) is int and 5<=value<=100 for value in (first,last))


def checked_request(project_id,clip_id,track_id,start_scale_percent,end_scale_percent,expected_revision):
    _id(project_id);_id(clip_id);_id(track_id)
    if not valid(start_scale_percent,end_scale_percent):raise ReadFault('BAD_SCALE_KEYS_REQUEST')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'startScalePercent':start_scale_percent,'endScalePercent':end_scale_percent,
            'expectedRevision':expected_revision}


def preview_saved(store,project_id,clip_id,track_id,start_scale_percent,end_scale_percent,expected_revision):
    request=checked_request(project_id,clip_id,track_id,start_scale_percent,end_scale_percent,expected_revision)
    with store._lock:
        summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
    result=preview_scale_keys(project,request)
    if not result['ok']:raise ReadFault(result['error']['code'])
    return result


class ApprovedScaleKeysCopyStore(PrivateApprovedCopyPublisher):
    """One operator-approved linear scale endpoint pair, new private immutable-source copy."""
    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,start_scale_percent,end_scale_percent,revision=approval
        try:checked_request(project_id,clip_id,track_id,start_scale_percent,end_scale_percent,revision)
        except ReadFault:raise ReadFault('INVALID_SCALE_KEYS_COPY_APPROVAL') from None
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply(self,project_id,clip_id,track_id,start_scale_percent,end_scale_percent,expected_revision):
        if not valid(start_scale_percent,end_scale_percent) or (project_id,clip_id,track_id,start_scale_percent,end_scale_percent,expected_revision)!=self._approval:
            raise ReadFault('SCALE_KEYS_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            request=checked_request(project_id,clip_id,track_id,start_scale_percent,end_scale_percent,expected_revision)
            result,payload=_validated_result(scale_keys_copy(project,request,new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:val for key,val in result.items() if key!='project'}
