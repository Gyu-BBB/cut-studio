"""Operator-approved local placement of one saved 48 kHz PCM WAV window."""
import math
from uuid import uuid4

from edit_preflight import _number,snapshot_revision
from edit_split_copy import _reserved_ids
from mcp_read_store import FPS,MAX_SECONDS,REVISION,ProjectStore,ReadFault,_id,_int
from mcp_shot_assembly import MAX_CATALOG_PAGE,MAX_SOURCE_SLOTS,_inventory
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result

SAMPLE_RATE=48000
MAX_SOURCE_SAMPLES=SAMPLE_RATE*MAX_SECONDS
MAX_PLACEMENT_FRAMES=300
_PCM={'pcm_s16le','pcm_s24le','pcm_s32le','pcm_f32le','pcm_u8'}


def _source(asset,fps):
    if asset.get('type')!='audio' or asset.get('hasAudio') is not True:return None
    count=asset.get('nativeWavSamples');duration=asset.get('duration')
    metadata=asset.get('sourceMetadata')
    audio=metadata.get('audio') if type(metadata) is dict else None
    if (type(count) is not int or not 1<=count<=MAX_SOURCE_SAMPLES or not _number(duration)
        or not 0<duration<=MAX_SECONDS or abs(duration*SAMPLE_RATE-count)>.03
        or type(audio) is not list or len(audio)!=1 or type(audio[0]) is not dict):
        return None
    tags=audio[0];channels=tags.get('channels');codec=tags.get('codec')
    if type(channels) is not int or channels not in (1,2) or type(codec) is not str or codec not in _PCM:
        return None
    grid=SAMPLE_RATE//fps
    # Match the native clip/window validator for import durations rounded to
    # microseconds. Never promise a sample span that native reopen would clamp.
    usable=min(count//grid,math.floor(duration*fps+1e-6))*grid
    if usable<grid:return None
    return {'sampleRate':SAMPLE_RATE,'channels':channels,'codec':codec,'storedSamples':count,
            'addressableSamplesExclusive':usable,'samplesPerTimelineFrame':grid}


def _validate(project_id,track_id,source_slot,source_in_sample,source_out_sample_exclusive,
              destination_start_frame,expected_revision):
    _id(project_id);_id(track_id)
    _int(source_slot,1,MAX_SOURCE_SLOTS,'INVALID_PCM_PLACEMENT_ARGUMENTS')
    for offset in (source_in_sample,source_out_sample_exclusive):
        _int(offset,0,MAX_SOURCE_SAMPLES,'INVALID_PCM_PLACEMENT_ARGUMENTS')
    _int(destination_start_frame,0,MAX_SECONDS*max(FPS),'INVALID_PCM_PLACEMENT_ARGUMENTS')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')


class PcmPlacementStore(ProjectStore):
    """Saved project catalog only. No audio device, source file or output access."""

    def list_pcm_placement_sources(self,project_id,expected_revision,limit=16,offset=0):
        _id(project_id)
        _int(limit,1,MAX_CATALOG_PAGE);_int(offset,0,MAX_SOURCE_SLOTS)
        if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
            raise ReadFault('INVALID_REVISION')
        with self._lock:
            summary,_,_,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
        sources=[]
        for slot,asset in enumerate(_inventory(project),1):
            row=_source(asset,summary['fps'])
            if row is not None:sources.append({'sourceSlot':slot,**row})
        page=sources[offset:offset+limit];next_offset=offset+len(page)
        return {'schemaVersion':1,'projectId':project_id,'revision':expected_revision,'fps':summary['fps'],
                'sources':page,'eligibleSourceCount':len(sources),'filesVerified':False,
                'nextOffset':next_offset if next_offset<len(sources) else None}

    def _preflight_placement(self,project_id,track_id,source_slot,source_in_sample,source_out_sample_exclusive,
                             destination_start_frame,expected_revision):
        _validate(project_id,track_id,source_slot,source_in_sample,source_out_sample_exclusive,
                  destination_start_frame,expected_revision)
        summary,tracks,clips,project=self._read(project_id,include_project=True)
        if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
        target=next((t for t in tracks if t['trackId']==track_id),None)
        raw_tracks={t['id']:t for t in project['tracks']}
        if target is None or target['type']!='audio' or raw_tracks[track_id].get('role')=='caption':
            raise ReadFault('PCM_TARGET_NOT_AUDIO')
        if target['locked']:raise ReadFault('PCM_TARGET_LOCKED')
        if target['muted']:raise ReadFault('PCM_TARGET_MUTED')
        if any(t.get('audioSolo') is True and not t.get('muted',False) and
            t.get('role')!='caption' for t in raw_tracks.values()) and raw_tracks[track_id].get('audioSolo') is not True:
            raise ReadFault('PCM_TARGET_EXCLUDED_BY_SOLO')
        assets=_inventory(project)
        fps=summary['fps']
        asset=assets[source_slot-1] if source_slot<=len(assets) else None
        meta=_source(asset,fps) if asset is not None else None
        if meta is None:raise ReadFault('PCM_SOURCE_NOT_ELIGIBLE')
        grid=meta['samplesPerTimelineFrame']
        if not 0<=source_in_sample<source_out_sample_exclusive<=meta['addressableSamplesExclusive']:
            raise ReadFault('PCM_SOURCE_RANGE_INVALID')
        if source_in_sample%grid or source_out_sample_exclusive%grid:
            raise ReadFault('PCM_SOURCE_OFF_FRAME_GRID')
        length=(source_out_sample_exclusive-source_in_sample)//grid
        end=destination_start_frame+length
        if length>MAX_PLACEMENT_FRAMES or end>fps*MAX_SECONDS:
            raise ReadFault('PCM_DESTINATION_RANGE_LIMIT')
        if any(c['trackId']==track_id and c['startFrame']<end and c['endFrameExclusive']>destination_start_frame for c in clips):
            raise ReadFault('PCM_AUDIO_INTERVAL_OCCUPIED')
        if len(clips)>=180:raise ReadFault('PCM_CLIP_LIMIT')
        result={'ok':True,'kind':'pcm_placement_preview','projectId':project_id,'revision':expected_revision,
            'trackId':track_id,'sourceSlot':source_slot,'fps':fps,'sampleRate':SAMPLE_RATE,
            'samplesPerTimelineFrame':grid,'sourceInSample':source_in_sample,
            'sourceOutSampleExclusive':source_out_sample_exclusive,'timelineInFrame':destination_start_frame,
            'timelineOutFrameExclusive':end,'plannedDurationFrames':max(summary['durationFrames'],end),
            'plannedClipCount':len(clips)+1,'filesVerified':False,'ripple':False}
        return result,project,asset

    def preview_pcm_placement(self,project_id,track_id,source_slot,source_in_sample,source_out_sample_exclusive,
                              destination_start_frame,expected_revision):
        with self._lock:
            plan,_,_=self._preflight_placement(project_id,track_id,source_slot,source_in_sample,
                source_out_sample_exclusive,destination_start_frame,expected_revision)
        return plan


def append_preflighted_pcm(project,asset,plan,clip_id):
    """Apply only the native values derived by a trusted in-process preflight."""
    project['clips'].append({'id':clip_id,'trackId':plan['trackId'],'assetId':asset['id'],'kind':'audio',
        'start':plan['timelineInFrame']/plan['fps'],'sourceIn':plan['sourceInSample']/SAMPLE_RATE,
        'duration':(plan['sourceOutSampleExclusive']-plan['sourceInSample'])/SAMPLE_RATE})


class ApprovedPcmPlacementStore(PrivateApprovedCopyPublisher,PcmPlacementStore):
    """Immutable-source exact placement into one private new project."""

    def __init__(self,data_root,project_id,track_id,source_slot,source_in_sample,source_out_sample_exclusive,
                 destination_start_frame,expected_revision):
        args=(project_id,track_id,source_slot,source_in_sample,source_out_sample_exclusive,
              destination_start_frame,expected_revision)
        _validate(*args)
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=args
        self._used=False

    def apply_approved_pcm_placement_copy(self,project_id,track_id,source_slot,source_in_sample,source_out_sample_exclusive,
                                           destination_start_frame,expected_revision):
        args=(project_id,track_id,source_slot,source_in_sample,source_out_sample_exclusive,
              destination_start_frame,expected_revision)
        _validate(*args)
        if args!=self._approval:raise ReadFault('PCM_PLACEMENT_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            plan,project,asset=self._preflight_placement(*args)
            pid,cid=uuid4().hex,uuid4().hex
            reserved=_reserved_ids(project)
            if pid==cid or pid in reserved or cid in reserved:raise ReadFault('ID_COLLISION')
            project['id']=pid
            append_preflighted_pcm(project,asset,plan,cid)
            result,payload=_validated_result(plan|{'kind':'pcm_placement_copy','sourceProjectId':project_id,
                'sourceRevision':expected_revision,'projectId':pid,'revision':snapshot_revision(project),
                'createdClipId':cid,'project':project})
            self._publish(payload,pid,project_id,expected_revision)
            return {key:value for key,value in result.items() if key!='project'}
