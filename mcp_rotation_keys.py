"""Two native linear rotation endpoint keys on one otherwise neutral still."""
from clip_opacity_edit import visual_fields_copy
from mcp_scale_keys import short_neutral_still_scope
from clip_volume_edit import _checked_clip, _error
from transform_keys import normalize_transform_keys
from mcp_read_store import REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result
from uuid import uuid4

_COORDS=('startRotationDegrees','endRotationDegrees')
_FIELDS={'projectId','clipId','trackId','expectedRevision',*_COORDS}
def _preview(project,request):
    if (type(request) is not dict or any(type(request.get(k)) is not int
                                         or not -90<=request[k]<=90 for k in _COORDS)):
        return None,_error('BAD_ROTATION_KEYS_REQUEST')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:return None,error
    length,error=short_neutral_still_scope(state,'ROTATION_KEYS')
    if error:return None,error
    saved,revision,clip,track,_,_=state
    first,last=(request[k] for k in _COORDS)
    if first==last:return None,_error('ROTATION_KEYS_NO_MOTION')
    return saved,{'ok':True,'kind':'rotation_keys_preview','projectId':saved['id'],'revision':revision,
                  'clipId':clip['id'],'trackId':track['id'],'durationFrames':length,
                  'interpolation':'linear',**{k:request[k] for k in _COORDS}}


def preview_rotation_keys(project,request):
    return _preview(project,request)[1]


def rotation_keys_copy(project,request,*,new_project_id):
    saved,check=_preview(project,request)
    if not check['ok']:return check
    first,last=(check[k] for k in _COORDS)
    keys=normalize_transform_keys({'rotation':[{'t':0,'v':first,'ease':'linear'},{'t':1,'v':last,'ease':'linear'}]})
    return visual_fields_copy(saved,check,new_project_id,{'transformKeys':keys},'rotation_keys_copy')


def valid(first,last):
    return all(type(value) is int and -90<=value<=90 for value in (first,last))


def checked_request(project_id,clip_id,track_id,start_rotation_degrees,end_rotation_degrees,expected_revision):
    _id(project_id);_id(clip_id);_id(track_id)
    if not valid(start_rotation_degrees,end_rotation_degrees):raise ReadFault('BAD_ROTATION_KEYS_REQUEST')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'startRotationDegrees':start_rotation_degrees,'endRotationDegrees':end_rotation_degrees,
            'expectedRevision':expected_revision}


def preview_saved(store,project_id,clip_id,track_id,start_rotation_degrees,end_rotation_degrees,expected_revision):
    request=checked_request(project_id,clip_id,track_id,start_rotation_degrees,end_rotation_degrees,expected_revision)
    with store._lock:
        summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
    result=preview_rotation_keys(project,request)
    if not result['ok']:raise ReadFault(result['error']['code'])
    return result


class ApprovedRotationKeysCopyStore(PrivateApprovedCopyPublisher):
    """One operator-approved linear rotation endpoint pair, new private immutable-source copy."""
    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,start_rotation_degrees,end_rotation_degrees,revision=approval
        try:checked_request(project_id,clip_id,track_id,start_rotation_degrees,end_rotation_degrees,revision)
        except ReadFault:raise ReadFault('INVALID_ROTATION_KEYS_COPY_APPROVAL') from None
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply(self,project_id,clip_id,track_id,start_rotation_degrees,end_rotation_degrees,expected_revision):
        if not valid(start_rotation_degrees,end_rotation_degrees) or (project_id,clip_id,track_id,start_rotation_degrees,end_rotation_degrees,expected_revision)!=self._approval:
            raise ReadFault('ROTATION_KEYS_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            request=checked_request(project_id,clip_id,track_id,start_rotation_degrees,end_rotation_degrees,expected_revision)
            result,payload=_validated_result(rotation_keys_copy(project,request,new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:val for key,val in result.items() if key!='project'}
