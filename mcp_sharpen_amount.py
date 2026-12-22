"""Exact FX-09 amount in an existing native sharpen effect row."""
from uuid import uuid4

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip,_error,clip_fields_copy
from mcp_read_store import REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result



def valid(value):
    return type(value) is int and 0<=value<=200


_FIELDS={'projectId','clipId','trackId','amount','expectedRevision'}
_INTEGER_FIELDS={'sharpen':{'amount':(0,200),'radius':(1,6),'threshold':(0,64)},
                 'posterize':{'levels':(2,32)},
                 'mirrorHorizontal':{},'mirrorVertical':{},'photoGray':{}}


def _preview(project,request):
    if type(request) is not dict or not valid(request.get('amount')):
        return None,_error('BAD_SHARPEN_AMOUNT_REQUEST'),None
    state,error=_checked_clip(project,request,_FIELDS)
    if error:
        return None,_error('BAD_SHARPEN_AMOUNT_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error,None
    saved,revision,clip,track,clips,assets=state
    projected={**clip,'effects':[]}
    if error:=ordinary_visual_error(saved,projected,track,{**clips,clip['id']:projected},assets):
        if error['error']['code']=='OPACITY_COMPOSITE_UNSUPPORTED':
            error=_error('SHARPEN_AMOUNT_COMPOSITE_UNSUPPORTED')
        return None,error,None
    source=assets[clip['assetId']]
    color=source.get('sourceColor')
    if source.get('nativeHdr10') or (isinstance(color,dict) and color.get('color_transfer') in ('smpte2084','arib-std-b67')):
        return None,_error('SHARPEN_AMOUNT_SOURCE_UNSUPPORTED'),None
    fx=clip.get('effects')
    if type(fx) is not list or not 1<=len(fx)<=8:
        return None,_error('SHARPEN_AMOUNT_STACK_UNSUPPORTED'),None
    matches=[]
    for index,row in enumerate(fx):
        if type(row) is not dict or type(row.get('type')) is not str or type(row.get('enabled')) is not bool:
            return None,_error('SHARPEN_AMOUNT_STACK_UNSUPPORTED'),None
        kind=row['type']
        keys=_INTEGER_FIELDS.get(kind)
        if (keys is None or set(row)!=(set(keys)|{'type','enabled'})
            or any(type(row[key]) is not int or not lo<=row[key]<=hi for key,(lo,hi) in keys.items())):
            return None,_error('SHARPEN_AMOUNT_STACK_UNSUPPORTED'),None
        if kind=='sharpen':matches.append(index)
    if len(matches)!=1 or not fx[matches[0]]['enabled']:
        return None,_error('SHARPEN_AMOUNT_STACK_UNSUPPORTED'),None
    index=matches[0]
    old=fx[index]['amount'];target=request['amount']
    if old==target:return None,_error('SHARPEN_AMOUNT_NO_CHANGE'),None
    patch=[{**row,'amount':target} if i==index else row for i,row in enumerate(fx)]
    return saved,{'ok':True,'kind':'sharpen_amount_preview','projectId':saved['id'],'revision':revision,
                   'clipId':clip['id'],'trackId':track['id'],'effectIndex':index,'beforeAmount':old,
                   'targetAmount':target,'filesVerified':False},patch


def preview_amount(project,request):
    return _preview(project,request)[1]


def amount_copy(project,request,*,new_project_id):
    saved,result,fx=_preview(project,request)
    if not result['ok']:return result
    return clip_fields_copy(saved,result,new_project_id,{'effects':fx},'sharpen_amount_copy')


def checked_request(project_id,clip_id,track_id,amount,expected_revision):
    _id(project_id);_id(clip_id);_id(track_id)
    if not valid(amount):raise ReadFault('BAD_SHARPEN_AMOUNT_REQUEST')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'amount':amount,
            'expectedRevision':expected_revision}


def preview_saved(store,project_id,clip_id,track_id,amount,expected_revision):
    request=checked_request(project_id,clip_id,track_id,amount,expected_revision)
    with store._lock:
        summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
    result=preview_amount(project,request)
    if not result['ok']:raise ReadFault(result['error']['code'])
    return result


class ApprovedSharpenAmountCopyStore(PrivateApprovedCopyPublisher):
    """One operator-approved sharpen amount, new private immutable-source copy."""
    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,amount,revision=approval
        try:checked_request(project_id,clip_id,track_id,amount,revision)
        except ReadFault:raise ReadFault('INVALID_SHARPEN_AMOUNT_COPY_APPROVAL') from None
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply(self,project_id,clip_id,track_id,amount,expected_revision):
        if not valid(amount) or (project_id,clip_id,track_id,amount,expected_revision)!=self._approval:
            raise ReadFault('SHARPEN_AMOUNT_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            request=checked_request(project_id,clip_id,track_id,amount,expected_revision)
            result,payload=_validated_result(amount_copy(project,request,new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:val for key,val in result.items() if key!='project'}
