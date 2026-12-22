"""Read one exact approved native rectangle-mask trajectory, never media or edits."""
from clip_opacity_edit import ordinary_visual_error
from clip_volume_edit import _checked_clip,_error
from edit_preflight import _frame,_number
from mask_frame_edits import normalize_frames
from mcp_approved_render import _private
from mcp_read_store import REVISION,ProjectStore,ReadFault,_id
from motion import normalize_motion

_FIELDS={'projectId','clipId','trackId','expectedRevision'}
_NEUTRAL={'x':.5,'y':.5,'scale':1,'rotation':0,'opacity':1,'brightness':0,'saturation':1,'contrast':1,
          'cropLeft':0,'cropRight':0,'cropTop':0,'cropBottom':0}


def _center(keys,t):
    if t<=keys[0]['t']:return keys[0]['x'],keys[0]['y']
    for left,right in zip(keys,keys[1:]):
        if t>=right['t']:continue
        p=(t-left['t'])/(right['t']-left['t'])
        return tuple(left[k]+p*(right[k]-left[k]) for k in ('x','y'))
    return keys[-1]['x'],keys[-1]['y']


def saved_mask_track_report(project,request):
    state,error=_checked_clip(project,request,_FIELDS)
    if error:return error
    saved,revision,clip,track,clips,assets=state
    keys=normalize_motion(clip.get('maskKeys'))
    if (clip.get('maskShape')!='rectangle' or not 2<=len(keys)<=12 or keys[0]['t']!=0
        or clip.get('maskKeys')!=keys or any(set(k)!={'t','x','y','ease'} or k['ease']!='linear' for k in keys)
        or any(not _number(p[k]) for p in clip['maskKeys'] for k in ('t','x','y'))
        or clip.get('maskInvert',False) is not False or clip.get('maskFeather',0)!=0
        or any(clip.get(k) is not None for k in ('maskPath','maskCompound','maskSimilarity','maskSourceSpan'))
        or any(not _number(clip.get(k,v)) or clip.get(k,v)!=v for k,v in _NEUTRAL.items())
        or clip.get('frameInterpolation') or track.get('hidden') or track.get('muted') or len(clips)!=1):
        return _error('MASK_TRACK_REPORT_SCOPE')
    projected={k:v for k,v in clip.items() if k not in ('maskShape','maskKeys','maskFrameEdits')}
    if error:=ordinary_visual_error(saved,projected,track,clips|{clip['id']:projected},assets,kinds=('video',)):
        return error
    fps=saved['fps']; timeline,count,source=(_frame(clip.get(k),fps) for k in ('start','duration','sourceIn'))
    asset=assets[clip['assetId']]
    frames=asset.get('reverseSource');duration=asset.get('duration')
    name=asset.get('name')
    color=asset.get('sourceColor')
    width,height=clip.get('maskWidth'),clip.get('maskHeight')
    if (source!=0 or not 2<=count<=60 or type(name) is not str or not name.lower().endswith('.mp4')
        or asset.get('hasAudio') is not False or asset.get('nativeHdr10') or asset.get('colorConversion') or asset.get('previewUrl')
        or isinstance(color,dict) and color.get('color_transfer') in ('smpte2084','arib-std-b67')
        or type(frames) is not dict or frames.get('fps')!=fps
        or type(frames.get('frames')) is not int or not count<=frames['frames']<=60
        or not _number(duration) or abs(duration*fps-frames['frames'])>.05
        or any(not _number(v) or not .01<=v<=1 for v in (width,height))):
        return _error('MASK_TRACK_REPORT_SCOPE')
    raw=clip.get('maskFrameEdits',[])
    corrections=normalize_frames(raw,count)
    if type(raw) is not list or raw!=corrections or any(not _number(r[k]) for r in raw for k in ('x','y')):
        return _error('MASK_TRACK_REPORT_INVALID_CORRECTIONS')
    overrides={row['frame']:row for row in corrections}
    rows=[]
    for i in range(count):
        x,y=_center(keys,i/count)
        row=overrides.get(i)
        rows.append({'clipFrame':i,'timelineFrame':timeline+i,'pathX':round(x,8),'pathY':round(y,8),
                     'effectiveX':row['x'] if row else round(x,8),'effectiveY':row['y'] if row else round(y,8),
                     'basis':'manual_correction' if row else 'saved_path'})
    return {'projectId':saved['id'],'revision':revision,'clipId':clip['id'],'trackId':track['id'],
            'basis':'saved_native_mask_metadata','fps':fps,'maskWidth':width,'maskHeight':height,
            'trackingKeys':keys,'manualCorrections':corrections,'frames':rows,'filesVerified':False}


class ApprovedMaskTrackReportStore(ProjectStore):
    """Explicit per-clip saved-state approval only; the media directory is not opened."""

    def __init__(self,root,approval):
        pid,cid,tid,revision=approval
        for ident in (pid,cid,tid):_id(ident)
        if type(revision) is not str or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_MASK_TRACK_REPORT_APPROVAL')
        super().__init__(root)
        try:self._privacy()
        except ReadFault:
            self.close()
            raise
        self._approval=tuple(approval)

    def _privacy(self):
        if not _private(self._fd):raise ReadFault('MASK_TRACK_REPORT_ROOT_NOT_PRIVATE')

    def inspect_approved_mask_track_report(self,project_id,clip_id,track_id,expected_revision):
        if (project_id,clip_id,track_id,expected_revision)!=self._approval:
            raise ReadFault('MASK_TRACK_REPORT_NOT_APPROVED')
        with self._lock:
            self._privacy()
            summary,_,_,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            result=saved_mask_track_report(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
                                                    'expectedRevision':expected_revision})
            if 'error' in result:raise ReadFault(result['error']['code'])
            return result
