"""Insert one saved ordinary video window at an exact native hard-cut boundary."""
from uuid import uuid4

from edit_preflight import _frame, snapshot_revision
from edit_split_copy import _reserved_ids
from mcp_read_store import MAX_SECONDS, ProjectStore, ReadFault
from mcp_ripple_delete import MAX_SHIFTED_CLIPS, ordinary_ripple_clip
from mcp_shot_assembly import (MAX_SEQUENCE_FRAMES, _eligible, _inventory,
                               _validate as _validate_shots, append_preflighted_shots)
from mcp_split_copy_store import PrivateApprovedCopyPublisher, _canonical_edits, _validated_result


class SourceInsertStore(ProjectStore):
    def _plan_source_insert(self,project_id,track_id,destination_start_frame,shot,expected_revision):
        _validate_shots(project_id,track_id,destination_start_frame,[shot],expected_revision)
        summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
        target=next((t for t in project['tracks'] if t['id']==track_id),None)
        if target is None or target['type']!='visual' or target.get('role'):
            raise ReadFault('INSERT_TARGET_NOT_ORDINARY_VISUAL')
        if target.get('locked'):raise ReadFault('TRACK_LOCKED')
        if target.get('muted'):raise ReadFault('INSERT_TARGET_MUTED')
        if len(project['clips'])>=180:raise ReadFault('INSERT_CLIP_LIMIT')
        fps=summary['fps']
        assets=_inventory(project)
        slot=shot['source_slot']
        meta=_eligible(assets[slot-1],fps) if slot<=len(assets) else None
        if meta is None:raise ReadFault('INSERT_SOURCE_NOT_ELIGIBLE')
        left,right=shot['source_in_frame'],shot['source_out_frame_exclusive']
        if not 0<=left<right<=meta['availableSourceFrames']:raise ReadFault('INSERT_SOURCE_RANGE_INVALID')
        length=right-left
        at=destination_start_frame
        if length>MAX_SEQUENCE_FRAMES or at+length>MAX_SECONDS*fps:raise ReadFault('INSERT_RANGE_LIMIT')
        lane=[]
        for clip in project['clips']:
            matte=clip.get('trackMatte')
            if matte and (type(matte) is not dict or clip['trackId']==track_id or matte.get('track')==track_id):
                raise ReadFault('INSERT_MATTE_DEPENDENCY')
            if clip['trackId']!=track_id:continue
            start,span=(_frame(clip.get(k),fps) for k in ('start','duration'))
            if start is None or span is None or span<1:raise ReadFault('BAD_SNAPSHOT')
            lane.append((start,start+span,clip['id']))
        lane.sort()
        if any(a[1]>b[0] for a,b in zip(lane,lane[1:])):raise ReadFault('INSERT_TARGET_OVERLAP')
        if any(start<at<end for start,end,_ in lane):raise ReadFault('INSERT_REQUIRES_BOUNDARY')
        # Require both a real existing boundary and at least one downstream
        # clip. A tail-only append goes through the separate placement APIs.
        affected=[r for r in lane if r[0]>=at]
        if not affected or not any(at in (start,end) for start,end,_ in lane):
            raise ReadFault('INSERT_REQUIRES_BOUNDARY')
        if len(affected)>MAX_SHIFTED_CLIPS:raise ReadFault('INSERT_SHIFT_LIMIT')
        changes=[]
        for start,end,cid in affected:
            if end+length>MAX_SECONDS*fps:raise ReadFault('INSERT_RANGE_LIMIT')
            before=ordinary_ripple_clip(project,project_id,cid,expected_revision)
            changes.append({'clipId':cid,'fromFrame':start,'toFrame':start+length,
                'endFrameExclusive':end+length,'sourceInFrame':before['sourceInFrame'],
                'sourceOutFrameExclusive':before['sourceOutFrame']})
        step={'sourceSlot':slot,'sourceInFrame':left,'sourceOutFrameExclusive':right,
              'timelineInFrame':at,'timelineOutFrameExclusive':at+length}
        return {'ok':True,'kind':'source_insert_preview','projectId':project_id,'revision':expected_revision,
                'trackId':track_id,'fps':fps,'inserted':step,'shiftByFrames':length,
                'shifted':changes,'filesVerified':False,'sourceUnchanged':True},project,assets

    def preview_source_insert(self,project_id,track_id,destination_start_frame,shot,expected_revision):
        with self._lock:
            plan,_,_=self._plan_source_insert(project_id,track_id,destination_start_frame,shot,expected_revision)
            return plan


class ApprovedSourceInsertStore(PrivateApprovedCopyPublisher,SourceInsertStore):
    def __init__(self,data_root,approval):
        project_id,track_id,frame,shot,revision=approval
        _validate_shots(project_id,track_id,frame,[shot],revision)
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=(project_id,track_id,frame,_canonical_edits(shot),revision)
        self._used=False

    def apply_approved_source_insert_copy(self,project_id,track_id,destination_start_frame,shot,expected_revision):
        args=(project_id,track_id,destination_start_frame,shot,expected_revision)
        if args[:3]+(_canonical_edits(shot),expected_revision)!=self._approval:
            raise ReadFault('SOURCE_INSERT_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            plan,project,assets=self._plan_source_insert(*args)
            return publish_insert(self,plan,project,assets,project_id,expected_revision,'source_insert_copy')


def publish_insert(store,plan,project,assets,project_id,expected_revision,kind):
    pid,cid=uuid4().hex,uuid4().hex
    if pid==cid or {pid,cid}&_reserved_ids(project):raise ReadFault('ID_COLLISION')
    project['id']=pid
    fps=plan['fps']
    shifts={row['clipId']:row['toFrame']/fps for row in plan['shifted']}
    for clip in project['clips']:
        if clip['id'] in shifts:clip['start']=shifts[clip['id']]
    append_preflighted_shots(project,assets,plan|{'shots':[plan['inserted']]},[cid])
    result,payload=_validated_result(plan|{'kind':kind,'sourceProjectId':project_id,
        'sourceRevision':expected_revision,'projectId':pid,'revision':snapshot_revision(project),
        'createdClipId':cid,'project':project})
    store._publish(payload,pid,project_id,expected_revision)
    return {k:v for k,v in result.items() if k!='project'}
