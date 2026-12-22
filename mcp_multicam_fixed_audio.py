"""Examine an explicitly named persisted native multicam fixed audio route."""
import math
from mcp_multicam_alignment import _alignment
from mcp_read_store import ProjectStore, REVISION, ReadFault, _id
from track_gain_edit import stored_gain_tenths


class ApprovedMulticamFixedAudioStore(ProjectStore):
    def __init__(self,root,approval):
        project,group,audio,revision=approval
        for ident in (project,group,audio):_id(ident)
        if type(revision) is not str or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_MULTICAM_FIXED_AUDIO_APPROVAL')
        super().__init__(root)
        self._approval=approval

    def get_approved_multicam_fixed_audio(self,project_id,group_id,audio_clip_id,expected_revision):
        if (project_id,group_id,audio_clip_id,expected_revision)!=self._approval:
            raise ReadFault('MULTICAM_FIXED_AUDIO_NOT_APPROVED')
        with self._lock:
            summary,tracks,clips,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            result=_route(group_id,audio_clip_id,summary['fps'],tracks,clips,project)
            if self._read(project_id)[0]['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
        return result


def _route(group_id,audio_clip_id,fps,tracks,clips,project):
    topology=_alignment(group_id,fps,tracks,clips,project,picture_volume=0)
    start,end=topology['groupStartFrame'],topology['groupEndFrameExclusive']
    if len({cut['angle'] for cut in topology['cuts']})<2:raise ReadFault('MULTICAM_FIXED_AUDIO_SWITCH_REQUIRED')
    indexed={t['id']:t for t in project['tracks']}
    raws={c['id']:c for c in project['clips']}
    audio=next((clip for clip in clips if clip['clipId']==audio_clip_id),None)
    if not audio or audio['kind']!='audio' or (audio['startFrame'],audio['endFrameExclusive'])!=(start,end):
        raise ReadFault('MULTICAM_FIXED_AUDIO_SPAN_MISMATCH')
    raw=raws[audio_clip_id];track=indexed[audio['trackId']]
    if (track['type']!='audio' or track.get('muted') or track.get('role')
        or stored_gain_tenths(track.get('audioGainDb',0))!=0
        or any(t.get('audioSolo') for t in indexed.values())):
        raise ReadFault('MULTICAM_FIXED_AUDIO_MIXER_UNSUPPORTED')
    if (type(raw.get('volume',1)) not in (int,float) or raw.get('volume',1)!=1
        or raw.get('ratePercent',100)!=100 or raw.get('freezeAt') is not None
        or any(raw.get(k) for k in ('audioFX','audioFadeIn','audioFadeOut','audioCrossfade','avPeerId',
            'reverseAudio','reverseVideo','speedCurve','frameInterpolation','stabilization'))
        or any(project.get(k) for k in ('trackGroups','audioCrossfades','trackAdjustment','trackColorAdjustment'))):
        raise ReadFault('MULTICAM_FIXED_AUDIO_COMPLEX')
    source=next((a for a in project['assets'] if a['id']==raw['assetId']),None)
    if not source or source.get('hasAudio') is not True or source.get('type') not in ('audio','video'):
        raise ReadFault('MULTICAM_FIXED_AUDIO_SOURCE_UNAVAILABLE')
    if source['type']=='video':
        if raw.get('audioFromVideo') is not True or raw.get('avOriginId')!=source['id']:
            raise ReadFault('MULTICAM_FIXED_AUDIO_SOURCE_UNAVAILABLE')
    elif raw.get('audioFromVideo') or raw.get('avOriginId'):
        raise ReadFault('MULTICAM_FIXED_AUDIO_SOURCE_UNAVAILABLE')
    source_in=audio['sourceInFrame'];source_out=source_in+audio['durationFrames']
    if source_out>math.floor(source['duration']*fps+1e-7):
        raise ReadFault('MULTICAM_FIXED_AUDIO_SOURCE_UNAVAILABLE')
    for clip in clips:
        if clip['clipId']==audio_clip_id or clip['startFrame']>=end or clip['endFrameExclusive']<=start:continue
        data=raws[clip['clipId']];group=data.get('multicamGroup')
        if type(group) is dict and group.get('groupId')==group_id:
            if (type(data.get('volume')) not in (int,float) or data['volume']!=0
                or any(data.get(k) for k in ('transition','trackMatte','audioFX','audioCrossfade'))):
                raise ReadFault('MULTICAM_FIXED_AUDIO_COMPLEX')
            continue
        if not indexed[clip['trackId']].get('muted'):
            raise ReadFault('MULTICAM_FIXED_AUDIO_OTHER_OVERLAP')
    return {'kind':'approved_multicam_fixed_audio','fps':fps,
            'groupStartFrame':start,'groupEndFrameExclusive':end,'cutCount':len(topology['cuts']),
            'sourceInFrame':source_in,'sourceOutFrameExclusive':source_out,
            'sourceKind':'video_audio' if source['type']=='video' else 'audio_asset',
            'basis':'saved_native_topology','pictureAudioMuted':True,'mediaChecked':False}
