"""Read-only whole-program native export timing; no source or render access."""
import math
import clip_retime
import output_cadence
import output_size
import track_matte
from mcp_range_plan_store import _technical_fields
from mcp_read_store import ProjectStore,ReadFault,REVISION,_id
from native_export_limits import MAX_TIME,MAX_FILE,MAX_TRACKS,MAX_CLIPS,MAX_ASSETS,ORDINARY_RENDER_WALL_SECONDS

FORMATS=output_cadence.VIDEO_FORMATS & output_size.VIDEO_FORMATS
SIZES={'native',*output_size.SIZES}
RATES={'native',*map(str,output_cadence.FPS),*output_cadence.NTSC_RATES}

def _keys(fmt,size,fps):
    if fmt not in FORMATS or size not in SIZES or fps not in RATES:raise ReadFault('INVALID_LONG_OUTPUT_PROFILE')
    return None if size=='native' else size,None if fps=='native' else fps if '/' in fps else int(fps)

def plan(p,fmt,size,rate):
    output_dimensions,output_rate=_keys(fmt,size,rate)
    fps=p['fps'];dims=(p['width'],p['height'])
    assets=p.get('assets')
    if not isinstance(assets,list) or len(assets)>MAX_ASSETS:raise ReadFault('LONG_OUTPUT_SAVED_BOUNDS')
    by_id={}
    try:
        for a in assets:
            ident=a['id'];_id(ident)
            if ident in by_id:raise ValueError
            _technical_fields(a);by_id[ident]=a
        tracks={t['id'] for t in p['tracks']}
        for c in p['clips']:
            kind=c['kind']
            if any(c.get(k) for k in ('speedCurve','frameInterpolation','maskSourceSpan')):raise ReadFault('LONG_OUTPUT_TIMING_SCOPE')
            if c.get('trackMatte'):
                matte=c['trackMatte']
                if type(matte) is not dict or matte.get('track') not in tracks or matte['track']==c['trackId']:raise ValueError
            if kind=='text':continue
            a=by_id[c['assetId']]
            if a['type']!=kind and not (kind=='audio' and a['type']=='video' and a['hasAudio'] and c.get('audioFromVideo') is True):raise ValueError
            if kind in ('video','audio'):
                cap=max(1,math.floor(a['duration']*fps+1e-6))
                source=round(c['sourceIn']*fps);count=round(c['duration']*fps)
                speed,hold=clip_retime.spec(c,kind)
                end=(round(hold*fps)+1 if hold is not None else source+clip_retime.source_frames(count,speed))
                if source>=cap or end>cap:raise ValueError
        ticks=round(track_matte.end_time(p)*fps)
        if not 1<=ticks<=MAX_TIME*fps:raise ValueError
    except (ValueError,TypeError,KeyError,OverflowError) as exc:
        if isinstance(exc,ReadFault) and str(exc)=='LONG_OUTPUT_TIMING_SCOPE':raise
        raise ReadFault('LONG_OUTPUT_SAVED_BOUNDS') from None
    try:
        resolved_size=output_size.choice(output_dimensions,fmt,dims) or dims
        resolved_fps=output_cadence.choice(output_rate,fmt,fps,ticks) or fps
        frames=output_cadence.frame_count(resolved_fps,fps,ticks)
    except ValueError:raise ReadFault('LONG_OUTPUT_PROFILE_INCOMPATIBLE') from None
    return dict(kind='approved_long_output_plan',basis='saved_native_timing_only',format=fmt,outputSize=size,outputRate=rate,
        projectFps=fps,programFrames=ticks,durationNumerator=ticks,durationDenominator=fps,
        outputWidth=resolved_size[0],outputHeight=resolved_size[1],outputFrames=frames,outputFps=str(resolved_fps),
        nominalAudioSamples=ticks*48000//fps,rasterPixelFrames=frames*resolved_size[0]*resolved_size[1],
        maxProgramSeconds=int(MAX_TIME),maxNativeRenderWallSeconds=ORDINARY_RENDER_WALL_SECONDS,
        maxImportFileBytes=MAX_FILE,maxTracks=MAX_TRACKS,maxClips=MAX_CLIPS,maxAssets=MAX_ASSETS,
        sourceFilesChecked=False,codecAvailabilityChecked=False,effectResourceChecked=False,renderCreated=False)

class ApprovedLongOutputPlanStore(ProjectStore):
    def __init__(self,root,approval):
        pid,revision,fmt,size,fps=approval
        _id(pid)
        if not isinstance(revision,str) or not REVISION.fullmatch(revision):raise ReadFault('INVALID_LONG_OUTPUT_APPROVAL')
        _keys(fmt,size,fps)
        super().__init__(root);self._approval=approval

    def inspect(self,project_id,expected_revision,format,output_size,output_rate):
        if (project_id,expected_revision,format,output_size,output_rate)!=self._approval:raise ReadFault('LONG_OUTPUT_NOT_APPROVED')
        with self._lock:
            summary,_,_,p=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            result=plan(p,format,output_size,output_rate)
            if self._read(project_id)[0]['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
            return result
