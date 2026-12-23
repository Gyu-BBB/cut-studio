"""Plan one exact saved ordinary same-track move with native snap geometry."""
import math

from clip_volume_edit import _checked_clip,_error
from edit_preflight import _frame,_MAX_SECONDS,_FPS
from mcp_approved_render import _private
from mcp_read_store import REVISION,ProjectStore,ReadFault,_id

MAX_SNAP_MILLIFRAME=_MAX_SECONDS*max(_FPS)*1000
_FIELDS={'projectId','clipId','trackId','expectedRevision','candidateMilliFrame',
         'playheadMilliFrame','zoomPixelsPerSecond','snapEnabled','shiftBypass'}


def native_snap_geometry(target,fps,zoom,enabled,bypass,rows):
    """Mirror static/timeline-snap.js; order, strict distance and float operations are intentional."""
    tolerance=min(.17,8/zoom)
    nearest=target
    best=tolerance
    match=None
    if enabled and not bypass:
        for row in rows:
            distance=abs(row['position']-target)
            if distance<best:
                best=distance
                nearest=row['position']
                match=row
    return {'frame':math.floor(max(0,nearest)*fps+.5+1e-8),
            'match':match,'toleranceSeconds':tolerance}


def snap_placement(project,request):
    if (type(request) is not dict
        or any(type(request.get(k)) is not bool for k in ('snapEnabled','shiftBypass'))
        or any(type(request.get(k)) is not int for k in ('candidateMilliFrame','playheadMilliFrame','zoomPixelsPerSecond'))
        or not -MAX_SNAP_MILLIFRAME<=request['candidateMilliFrame']<=MAX_SNAP_MILLIFRAME
        or not 0<=request['playheadMilliFrame']<=MAX_SNAP_MILLIFRAME
        or not 25<=request['zoomPixelsPerSecond']<=200):
        return _error('BAD_SNAP_PLACEMENT_ARGUMENTS')
    state,error=_checked_clip(project,request,_FIELDS)
    if error:return error
    saved,revision,clip,track,clips,assets=state
    fps=saved.get('fps')
    if (type(fps) is not int or fps not in _FPS or clip.get('kind') not in ('image','text')
        or track['type']!='visual' or track.get('role')=='caption'
        or any(clip.get(k) for k in ('avPeerId','avOriginId','audioDetached','audioFromVideo','transition','audioCrossfade'))):
        return _error('SNAP_PLACEMENT_UNSUPPORTED_MOVE')
    max_frame=_MAX_SECONDS*fps
    if (not -max_frame*1000<=request['candidateMilliFrame']<=max_frame*1000
        or not 0<=request['playheadMilliFrame']<=max_frame*1000):
        return _error('SNAP_PLACEMENT_OUTSIDE_CLOCK')
    rows=[{'kind':'origin','position':0},{'kind':'playhead','position':request['playheadMilliFrame']/1000/fps}]
    for peer in clips.values():
        start,length=(_frame(peer.get(k),fps) for k in ('start','duration'))
        if start is None or length is None or length<1 or start+length>max_frame:
            return _error('SNAP_PLACEMENT_INVALID_BOUNDARY')
        if peer is clip:continue
        t=start/fps
        rows.extend([{'kind':'clip_start','position':t,'clipId':peer['id']},
                     {'kind':'clip_end','position':t+length/fps,'clipId':peer['id']}])
    zoom=request['zoomPixelsPerSecond']; enabled=request['snapEnabled'];shift=request['shiftBypass']
    raw=request['candidateMilliFrame']/1000/fps
    geometry=native_snap_geometry(raw,fps,zoom,enabled,shift,rows)
    frame=geometry['frame']; length=_frame(clip['duration'],fps)
    match=geometry['match']
    return {'projectId':saved['id'],'clipId':clip['id'],'trackId':track['id'],'revision':revision,'fps':fps,
            'candidateMilliFrame':request['candidateMilliFrame'],'playheadMilliFrame':request['playheadMilliFrame'],
            'zoomPixelsPerSecond':zoom,'snapEnabled':enabled,'shiftBypass':shift,
            'toleranceSeconds':geometry['toleranceSeconds'],'boundaryCount':len(rows),
            'snappedFrame':frame,'plannedStartFrame':min(frame,max_frame-length),
            'match':None if match is None else {'kind':match['kind'],'clipId':match.get('clipId'),
                                                'frame':math.floor(match['position']*fps+.5+1e-8)},
            'basis':'saved_timeline_explicit_view_inputs','filesVerified':False}


class ApprovedSnapPlacementStore(ProjectStore):
    """Read only a single exact saved timeline; view parameters are supplied explicitly."""

    def __init__(self,root,approval):
        pid,cid,tid,revision=approval
        for ident in (pid,cid,tid):_id(ident)
        if type(revision) is not str or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_SNAP_PLACEMENT_APPROVAL')
        super().__init__(root)
        try:self._privacy()
        except ReadFault:
            self.close()
            raise
        self._approval=tuple(approval)

    def _privacy(self):
        if not _private(self._fd):raise ReadFault('SNAP_PLACEMENT_ROOT_NOT_PRIVATE')

    def inspect_approved_snap_placement(self,project_id,clip_id,track_id,expected_revision,candidate_milli_frame,
                                        playhead_milli_frame,zoom_pixels_per_second,snap_enabled,shift_bypass):
        if (project_id,clip_id,track_id,expected_revision)!=self._approval:
            raise ReadFault('SNAP_PLACEMENT_NOT_APPROVED')
        with self._lock:
            self._privacy()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            result=snap_placement(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
                 'expectedRevision':expected_revision,'candidateMilliFrame':candidate_milli_frame,
                 'playheadMilliFrame':playhead_milli_frame,'zoomPixelsPerSecond':zoom_pixels_per_second,
                 'snapEnabled':snap_enabled,'shiftBypass':shift_bypass})
            if 'error' in result:raise ReadFault(result['error']['code'])
            return result
