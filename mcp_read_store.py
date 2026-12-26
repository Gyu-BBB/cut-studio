"""Narrow local Cut Studio MCP data projection. Standard library only."""
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import threading

from title_color_edit import is_title_color, preview_title_color
from title_size_edit import FONT_SIZE_MIN, FONT_SIZE_MAX, preview_title_size
from audio_fade_edit import MAX_FADE_FRAMES, preview_audio_fades
from video_fade_edit import preview_video_fades
from dissolve_edit import MATCH_OFFSET_PERCENT, MATCH_MCP_MAX_FRAMES, preview_motion_match, MAX_DISSOLVE_FRAMES, WIPE_KINDS, SPATIAL_TRANSITION_KINDS, COLOR_DIP_KINDS, preview_dissolve, preview_wipe, preview_spatial_transition, preview_color_dip
from motion_split_edit import preview_motion_split
from position_ease_edit import POSITION_EASES, preview_position_ease
from brightness_keys_edit import preview_brightness_keys
from opacity_keys_edit import preview_opacity_keys
from position_keys_edit import preview_position_keys
from clip_position_edit import POSITION_PERCENT_MIN, POSITION_PERCENT_MAX, preview_clip_position
from clip_rotation_edit import ROTATION_MIN, ROTATION_MAX, preview_clip_rotation
from clip_scale_edit import SCALE_PERCENT_MIN, SCALE_PERCENT_MAX, preview_clip_scale
from clip_brightness_edit import BRIGHTNESS_PERCENT_MIN, BRIGHTNESS_PERCENT_MAX, preview_clip_brightness
from clip_opacity_edit import OPACITY_PERCENT_MIN, OPACITY_PERCENT_MAX, preview_clip_opacity
from clip_volume_edit import VOLUME_PERCENT_MIN, VOLUME_PERCENT_MAX, preview_clip_volume
from track_gain_edit import MIN_GAIN_TENTHS, MAX_GAIN_TENTHS, stored_gain_tenths, preview_track_gain, preview_track_solo, preview_track_mute
from marker_placement import MAX_MARKERS, preview_marker_placement, preview_marker_move, preview_marker_omission

ID=re.compile(r'[A-Za-z0-9_-]{1,64}\Z',re.ASCII)
REVISION=re.compile(r'sha256:[a-f0-9]{64}\Z',re.ASCII)
SUFFIX='.cutstudio.json'
MAX_BYTES=2*1024**2
MAX_SECONDS=1800
MAX_CATALOG=2048
MAX_LIST_READS=64
MAX_LIST_PAGE=25
MAX_CLIP_PAGE=100
MAX_GAP_RESULTS=20
MAX_SPLIT_BATCH=8
MAX_TRIM_BATCH=8
MAX_REDUCE_BATCH=8
FPS={24,25,30,50,60}
PROFILES={(1280,720),(720,1280),(720,720),(1920,1080),(1080,1920),(1080,1080),(3840,2160),(2160,3840)}
# ECMAScript String.trim characters, matching the SRT encoder's nonblank check.
_CAPTION_TRIM=' \t\n\r\v\f\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff'
DIR_FLAGS=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
READ_FLAGS=os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC

class ReadFault(ValueError):
    """Fixed machine-readable code, never wraps filenames or project text."""

def _fault(code):
    raise ReadFault(code)

def _id(value):
    if not isinstance(value,str) or not ID.fullmatch(value):_fault('INVALID_ID')
    return value

def _int(value, lo, hi, code='INVALID_RANGE'):
    if type(value) is not int or not lo<=value<=hi:_fault(code)
    return value

def _score(value,fps,span):
    if not isinstance(value,(int,float)) or isinstance(value,bool) or not 0<=value<=span or not math.isfinite(value):
        _fault('INVALID_PROJECT')
    product=value*fps
    frames=round(product)
    if abs(product-frames)>1e-5:_fault('INVALID_PROJECT')
    return frames

def saved_export_bounds(bounds,fps,duration):
    if type(bounds) is not dict or not bounds.keys()<={'in','out'}:_fault('INVALID_PROJECT')
    start=_score(bounds['in'],fps,MAX_SECONDS) if 'in' in bounds else None
    end=_score(bounds['out'],fps,MAX_SECONDS) if 'out' in bounds else None
    if start is None and end is None:status='unset'
    elif start is None or end is None:status='incomplete'
    elif start<end<=duration:status='ready'
    else:status='invalid'
    return {'startFrame':start,'endFrameExclusive':end,'status':status}


def _unknown_constant(_):
    _fault('INVALID_PROJECT')

def _pairs(items):
    out={}
    for k,v in items:
        if k in out:_fault('INVALID_PROJECT')
        out[k]=v
    return out

def snapshot_revision(project):
    """Same canonical saved-snapshot token as the independent editor preflight contract."""
    try:
        canonical=json.dumps(project,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')
    except (ValueError,TypeError,OverflowError,RecursionError):
        _fault('INVALID_PROJECT')
    if len(canonical)>4*1024**2:_fault('INVALID_PROJECT')
    return 'sha256:'+hashlib.sha256(canonical).hexdigest()

def _snapshot(raw, ident, *, include_project=False):
    try:project=json.loads(raw.decode('utf-8'),object_pairs_hook=_pairs,parse_constant=_unknown_constant)
    except (ValueError,RecursionError,UnicodeError):_fault('INVALID_PROJECT')
    from mask_extent_workbench import reject_ordinary
    try:reject_ordinary(project)
    except ValueError:_fault('UNSUPPORTED_EXTENT_WORKBENCH')
    if not isinstance(project,dict) or type(project.get('version')) is not int or project['version']!=1 or project.get('id')!=ident:
        _fault('INVALID_PROJECT')
    # Never describe an incomplete native timeline or authorize edits/render.
    if 'nestedTimeline' in project:_fault('INVALID_PROJECT')
    if include_project and 'assetTags' in project:_fault('UNSUPPORTED_ASSET_TAG_METADATA')
    fps=project.get('fps');w=project.get('width');h=project.get('height')
    if type(fps) is not int or fps not in FPS or type(w) is not int or type(h) is not int or (w,h) not in PROFILES:
        _fault('INVALID_PROJECT')
    tracks=project.get('tracks');clips=project.get('clips')
    if not isinstance(tracks,list) or not 1<=len(tracks)<=16 or not isinstance(clips,list) or len(clips)>180:
        _fault('INVALID_PROJECT')
    track_out=[];index={};tracks_by_id={}
    for n,track in enumerate(tracks):
        if not isinstance(track,dict):_fault('INVALID_PROJECT')
        tid=track.get('id');kind=track.get('type')
        if not isinstance(tid,str) or not ID.fullmatch(tid) or tid in index or kind not in ('audio','visual'):
            _fault('INVALID_PROJECT')
        if any(k in track and type(track[k]) is not bool for k in ('locked','muted')):
            _fault('INVALID_PROJECT')
        out={'trackId':tid,'type':kind,'locked':track.get('locked',False),'muted':track.get('muted',False)}
        track_out.append(out);index[tid]=n;tracks_by_id[tid]=out
    clip_out=[];seen=set()
    for n,clip in enumerate(clips):
        if not isinstance(clip,dict):_fault('INVALID_PROJECT')
        cid=clip.get('id');tid=clip.get('trackId');kind=clip.get('kind')
        if (not isinstance(cid,str) or not ID.fullmatch(cid) or cid in seen or not isinstance(tid,str)
                or tid not in tracks_by_id or kind not in ('video','audio','image','text')
                or (kind=='audio')!=(tracks_by_id[tid]['type']=='audio')):
            _fault('INVALID_PROJECT')
        seen.add(cid)
        start=_score(clip.get('start'),fps,MAX_SECONDS)
        dur=_score(clip.get('duration'),fps,MAX_SECONDS)
        if dur<1 or start+dur>fps*MAX_SECONDS:_fault('INVALID_PROJECT')
        # Source media isn't opened; this is the saved timeline's relative position.
        source=_score(clip.get('sourceIn'),fps,10**7) if kind in ('audio','video') else 0
        clip_out.append((start,index[tid],n,{'clipId':cid,'trackId':tid,'kind':kind,
                        'startFrame':start,'endFrameExclusive':start+dur,'durationFrames':dur,'sourceInFrame':source}))
    clip_out.sort(key=lambda item:item[:3])
    projected=[row for _,_,_,row in clip_out]
    counts=Counter(c['kind'] for c in projected)
    summary={'projectId':ident,'revision':snapshot_revision(project),'fps':fps,'width':w,'height':h,
             'durationFrames':max((c['endFrameExclusive'] for c in projected),default=0),
             'trackCount':len(track_out),'clipCount':len(projected),
             'videoClipCount':counts['video'],'audioClipCount':counts['audio'],
             'imageClipCount':counts['image'],'textClipCount':counts['text']}
    result=(summary,track_out,projected)
    return (*result,project) if include_project else result

def _public_edit(result):
    # Asset identifiers are intentionally excluded from all MCP responses.
    def public_row(row):
        return {k:row[k] for k in ('role','clipId','kind','trackId','sequenceInFrame',
                                  'sequenceOutFrame','sourceInFrame','sourceOutFrame')}
    return {**result,'before':public_row(result['before']),
            'changes':[public_row(row) for row in result['changes']]}


class ProjectStore:
    """Pin a trusted operator-selected data root and its projects directory by descriptors."""

    def __init__(self, data_root, *, pin_media=False, pin_render_output=False, pin_package_output=False, pin_media_import=False):
        root=Path(data_root)
        if not root.is_absolute():_fault('PROJECT_ROOT_UNAVAILABLE')
        self._fd=None
        self._media_fd=None
        self._render_output_fd=None
        self._package_output_fd=None
        self._media_import_fd=None
        try:
            fd=os.open(root,DIR_FLAGS)
            try:
                self._fd=os.open('projects',DIR_FLAGS,dir_fd=fd)
                if pin_media:
                    self._media_fd=os.open('media',DIR_FLAGS,dir_fd=fd)
                if pin_render_output:
                    self._render_output_fd=os.open('mcp-render-output',DIR_FLAGS,dir_fd=fd)
                if pin_package_output:
                    self._package_output_fd=os.open('mcp-package-output',DIR_FLAGS,dir_fd=fd)
                if pin_media_import:
                    self._media_import_fd=os.open('mcp-media-import',DIR_FLAGS,dir_fd=fd)
            finally:os.close(fd)
        except (OSError,ValueError):
            if self._fd is not None:os.close(self._fd)
            if self._media_fd is not None:os.close(self._media_fd)
            if self._render_output_fd is not None:os.close(self._render_output_fd)
            if self._package_output_fd is not None:os.close(self._package_output_fd)
            if self._media_import_fd is not None:os.close(self._media_import_fd)
            _fault('PROJECT_ROOT_UNAVAILABLE')
        self._lock=threading.Lock()

    def close(self):
        with self._lock:
            if self._fd is not None:
                os.close(self._fd);self._fd=None
            if self._media_fd is not None:
                os.close(self._media_fd);self._media_fd=None
            if self._render_output_fd is not None:
                os.close(self._render_output_fd);self._render_output_fd=None

            if self._package_output_fd is not None:
                os.close(self._package_output_fd);self._package_output_fd=None

            if self._media_import_fd is not None:
                os.close(self._media_import_fd);self._media_import_fd=None

    def _read(self,ident, *, include_project=False):
        _id(ident)
        if self._fd is None:_fault('PROJECT_ROOT_UNAVAILABLE')
        try:
            fd=os.open(ident+SUFFIX,READ_FLAGS,dir_fd=self._fd)
            with os.fdopen(fd,'rb') as f:
                initial=os.fstat(f.fileno())
                if not stat.S_ISREG(initial.st_mode) or initial.st_nlink!=1:
                    _fault('PROJECT_UNAVAILABLE')
                if not 0<initial.st_size<=MAX_BYTES:_fault('PROJECT_TOO_LARGE_OR_EMPTY')
                raw=f.read(MAX_BYTES+1)
                final=os.fstat(f.fileno())
                if len(raw)!=initial.st_size or len(raw)>MAX_BYTES or initial.st_mtime_ns!=final.st_mtime_ns:
                    _fault('PROJECT_CHANGED_DURING_READ')
        except OSError:_fault('PROJECT_UNAVAILABLE')
        return _snapshot(raw,ident,include_project=include_project)

    def list_projects(self,limit=10,after_project_id=None):
        _int(limit,1,MAX_LIST_PAGE)
        if after_project_id is not None:_id(after_project_id)
        with self._lock:
            if self._fd is None:_fault('PROJECT_ROOT_UNAVAILABLE')
            try:
                ids=[]
                # Open a fresh directory description at the pinned descriptor for repeatable scans.
                scan_fd=os.open('.',DIR_FLAGS,dir_fd=self._fd)
                try:
                    with os.scandir(scan_fd) as scan:
                        for i,entry in enumerate(scan):
                            if i>=MAX_CATALOG:_fault('CATALOG_LIMIT')
                            name=entry.name
                            if not name.endswith(SUFFIX):continue
                            ident=name[:-len(SUFFIX)]
                            if not ID.fullmatch(ident) or ident<=(after_project_id or ''):continue
                            # Do not advertise symlinks, FIFOs, hardlinks or other special files.
                            try:attrs=entry.stat(follow_symlinks=False)
                            except OSError:continue
                            if stat.S_ISREG(attrs.st_mode) and attrs.st_nlink==1:ids.append(ident)
                finally:os.close(scan_fd)
            except OSError:_fault('PROJECT_ROOT_UNAVAILABLE')
            ids.sort()
            items=[];read=0;cursor=None
            for pos,ident in enumerate(ids):
                if read>=MAX_LIST_READS or len(items)>=limit:
                    cursor=ids[pos-1];break
                read+=1
                try:summary,_,_ = self._read(ident)
                except ReadFault:continue
                items.append(summary)
            return {'schemaVersion':1,'items':items,'nextAfterProjectId':cursor,
                    'skippedInvalid':read-len(items)}

    def get_timeline(self,project_id,start_frame=0,end_frame_exclusive=None,limit=50,offset=0,expected_revision=None):
        _id(project_id);_int(limit,1,MAX_CLIP_PAGE);_int(offset,0,180)
        _int(start_frame,0,MAX_SECONDS*max(FPS))
        if end_frame_exclusive is not None:_int(end_frame_exclusive,0,MAX_SECONDS*max(FPS))
        if expected_revision is not None and (not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision)):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,tracks,all_clips=self._read(project_id)
        if expected_revision is not None and expected_revision!=summary['revision']:
            _fault('REVISION_MISMATCH')
        available=summary['durationFrames']
        end=available if end_frame_exclusive is None else end_frame_exclusive
        if not 0<=start_frame<=end<=available:_fault('INVALID_RANGE')
        hits=[] if start_frame==end else [c for c in all_clips if c['startFrame']<end and c['endFrameExclusive']>start_frame]
        if offset>len(hits):_fault('INVALID_RANGE')
        stop=offset+limit
        return {'schemaVersion':1,'projectId':project_id,'revision':summary['revision'],'fps':summary['fps'],
                'width':summary['width'],'height':summary['height'],'durationFrames':available,
                'range':{'startFrame':start_frame,'endFrameExclusive':end},'tracks':tracks,'clips':hits[offset:stop],
                'totalClipsInRange':len(hits),'nextOffset':stop if stop<len(hits) else None}

    def get_caption_export_diagnostics(self, project_id, start_frame, end_frame_exclusive, expected_revision):
        """Inspect saved cue geometry for the plain SRT path without returning cue text."""
        _id(project_id);_int(start_frame,0,MAX_SECONDS*max(FPS))
        _int(end_frame_exclusive,0,MAX_SECONDS*max(FPS))
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,tracks,clips,project=self._read(project_id,include_project=True)
        if expected_revision!=summary['revision']:
            _fault('REVISION_MISMATCH')
        if not start_frame<end_frame_exclusive<=summary['fps']*MAX_SECONDS:
            _fault('INVALID_RANGE')
        caption_tracks={t['trackId']:t for t,raw in zip(tracks,project['tracks'])
                        if t['type']=='visual' and raw.get('role')=='caption'}
        raw_clips={c['id']:c for c in project['clips']}
        cue_count=muted=crossing=overlapping=0
        endings=[]
        for clip in clips:  # Sorted by sequence start.
            start,end=clip['startFrame'],clip['endFrameExclusive']
            if start>=end_frame_exclusive:break
            tid=clip['trackId']
            if end<=start_frame or clip['kind']!='text' or tid not in caption_tracks:continue
            value=raw_clips[clip['clipId']].get('text','')
            if type(value) is not str:_fault('INVALID_PROJECT')
            cue_count+=1
            if not value.strip(_CAPTION_TRIM):continue
            muted+=caption_tracks[tid]['muted']
            crossing+=start<start_frame or end>end_frame_exclusive
            overlapping+=sum(past_end>start for past_end in endings)
            endings.append(end)
        count=len(endings)
        warnings=[code for condition,code in (
            (not count,'NO_NONBLANK_CUES'),(cue_count>count,'BLANK_CUES_EXCLUDED'),
            (muted,'MUTED_CUES_INCLUDED_IN_SRT'),(crossing,'WINDOW_CROSSES_CUES'),
            (overlapping,'OVERLAPPING_CUES')) if condition]
        return {'schemaVersion':1,'projectId':project_id,'revision':expected_revision,'fps':summary['fps'],
                'range':{'startFrame':start_frame,'endFrameExclusive':end_frame_exclusive},
                'captionTrackCount':len(caption_tracks),'cueCount':cue_count,'nonblankCueCount':count,
                'mutedNonblankCueCount':muted,'windowCrossingCueCount':crossing,
                'overlappingCuePairCount':overlapping,'warningCodes':warnings}

    def get_track_gaps(self, project_id, track_id, start_frame, end_frame_exclusive,
                       min_gap_frames, expected_revision):
        """Find maximal unoccupied portions of a saved track in an exact frame window."""
        _id(project_id);_id(track_id)
        bound=MAX_SECONDS*max(FPS)
        _int(start_frame,0,bound);_int(end_frame_exclusive,0,bound);_int(min_gap_frames,1,bound)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,tracks,clips=self._read(project_id)
        if expected_revision!=summary['revision']:
            _fault('REVISION_MISMATCH')
        if not start_frame<end_frame_exclusive<=summary['fps']*MAX_SECONDS:
            _fault('INVALID_RANGE')
        track=next((track for track in tracks if track['trackId']==track_id),None)
        if track is None:_fault('TRACK_UNAVAILABLE')
        cursor=start_frame
        gaps=[]
        total=0
        def record(start,end):
            nonlocal total
            if end-start < min_gap_frames:return
            total+=1
            if len(gaps)<MAX_GAP_RESULTS:
                gaps.append({'startFrame':start,'endFrameExclusive':end,'durationFrames':end-start})
        for clip in clips:  # Already sorted by start frame.
            if clip['startFrame']>=end_frame_exclusive:break
            if clip['trackId']!=track_id or clip['endFrameExclusive']<=cursor:continue
            if clip['startFrame']>cursor:
                record(cursor,clip['startFrame'])
            cursor=max(cursor,min(end_frame_exclusive,clip['endFrameExclusive']))
        record(cursor,end_frame_exclusive)
        return {'schemaVersion':1,'projectId':project_id,'revision':expected_revision,'fps':summary['fps'],
                'trackId':track_id,'trackLocked':track['locked'],
                'range':{'startFrame':start_frame,'endFrameExclusive':end_frame_exclusive},
                'timelineDurationFrames':summary['durationFrames'],'gaps':gaps,
                'totalMatchingGapCount':total,'truncated':total>len(gaps)}

    def get_track_states(self, project_id, expected_revision):
        """Project saved track controls and effective gates, not media or loudness."""
        _id(project_id)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary, tracks, _, project=self._read(project_id,include_project=True)
        if expected_revision!=summary['revision']:
            _fault('REVISION_MISMATCH')
        rows=[]
        for raw, track in zip(project['tracks'], tracks):
            is_caption = track['type']=='visual' and raw.get('role')=='caption'
            if any(k in raw and type(raw[k]) is not bool for k in ('audioSolo','syncRipple')):
                _fault('INVALID_PROJECT')
            gain=raw.get('audioGainDb',0)
            if stored_gain_tenths(gain) is None:
                _fault('INVALID_PROJECT')
            # The saved-project normalizer strips mixer controls from caption tracks.
            if is_caption:
                gain=0
            solo = not is_caption and raw.get('audioSolo',False)
            rows.append({**track,'isCaption':is_caption,'audioSolo':solo,'audioGainDb':gain,
                         'syncRipple':raw.get('syncRipple',False)})
        active_solo=any(row['audioSolo'] and not row['muted'] for row in rows)
        for row in rows:
            row['visualLayerEnabled']=row['type']=='visual' and not row['muted']
            row['audioMixEnabled']=(not row['isCaption'] and not row['muted']
                                   and (not active_solo or row['audioSolo']))
        return {'schemaVersion':1,'projectId':project_id,'revision':expected_revision,
                'audioSoloActive':active_solo,'tracks':rows}

    def preview_track_gain(self,project_id,track_id,gain_tenths_db,expected_revision):
        _id(project_id); _id(track_id); _int(gain_tenths_db,MIN_GAIN_TENTHS,MAX_GAIN_TENTHS)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            _fault('REVISION_MISMATCH')
        result=preview_track_gain(project,{'projectId':project_id,'trackId':track_id,
            'gainTenthsDb':gain_tenths_db,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return result

    def preview_track_solo(self,project_id,track_id,audio_solo,expected_revision):
        _id(project_id); _id(track_id)
        if type(audio_solo) is not bool:
            _fault('BAD_TRACK_SOLO_REQUEST')
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            _fault('REVISION_MISMATCH')
        result=preview_track_solo(project,{'projectId':project_id,'trackId':track_id,
            'audioSolo':audio_solo,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return result

    def preview_clip_volume(self,project_id,clip_id,track_id,volume_percent,expected_revision):
        _id(project_id); _id(clip_id); _id(track_id); _int(volume_percent,VOLUME_PERCENT_MIN,VOLUME_PERCENT_MAX)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            _fault('REVISION_MISMATCH')
        result=preview_clip_volume(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
            'volumePercent':volume_percent,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return result

    def preview_clip_opacity(self,project_id,clip_id,track_id,opacity_percent,expected_revision):
        _id(project_id); _id(clip_id); _id(track_id); _int(opacity_percent,OPACITY_PERCENT_MIN,OPACITY_PERCENT_MAX)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            _fault('REVISION_MISMATCH')
        result=preview_clip_opacity(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
            'opacityPercent':opacity_percent,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return result

    def preview_clip_brightness(self,project_id,clip_id,track_id,brightness_percent,expected_revision):
        _id(project_id); _id(clip_id); _id(track_id); _int(brightness_percent,BRIGHTNESS_PERCENT_MIN,BRIGHTNESS_PERCENT_MAX)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            _fault('REVISION_MISMATCH')
        result=preview_clip_brightness(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
            'brightnessPercent':brightness_percent,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return result

    def preview_clip_scale(self,project_id,clip_id,track_id,scale_percent,expected_revision):
        _id(project_id); _id(clip_id); _id(track_id); _int(scale_percent,SCALE_PERCENT_MIN,SCALE_PERCENT_MAX)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            _fault('REVISION_MISMATCH')
        result=preview_clip_scale(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
            'scalePercent':scale_percent,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return result

    def preview_title_size(self,project_id,clip_id,track_id,font_size_px,expected_revision):
        _id(project_id); _id(clip_id); _id(track_id); _int(font_size_px,FONT_SIZE_MIN,FONT_SIZE_MAX)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            _fault('REVISION_MISMATCH')
        result=preview_title_size(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
            'fontSizePx':font_size_px,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return result

    def preview_title_color(self,project_id,clip_id,track_id,color_hex,expected_revision):
        _id(project_id); _id(clip_id); _id(track_id)
        if not is_title_color(color_hex):
            _fault('BAD_TITLE_COLOR_REQUEST')
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            _fault('REVISION_MISMATCH')
        result=preview_title_color(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
            'colorHex':color_hex,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return result

    def preview_audio_fades(self,project_id,clip_id,track_id,fade_in_frames,fade_out_frames,expected_revision):
        _id(project_id); _id(clip_id); _id(track_id)
        for duration in (fade_in_frames,fade_out_frames):
            _int(duration,0,MAX_FADE_FRAMES)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            _fault('REVISION_MISMATCH')
        result=preview_audio_fades(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
            'fadeInFrames':fade_in_frames,'fadeOutFrames':fade_out_frames,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return result

    def preview_video_fades(self,project_id,clip_id,track_id,fade_in_frames,fade_out_frames,expected_revision):
        _id(project_id); _id(clip_id); _id(track_id)
        for duration in (fade_in_frames,fade_out_frames):
            _int(duration,0,MAX_FADE_FRAMES)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            _fault('REVISION_MISMATCH')
        result=preview_video_fades(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
            'fadeInFrames':fade_in_frames,'fadeOutFrames':fade_out_frames,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return result

    def preview_dissolve(self,project_id,clip_id,track_id,from_clip_id,duration_frames,expected_revision):
        _id(project_id); _id(clip_id); _id(track_id)
        _id(from_clip_id); _int(duration_frames,1,MAX_DISSOLVE_FRAMES)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            _fault('REVISION_MISMATCH')
        result=preview_dissolve(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
            'fromClipId':from_clip_id,'durationFrames':duration_frames,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return result

    def preview_wipe(self,project_id,clip_id,track_id,from_clip_id,duration_frames,transition_kind,expected_revision):
        _id(project_id); _id(clip_id); _id(track_id)
        _id(from_clip_id); _int(duration_frames,1,MAX_DISSOLVE_FRAMES)
        if transition_kind not in WIPE_KINDS: _fault("BAD_WIPE_KIND")
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            _fault('REVISION_MISMATCH')
        result=preview_wipe(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
            'fromClipId':from_clip_id,'durationFrames':duration_frames,'transitionKind':transition_kind,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return result

    def preview_spatial_transition(self,project_id,clip_id,track_id,from_clip_id,duration_frames,transition_kind,expected_revision):
        _id(project_id); _id(clip_id); _id(track_id)
        _id(from_clip_id); _int(duration_frames,1,MAX_DISSOLVE_FRAMES)
        if transition_kind not in SPATIAL_TRANSITION_KINDS: _fault("BAD_SPATIAL_TRANSITION_KIND")
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            _fault('REVISION_MISMATCH')
        result=preview_spatial_transition(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
            'fromClipId':from_clip_id,'durationFrames':duration_frames,'transitionKind':transition_kind,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return result

    def preview_color_dip(self,project_id,clip_id,track_id,from_clip_id,duration_frames,transition_kind,expected_revision):
        _id(project_id); _id(clip_id); _id(track_id)
        _id(from_clip_id); _int(duration_frames,1,MAX_DISSOLVE_FRAMES)
        if transition_kind not in COLOR_DIP_KINDS: _fault("BAD_COLOR_DIP_KIND")
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            _fault('REVISION_MISMATCH')
        result=preview_color_dip(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
            'fromClipId':from_clip_id,'durationFrames':duration_frames,'transitionKind':transition_kind,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return result

    def preview_motion_match(self,project_id,clip_id,track_id,from_clip_id,duration_frames,dx_percent,dy_percent,expected_revision):
        _id(project_id); _id(clip_id); _id(track_id)
        _id(from_clip_id); _int(duration_frames,1,MATCH_MCP_MAX_FRAMES)
        _int(dx_percent,-MATCH_OFFSET_PERCENT,MATCH_OFFSET_PERCENT)
        _int(dy_percent,-MATCH_OFFSET_PERCENT,MATCH_OFFSET_PERCENT)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            _fault('REVISION_MISMATCH')
        result=preview_motion_match(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
            'fromClipId':from_clip_id,'durationFrames':duration_frames,'dxPercent':dx_percent,'dyPercent':dy_percent,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return result

    def preview_clip_position(self,project_id,clip_id,track_id,x_percent,y_percent,expected_revision):
        _id(project_id); _id(clip_id); _id(track_id)
        for coord in (x_percent,y_percent):
            _int(coord,POSITION_PERCENT_MIN,POSITION_PERCENT_MAX)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            _fault('REVISION_MISMATCH')
        result=preview_clip_position(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
            'xPercent':x_percent,'yPercent':y_percent,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return result

    def preview_position_keys(self,project_id,clip_id,track_id,start_x_percent,start_y_percent,end_x_percent,end_y_percent,expected_revision):
        _id(project_id); _id(clip_id); _id(track_id)
        for coord in (start_x_percent,start_y_percent,end_x_percent,end_y_percent):
            _int(coord,POSITION_PERCENT_MIN,POSITION_PERCENT_MAX)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            _fault('REVISION_MISMATCH')
        result=preview_position_keys(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
            'startXPercent':start_x_percent,'startYPercent':start_y_percent,
                'endXPercent':end_x_percent,'endYPercent':end_y_percent,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return result

    def preview_opacity_keys(self,project_id,clip_id,track_id,start_opacity_percent,end_opacity_percent,expected_revision):
        _id(project_id); _id(clip_id); _id(track_id)
        for coord in (start_opacity_percent,end_opacity_percent):
            _int(coord,POSITION_PERCENT_MIN,POSITION_PERCENT_MAX)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            _fault('REVISION_MISMATCH')
        result=preview_opacity_keys(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
            'startOpacityPercent':start_opacity_percent,'endOpacityPercent':end_opacity_percent,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return result

    def preview_brightness_keys(self,project_id,clip_id,track_id,start_brightness_percent,end_brightness_percent,expected_revision):
        _id(project_id); _id(clip_id); _id(track_id)
        for coord in (start_brightness_percent,end_brightness_percent):
            _int(coord,BRIGHTNESS_PERCENT_MIN,BRIGHTNESS_PERCENT_MAX)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            _fault('REVISION_MISMATCH')
        result=preview_brightness_keys(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
            'startBrightnessPercent':start_brightness_percent,'endBrightnessPercent':end_brightness_percent,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return result

    def preview_position_ease(self,project_id,clip_id,track_id,easing,expected_revision):
        _id(project_id); _id(clip_id); _id(track_id)
        if easing not in POSITION_EASES:_fault("BAD_POSITION_EASE_MODE")
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            _fault('REVISION_MISMATCH')
        result=preview_position_ease(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
            'easing':easing,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return result

    def preview_motion_split(self,project_id,clip_id,track_id,at_frame,expected_revision):
        _id(project_id); _id(clip_id); _id(track_id)
        _int(at_frame,0,MAX_SECONDS*max(FPS))
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            _fault('REVISION_MISMATCH')
        result=preview_motion_split(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
            'atFrame':at_frame,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return result

    def preview_clip_rotation(self,project_id,clip_id,track_id,rotation_degrees,expected_revision):
        _id(project_id); _id(clip_id); _id(track_id); _int(rotation_degrees,ROTATION_MIN,ROTATION_MAX)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            _fault('REVISION_MISMATCH')
        result=preview_clip_rotation(project,{'projectId':project_id,'clipId':clip_id,'trackId':track_id,
            'rotationDegrees':rotation_degrees,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return result

    def preview_track_mute(self,project_id,track_id,muted,expected_revision):
        _id(project_id); _id(track_id)
        if type(muted) is not bool:
            _fault('BAD_TRACK_MUTE_REQUEST')
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            _fault('REVISION_MISMATCH')
        result=preview_track_mute(project,{'projectId':project_id,'trackId':track_id,
            'muted':muted,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return result

    def get_timeline_guides(self, project_id, expected_revision):
        """Read marker positions and authored export bounds without exposing labels."""
        _id(project_id)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if expected_revision!=summary['revision']:
            _fault('REVISION_MISMATCH')
        fps=summary['fps']
        duration=summary['durationFrames']
        markers=project.get('markers',[])
        if type(markers) is not list or len(markers)>MAX_MARKERS:
            _fault('INVALID_PROJECT')
        frames=[]
        for marker in markers:
            if type(marker) is not dict:_fault('INVALID_PROJECT')
            frames.append(_score(marker.get('time'),fps,MAX_SECONDS))
        return {'schemaVersion':1,'projectId':project_id,'revision':expected_revision,
                'fps':fps,'durationFrames':duration,'markerFrames':sorted(frames),
                'exportRange':saved_export_bounds(project.get('exportRange',{}),fps,duration)}

    def preview_marker_placement(self, project_id, frame, marker_kind, expected_revision):
        _id(project_id); _int(frame,0,MAX_SECONDS*max(FPS))
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            _fault('REVISION_MISMATCH')
        result=preview_marker_placement(project,{'projectId':project_id,'frame':frame,
            'expectedRevision':expected_revision,'markerKind':marker_kind})
        if not result['ok']:
            _fault(result['error']['code'])
        return result

    def preview_marker_move(self,project_id,marker_id,target_frame,expected_revision):
        _id(project_id); _id(marker_id); _int(target_frame,0,MAX_SECONDS*max(FPS))
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            _fault('REVISION_MISMATCH')
        result=preview_marker_move(project,{'projectId':project_id,'markerId':marker_id,
            'targetFrame':target_frame,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return result

    def preview_marker_omission(self,project_id,marker_id,expected_revision):
        _id(project_id); _id(marker_id)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:
            _fault('REVISION_MISMATCH')
        result=preview_marker_omission(project,{'projectId':project_id,'markerId':marker_id,
            'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return result

    def get_clip_details(self, project_id, clip_id, expected_revision):
        """Read technical context for one clip at an exact saved revision."""
        _id(project_id);_id(clip_id)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,tracks,clips=self._read(project_id)
        if expected_revision!=summary['revision']:
            _fault('REVISION_MISMATCH')
        selected=next((c for c in clips if c['clipId']==clip_id),None)
        if selected is None:_fault('CLIP_UNAVAILABLE')
        track=next(t for t in tracks if t['trackId']==selected['trackId'])
        start,end=selected['startFrame'],selected['endFrameExclusive']
        peers=[c for c in clips if c['trackId']==track['trackId'] and c['clipId']!=clip_id]
        prior=max((c['endFrameExclusive'] for c in peers if c['endFrameExclusive']<=start),default=None)
        following=min((c['startFrame'] for c in peers if c['startFrame']>=end),default=None)
        overlap=sum(c['startFrame']<end and c['endFrameExclusive']>start for c in peers)
        return {'schemaVersion':1,'projectId':project_id,'revision':summary['revision'],
                'fps':summary['fps'],'clip':selected,'track':track,
                'priorClipEndFrameExclusive':prior,'nextClipStartFrame':following,
                'overlappingClipsOnTrack':overlap}

    def preview_split(self, project_id, clip_id, at_frame, expected_revision):
        """Apply no mutation; expose only the already-approved technical projection."""
        from edit_preflight import preview_split
        _id(project_id);_id(clip_id);_int(at_frame,0,MAX_SECONDS*max(FPS))
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if expected_revision!=summary['revision']:
            _fault('REVISION_MISMATCH')
        result=preview_split(project,{
            'projectId':project_id,'clipId':clip_id,'atFrame':at_frame,'expectedRevision':expected_revision})
        if not result['ok']:
            return result
        return _public_edit(result)

    def preview_trim(self, project_id, clip_id, start_frame, end_frame_exclusive, expected_revision):
        """Predict a shortening non-ripple trim of an exact saved snapshot."""
        from edit_preflight import preview_trim
        _id(project_id);_id(clip_id)
        _int(start_frame,0,MAX_SECONDS*max(FPS));_int(end_frame_exclusive,0,MAX_SECONDS*max(FPS))
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if expected_revision!=summary['revision']:
            _fault('REVISION_MISMATCH')
        result=preview_trim(project,{'projectId':project_id,'clipId':clip_id,
                            'startFrame':start_frame,'endFrameExclusive':end_frame_exclusive,
                            'expectedRevision':expected_revision})
        return _public_edit(result) if result['ok'] else result

    def preview_slide_clip(self,project_id,left_clip_id,center_clip_id,right_clip_id,track_id,delta_frames,expected_revision):
        from edit_slide import preview_slide_clip, public_slide
        for ident in (project_id,left_clip_id,center_clip_id,right_clip_id,track_id):
            _id(ident)
        _int(delta_frames,-MAX_SECONDS*max(FPS),MAX_SECONDS*max(FPS))
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if expected_revision!=summary['revision']:
            _fault('REVISION_MISMATCH')
        result=preview_slide_clip(project,{'projectId':project_id,'leftClipId':left_clip_id,
             'centerClipId':center_clip_id,'rightClipId':right_clip_id,'trackId':track_id,
             'deltaFrames':delta_frames,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return public_slide(result)

    def preview_roll_cut(self,project_id,left_clip_id,right_clip_id,track_id,delta_frames,expected_revision):
        from edit_roll import preview_roll_cut, public_roll
        _id(project_id); _id(left_clip_id); _id(right_clip_id); _id(track_id)
        _int(delta_frames,-MAX_SECONDS*max(FPS),MAX_SECONDS*max(FPS))
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if expected_revision!=summary['revision']:
            _fault('REVISION_MISMATCH')
        result=preview_roll_cut(project,{'projectId':project_id,'leftClipId':left_clip_id,'rightClipId':right_clip_id,
             'trackId':track_id,'deltaFrames':delta_frames,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return public_roll(result)

    def preview_slip_clip(self,project_id,clip_id,delta_frames,expected_revision):
        from edit_preflight import preview_slip_clip
        _id(project_id); _id(clip_id); _int(delta_frames,-MAX_SECONDS*max(FPS),MAX_SECONDS*max(FPS))
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if expected_revision!=summary['revision']:
            _fault('REVISION_MISMATCH')
        result=preview_slip_clip(project,{'projectId':project_id,'clipId':clip_id,
                                         'deltaFrames':delta_frames,'expectedRevision':expected_revision})
        if not result['ok']:
            _fault(result['error']['code'])
        return _public_edit(result)

    def preview_move_clip(self, project_id, clip_id, target_start_frame, expected_revision):
        """Predict a same-track absolute relocation without modifying a saved snapshot."""
        from edit_preflight import preview_move_clip
        _id(project_id);_id(clip_id);_int(target_start_frame,0,MAX_SECONDS*max(FPS))
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,clips,project=self._read(project_id,include_project=True)
        if expected_revision!=summary['revision']:
            _fault('REVISION_MISMATCH')
        result=preview_move_clip(project,{'projectId':project_id,'clipId':clip_id,
                               'targetStartFrame':target_start_frame,'expectedRevision':expected_revision})
        if not result['ok']:return result
        retained=[clip['endFrameExclusive'] for clip in clips if clip['clipId']!=clip_id]
        return {**_public_edit(result),'durationFramesBefore':summary['durationFrames'],
                'plannedDurationFrames':max([result['changes'][0]['sequenceOutFrame'],*retained])}

    def preview_duplicate_clip(self, project_id, clip_id, target_start_frame, expected_revision):
        """Predict a same-track copy into a vacant region; do not allocate an ID."""
        from edit_preflight import preview_duplicate_clip
        _id(project_id);_id(clip_id);_int(target_start_frame,0,MAX_SECONDS*max(FPS))
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if expected_revision!=summary['revision']:
            _fault('REVISION_MISMATCH')
        result=preview_duplicate_clip(project,{'projectId':project_id,'clipId':clip_id,
                               'targetStartFrame':target_start_frame,'expectedRevision':expected_revision})
        if not result['ok']:return result
        return {**_public_edit(result),'clipCountBefore':summary['clipCount'],'plannedClipCount':summary['clipCount']+1,
                'durationFramesBefore':summary['durationFrames'],
                'plannedDurationFrames':max(summary['durationFrames'],result['changes'][0]['sequenceOutFrame'])}

    def preview_duplicate_clip_batch(self, project_id, copies, expected_revision):
        """Validate copies against the saved layout and against earlier proposed copies."""
        from edit_preflight import preview_duplicate_clip
        _id(project_id)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        if type(copies) is not list or not 1<=len(copies)<=8:
            _fault('INVALID_DUPLICATE_BATCH_ARGUMENTS')
        for copy in copies:
            if type(copy) is not dict or set(copy)!={'clip_id','target_start_frame'}:
                _fault('INVALID_DUPLICATE_BATCH_ARGUMENTS')
            _id(copy['clip_id']);_int(copy['target_start_frame'],0,MAX_SECONDS*max(FPS))
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if expected_revision!=summary['revision']:
            _fault('REVISION_MISMATCH')
        if summary['clipCount']+len(copies)>180:
            _fault('DUPLICATE_BATCH_CLIP_LIMIT')
        plans=[]
        intervals=[]
        for i,copy in enumerate(copies,1):
            result=preview_duplicate_clip(project,{'projectId':project_id,'clipId':copy['clip_id'],
                'targetStartFrame':copy['target_start_frame'],'expectedRevision':expected_revision})
            if not result['ok']:
                _fault(f"DUPLICATE_BATCH_ITEM_REJECTED:{i}:{result['error']['code']}")
            row=result['changes'][0];track=row['trackId']
            start,end=row['sequenceInFrame'],row['sequenceOutFrame']
            if any(track==t and start<b and a<end for t,a,b in intervals):
                _fault(f'DUPLICATE_BATCH_ITEM_REJECTED:{i}:PROPOSED_OVERLAP')
            plans.append(_public_edit(result))
            intervals.append((track,start,end))
        before=summary['durationFrames']
        return {'ok':True,'kind':'duplicate_clip_batch_preview','projectId':project_id,
                'revision':expected_revision,'fps':summary['fps'],'ripple':False,'plans':plans,
                'clipCountBefore':summary['clipCount'],'plannedClipCount':summary['clipCount']+len(plans),
                'durationFramesBefore':before,'plannedDurationFrames':max(before,*(b for _,_,b in intervals))}

    def preview_delete_clip(self, project_id, clip_id, expected_revision):
        """Predict removing one clip instance, without moving peers or removing media."""
        from edit_preflight import preview_delete_clip
        _id(project_id);_id(clip_id)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,clips,project=self._read(project_id,include_project=True)
        if expected_revision!=summary['revision']:
            _fault('REVISION_MISMATCH')
        result=preview_delete_clip(project,{'projectId':project_id,'clipId':clip_id,'expectedRevision':expected_revision})
        if not result['ok']:return result
        original=result['before']
        retained=[clip for clip in clips if clip['clipId']!=clip_id]
        overlap=sum(clip['trackId']==original['trackId'] and clip['startFrame']<original['sequenceOutFrame']
                    and clip['endFrameExclusive']>original['sequenceInFrame'] for clip in retained)
        return {**_public_edit(result),'clipCountBefore':len(clips),'plannedClipCount':len(retained),
                'durationFramesBefore':summary['durationFrames'],
                'plannedDurationFrames':max((clip['endFrameExclusive'] for clip in retained),default=0),
                'remainingSameTrackOverlapCount':overlap}

    def preview_split_batch(self, project_id, splits, expected_revision):
        """Preview one split each for up to eight distinct clips on one saved snapshot."""
        from edit_preflight import preview_split

        _id(project_id)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        if type(splits) is not list or not 1<=len(splits)<=MAX_SPLIT_BATCH:
            _fault('INVALID_SPLIT_BATCH_ARGUMENTS')
        identifiers=set()
        for i,split in enumerate(splits,1):
            if type(split) is not dict or set(split)!={'clip_id','at_frame'}:
                _fault('INVALID_SPLIT_BATCH_ARGUMENTS')
            clip_id=_id(split['clip_id'])
            _int(split['at_frame'],0,MAX_SECONDS*max(FPS))
            if clip_id in identifiers:
                _fault(f'SPLIT_BATCH_ITEM_REJECTED:{i}:DUPLICATE_CLIP')
            identifiers.add(clip_id)
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if expected_revision!=summary['revision']:
            _fault('REVISION_MISMATCH')
        if summary['clipCount']+len(splits)>180:
            _fault('SPLIT_BATCH_CLIP_LIMIT')
        plans=[]
        for i,split in enumerate(splits,1):
            result=preview_split(project,{
                'projectId':project_id,'clipId':split['clip_id'],'atFrame':split['at_frame'],
                'expectedRevision':expected_revision})
            if not result['ok']:
                _fault(f"SPLIT_BATCH_ITEM_REJECTED:{i}:{result['error']['code']}")
            plans.append(_public_edit(result))
        return {'ok':True,'kind':'split_batch_preview','projectId':project_id,
                'revision':expected_revision,'fps':summary['fps'],'plans':plans,
                'clipCountBefore':summary['clipCount'],'plannedClipCount':summary['clipCount']+len(plans)}


    def preview_trim_batch(self, project_id, trims, expected_revision):
        """Predict independent same-position shortening trims against one saved snapshot."""
        from edit_preflight import preview_trim
        _id(project_id)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        if type(trims) is not list or not 1<=len(trims)<=MAX_TRIM_BATCH:
            _fault('INVALID_TRIM_BATCH_ARGUMENTS')
        targets=set()
        for i,trim in enumerate(trims,1):
            if type(trim) is not dict or set(trim)!={'clip_id','start_frame','end_frame_exclusive'}:
                _fault('INVALID_TRIM_BATCH_ARGUMENTS')
            clip_id=_id(trim['clip_id'])
            _int(trim['start_frame'],0,MAX_SECONDS*max(FPS))
            _int(trim['end_frame_exclusive'],0,MAX_SECONDS*max(FPS))
            if clip_id in targets:
                _fault(f'TRIM_BATCH_ITEM_REJECTED:{i}:DUPLICATE_CLIP')
            targets.add(clip_id)
        with self._lock:
            summary,_,clips,project=self._read(project_id,include_project=True)
        if expected_revision!=summary['revision']:
            _fault('REVISION_MISMATCH')
        retained_ends=[clip['endFrameExclusive'] for clip in clips if clip['clipId'] not in targets]
        plans=[]
        for i,trim in enumerate(trims,1):
            result=preview_trim(project,{'projectId':project_id,'clipId':trim['clip_id'],
                'startFrame':trim['start_frame'],'endFrameExclusive':trim['end_frame_exclusive'],
                'expectedRevision':expected_revision})
            if not result['ok']:
                _fault(f"TRIM_BATCH_ITEM_REJECTED:{i}:{result['error']['code']}")
            plans.append(_public_edit(result))
            retained_ends.append(result['changes'][0]['sequenceOutFrame'])
        return {'ok':True,'kind':'trim_batch_preview','projectId':project_id,
                'revision':expected_revision,'fps':summary['fps'],'ripple':False,'plans':plans,
                'clipCount':summary['clipCount'],'durationFramesBefore':summary['durationFrames'],
                'plannedDurationFrames':max(retained_ends,default=0)}


    def _validate_mixed_transaction(self,project_id,plan,expected_revision):
        from clip_property_batch import valid_shape
        if type(plan) is not dict or set(plan)!={'cuts','properties'}:
            _fault('INVALID_MIXED_TRANSACTION_ARGUMENTS')
        targets=self._validate_reduce_edit_batch(project_id,plan['cuts'],expected_revision)
        if not valid_shape(plan['properties']) or len(plan['cuts'])+len(plan['properties'])>8:
            _fault('INVALID_MIXED_TRANSACTION_ARGUMENTS')
        if any(edit['clip_id'] in targets for edit in plan['properties']):
            _fault('MIXED_TRANSACTION_CROSS_FAMILY_TARGET')

    def _preflight_mixed_transaction(self,project_id,plan,expected_revision):
        from clip_property_batch import property_batch
        self._validate_mixed_transaction(project_id,plan,expected_revision)
        cuts,project=self._preflight_reduce_edit_batch(project_id,plan['cuts'],expected_revision)
        properties=property_batch(project,project_id,plan['properties'],expected_revision)
        if not properties['ok']:_fault(properties['error']['code'])
        return {'ok':True,'kind':'mixed_transaction_preview','projectId':project_id,
                'revision':expected_revision,'stepCount':len(plan['cuts'])+len(plan['properties']),
                'cutPlan':cuts,'propertyPlan':properties,'sourceUnchanged':True},project

    def preview_mixed_transaction(self,project_id,plan,expected_revision):
        with self._lock:
            result,_=self._preflight_mixed_transaction(project_id,plan,expected_revision)
        return result

    def preview_property_batch(self,project_id,edits,expected_revision):
        from clip_property_batch import property_batch
        _id(project_id)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:_fault('REVISION_MISMATCH')
        result=property_batch(project,project_id,edits,expected_revision)
        if not result['ok']:_fault(result['error']['code'])
        return result

    def preview_reduce_edit_batch(self, project_id, edits, expected_revision):
        """Validate independent per-clip trims/removals without simulating chained edits."""
        with self._lock:
            reviewed,_=self._preflight_reduce_edit_batch(project_id,edits,expected_revision)
        return reviewed

    @staticmethod
    def _validate_reduce_edit_batch(project_id,edits,expected_revision):
        _id(project_id)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        if type(edits) is not list or not 1<=len(edits)<=MAX_REDUCE_BATCH:
            _fault('INVALID_REDUCE_BATCH_ARGUMENTS')
        targets=set()
        for i,edit in enumerate(edits,1):
            if type(edit) is not dict:_fault('INVALID_REDUCE_BATCH_ARGUMENTS')
            mode=edit.get('op')
            if mode=='trim' and set(edit)=={'op','clip_id','start_frame','end_frame_exclusive'}:
                _int(edit['start_frame'],0,MAX_SECONDS*max(FPS))
                _int(edit['end_frame_exclusive'],0,MAX_SECONDS*max(FPS))
            elif not (mode=='delete' and set(edit)=={'op','clip_id'}):
                _fault('INVALID_REDUCE_BATCH_ARGUMENTS')
            clip_id=_id(edit['clip_id'])
            if clip_id in targets:
                _fault(f'REDUCE_BATCH_ITEM_REJECTED:{i}:DUPLICATE_CLIP')
            targets.add(clip_id)
        return targets

    def _preflight_reduce_edit_batch(self,project_id,edits,expected_revision):
        # Both callers hold the store lock. Return the same snapshot as the plan.
        from edit_preflight import preview_trim,preview_delete_clip
        targets=self._validate_reduce_edit_batch(project_id,edits,expected_revision)
        summary,_,clips,project=self._read(project_id,include_project=True)
        if expected_revision!=summary['revision']:
            _fault('REVISION_MISMATCH')
        retained_ends=[clip['endFrameExclusive'] for clip in clips if clip['clipId'] not in targets]
        plans=[]; deleted=0
        for i,edit in enumerate(edits,1):
            args={'projectId':project_id,'clipId':edit['clip_id'],'expectedRevision':expected_revision}
            if edit['op']=='trim':
                result=preview_trim(project,{**args,'startFrame':edit['start_frame'],
                    'endFrameExclusive':edit['end_frame_exclusive']})
            else:
                result=preview_delete_clip(project,args)
            if not result['ok']:
                _fault(f"REDUCE_BATCH_ITEM_REJECTED:{i}:{result['error']['code']}")
            plans.append(_public_edit(result))
            if edit['op']=='trim':
                retained_ends.append(result['changes'][0]['sequenceOutFrame'])
            else:
                deleted+=1
        return {'ok':True,'kind':'reduce_edit_batch_preview','projectId':project_id,
                'revision':expected_revision,'fps':summary['fps'],'ripple':False,'plans':plans,
                'clipCountBefore':summary['clipCount'],'plannedClipCount':summary['clipCount']-deleted,
                'durationFramesBefore':summary['durationFrames'],
                'plannedDurationFrames':max(retained_ends,default=0)},project
