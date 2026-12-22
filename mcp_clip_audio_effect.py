"""Shared exact native single-clip audio metadata copy machinery."""
import math
from uuid import uuid4

import audio_fx
from clip_volume_edit import _checked_clip, _error, clip_fields_copy
from mcp_read_store import REVISION, ProjectStore, ReadFault, _id
from mcp_split_copy_store import PrivateApprovedCopyPublisher, _canonical_edits, _validated_result

FIELDS={'projectId','clipId','trackId','setting','expectedRevision'}
def bounded_numbers(block,ranges,error):
    for key,(lo,hi) in ranges.items():
        value=block[key]
        if type(value) not in (int,float) or not lo<=value<=hi or not math.isfinite(value) or value!=round(value,5):
            raise ReadFault(error)


def _review(project,request,spec):
    state,error=_checked_clip(project,request,FIELDS)
    if error:return None,error,None
    saved,revision,clip,track,clips,assets=state
    setting=spec.reviewed(request['setting'])
    if clip.get('kind')!='audio' or track.get('type')!='audio' or track.get('role')=='caption':
        return None,_error('UNSUPPORTED_KIND'),None
    if (any(clip.get(k) for k in ('avPeerId','audioFromVideo','audioDetached','avOriginId'))
        or any(p.get('avPeerId')==clip['id'] or p.get('avOriginId')==clip['id'] for p in clips.values())):
        return None,_error('LINKED_MEDIA'),None
    if (clip.get('speedCurve') or clip.get('reverseAudio') or clip.get('ratePercent',100)!=100
            or clip.get('freezeAt') is not None or clip.get('audioCrossfade')
            or any((p.get('audioCrossfade') or {}).get('fromId')==clip['id'] for p in clips.values()
                   if type(p.get('audioCrossfade')) is dict)):
        return None,_error(spec.error+'_COMPOSITE_UNSUPPORTED'),None
    asset_id=clip.get('assetId')
    source=assets.get(asset_id) if type(asset_id) is str else None
    if not source or source.get('type')!='audio':
        return None,_error('CLIP_AUDIO_UNAVAILABLE'),None
    old=clip.get('audioFX')
    fx=audio_fx.normalize(old)
    if 'audioFX' in clip and (type(old) is not dict or old!=fx):
        return None,_error('BAD_SNAPSHOT'),None
    previous=spec.read_effect(fx)
    if previous==setting:
        return None,_error(spec.error+'_NO_CHANGE'),None
    result={'ok':True,'kind':spec.kind+'_preview','projectId':saved['id'],'revision':revision,
            'clipId':clip['id'],'trackId':track['id'],'saved'+spec.result_label:previous,'planned'+spec.result_label:setting,'filesVerified':False}
    return saved,result,{'audioFX':fx|spec.write_effect(setting)}


def _validate(spec,project_id,clip_id,track_id,setting,expected_revision):
    for ident in (project_id,clip_id,track_id):_id(ident)
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):raise ReadFault('INVALID_REVISION')
    return spec.reviewed(setting)


class NativeClipAudioEffectStore(ProjectStore):
    def read_effect(self,fx):
        return fx[self.effect]

    def write_effect(self,setting):
        return {self.effect:setting}

    def _preflight_effect(self,project_id,clip_id,track_id,setting,expected_revision):
        setting=_validate(self,project_id,clip_id,track_id,setting,expected_revision)
        summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
        saved,preview,patch=_review(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
                                          'setting':setting,'expectedRevision':expected_revision},self)
        if not preview['ok']:raise ReadFault(preview['error']['code'])
        return saved,preview,patch

    def _preview_effect(self,project_id,clip_id,track_id,setting,expected_revision):
        with self._lock:
            _,preview,_=self._preflight_effect(project_id,clip_id,track_id,setting,expected_revision)
        return preview


class ApprovedAudioEffectCopyPublisher(PrivateApprovedCopyPublisher):
    def __init__(self,data_root,project_id,clip_id,track_id,setting,expected_revision):
        setting=_validate(self,project_id,clip_id,track_id,setting,expected_revision)
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=(project_id,clip_id,track_id,_canonical_edits(setting),expected_revision)
        self._used=False

    def _apply_effect_copy(self,project_id,clip_id,track_id,setting,expected_revision):
        setting=_validate(self,project_id,clip_id,track_id,setting,expected_revision)
        if (project_id,clip_id,track_id,_canonical_edits(setting),expected_revision)!=self._approval:
            raise ReadFault(self.error+'_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            saved,preview,patch=self._preflight_effect(project_id,clip_id,track_id,setting,expected_revision)
            result,payload=_validated_result(clip_fields_copy(saved,preview,uuid4().hex,patch,self.kind+'_copy'))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:value for key,value in result.items() if key!='project'}
