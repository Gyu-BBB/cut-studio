"""Exact paired relative temperature/tint values of an existing COL-06 SDR grade."""
from uuid import uuid4

from clip_volume_edit import _error,clip_fields_copy
from mcp_read_store import REVISION,ReadFault,_id
from mcp_sdr_exposure import grade_state
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result


def valid(value):
    return type(value) is int and -100<=value<=100


_FIELDS={'projectId','clipId','trackId','temperature','tint','expectedRevision'}
_TAG='SDR_WHITE_BALANCE'


def _preview(project,request):
    if type(request) is not dict or not all(valid(request.get(k)) for k in ('temperature','tint')):
        return None,_error('BAD_SDR_WHITE_BALANCE_REQUEST'),None
    state,error=grade_state(project,request,_FIELDS,_TAG)
    if error:return None,error,None
    saved,revision,clip,track,grade=state
    t,i=request['temperature'],request['tint']
    if (grade['temperature'],grade['tint'])==(t,i):
        return None,_error('SDR_WHITE_BALANCE_NO_CHANGE'),None
    return saved,{'ok':True,'kind':'sdr_white_balance_preview','projectId':saved['id'],'revision':revision,
                  'clipId':clip['id'],'trackId':track['id'],'beforeTemperature':grade['temperature'],
                  'beforeTint':grade['tint'],'targetTemperature':t,'targetTint':i,'filesVerified':False},[
                  {**grade,'temperature':t,'tint':i}]


def preview_white_balance(project,request):
    return _preview(project,request)[1]


def white_balance_copy(project,request,*,new_project_id):
    saved,result,fx=_preview(project,request)
    if not result['ok']:return result
    return clip_fields_copy(saved,result,new_project_id,{'effects':fx},'sdr_white_balance_copy')


def checked_request(project_id,clip_id,track_id,temperature,tint,expected_revision):
    _id(project_id);_id(clip_id);_id(track_id)
    if not valid(temperature) or not valid(tint):raise ReadFault('BAD_SDR_WHITE_BALANCE_REQUEST')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'temperature':temperature,'tint':tint,
            'expectedRevision':expected_revision}


def preview_saved(store,project_id,clip_id,track_id,temperature,tint,expected_revision):
    req=checked_request(project_id,clip_id,track_id,temperature,tint,expected_revision)
    with store._lock:
        summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
    result=preview_white_balance(project,req)
    if not result['ok']:raise ReadFault(result['error']['code'])
    return result


class ApprovedSdrWhiteBalanceCopyStore(PrivateApprovedCopyPublisher):
    """One exact approved native temperature/tint pair in a new private copy."""
    def __init__(self,data_root,approval):
        try:checked_request(*approval)
        except ReadFault:raise ReadFault('INVALID_SDR_WHITE_BALANCE_COPY_APPROVAL') from None
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply(self,project_id,clip_id,track_id,temperature,tint,expected_revision):
        args=(project_id,clip_id,track_id,temperature,tint,expected_revision)
        if not valid(temperature) or not valid(tint) or args!=self._approval:
            raise ReadFault('SDR_WHITE_BALANCE_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            result,payload=_validated_result(white_balance_copy(project,checked_request(*args),new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:val for key,val in result.items() if key!='project'}
