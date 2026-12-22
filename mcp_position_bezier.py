"""Edit one native cubic Bézier segment on existing position endpoints."""
from clip_opacity_edit import visual_fields_copy
from mcp_scale_keys import short_neutral_still_scope
from clip_volume_edit import _checked_clip, _error
from motion import normalize_motion, TIME1, TIME2
from edit_preflight import _number
from mcp_read_store import REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result
from uuid import uuid4

_CONTROLS=('time1Percent','time2Percent','progress1Percent','progress2Percent')
_FIELDS={'projectId','clipId','trackId','expectedRevision',*_CONTROLS}
_CONTROL_FIELDS=('bezierTime1','bezierTime2','bezier1','bezier2')


def valid(time1,time2,progress1,progress2):
    return (all(type(value) is int and 0<=value<=100 for value in (time1,time2,progress1,progress2))
            and time1<=time2 and progress1<=progress2)


def _canonical_endpoints(keys):
    if type(keys) is not list or len(keys)!=2:
        return False
    base={'t','x','y','ease'}
    if any(type(k) is not dict or not base<=k.keys() or
           any(not _number(k[v]) for v in ('t','x','y')) for k in keys):
        return False
    first,last=keys
    if first['t']!=0 or last['t']!=1 or last['ease']!='linear' or last.keys()!=base:
        return False
    if first['ease']=='linear':
        if first.keys()!=base:return False
    elif first['ease']=='bezier':
        known=base|{'bezier1','bezier2'}
        if first.keys() not in (known,known|{'bezierTime1','bezierTime2'}):
            return False
        if any(not _number(first[k]) for k in first.keys()-base):return False
    else:
        return False
    return keys==normalize_motion(keys) and (first['x'],first['y'])!=(last['x'],last['y'])


def _preview(project,request):
    if type(request) is not dict or not valid(*(request.get(k) for k in _CONTROLS)):
        return None,_error('BAD_POSITION_BEZIER_REQUEST'),None
    state,error=_checked_clip(project,request,_FIELDS)
    if error:return None,error,None
    saved,revision,clip,track,clips,assets=state
    keys=clip.get('motionKeys')
    if not _canonical_endpoints(keys):
        return None,_error('POSITION_BEZIER_ENDPOINTS_UNSUPPORTED'),None
    projected={**clip,'motionKeys':[]}
    length,error=short_neutral_still_scope((saved,revision,projected,track,{**clips,clip['id']:projected},assets),'POSITION_BEZIER')
    if error:return None,error,None
    first,last=keys
    before={'ease':first['ease']}
    if first['ease']=='bezier':
        before|={'time1':first.get('bezierTime1',TIME1),'time2':first.get('bezierTime2',TIME2),
                 'progress1':first['bezier1'],'progress2':first['bezier2']}
    updates=dict(zip(_CONTROL_FIELDS,(request[k]/100 for k in _CONTROLS)))
    new_first=normalize_motion([{**first,**updates,'ease':'bezier'}])[0]
    if new_first==first:return None,_error('POSITION_BEZIER_NO_CHANGE'),None
    target={label:request[key] for label,key in zip(('time1','time2','progress1','progress2'),_CONTROLS)}
    return saved,{'ok':True,'kind':'position_bezier_preview','projectId':saved['id'],'revision':revision,
                  'clipId':clip['id'],'trackId':track['id'],'durationFrames':length,
                  'before':before,'targetPercent':target},[new_first,last]


def preview_position_bezier(project,request):
    return _preview(project,request)[1]


def position_bezier_copy(project,request,*,new_project_id):
    saved,check,keys=_preview(project,request)
    if not check['ok']:return check
    return visual_fields_copy(saved,check,new_project_id,{'motionKeys':keys},'position_bezier_copy')


def checked_request(project_id,clip_id,track_id,time1_percent,time2_percent,progress1_percent,progress2_percent,expected_revision):
    _id(project_id);_id(clip_id);_id(track_id)
    if not valid(time1_percent,time2_percent,progress1_percent,progress2_percent):raise ReadFault('BAD_POSITION_BEZIER_REQUEST')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'time1Percent':time1_percent,'time2Percent':time2_percent,'progress1Percent':progress1_percent,'progress2Percent':progress2_percent,
            'expectedRevision':expected_revision}


def preview_saved(store,project_id,clip_id,track_id,time1_percent,time2_percent,progress1_percent,progress2_percent,expected_revision):
    request=checked_request(project_id,clip_id,track_id,time1_percent,time2_percent,progress1_percent,progress2_percent,expected_revision)
    with store._lock:
        summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
    result=preview_position_bezier(project,request)
    if not result['ok']:raise ReadFault(result['error']['code'])
    return result


class ApprovedPositionBezierCopyStore(PrivateApprovedCopyPublisher):
    """One operator-approved position Bézier envelope, new private immutable-source copy."""
    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,time1_percent,time2_percent,progress1_percent,progress2_percent,revision=approval
        try:checked_request(project_id,clip_id,track_id,time1_percent,time2_percent,progress1_percent,progress2_percent,revision)
        except ReadFault:raise ReadFault('INVALID_POSITION_BEZIER_COPY_APPROVAL') from None
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply(self,project_id,clip_id,track_id,time1_percent,time2_percent,progress1_percent,progress2_percent,expected_revision):
        if not valid(time1_percent,time2_percent,progress1_percent,progress2_percent) or (project_id,clip_id,track_id,time1_percent,time2_percent,progress1_percent,progress2_percent,expected_revision)!=self._approval:
            raise ReadFault('POSITION_BEZIER_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            request=checked_request(project_id,clip_id,track_id,time1_percent,time2_percent,progress1_percent,progress2_percent,expected_revision)
            result,payload=_validated_result(position_bezier_copy(project,request,new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:val for key,val in result.items() if key!='project'}
