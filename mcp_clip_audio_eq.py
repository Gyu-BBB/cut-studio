"""Exact native 3-band per-clip EQ through approved local project copies."""
import math
from uuid import uuid4

import audio_fx
from clip_volume_edit import _checked_clip, _error, clip_fields_copy
from mcp_read_store import REVISION, ProjectStore, ReadFault, _id
from mcp_split_copy_store import PrivateApprovedCopyPublisher, _canonical_edits, _validated_result

FIELDS={'projectId','clipId','trackId','setting','expectedRevision'}
RANGES={'frequency':(30,16000),'q':(.2,10),'gain':(-18,18)}


def reviewed(setting):
    if (type(setting) is not dict or setting.keys()!={'enabled','bands'} or type(setting['enabled']) is not bool
            or type(setting['bands']) is not list or len(setting['bands'])!=3):
        raise ReadFault('INVALID_CLIP_AUDIO_EQ_ARGUMENTS')
    for band in setting['bands']:
        if type(band) is not dict or band.keys()!=RANGES.keys():
            raise ReadFault('INVALID_CLIP_AUDIO_EQ_ARGUMENTS')
        for key,(lo,hi) in RANGES.items():
            value=band[key]
            if type(value) not in (int,float) or not lo<=value<=hi or not math.isfinite(value) or value!=round(value,5):
                raise ReadFault('INVALID_CLIP_AUDIO_EQ_ARGUMENTS')
    return audio_fx.normalize({'eq':setting})['eq']


def _review(project,request):
    state,error=_checked_clip(project,request,FIELDS)
    if error:return None,error,None
    saved,revision,clip,track,clips,assets=state
    setting=reviewed(request['setting'])
    if clip.get('kind')!='audio' or track.get('type')!='audio' or track.get('role')=='caption':
        return None,_error('UNSUPPORTED_KIND'),None
    if (any(clip.get(k) for k in ('avPeerId','audioFromVideo','audioDetached','avOriginId'))
        or any(p.get('avPeerId')==clip['id'] or p.get('avOriginId')==clip['id'] for p in clips.values())):
        return None,_error('LINKED_MEDIA'),None
    if (clip.get('speedCurve') or clip.get('reverseAudio') or clip.get('ratePercent',100)!=100
            or clip.get('freezeAt') is not None or clip.get('audioCrossfade')
            or any((p.get('audioCrossfade') or {}).get('fromId')==clip['id'] for p in clips.values()
                   if type(p.get('audioCrossfade')) is dict)):
        return None,_error('CLIP_AUDIO_EQ_COMPOSITE_UNSUPPORTED'),None
    asset_id=clip.get('assetId')
    source=assets.get(asset_id) if type(asset_id) is str else None
    if not source or source.get('type')!='audio':
        return None,_error('CLIP_AUDIO_UNAVAILABLE'),None
    old=clip.get('audioFX')
    fx=audio_fx.normalize(old)
    if 'audioFX' in clip and (type(old) is not dict or old!=fx):
        return None,_error('BAD_SNAPSHOT'),None
    if fx['eq']==setting:
        return None,_error('CLIP_AUDIO_EQ_NO_CHANGE'),None
    result={'ok':True,'kind':'clip_audio_eq_preview','projectId':saved['id'],'revision':revision,
            'clipId':clip['id'],'trackId':track['id'],'savedEq':fx['eq'],'plannedEq':setting,'filesVerified':False}
    return saved,result,{'audioFX':fx|{'eq':setting}}


def _validate(project_id,clip_id,track_id,setting,expected_revision):
    for ident in (project_id,clip_id,track_id):_id(ident)
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):raise ReadFault('INVALID_REVISION')
    return reviewed(setting)


class ClipAudioEqStore(ProjectStore):
    def _preflight_clip_audio_eq(self,project_id,clip_id,track_id,setting,expected_revision):
        setting=_validate(project_id,clip_id,track_id,setting,expected_revision)
        summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
        saved,preview,patch=_review(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
                                          'setting':setting,'expectedRevision':expected_revision})
        if not preview['ok']:raise ReadFault(preview['error']['code'])
        return saved,preview,patch

    def preview_clip_audio_eq(self,project_id,clip_id,track_id,setting,expected_revision):
        with self._lock:
            _,preview,_=self._preflight_clip_audio_eq(project_id,clip_id,track_id,setting,expected_revision)
        return preview


class ApprovedClipAudioEqStore(PrivateApprovedCopyPublisher,ClipAudioEqStore):
    def __init__(self,data_root,project_id,clip_id,track_id,setting,expected_revision):
        setting=_validate(project_id,clip_id,track_id,setting,expected_revision)
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=(project_id,clip_id,track_id,_canonical_edits(setting),expected_revision)
        self._used=False

    def apply_approved_clip_audio_eq_copy(self,project_id,clip_id,track_id,setting,expected_revision):
        setting=_validate(project_id,clip_id,track_id,setting,expected_revision)
        if (project_id,clip_id,track_id,_canonical_edits(setting),expected_revision)!=self._approval:
            raise ReadFault('CLIP_AUDIO_EQ_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            saved,preview,patch=self._preflight_clip_audio_eq(project_id,clip_id,track_id,setting,expected_revision)
            result,payload=_validated_result(clip_fields_copy(saved,preview,uuid4().hex,patch,'clip_audio_eq_copy'))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:value for key,value in result.items() if key!='project'}
