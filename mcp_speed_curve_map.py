"""Read one approved saved MOT-09 constant-dimension linear speed map."""
from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip, _error
import clip_retime
from edit_preflight import _frame, _number
from mcp_approved_render import _private
from mcp_read_store import FPS, MAX_SECONDS, REVISION, ProjectStore, ReadFault, _id

_FIELDS={'projectId','clipId','trackId','expectedRevision'}


def saved_speed_curve_map(project,request):
    state,error=_checked_clip(project,request,_FIELDS)
    if error:return error
    saved,revision,clip,track,clips,assets=state
    mode=clip.get('speedCurve')
    rate=clip_retime.curve_start(mode)
    if rate is None:
        return _error('SPEED_CURVE_MAP_CURVE_UNAVAILABLE')
    if (clip.get('curveHold') is not None or clip.get('curveAudio') is not None
        or clip.get('frameInterpolation') or clip.get('reverseAudio') or clip.get('maskKeys')
        or clip.get('maskSourceSpan') or track.get('hidden') or track.get('muted')
        or any(peer is not clip for peer in clips.values())):
        return _error('SPEED_CURVE_MAP_UNSUPPORTED_SCOPE')
    projected={**clip,'speedCurve':None}
    if error:=ordinary_visual_error(saved,projected,track,{**clips,clip['id']:projected},assets,kinds=('video',)):
        return error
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
        return _error('SPEED_CURVE_MAP_SAVED_CLOCK_UNAVAILABLE')
    start,length,source=(_frame(clip.get(k),fps) for k in ('start','duration','sourceIn'))
    if start is None or length is None or source is None or type(clip.get('ratePercent',100)) is not int:
        return _error('BAD_SNAPSHOT')
    try:
        checked,patch=clip_retime.validate_curve(clip,asset,fps,start,source,proof['frames'],
                                                'video',MAX_SECONDS*fps,length)
        if checked!=length or patch!={'speedCurve':mode}:
            return _error('SPEED_CURVE_MAP_UNSUPPORTED_SCOPE')
    except (ValueError,TypeError):
        return _error('SPEED_CURVE_MAP_UNSUPPORTED_SCOPE')
    # Exact integer address rule for the native linear envelope; its
    # fractional integral is floored per displayed output frame.
    samples=[source+(rate*length*j+(100-rate)*j*j)//(100*length) for j in range(length)]
    return {'projectId':saved['id'],'revision':revision,'clipId':clip['id'],'trackId':track['id'],
            'basis':'saved_native_clock','profile':mode,'fps':fps,'startSpeedPercent':rate,'endSpeedPercent':200-rate,
            'timelineInFrame':start,'timelineOutFrameExclusive':start+length,
            'sourceInFrame':source,'sourceOutFrameExclusive':source+length,
            'sourceFramesByTimelineOffset':samples,'filesVerified':False}


class ApprovedSpeedCurveMapStore(ProjectStore):
    """Read only an exact operator-approved native speed curve at one revision."""
    def __init__(self,root,approval):
        pid,cid,tid,revision=approval
        for ident in (pid,cid,tid):_id(ident)
        if type(revision) is not str or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_SPEED_CURVE_MAP_APPROVAL')
        super().__init__(root)
        try:self._privacy()
        except ReadFault:
            self.close()
            raise
        self._approval=tuple(approval)

    def _privacy(self):
        if not _private(self._fd):raise ReadFault('SPEED_CURVE_MAP_ROOT_NOT_PRIVATE')

    def inspect_approved_speed_curve_map(self,project_id,clip_id,track_id,expected_revision):
        if (project_id,clip_id,track_id,expected_revision)!=self._approval:
            raise ReadFault('SPEED_CURVE_MAP_NOT_APPROVED')
        with self._lock:
            self._privacy()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            reply=saved_speed_curve_map(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
                                                  'expectedRevision':expected_revision})
            if 'error' in reply:raise ReadFault(reply['error']['code'])
            return reply
