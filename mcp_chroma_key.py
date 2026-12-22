"""Exact FX-11 settings in an existing native chroma key effect row."""
import re
from uuid import uuid4

from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip,_error,clip_fields_copy
from mcp_read_store import REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result



def valid(key_color,tolerance,softness,spill):
    return (type(key_color) is str and re.fullmatch(r'#[0-9a-f]{6}',key_color) is not None
            and type(tolerance) is int and 1<=tolerance<=100
            and all(type(value) is int and 0<=value<=100 for value in (softness,spill)))


_KEYS=('keyColor','tolerance','softness','spill')
_FIELDS={'projectId','clipId','trackId',*_KEYS,'expectedRevision'}
_COMPANIONS={'mirrorHorizontal','mirrorVertical'}


def _preview(project,request):
    if type(request) is not dict or not valid(*(request.get(key) for key in _KEYS)):
        return None,_error('BAD_CHROMA_KEY_REQUEST'),None
    state,error=_checked_clip(project,request,_FIELDS)
    if error:
        return None,_error('BAD_CHROMA_KEY_REQUEST') if error['error']['code']=='BAD_CLIP_METADATA_REQUEST' else error,None
    saved,revision,clip,track,clips,assets=state
    projected={**clip,'effects':[]}
    if error:=ordinary_visual_error(saved,projected,track,{**clips,clip['id']:projected},assets):
        if error['error']['code']=='OPACITY_COMPOSITE_UNSUPPORTED':
            error=_error('CHROMA_KEY_COMPOSITE_UNSUPPORTED')
        return None,error,None
    source=assets[clip['assetId']]
    color=source.get('sourceColor')
    if source.get('nativeHdr10') or (isinstance(color,dict) and color.get('color_transfer') in ('smpte2084','arib-std-b67')):
        return None,_error('CHROMA_KEY_SOURCE_UNSUPPORTED'),None
    fx=clip.get('effects')
    if type(fx) is not list or not 1<=len(fx)<=8:
        return None,_error('CHROMA_KEY_STACK_UNSUPPORTED'),None
    matches=[]
    for index,row in enumerate(fx):
        if type(row) is not dict or type(row.get('type')) is not str or type(row.get('enabled')) is not bool:
            return None,_error('CHROMA_KEY_STACK_UNSUPPORTED'),None
        kind=row['type']
        if kind=='chromaKey':
            if set(row)!=(set(_KEYS)|{'type','enabled'}) or not valid(*(row[key] for key in _KEYS)):
                return None,_error('CHROMA_KEY_STACK_UNSUPPORTED'),None
            matches.append(index)
        elif kind not in _COMPANIONS or set(row)!={'type','enabled'}:
            return None,_error('CHROMA_KEY_STACK_UNSUPPORTED'),None
    if len(matches)!=1 or not fx[matches[0]]['enabled']:
        return None,_error('CHROMA_KEY_STACK_UNSUPPORTED'),None
    index=matches[0]
    old={key:fx[index][key] for key in _KEYS}
    target={key:request[key] for key in _KEYS}
    if old==target:return None,_error('CHROMA_KEY_NO_CHANGE'),None
    patch=[{**row,**target} if i==index else row for i,row in enumerate(fx)]
    return saved,{'ok':True,'kind':'chroma_key_preview','projectId':saved['id'],'revision':revision,
                   'clipId':clip['id'],'trackId':track['id'],'effectIndex':index,'before':old,
                   'target':target,'filesVerified':False},patch


def preview_key(project,request):
    return _preview(project,request)[1]


def key_copy(project,request,*,new_project_id):
    saved,result,fx=_preview(project,request)
    if not result['ok']:return result
    return clip_fields_copy(saved,result,new_project_id,{'effects':fx},'chroma_key_copy')


def checked_request(project_id,clip_id,track_id,key_color,tolerance,softness,spill,expected_revision):
    _id(project_id);_id(clip_id);_id(track_id)
    if not valid(key_color,tolerance,softness,spill):raise ReadFault('BAD_CHROMA_KEY_REQUEST')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'keyColor':key_color,'tolerance':tolerance,'softness':softness,'spill':spill,
            'expectedRevision':expected_revision}


def preview_saved(store,project_id,clip_id,track_id,key_color,tolerance,softness,spill,expected_revision):
    request=checked_request(project_id,clip_id,track_id,key_color,tolerance,softness,spill,expected_revision)
    with store._lock:
        summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
    result=preview_key(project,request)
    if not result['ok']:raise ReadFault(result['error']['code'])
    return result


class ApprovedChromaKeyCopyStore(PrivateApprovedCopyPublisher):
    """One operator-approved chroma key setting, new private immutable-source copy."""
    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,key_color,tolerance,softness,spill,revision=approval
        try:checked_request(project_id,clip_id,track_id,key_color,tolerance,softness,spill,revision)
        except ReadFault:raise ReadFault('INVALID_CHROMA_KEY_COPY_APPROVAL') from None
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply(self,project_id,clip_id,track_id,key_color,tolerance,softness,spill,expected_revision):
        if not valid(key_color,tolerance,softness,spill) or (project_id,clip_id,track_id,key_color,tolerance,softness,spill,expected_revision)!=self._approval:
            raise ReadFault('CHROMA_KEY_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            request=checked_request(project_id,clip_id,track_id,key_color,tolerance,softness,spill,expected_revision)
            result,payload=_validated_result(key_copy(project,request,new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:val for key,val in result.items() if key!='project'}
