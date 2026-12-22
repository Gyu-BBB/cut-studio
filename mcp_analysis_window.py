"""Opt-in local project metadata for edit planning, with no media access."""
import re
from typing import Literal
from typing_extensions import TypedDict

from mcp_approved_render import JOB_LIMITS, _bounded_project
from mcp_read_store import FPS,ID,MAX_SECONDS,REVISION,ProjectStore,ReadFault,_id,_int
from render_preflight import inspect_range_render_layout

MAX_ANALYSIS_FRAMES=600
MAX_ANALYSIS_ROWS=16
_TIMECODE=re.compile(r'([01][0-9]|2[0-3]):([0-5][0-9]):([0-5][0-9])([:;])([0-5][0-9])',re.ASCII)
Codec=Literal['aac','pcm_s16le','pcm_s24le','pcm_f32le','alac','mp3','opus','vorbis','flac','other']
Transfer=Literal['bt709','smpte2084','arib-std-b67','iec61966-2-1','other']
_CODECS={'aac','pcm_s16le','pcm_s24le','pcm_f32le','alac','mp3','opus','vorbis','flac'}
_TRANSFERS={'bt709','smpte2084','arib-std-b67','iec61966-2-1'}
_DYNAMIC=('speedCurve','reverseVideo','reverseAudio','frameInterpolation','multicamGroup','linkedSource')


class AnalysisTimecode(TypedDict):
    hours: int
    minutes: int
    seconds: int
    frames: int
    notation: Literal['colon','semicolon']


class AnalysisClock(TypedDict):
    fps: int
    frameCount: int


class AnalysisSource(TypedDict):
    slot: int
    kind: Literal['video','audio','image']
    width: int|None
    height: int|None
    durationMicroseconds: int|None
    declaredAudio: bool|None
    savedAudioStreamCount: int|None
    savedAudioFirstChannels: int|None
    savedAudioFirstCodec: Codec|None
    savedIntegralClockHint: AnalysisClock|None
    savedTimecode: AnalysisTimecode|None
    savedColorTransfer: Transfer|None


class AnalysisClip(TypedDict):
    clipId: str
    trackId: str
    kind: Literal['video','audio','image','text']
    clipStartFrame: int
    clipEndFrameExclusive: int
    intersectionStartFrame: int
    intersectionEndFrameExclusive: int
    trackMuted: bool
    trackLocked: bool
    sourceBinding: Literal['saved','unresolved','not_applicable']
    sourceSlot: int|None
    clipSourceInProjectFrames: int|None
    sourceTiming: Literal['ordinary','dynamic','not_applicable']
    savedClipAudioLevelNonzero: bool|None


class AnalysisRange(TypedDict):
    startFrame: int
    endFrameExclusive: int


class AnalysisReadiness(TypedDict):
    layout: Literal['match','blocked']
    layoutReason: Literal['EMPTY_RANGE','MISSING_SOURCE','SOURCE_WINDOW_INVALID','UNSUPPORTED_CLIP_FEATURE',
                          'UNSUPPORTED_TRANSITION_LAYOUT','INVALID_SAVED_LAYOUT']|None
    approvedJobProfile: Literal['match','blocked']
    fitsJobRangeLimit: bool
    singleFrameRequest: bool
    filesVerified: Literal[False]
    approvalGranted: Literal[False]


class AnalysisWindow(TypedDict):
    schemaVersion: Literal[1]
    kind: Literal['saved_analysis_window']
    basis: Literal['saved_project_only']
    projectId: str
    revision: str
    fps: int
    width: int
    height: int
    durationFrames: int
    range: AnalysisRange
    clips: list[AnalysisClip]
    sources: list[AnalysisSource]
    matchingClipCount: int
    nextOffset: int|None
    readiness: AnalysisReadiness


def _bounded_int(value,lo,hi):
    return value if type(value) is int and lo<=value<=hi else None


def _clock(asset):
    proof=asset.get('reverseSource')
    if type(proof) is not dict:
        return None
    fps=_bounded_int(proof.get('fps'),1,60)
    frames=_bounded_int(proof.get('frames'),1,999_999_999)
    if fps not in FPS or frames is None:return None
    return {'fps':fps,'frameCount':frames}


def _timecode(metadata,clock):
    raw=metadata.get('timecode')
    m=_TIMECODE.fullmatch(raw) if type(raw) is str and len(raw)==11 else None
    if not m:return None
    hh,mm,ss,delimiter,ff=m.groups()
    if clock is not None and int(ff)>=clock['fps']:return None
    # This is the stored label only, never an inferred drop-frame convention,
    # physical recording timestamp or synchronized native offset.
    return {'hours':int(hh),'minutes':int(mm),'seconds':int(ss),'frames':int(ff),
            'notation':'semicolon' if delimiter==';' else 'colon'}


def _source(slot,asset):
    kind=asset['type']
    duration=asset.get('duration')
    duration_us=round(duration*1_000_000) if type(duration) in (float,int) and 0<duration<=10**7 else None
    metadata=asset.get('sourceMetadata')
    metadata=metadata if type(metadata) is dict else {}
    aud=metadata.get('audio')
    count=len(aud) if type(aud) is list and len(aud)<=32 and all(type(row) is dict for row in aud) else None
    first=aud[0] if count else {}
    codec=first.get('codec')
    codec=(codec if codec in _CODECS else 'other') if type(codec) is str else None
    transfer=asset.get('sourceColor')
    transfer=transfer.get('color_transfer') if type(transfer) is dict else None
    transfer=(transfer if transfer in _TRANSFERS else 'other') if type(transfer) is str else None
    clock=_clock(asset) if kind=='video' else None
    audio=asset.get('hasAudio')
    return {'slot':slot,'kind':kind,'width':_bounded_int(asset.get('width'),1,32768) if kind!='audio' else None,
            'height':_bounded_int(asset.get('height'),1,32768) if kind!='audio' else None,
            'durationMicroseconds':duration_us if kind!='image' else None,
            'declaredAudio':audio if type(audio) is bool else None,
            'savedAudioStreamCount':count,
            'savedAudioFirstChannels':_bounded_int(first.get('channels'),1,1024),
            'savedAudioFirstCodec':codec,'savedIntegralClockHint':clock,
            'savedTimecode':_timecode(metadata,clock),'savedColorTransfer':transfer}


class AnalysisWindowStore(ProjectStore):
    """Inherits a pinned project FD only, never a media or output FD."""

    def inspect_saved_analysis_window(self,project_id,start_frame,end_frame_exclusive,expected_revision,limit=16,offset=0):
        _id(project_id)
        for value in (start_frame,end_frame_exclusive):
            _int(value,0,MAX_SECONDS*max(FPS))
        _int(limit,1,MAX_ANALYSIS_ROWS);_int(offset,0,180)
        if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
            raise ReadFault('INVALID_REVISION')
        with self._lock:
            summary,tracks,projected,project=self._read(project_id,include_project=True)
        if expected_revision!=summary['revision']:raise ReadFault('REVISION_MISMATCH')
        if not 0<=start_frame<end_frame_exclusive<=summary['durationFrames'] or (
            end_frame_exclusive-start_frame>MAX_ANALYSIS_FRAMES):
            raise ReadFault('INVALID_ANALYSIS_RANGE')
        raw_assets=project.get('assets',[])
        if type(raw_assets) is not list or len(raw_assets)>500:raise ReadFault('INVALID_PROJECT')
        inventory={}
        for slot,asset in enumerate(raw_assets,1):
            if type(asset) is not dict:raise ReadFault('INVALID_PROJECT')
            aid=_id(asset.get('id'))
            if aid in inventory:raise ReadFault('INVALID_PROJECT')
            inventory[aid]=(slot,asset)
        matching=[c for c in projected if c['startFrame']<end_frame_exclusive and c['endFrameExclusive']>start_frame]
        clips={c['id']:c for c in project['clips']}
        track={t['trackId']:t for t in tracks}
        rows=[];sources={}
        for clip in matching[offset:offset+limit]:
            original=clips[clip['clipId']]
            kind=clip['kind']
            aid=original.get('assetId')
            binding='not_applicable' if kind=='text' else 'unresolved'
            source_slot=None
            found=inventory.get(aid) if type(aid) is str and ID.fullmatch(aid) else None
            if kind!='text' and found is not None and found[1].get('type')==kind:
                source_slot=found[0];binding='saved'
                if source_slot not in sources:sources[source_slot]=_source(source_slot,found[1])
            dynamic=(original.get('freezeAt') is not None or original.get('ratePercent',100)!=100
                     or any(original.get(k) for k in _DYNAMIC))
            t=track[clip['trackId']]
            audio_gain=original.get('volume',1)
            if original.get('audioDetached') is True:saved_audio_nonzero=False
            else:saved_audio_nonzero=bool(audio_gain) if type(audio_gain) in (int,float) and 0<=audio_gain<=2 else None
            timed=kind in ('audio','video')
            rows.append({'clipId':clip['clipId'],'trackId':clip['trackId'],'kind':kind,
                         'clipStartFrame':clip['startFrame'],'clipEndFrameExclusive':clip['endFrameExclusive'],
                         'intersectionStartFrame':max(start_frame,clip['startFrame']),
                         'intersectionEndFrameExclusive':min(end_frame_exclusive,clip['endFrameExclusive']),
                         'trackMuted':t['muted'],'trackLocked':t['locked'],'sourceBinding':binding,
                         'sourceSlot':source_slot,'clipSourceInProjectFrames':clip['sourceInFrame'] if timed else None,
                         'sourceTiming':('dynamic' if dynamic else 'ordinary') if timed else 'not_applicable',
                         'savedClipAudioLevelNonzero':saved_audio_nonzero if timed else None})
        req={'projectId':project_id,'expectedRevision':expected_revision,'startFrame':start_frame,
             'endFrameExclusive':end_frame_exclusive,'preset':'mp4'}
        result=inspect_range_render_layout(project,req)
        recognized={'EMPTY_RANGE','MISSING_SOURCE','SOURCE_WINDOW_INVALID','UNSUPPORTED_CLIP_FEATURE','UNSUPPORTED_TRANSITION_LAYOUT'}
        reason=None if result is None else result if result in recognized else 'INVALID_SAVED_LAYOUT'
        profile='match'
        try:_bounded_project(project,JOB_LIMITS)
        except (ReadFault,KeyError,TypeError,ValueError,OverflowError):profile='blocked'
        length=end_frame_exclusive-start_frame
        next_offset=offset+len(rows)
        return {'schemaVersion':1,'kind':'saved_analysis_window','basis':'saved_project_only','projectId':project_id,
                'revision':expected_revision,'fps':summary['fps'],'width':summary['width'],'height':summary['height'],
                'durationFrames':summary['durationFrames'],'range':{'startFrame':start_frame,'endFrameExclusive':end_frame_exclusive},
                'clips':rows,'sources':[sources[key] for key in sorted(sources)],
                'matchingClipCount':len(matching),'nextOffset':next_offset if next_offset<len(matching) else None,
                'readiness':{'layout':'blocked' if reason else 'match','layoutReason':reason,'approvedJobProfile':profile,
                             'fitsJobRangeLimit':length<=JOB_LIMITS.range_frames,
                             'singleFrameRequest':length==1,'filesVerified':False,'approvalGranted':False}}
