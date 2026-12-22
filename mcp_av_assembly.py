"""One exact synced native silent-shot and PCM copy; no media reads or edits in place."""
from uuid import uuid4

from edit_preflight import snapshot_revision
from edit_split_copy import _reserved_ids
from mcp_pcm_placement import PcmPlacementStore,append_preflighted_pcm,_validate as _validate_pcm
from mcp_read_store import ReadFault
from mcp_shot_assembly import ShotAssemblyStore,append_preflighted_shots,_validate as _validate_shots
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_canonical_edits,_validated_result

_FIELDS={'video_track_id','audio_track_id','destination_start_frame','shots',
         'pcm_source_slot','pcm_source_in_sample','pcm_source_out_sample_exclusive'}


def _validate(project_id,assembly,expected_revision):
    if type(assembly) is not dict or set(assembly)!=_FIELDS:raise ReadFault('INVALID_AV_ASSEMBLY_ARGUMENTS')
    if assembly['video_track_id']==assembly['audio_track_id']:raise ReadFault('AV_ASSEMBLY_NEEDS_DISTINCT_TRACKS')
    _validate_shots(project_id,assembly['video_track_id'],assembly['destination_start_frame'],
                    assembly['shots'],expected_revision)
    _validate_pcm(project_id,assembly['audio_track_id'],assembly['pcm_source_slot'],
                  assembly['pcm_source_in_sample'],assembly['pcm_source_out_sample_exclusive'],
                  assembly['destination_start_frame'],expected_revision)


class AvAssemblyStore(ShotAssemblyStore,PcmPlacementStore):
    """Read both native independent placement preflights on the same exact revision."""

    def _preflight_av(self,project_id,assembly,expected_revision):
        _validate(project_id,assembly,expected_revision)
        destination=assembly['destination_start_frame']
        video,project,assets=self._preflight_shot_sequence(project_id,assembly['video_track_id'],destination,
                                                           assembly['shots'],expected_revision)
        # Both guards bind the identical canonical revision, including order of
        # registered assets. Nothing is applied before both have passed.
        audio,_,asset=self._preflight_placement(project_id,assembly['audio_track_id'],assembly['pcm_source_slot'],
            assembly['pcm_source_in_sample'],assembly['pcm_source_out_sample_exclusive'],destination,expected_revision)
        if (video['timelineInFrame'],video['timelineOutFrameExclusive'])!=(
            audio['timelineInFrame'],audio['timelineOutFrameExclusive']):
            raise ReadFault('AV_ASSEMBLY_SPANS_MUST_MATCH')
        if len(project['clips'])+len(video['shots'])+1>180:raise ReadFault('AV_ASSEMBLY_CLIP_LIMIT')
        result={'ok':True,'kind':'av_assembly_preview','projectId':project_id,'revision':expected_revision,
                'video':video,'audio':audio,'fps':video['fps'],'timelineInFrame':destination,
                'timelineOutFrameExclusive':video['timelineOutFrameExclusive'],
                'plannedDurationFrames':video['plannedDurationFrames'],
                'plannedClipCount':len(project['clips'])+len(video['shots'])+1,'filesVerified':False,'ripple':False}
        return result,project,assets,asset

    def preview_av_assembly(self,project_id,assembly,expected_revision):
        with self._lock:
            plan,_,_,_=self._preflight_av(project_id,assembly,expected_revision)
        return plan


class ApprovedAvAssemblyStore(PrivateApprovedCopyPublisher,AvAssemblyStore):
    """Publish a single exact video+audio assembly as a distinct UUID copy."""

    def __init__(self,data_root,project_id,assembly,expected_revision):
        _validate(project_id,assembly,expected_revision)
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=(project_id,_canonical_edits(assembly),expected_revision)
        self._used=False

    def apply_approved_av_assembly_copy(self,project_id,assembly,expected_revision):
        if (project_id,_canonical_edits(assembly),expected_revision)!=self._approval:
            raise ReadFault('AV_ASSEMBLY_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            plan,project,video_assets,audio_asset=self._preflight_av(project_id,assembly,expected_revision)
            ids=[uuid4().hex for _ in range(len(plan['video']['shots'])+2)]
            if len(ids)!=len(set(ids)) or _reserved_ids(project).intersection(ids):raise ReadFault('ID_COLLISION')
            pid,audio_id,*video_ids=ids
            project['id']=pid
            append_preflighted_shots(project,video_assets,plan['video'],video_ids)
            append_preflighted_pcm(project,audio_asset,plan['audio'],audio_id)
            result,payload=_validated_result(plan|{'kind':'av_assembly_copy','sourceProjectId':project_id,
                'sourceRevision':expected_revision,'projectId':pid,'revision':snapshot_revision(project),
                'createdVideoClipIds':video_ids,'createdAudioClipId':audio_id,'project':project})
            self._publish(payload,pid,project_id,expected_revision)
            return {key:value for key,value in result.items() if key!='project'}
