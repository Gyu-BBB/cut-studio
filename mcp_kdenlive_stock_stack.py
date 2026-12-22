"""QA-02 bounded data-only stock XML → a private native effect copy."""
from uuid import uuid4

from clip_volume_edit import clip_fields_copy
import kdenlive_effect_stack
from mcp_native_visual_preset import checked
from mcp_native_visual_preset_import import _plan as plain_visual_plan
from mcp_read_store import ReadFault
from mcp_split_copy_store import PrivateApprovedCopyPublisher, _validated_result
from mcp_staged_data_read import ApprovedStagedReadStore


def _stock_effects(raw):
    try:
        parsed=kdenlive_effect_stack.parse({'xml':raw.decode('utf-8-sig')})
        effects=parsed['effects']
        if [row['type'] for row in effects]!=['mirrorHorizontal','rgbChannelRoute','mirrorVertical']:
            raise ValueError()
        if (effects[0]!={'type':'mirrorHorizontal','enabled':True}
            or effects[2]!={'type':'mirrorVertical','enabled':True}
            or effects[1].get('enabled') is not True
            or sorted(effects[1][k] for k in ('fromRed','fromGreen','fromBlue'))!=[0,1,2]):
            raise ValueError()
        return effects
    except (UnicodeError,ValueError,KeyError,TypeError):
        raise ReadFault('KDENLIVE_STACK_FIXED_ORDER_REQUIRED') from None


def _plan(store,request):
    project,base=plain_visual_plan(store,request)
    target=next(c for c in project['clips'] if c['id']==request['clipId'])
    if target.get('effects'):
        raise ReadFault('KDENLIVE_STACK_ALREADY_HAS_EFFECTS')
    base.pop('formatVersion')
    return project,{**base,'kind':'kdenlive_stock_stack_preview','effectCount':3,'format':'kdenlive_stock_data_xml'}


class ApprovedKdenliveStockStackStore(ApprovedStagedReadStore,PrivateApprovedCopyPublisher):
    prefix='KDENLIVE_STACK'
    suffix='.xml'
    max_bytes=4096

    def __init__(self,root,approval):
        token,digest,pid,cid,tid,revision=approval
        checked(pid,cid,tid,revision)
        super().__init__(root,(token,digest))
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._scope=(token,pid,cid,tid,revision)
        self._used=False

    def _request(self,approval_id,project_id,clip_id,track_id,expected_revision):
        request=checked(project_id,clip_id,track_id,expected_revision)
        if (approval_id,project_id,clip_id,track_id,expected_revision)!=self._scope:
            raise ReadFault('KDENLIVE_STACK_NOT_APPROVED')
        return request

    def preview(self,approval_id,project_id,clip_id,track_id,expected_revision):
        request=self._request(approval_id,project_id,clip_id,track_id,expected_revision)
        _stock_effects(self._approved_bytes(approval_id))
        with self._lock:
            _,result=_plan(self,request)
            if self._read(project_id)[0]['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            return result

    def apply(self,approval_id,project_id,clip_id,track_id,expected_revision):
        request=self._request(approval_id,project_id,clip_id,track_id,expected_revision)
        stack=_stock_effects(self._approved_bytes(approval_id))
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            project,receipt=_plan(self,request)
            result,payload=_validated_result(clip_fields_copy(project,receipt,uuid4().hex,{'effects':stack},'kdenlive_stock_stack_copy'))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:value for key,value in result.items() if key!='project'}
