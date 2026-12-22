"""Native audio-only overlap crossfade, with exact revision and copy approval."""
import math
from uuid import uuid4

import audio_crossfade
from clip_volume_edit import _checked_clip, _error, clip_fields_copy
from edit_preflight import _frame, _number
from mcp_read_store import MAX_SECONDS, REVISION, ProjectStore, ReadFault, _id, _int
from mcp_split_copy_store import PrivateApprovedCopyPublisher, _validated_result

_FIELDS={'projectId','clipId','trackId','leftClipId','overlapFrames','curve','expectedRevision'}
MAX_AUDIO_OVERLAP_FRAMES=120*60
INVALID='INVALID_AUDIO_CROSSFADE_ARGUMENTS'


def _validate(project_id,left_clip_id,right_clip_id,track_id,overlap_frames,curve,expected_revision):
    for ident in (project_id,left_clip_id,right_clip_id,track_id):_id(ident)
    _int(overlap_frames,1,MAX_AUDIO_OVERLAP_FRAMES,INVALID)
    if left_clip_id==right_clip_id or type(curve) is not str or curve not in audio_crossfade.CURVES:
        raise ReadFault(INVALID)
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):raise ReadFault('INVALID_REVISION')


def _review(project,request):
    state,error=_checked_clip(project,request,_FIELDS)
    if error:return None,error,None
    saved,revision,right,track,clips,assets=state
    left=clips.get(request['leftClipId'])
    if not left:return None,_error('CLIP_UNKNOWN'),None
    if left.get('trackId')!=track['id']:return None,_error('TRACK_MISMATCH'),None
    if track.get('type')!='audio' or track.get('role')=='caption' or any(c.get('kind')!='audio' for c in (left,right)):
        return None,_error('UNSUPPORTED_KIND'),None
    members={left['id'],right['id']}
    if (any(c.get(k) for c in (left,right) for k in ('avPeerId','audioFromVideo','audioDetached','avOriginId'))
        or any(c.get(k) in members for c in clips.values() for k in ('avPeerId','avOriginId') if type(c.get(k)) is str)):
        return None,_error('LINKED_MEDIA'),None
    if any(c.get('speedCurve') or c.get('reverseAudio') or c.get('ratePercent',100)!=100 or c.get('freezeAt') is not None
           for c in (left,right)):
        return None,_error('AUDIO_CROSSFADE_COMPOSITE_UNSUPPORTED'),None
    fps=saved.get('fps')
    if type(fps) is not int or fps not in (24,25,30,50,60):
        return None,_error('BAD_SNAPSHOT'),None
    spans=[]
    for c in (left,right):
        at,length,source=(_frame(c.get(k),fps) for k in ('start','duration','sourceIn'))
        if at is None or length is None or length<1 or source is None:
            return None,_error('AUDIO_CROSSFADE_OFF_FRAME_GRID'),None
        asset_id=c.get('assetId')
        asset=assets.get(asset_id) if type(asset_id) is str else None
        duration=asset.get('duration') if asset and asset.get('type')=='audio' and asset.get('hasAudio') is True else None
        if not _number(duration) or not 0<duration<=MAX_SECONDS or source+length>math.floor(duration*fps+1e-6):
            return None,_error('CLIP_AUDIO_UNAVAILABLE'),None
        spans.append((at,at+length))
    (start,end),(edge,stop)=spans
    overlap=end-edge
    if not start<edge<end<stop or overlap!=request['overlapFrames'] or overlap>120*fps:
        return None,_error('AUDIO_CROSSFADE_OVERLAP_MISMATCH'),None
    for c in clips.values():
        if c['id'] in members or c.get('trackId')!=track['id']:continue
        a,n=(_frame(c.get(k),fps) for k in ('start','duration'))
        # Keep just the independent pair: no other clip intersecting either
        # member. Allows neighbors outside the pair and unrelated tracks.
        if a is None or n is None or n<1:return None,_error('AUDIO_CROSSFADE_OFF_FRAME_GRID'),None
        if a<stop and a+n>start:return None,_error('AUDIO_CROSSFADE_THIRD_CLIP'),None
    prior=right.get('audioCrossfade')
    if 'audioCrossfade' in right and (type(prior) is not dict or audio_crossfade.normalize(prior)!=prior):
        return None,_error('BAD_SNAPSHOT'),None
    if (left.get('audioCrossfade') or any(c['id']!=right['id'] and type(c.get('audioCrossfade')) is dict
           and type(c['audioCrossfade'].get('fromId')) is str and c['audioCrossfade']['fromId'] in members for c in clips.values())):
        return None,_error('AUDIO_CROSSFADE_COMPOSITE_UNSUPPORTED'),None
    if prior and (prior['fromId']!=left['id'] or prior['duration']!=round(overlap/fps,8)):
        return None,_error('AUDIO_CROSSFADE_COMPOSITE_UNSUPPORTED'),None
    patch=audio_crossfade.normalize({'fromId':left['id'],'kind':request['curve'],'duration':overlap/fps})
    if patch is None:return None,_error('AUDIO_CROSSFADE_OVERLAP_MISMATCH'),None
    if prior==patch:return None,_error('AUDIO_CROSSFADE_NO_CHANGE'),None
    samples=audio_crossfade.RATE//fps
    next_pair=[left,right|{'audioCrossfade':patch}]
    kind=audio_crossfade.CURVES[patch['kind']]
    expected={left['id']:[('out',(edge-start)*samples,overlap*samples,kind)],
              right['id']:[('in',0,overlap*samples,kind)]}
    if audio_crossfade.intervals(next_pair)!=expected:
        return None,_error('AUDIO_CROSSFADE_OVERLAP_MISMATCH'),None
    response={'ok':True,'kind':'audio_crossfade_preview','projectId':saved['id'],'revision':revision,'fps':fps,
              'clipId':right['id'],'leftClipId':left['id'],'trackId':track['id'],'curve':patch['kind'],
              'overlapFrames':overlap,'timelineInFrame':edge,'timelineOutFrameExclusive':end,
              'sampleRate':audio_crossfade.RATE,'timelineInSample':edge*samples,'timelineOutSampleExclusive':end*samples,
              'filesVerified':False}
    return saved,response,{'audioCrossfade':patch}


class AudioCrossfadeStore(ProjectStore):
    def _preflight_crossfade(self,project_id,left_clip_id,right_clip_id,track_id,overlap_frames,curve,expected_revision):
        _validate(project_id,left_clip_id,right_clip_id,track_id,overlap_frames,curve,expected_revision)
        summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
        saved,preview,patch=_review(project,{'projectId':project_id,'clipId':right_clip_id,'trackId':track_id,
                            'leftClipId':left_clip_id,'overlapFrames':overlap_frames,'curve':curve,'expectedRevision':expected_revision})
        if not preview['ok']:raise ReadFault(preview['error']['code'])
        return saved,preview,patch

    def preview_audio_crossfade(self,project_id,left_clip_id,right_clip_id,track_id,overlap_frames,curve,expected_revision):
        with self._lock:
            _,preview,_=self._preflight_crossfade(project_id,left_clip_id,right_clip_id,track_id,overlap_frames,curve,expected_revision)
        return preview


class ApprovedAudioCrossfadeStore(PrivateApprovedCopyPublisher,AudioCrossfadeStore):
    def __init__(self,data_root,*scope):
        _validate(*scope)
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=scope
        self._used=False

    def apply_approved_audio_crossfade_copy(self,project_id,left_clip_id,right_clip_id,track_id,overlap_frames,curve,expected_revision):
        scope=(project_id,left_clip_id,right_clip_id,track_id,overlap_frames,curve,expected_revision)
        _validate(*scope)
        if scope!=self._approval:raise ReadFault('AUDIO_CROSSFADE_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            saved,preview,patch=self._preflight_crossfade(*scope)
            result,payload=_validated_result(clip_fields_copy(saved,preview,uuid4().hex,patch,'audio_crossfade_copy'))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:value for key,value in result.items() if key!='project'}
