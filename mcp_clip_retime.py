"""Exact ordinary video retiming without overlap, source reads or live mutation."""
import math
from uuid import uuid4

import clip_retime
from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip, _error, clip_fields_copy
from edit_preflight import _frame, _number
from mcp_read_store import MAX_SECONDS, FPS, REVISION, ProjectStore, ReadFault, _id, _int
from mcp_split_copy_store import PrivateApprovedCopyPublisher, _canonical_edits, _validated_result

EXACT_RATES=frozenset(rate for rate in clip_retime.RATES if rate!=100)
_REQUEST={'projectId','clipId','trackId','setting','expectedRevision'}


def valid_setting(setting):
    if type(setting) is not dict:return False
    mode=setting.get('mode')
    if mode=='speed':
        return set(setting)=={'mode','rate_percent'} and type(setting['rate_percent']) is int and setting['rate_percent'] in EXACT_RATES
    if mode=='freeze':
        return (set(setting)=={'mode','timeline_frame'} and type(setting['timeline_frame']) is int
                and 0<=setting['timeline_frame']<=MAX_SECONDS*max(FPS))
    return False


def _review(project,request):
    state,error=_checked_clip(project,request,_REQUEST)
    if error:return None,error,None
    saved,revision,clip,track,clips,assets=state
    setting=request['setting']
    if not valid_setting(setting):return None,_error('INVALID_CLIP_RETIME_ARGUMENTS'),None
    error=ordinary_visual_error(saved,clip,track,clips,assets,kinds=('video',))
    if error:
        if error['error']['code']=='OPACITY_COMPOSITE_UNSUPPORTED':error=_error('RETIME_COMPOSITE_UNSUPPORTED')
        return None,error,None
    if any(clip.get(k) for k in ('frameInterpolation','curveHold','maskSourceSpan','audioFX','audioFadeIn','audioFadeOut')):
        return None,_error('RETIME_COMPOSITE_UNSUPPORTED'),None
    # The UI also clears rate, reverse and interpolation in its generic
    # retimer. This scope deliberately accepts only the untouched 1x case.
    if type(clip.get('ratePercent',100)) is not int:return None,_error('BAD_SNAPSHOT'),None
    asset=assets[clip['assetId']]
    fps=saved['fps']
    if fps not in FPS:return None,_error('BAD_SNAPSHOT'),None
    start,length,source=(_frame(clip.get(k),fps) for k in ('start','duration','sourceIn'))
    if start is None or length is None or length<1 or source is None:
        return None,_error('BAD_SNAPSHOT'),None
    duration=asset.get('duration')
    proof=asset.get('reverseSource')
    if (not _number(duration) or not 0<duration<=MAX_SECONDS or type(proof) is not dict
        or type(proof.get('fps')) is not int or proof['fps']!=fps
        or type(proof.get('frames')) is not int or not 1<=proof['frames']<=MAX_SECONDS*fps
        or abs(duration*fps-proof['frames'])>.05):
        return None,_error('RETIME_SAVED_CLOCK_UNAVAILABLE'),None
    cap=min(proof['frames'],math.floor(duration*fps+1e-6))
    if source+length>cap:return None,_error('RETIME_SOURCE_RANGE_INVALID'),None
    rate=None;held=None;timeline_anchor=None
    if setting['mode']=='speed':
        rate=setting['rate_percent']
        raw=clip|{'ratePercent':rate}
        read_start,read_end=source,source+clip_retime.source_frames(length,rate)
    else:
        timeline_anchor=setting['timeline_frame']
        if not start<=timeline_anchor<start+length:
            return None,_error('RETIME_FREEZE_OUTSIDE_CLIP'),None
        held=source+timeline_anchor-start
        read_start,read_end=held,held+1
        raw=clip|{'freezeAt':held/fps}
    try:
        checked=clip_retime.validate_explicit(raw,fps,start,source,cap,'video',MAX_SECONDS*fps,length)
        if checked is None or checked[0]!=length or read_end>cap:
            return None,_error('RETIME_SOURCE_RANGE_INVALID'),None
    except ValueError:
        return None,_error('RETIME_SOURCE_RANGE_INVALID'),None
    result={'ok':True,'kind':'video_clip_retime_preview','projectId':saved['id'],'revision':revision,'fps':fps,
            'clipId':clip['id'],'trackId':track['id'],'mode':setting['mode'],
            'ratePercent':rate,'freezeTimelineFrame':timeline_anchor,'freezeSourceFrame':held,
            'timelineInFrame':start,'timelineOutFrameExclusive':start+length,
            'sourceInFrame':source,'readInFrame':read_start,'readOutFrameExclusive':read_end,
            'audioPolicy':'silent' if held is not None else 'native_tempo',
            'filesVerified':False}
    return saved,result,checked[1]


def _validate(project_id,clip_id,track_id,setting,expected_revision):
    for ident in (project_id,clip_id,track_id):_id(ident)
    if not valid_setting(setting):raise ReadFault('INVALID_CLIP_RETIME_ARGUMENTS')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):raise ReadFault('INVALID_REVISION')


class McpClipRetimeStore(ProjectStore):
    def _preflight_clip_retime(self,project_id,clip_id,track_id,setting,expected_revision):
        _validate(project_id,clip_id,track_id,setting,expected_revision)
        summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
        saved,preview,patch=_review(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
                                          'setting':setting,'expectedRevision':expected_revision})
        if not preview['ok']:raise ReadFault(preview['error']['code'])
        return saved,preview,patch

    def preview_video_clip_retime(self,project_id,clip_id,track_id,setting,expected_revision):
        with self._lock:
            _,preview,_=self._preflight_clip_retime(project_id,clip_id,track_id,setting,expected_revision)
        return preview


class ApprovedVideoClipRetimeStore(PrivateApprovedCopyPublisher,McpClipRetimeStore):
    def __init__(self,data_root,project_id,clip_id,track_id,setting,expected_revision):
        _validate(project_id,clip_id,track_id,setting,expected_revision)
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=(project_id,clip_id,track_id,_canonical_edits(setting),expected_revision)
        self._used=False

    def apply_approved_video_clip_retime_copy(self,project_id,clip_id,track_id,setting,expected_revision):
        _validate(project_id,clip_id,track_id,setting,expected_revision)
        if (project_id,clip_id,track_id,_canonical_edits(setting),expected_revision)!=self._approval:
            raise ReadFault('CLIP_RETIME_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            saved,preview,patch=self._preflight_clip_retime(project_id,clip_id,track_id,setting,expected_revision)
            result,payload=_validated_result(clip_fields_copy(saved,preview,uuid4().hex,patch,'video_clip_retime_copy'))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:value for key,value in result.items() if key!='project'}
