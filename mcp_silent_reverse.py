"""Approve one silent native video reverse in a new private saved project."""
from uuid import uuid4

import clip_retime
from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip,_error,clip_fields_copy
from edit_preflight import _frame,_number
from mcp_read_store import MAX_SECONDS,FPS,REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result

_FIELDS={'projectId','clipId','trackId','expectedRevision'}


def _preview(project,request):
    state,error=_checked_clip(project,request,_FIELDS)
    if error:return None,error
    saved,revision,clip,track,clips,assets=state
    if error:=ordinary_visual_error(saved,clip,track,clips,assets,kinds=('video',)):
        return None,error
    if (track.get('hidden') or track.get('muted') or any(peer is not clip for peer in clips.values())
        or any(clip.get(k) for k in ('frameInterpolation','reverseAudio','curveHold','curveAudio','maskSourceSpan',
                                    'audioMuted','audioFX','audioCrossfade','audioFadeIn','audioFadeOut'))):
        return None,_error('SILENT_REVERSE_UNSUPPORTED_SCOPE')
    if clip.get('reverseVideo',False) is not False or type(clip.get('ratePercent',100)) is not int:
        return None,_error('BAD_SNAPSHOT')
    asset=assets[clip['assetId']]
    fps=saved.get('fps')
    duration=asset.get('duration')
    proof=asset.get('reverseSource')
    color=asset.get('sourceColor')
    if (type(fps) is not int or fps not in FPS or asset.get('hasAudio') is not False
        or asset.get('nativeHdr10') or asset.get('colorConversion')
        or (isinstance(color,dict) and color.get('color_transfer') in ('smpte2084','arib-std-b67'))
        or type(proof) is not dict or set(proof)!={'fps','frames'}
        or type(proof['fps']) is not int or proof['fps']!=fps
        or type(proof['frames']) is not int or not 1<=proof['frames']<=MAX_SECONDS*fps
        or not _number(duration) or abs(duration*fps-proof['frames'])>.05
        or any(type(asset.get(k)) is not int or not 2<=asset[k]<=8192 for k in ('width','height'))):
        return None,_error('SILENT_REVERSE_SAVED_CLOCK_UNAVAILABLE')
    start,length,source=(_frame(clip.get(k),fps) for k in ('start','duration','sourceIn'))
    if start is None or length is None or source is None or not 2<=length<=3*fps or start+length>MAX_SECONDS*fps:
        return None,_error('SILENT_REVERSE_RANGE_UNSUPPORTED')
    try:
        clip_retime.spec({**clip,'reverseVideo':True},'video')
        clip_retime.validate_reverse(asset,fps,source,length)
    except ValueError:
        return None,_error('SILENT_REVERSE_RANGE_UNSUPPORTED')
    return saved,{'ok':True,'kind':'silent_reverse_preview','projectId':saved['id'],'revision':revision,
                  'clipId':clip['id'],'trackId':track['id'],'fps':fps,'audioPolicy':'silent',
                  'timelineInFrame':start,'timelineOutFrameExclusive':start+length,
                  'sourceInFrame':source,'sourceOutFrameExclusive':source+length,
                  'firstDisplayedSourceFrame':source+length-1,'lastDisplayedSourceFrame':source,
                  'filesVerified':False}


def preview_silent_reverse(project,request):return _preview(project,request)[1]


def silent_reverse_copy(project,request,*,new_project_id):
    saved,result=_preview(project,request)
    if not result['ok']:return result
    return clip_fields_copy(saved,result,new_project_id,{'reverseVideo':True},'silent_reverse_copy')


def checked_request(project_id,clip_id,track_id,expected_revision):
    for ident in (project_id,clip_id,track_id):_id(ident)
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')
    return {'projectId':project_id,'clipId':clip_id,'trackId':track_id,'expectedRevision':expected_revision}


def preview_saved(store,project_id,clip_id,track_id,expected_revision):
    request=checked_request(project_id,clip_id,track_id,expected_revision)
    with store._lock:
        summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
    result=preview_silent_reverse(project,request)
    if not result['ok']:raise ReadFault(result['error']['code'])
    return result


class ApprovedSilentReverseCopyStore(PrivateApprovedCopyPublisher):
    """Only set the native silent reverse flag, preserving the original project."""
    def __init__(self,data_root,approval):
        project_id,clip_id,track_id,revision=approval
        try:checked_request(project_id,clip_id,track_id,revision)
        except ReadFault:raise ReadFault('INVALID_SILENT_REVERSE_COPY_APPROVAL') from None
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=tuple(approval)
        self._used=False

    def apply(self,project_id,clip_id,track_id,expected_revision):
        if (project_id,clip_id,track_id,expected_revision)!=self._approval:
            raise ReadFault('SILENT_REVERSE_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            request=checked_request(project_id,clip_id,track_id,expected_revision)
            result,payload=_validated_result(silent_reverse_copy(project,request,new_project_id=uuid4().hex))
            self._publish(payload,result['projectId'],project_id,expected_revision)
            return {key:val for key,val in result.items() if key!='project'}
