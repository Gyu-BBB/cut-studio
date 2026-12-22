"""Local exact shot assembly from registered, saved same-rate silent source slots."""
import math
from uuid import uuid4

from edit_preflight import _number, snapshot_revision
from edit_split_copy import _reserved_ids
from mcp_read_store import FPS, MAX_SECONDS, REVISION, ProjectStore, ReadFault, _id, _int
from mcp_split_copy_store import PrivateApprovedCopyPublisher, _canonical_edits, _validated_result

MAX_SHOTS=6
MAX_SEQUENCE_FRAMES=300
MAX_SOURCE_SLOTS=500
MAX_CATALOG_PAGE=16


def _inventory(project):
    assets=project.get('assets',[])
    if type(assets) is not list or len(assets)>MAX_SOURCE_SLOTS:raise ReadFault('INVALID_PROJECT')
    seen=set()
    for asset in assets:
        if type(asset) is not dict:raise ReadFault('INVALID_PROJECT')
        aid=_id(asset.get('id'))
        if aid in seen:raise ReadFault('INVALID_PROJECT')
        seen.add(aid)
    return assets


def _eligible(asset,fps):
    if asset.get('type')!='video' or asset.get('hasAudio') is not False:return None
    clock=asset.get('reverseSource')
    if type(clock) is not dict or type(clock.get('fps')) is not int or clock['fps']!=fps:return None
    frames=clock.get('frames');duration=asset.get('duration')
    if (type(frames) is not int or not 1<=frames<=999_999_999
        or not _number(duration) or not 0<duration<=10**7
        or abs(duration*fps-frames)>.05):
        return None
    # A saved frame-count hint alone must not extend the duration accepted
    # by native validation when it later clamps a new clip to its asset.
    safe=min(frames,math.floor(duration*fps+1e-6))
    w,h=asset.get('width'),asset.get('height')
    if safe<1 or any(type(x) is not int or not 1<=x<=32768 for x in (w,h)) or w*h>45_000_000:
        return None
    return {'availableSourceFrames':safe,'width':w,'height':h,'savedSilent':True}


def _validate(project_id,track_id,destination_start_frame,shots,expected_revision):
    _id(project_id);_id(track_id)
    _int(destination_start_frame,0,MAX_SECONDS*max(FPS))
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):raise ReadFault('INVALID_REVISION')
    if type(shots) is not list or not 1<=len(shots)<=MAX_SHOTS:raise ReadFault('INVALID_SHOT_SEQUENCE_ARGUMENTS')
    for row in shots:
        if type(row) is not dict or set(row)!={'source_slot','source_in_frame','source_out_frame_exclusive'}:
            raise ReadFault('INVALID_SHOT_SEQUENCE_ARGUMENTS')
        _int(row['source_slot'],1,MAX_SOURCE_SLOTS,'INVALID_SHOT_SEQUENCE_ARGUMENTS')
        for key in ('source_in_frame','source_out_frame_exclusive'):
            _int(row[key],0,999_999_999,'INVALID_SHOT_SEQUENCE_ARGUMENTS')


class ShotAssemblyStore(ProjectStore):
    """Saved-project-only catalog and plan; not a media inventory check."""

    def list_shot_sources(self,project_id,expected_revision,limit=16,offset=0):
        _id(project_id)
        _int(limit,1,MAX_CATALOG_PAGE);_int(offset,0,MAX_SOURCE_SLOTS)
        if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):raise ReadFault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
        rows=[]
        for slot,asset in enumerate(_inventory(project),1):
            meta=_eligible(asset,summary['fps'])
            if meta is not None:rows.append({'sourceSlot':slot,**meta})
        count=len(rows);selected=rows[offset:offset+limit]
        return {'schemaVersion':1,'projectId':project_id,'revision':expected_revision,'fps':summary['fps'],
                'eligibleSourceCount':count,'sources':selected,'filesVerified':False,
                'nextOffset':offset+len(selected) if offset+len(selected)<count else None}

    def _preflight_shot_sequence(self,project_id,track_id,destination_start_frame,shots,expected_revision):
        _validate(project_id,track_id,destination_start_frame,shots,expected_revision)
        summary,tracks,clips,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
        target=next((t for t in tracks if t['trackId']==track_id),None)
        original_track=next((t for t in project['tracks'] if t['id']==track_id),{})
        if target is None or target['type']!='visual' or original_track.get('role')=='caption':
            raise ReadFault('SHOT_TARGET_NOT_VISUAL')
        if target['locked']:raise ReadFault('SHOT_TARGET_LOCKED')
        if target['muted']:raise ReadFault('SHOT_TARGET_MUTED')
        if any(project.get(k) for k in ('trackAdjustment','trackColorAdjustment','trackMatte')) or any(
            c.get('trackMatte') for c in project['clips']):
            raise ReadFault('SHOT_PROJECT_COMPOSITE_UNSUPPORTED')
        if len(clips)+len(shots)>180:raise ReadFault('SHOT_CLIP_LIMIT')
        assets=_inventory(project)
        fps=summary['fps'];at=destination_start_frame;steps=[]
        for index,row in enumerate(shots,1):
            slot=row['source_slot']
            asset=assets[slot-1] if slot<=len(assets) else None
            eligible=_eligible(asset,fps) if asset is not None else None
            if eligible is None:raise ReadFault(f'SHOT_STEP_REJECTED:{index}:SOURCE_NOT_ELIGIBLE')
            left,right=row['source_in_frame'],row['source_out_frame_exclusive']
            if not 0<=left<right<=eligible['availableSourceFrames']:
                raise ReadFault(f'SHOT_STEP_REJECTED:{index}:SOURCE_RANGE_INVALID')
            end=at+(right-left)
            if end>MAX_SECONDS*fps or end-destination_start_frame>MAX_SEQUENCE_FRAMES:
                raise ReadFault('SHOT_SEQUENCE_RANGE_LIMIT')
            steps.append({'sourceSlot':slot,'sourceInFrame':left,'sourceOutFrameExclusive':right,
                          'timelineInFrame':at,'timelineOutFrameExclusive':end})
            at=end
        visible={track['trackId'] for track in tracks if track['type']=='visual' and not track['muted']}
        if any(c['trackId'] in visible and c['startFrame']<at and c['endFrameExclusive']>destination_start_frame
               for c in clips):
            raise ReadFault('SHOT_PROGRAM_INTERVAL_OCCUPIED')
        return {'ok':True,'kind':'shot_sequence_preview','projectId':project_id,'revision':expected_revision,
                'trackId':track_id,'fps':fps,'shots':steps,'plannedClipCount':len(clips)+len(steps),
                'timelineInFrame':destination_start_frame,'timelineOutFrameExclusive':at,
                'plannedDurationFrames':max(summary['durationFrames'],at),'filesVerified':False,'ripple':False},project,assets

    def preview_shot_sequence(self,project_id,track_id,destination_start_frame,shots,expected_revision):
        with self._lock:
            plan,_,_=self._preflight_shot_sequence(project_id,track_id,destination_start_frame,shots,expected_revision)
        return plan


def append_preflighted_shots(project,assets,plan,new_clip_ids):
    """Apply a trusted local preflight result only; never accept client patch fields."""
    fps=plan['fps']
    for new_id,step in zip(new_clip_ids,plan['shots'],strict=True):
        project['clips'].append({'id':new_id,'kind':'video','trackId':plan['trackId'],
            'assetId':assets[step['sourceSlot']-1]['id'],
            'start':step['timelineInFrame']/fps,
            'duration':(step['timelineOutFrameExclusive']-step['timelineInFrame'])/fps,
            'sourceIn':step['sourceInFrame']/fps})


class ApprovedShotSequenceStore(PrivateApprovedCopyPublisher,ShotAssemblyStore):
    """An exact reviewed ordered shot list may publish one separate native copy."""

    def __init__(self,data_root,project_id,track_id,destination_start_frame,shots,expected_revision):
        _validate(project_id,track_id,destination_start_frame,shots,expected_revision)
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=(project_id,track_id,destination_start_frame,_canonical_edits(shots),expected_revision)
        self._used=False

    def apply_approved_shot_sequence_copy(self,project_id,track_id,destination_start_frame,shots,expected_revision):
        if (project_id,track_id,destination_start_frame,_canonical_edits(shots),expected_revision)!=self._approval:
            raise ReadFault('SHOT_SEQUENCE_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            plan,project,assets=self._preflight_shot_sequence(project_id,track_id,destination_start_frame,shots,expected_revision)
            reserved=_reserved_ids(project)
            ids=[uuid4().hex for _ in range(len(shots)+1)]
            if len(set(ids))!=len(ids) or reserved.intersection(ids):raise ReadFault('ID_COLLISION')
            pid,*new_clips=ids
            project['id']=pid
            append_preflighted_shots(project,assets,plan,new_clips)
            result,payload=_validated_result(plan|{'kind':'shot_sequence_copy','sourceProjectId':project_id,
                'sourceRevision':expected_revision,'projectId':pid,'revision':snapshot_revision(project),
                'createdClipIds':new_clips,'project':project})
            self._publish(payload,pid,project_id,expected_revision)
            return {key:value for key,value in result.items() if key!='project'}
