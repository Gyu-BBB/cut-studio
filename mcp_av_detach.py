"""Native split to a new empty audio track, with an exactly approved saved window."""
import math
from uuid import uuid4

from edit_preflight import _frame, _number, snapshot_revision
from edit_split_copy import _reserved_ids
from mcp_read_store import FPS, MAX_SECONDS, REVISION, ProjectStore, ReadFault, _id, _int
from mcp_ripple_delete import ordinary_ripple_clip
from mcp_shot_assembly import _inventory
from mcp_split_copy_store import PrivateApprovedCopyPublisher, _canonical_edits, _validated_result
from track_gain_edit import stored_gain_tenths

_KEYS={'timeline_start_frame','source_in_frame','source_out_frame_exclusive'}


def _validate(project_id,clip_id,track_id,window,expected_revision):
    for ident in (project_id,clip_id,track_id):_id(ident)
    if type(window) is not dict or set(window)!=_KEYS:raise ReadFault('INVALID_AV_DETACH_WINDOW')
    for key in _KEYS:_int(window[key],0,MAX_SECONDS*max(FPS),'INVALID_AV_DETACH_WINDOW')
    if window['source_out_frame_exclusive']<=window['source_in_frame']:
        raise ReadFault('INVALID_AV_DETACH_WINDOW')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')


class AVDetachStore(ProjectStore):
    def _plan_av_detach(self,project_id,clip_id,track_id,window,expected_revision):
        _validate(project_id,clip_id,track_id,window,expected_revision)
        summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
        if len(project['tracks'])>=16 or len(project['clips'])>=180:
            raise ReadFault('AV_DETACH_PROJECT_LIMIT')
        before=ordinary_ripple_clip(project,project_id,clip_id,expected_revision)
        if before['kind']!='video' or before['trackId']!=track_id:
            raise ReadFault('AV_DETACH_TRACK_MISMATCH')
        if (before['sequenceInFrame'],before['sourceInFrame'],before['sourceOutFrame'])!=(
            window['timeline_start_frame'],window['source_in_frame'],window['source_out_frame_exclusive']):
            raise ReadFault('AV_DETACH_WINDOW_MISMATCH')
        track=next(t for t in project['tracks'] if t['id']==track_id)
        video=next(c for c in project['clips'] if c['id']==clip_id)
        if track.get('role') or any(video.get(k) for k in ('audioFX','trackMatte','frameInterpolation','curveHold')):
            raise ReadFault('AV_DETACH_COMPLEX_CLIP')
        if any(c.get('trackMatte') for c in project['clips']):
            raise ReadFault('AV_DETACH_MATTE_DEPENDENCY')
        source=next((a for a in _inventory(project) if a['id']==before['assetId']),None)
        fps=summary['fps']
        clock=source.get('reverseSource') if source else None
        if (not source or source.get('hasAudio') is not True or type(clock) is not dict
            or type(clock.get('fps')) is not int or clock['fps']!=fps
            or type(clock.get('frames')) is not int or not 1<=clock['frames']<=MAX_SECONDS*fps
            or abs(source['duration']*fps-clock['frames'])>.05
            or before['sourceOutFrame']>min(clock['frames'],math.floor(source['duration']*fps+1e-6))):
            raise ReadFault('AV_DETACH_SOURCE_UNAVAILABLE')
        volume=video.get('volume',1)
        gain=stored_gain_tenths(track.get('audioGainDb',0))
        if not _number(volume) or not 0<=volume<=2 or gain is None or type(track.get('audioSolo',False)) is not bool:
            raise ReadFault('AV_DETACH_MIXER_UNAVAILABLE')
        for c in project['clips']:
            if c['trackId']!=track_id or c['id']==clip_id:continue
            at,length=(_frame(c.get(k),fps) for k in ('start','duration'))
            if at is None or length is None:raise ReadFault('BAD_SNAPSHOT')
            if at<before['sequenceOutFrame'] and before['sequenceInFrame']<at+length:
                raise ReadFault('AV_DETACH_OVERLAP')
        index=next(i for i,t in enumerate(project['tracks']) if t['type']=='visual')
        plan={'ok':True,'kind':'av_detach_preview','projectId':project_id,'revision':expected_revision,
            'clipId':clip_id,'trackId':track_id,'fps':fps,'timelineStartFrame':before['sequenceInFrame'],
            'timelineEndFrameExclusive':before['sequenceOutFrame'],'sourceInFrame':before['sourceInFrame'],
            'sourceOutFrameExclusive':before['sourceOutFrame'],'newAudioTrackIndex':index,
            'embeddedAudioDisabled':True,'sourceUnchanged':True,'filesVerified':False}
        return plan,project,video,track,volume

    def preview_av_detach(self,project_id,clip_id,track_id,window,expected_revision):
        with self._lock:
            plan,*_=self._plan_av_detach(project_id,clip_id,track_id,window,expected_revision)
            return plan


class ApprovedAVDetachStore(PrivateApprovedCopyPublisher,AVDetachStore):
    def __init__(self,data_root,approval):
        _validate(*approval)
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=approval[:3]+(_canonical_edits(approval[3]),approval[4])
        self._used=False

    def apply_approved_av_detach_copy(self,project_id,clip_id,track_id,window,expected_revision):
        if (project_id,clip_id,track_id,_canonical_edits(window),expected_revision)!=self._approval:
            raise ReadFault('AV_DETACH_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            plan,project,video,track,volume=self._plan_av_detach(project_id,clip_id,track_id,window,expected_revision)
            pid,tid,cid=(uuid4().hex for _ in range(3))
            ids={pid,tid,cid}
            if len(ids)!=3 or ids&_reserved_ids(project):raise ReadFault('ID_COLLISION')
            audio_track={'id':tid,'name':'분리 오디오','type':'audio','muted':track.get('muted',False)}
            if track.get('audioGainDb'):audio_track['audioGainDb']=track['audioGainDb']
            if track.get('audioSolo'):audio_track['audioSolo']=True
            fps=plan['fps']
            audio={'id':cid,'kind':'audio','trackId':tid,'assetId':video['assetId'],
                'start':plan['timelineStartFrame']/fps,'duration':(plan['timelineEndFrameExclusive']-plan['timelineStartFrame'])/fps,
                'sourceIn':plan['sourceInFrame']/fps,'volume':volume,'audioFadeIn':0,'audioFadeOut':0,
                'audioFromVideo':True,'avOriginId':clip_id,'avPeerId':clip_id}
            video.update(audioDetached=True,avPeerId=cid)
            project['id']=pid
            project['tracks'].insert(plan['newAudioTrackIndex'],audio_track)
            project['clips'].append(audio)
            result,payload=_validated_result(plan|{'kind':'av_detach_copy','sourceProjectId':project_id,
                'sourceRevision':expected_revision,'projectId':pid,'revision':snapshot_revision(project),
                'audioTrackId':tid,'audioClipId':cid,'project':project})
            self._publish(payload,pid,project_id,expected_revision)
            return {k:v for k,v in result.items() if k!='project'}
