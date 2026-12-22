"""A bounded non-ripple cross-track move of one ordinary native A/V clip."""
from uuid import uuid4

from clip_volume_edit import clip_fields_copy
from edit_preflight import _frame, preview_delete_clip
from mcp_read_store import FPS, MAX_SECONDS, REVISION, ProjectStore, ReadFault, _id, _int
from mcp_split_copy_store import PrivateApprovedCopyPublisher, _validated_result


def _validate(project_id,clip_id,source_track_id,target_track_id,target_start_frame,expected_revision):
    for ident in (project_id,clip_id,source_track_id,target_track_id):_id(ident)
    if source_track_id==target_track_id:raise ReadFault('CROSS_TRACK_DISTINCT_REQUIRED')
    _int(target_start_frame,0,MAX_SECONDS*max(FPS),'CROSS_TRACK_RANGE_INVALID')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')


class CrossTrackMoveStore(ProjectStore):
    def _plan_cross_track(self,project_id,clip_id,source_track_id,target_track_id,target_start_frame,expected_revision):
        _validate(project_id,clip_id,source_track_id,target_track_id,target_start_frame,expected_revision)
        summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
        # Reuse the ordinary non-ripple planner's source validation without
        # imposing same-track destination geometry or mutating the snapshot.
        check=preview_delete_clip(project,{'projectId':project_id,'clipId':clip_id,'expectedRevision':expected_revision})
        if not check['ok']:raise ReadFault(check['error']['code'])
        before=check['before']
        if before['trackId']!=source_track_id:raise ReadFault('CROSS_TRACK_SOURCE_MISMATCH')
        tracks={t['id']:t for t in project['tracks']}
        source,target=tracks[source_track_id],tracks.get(target_track_id)
        if target is None:raise ReadFault('TRACK_NOT_FOUND')
        if target.get('locked'):raise ReadFault('TRACK_LOCKED')
        if source.get('role') or target.get('role'):raise ReadFault('CROSS_TRACK_SPECIAL_ROLE')
        if source['type']!=target['type']:raise ReadFault('CROSS_TRACK_KIND_MISMATCH')
        if (bool(source.get('audioSolo'))!=bool(target.get('audioSolo'))
            or bool(source.get('muted'))!=bool(target.get('muted'))
            or source.get('audioGainDb',0)!=target.get('audioGainDb',0)):
            raise ReadFault('CROSS_TRACK_MIXER_MISMATCH')
        fps=check['fps']
        length=before['sequenceOutFrame']-before['sequenceInFrame']
        end=target_start_frame+length
        if end>MAX_SECONDS*fps:raise ReadFault('CROSS_TRACK_RANGE_INVALID')
        for peer in project['clips']:
            matte=peer.get('trackMatte')
            if matte and (type(matte) is not dict or peer['id']==clip_id
                or matte.get('track') in (source_track_id,target_track_id)):
                raise ReadFault('CROSS_TRACK_MATTE_DEPENDENCY')
            if peer.get('trackId')!=target_track_id:continue
            at,duration=(_frame(peer.get(k),fps) for k in ('start','duration'))
            if at is None or duration is None or duration<1:raise ReadFault('BAD_SNAPSHOT')
            if target_start_frame<at+duration and at<end:
                raise ReadFault('CROSS_TRACK_OVERLAP')
            # Do not enter the affect region of an allocated transition even
            # when a saved relationship disagrees with the raw clip geometry.
            if peer.get('transition') or peer.get('audioCrossfade'):
                raise ReadFault('CROSS_TRACK_TARGET_TRANSITION')
        return {'ok':True,'kind':'cross_track_move_preview','projectId':project_id,
                'revision':expected_revision,'clipId':clip_id,'sourceTrackId':source_track_id,
                'targetTrackId':target_track_id,'fps':fps,'clipKind':before['kind'],
                'previousStartFrame':before['sequenceInFrame'],'targetStartFrame':target_start_frame,
                'targetEndFrameExclusive':end,'sourceInFrame':before['sourceInFrame'],
                'sourceOutFrameExclusive':before['sourceOutFrame'],'ripple':False,
                'sourceUnchanged':True},project

    def preview_cross_track_move(self,project_id,clip_id,source_track_id,target_track_id,target_start_frame,expected_revision):
        with self._lock:
            plan,_=self._plan_cross_track(project_id,clip_id,source_track_id,target_track_id,target_start_frame,expected_revision)
            return plan


class ApprovedCrossTrackMoveStore(PrivateApprovedCopyPublisher,CrossTrackMoveStore):
    def __init__(self,data_root,approval):
        _validate(*approval)
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval
        self._used=False

    def apply_approved_cross_track_move_copy(self,project_id,clip_id,source_track_id,target_track_id,target_start_frame,expected_revision):
        args=(project_id,clip_id,source_track_id,target_track_id,target_start_frame,expected_revision)
        _validate(*args)
        if args!=self._approval:raise ReadFault('CROSS_TRACK_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            plan,project=self._plan_cross_track(*args)
            result,payload=_validated_result(clip_fields_copy(project,plan,uuid4().hex,
                {'trackId':target_track_id,'start':target_start_frame/plan['fps']},'cross_track_move_copy'))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {k:v for k,v in result.items() if k!='project'}
