#!/usr/bin/env python3
"""Cut Studio local stdio MCP: read-only by default."""
import argparse
import json
import logging
import re

import sys
from typing import Annotated, Literal
from typing_extensions import NotRequired, TypedDict

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import TextContent, ToolAnnotations
from mcp.server.mcpserver.utilities.types import Image
from pydantic import BeforeValidator, ConfigDict, Field, TypeAdapter, ValidationError

from mcp_caption_style import COLOR_PATTERN as CAPTION_COLOR_PATTERN
from mcp_pcm_placement import MAX_SOURCE_SAMPLES
from mcp_shot_assembly import MAX_CATALOG_PAGE, MAX_SHOTS, MAX_SOURCE_SLOTS
from mcp_analysis_window import AnalysisWindow, MAX_ANALYSIS_ROWS
from mcp_frame_source_address import MAX_FRAMES
from graphic_blend import MODES as LAYER_BLEND_MODES
from title_color_edit import TITLE_COLOR_PATTERN
from title_typography import FONTS as BUILTIN_TITLE_FONTS
from title_size_edit import FONT_SIZE_MIN, FONT_SIZE_MAX
from audio_fade_edit import MAX_FADE_FRAMES
from dissolve_edit import MAX_DISSOLVE_FRAMES, MATCH_MCP_MAX_FRAMES, MATCH_OFFSET_PERCENT
from clip_property_batch import MAX_PROPERTY_STEPS
from clip_position_edit import POSITION_PERCENT_MIN, POSITION_PERCENT_MAX
from clip_rotation_edit import ROTATION_MIN, ROTATION_MAX
from clip_scale_edit import SCALE_PERCENT_MIN, SCALE_PERCENT_MAX
from clip_brightness_edit import BRIGHTNESS_PERCENT_MIN, BRIGHTNESS_PERCENT_MAX
from clip_opacity_edit import OPACITY_PERCENT_MIN, OPACITY_PERCENT_MAX
from clip_volume_edit import VOLUME_PERCENT_MIN, VOLUME_PERCENT_MAX
from track_gain_edit import MIN_GAIN_TENTHS, MAX_GAIN_TENTHS
from mcp_capability_report import CapabilityReport, capability_report
from mcp_feature_routing import FeatureRoutingList,FeatureRoutingResult,feature_index,feature_route
from transition_catalog import TransitionCatalog, transition_catalog
from mcp_shortcut_route import ShortcutRouteArguments,ShortcutRouteResult,KeyEvent,KeyContext,preview_native_shortcut_route as preview_native_route
from mcp_dirty_guard import DirtyGuardArguments,DirtyGuardResult,Events as DirtyEvents,preview_dirty_guard
from mcp_shortcut_profile import ShortcutArguments,ShortcutResult,ProfileInput,Action as ShortcutAction,ProposedKey,inspect_shortcut_profile
from mcp_workspace_topology import TopologyArguments,Topology,Language as TopologyLanguage,inspect_workspace_topology
from mcp_4k_output_plan import OutputPlanArguments as Output4kArguments,OutputPlan as Output4kPlan,Scope as Output4kScope,Rate as Output4kRate
from mcp_workspace_plan import (WorkspacePlanArguments,WorkspacePlan,WorkspacePreferences,Preset as WorkspacePreset,
    Geometry as WorkspaceGeometry,workspace_plan)
from mcp_workspace_panel import ResizeArguments,ResizeResult,Preset as WorkspaceResizePreset,Panel as WorkspacePanel,Dimension as WorkspaceDimension,Delta as WorkspaceDelta,inspect_workspace_resize
from mcp_brush_pressure import BrushArguments as BrushPressureArguments,BrushResult as BrushPressureResult,Number as BrushPressureNumber
from mcp_command_catalog import (CommandSearchArguments,CommandSearchResult,Language as CommandLanguage,
    Query as CommandQuery,Controls as CommandControls,search_native_commands as native_command_search)
from mcp_locale_catalog import LocaleArguments,LocaleCatalog,Language as LocaleLanguage,get_native_locale as native_locale
from mcp_effect_browser import (EffectBrowserArguments,EffectBrowserResult,Favorites as EffectFavorites,
    search_native_effects as native_effect_search)
from mcp_read_store import MAX_SPLIT_BATCH, MAX_TRIM_BATCH, MAX_REDUCE_BATCH, ProjectStore, ReadFault

ProjectId=Annotated[str,Field(min_length=1,max_length=64,pattern=r'^[A-Za-z0-9_-]{1,64}$',strict=True)]
Revision=Annotated[str,Field(min_length=71,max_length=71,pattern=r'^sha256:[a-f0-9]{64}$',strict=True)]
ListLimit=Annotated[int,Field(ge=1,le=25,strict=True)]
ClipLimit=Annotated[int,Field(ge=1,le=100,strict=True)]
ClipOffset=Annotated[int,Field(ge=0,le=180,strict=True)]
Frame=Annotated[int,Field(ge=0,le=108000,strict=True)]
SignedFrame=Annotated[int,Field(ge=-108000,le=108000,strict=True)]

class ProjectSummary(TypedDict):
    projectId: str
    revision: str
    width: int
    height: int
    fps: int
    durationFrames: int
    trackCount: int
    clipCount: int
    videoClipCount: int
    audioClipCount: int
    imageClipCount: int
    textClipCount: int

class ProjectPage(TypedDict):
    schemaVersion: Literal[1]
    items: list[ProjectSummary]
    nextAfterProjectId: str | None
    skippedInvalid: int

class TimelineRange(TypedDict):
    startFrame: int
    endFrameExclusive: int

class Track(TypedDict):
    trackId: str
    type: Literal['audio','visual']
    muted: bool
    locked: bool

class TrackState(Track):
    isCaption: bool
    audioSolo: bool
    audioGainDb: float
    syncRipple: bool
    visualLayerEnabled: bool
    audioMixEnabled: bool


PositiveFrame=Annotated[int,Field(ge=1,le=108000,strict=True)]


class CaptionDiagnosticsArguments(TypedDict):
    project_id: ProjectId
    start_frame: Frame
    end_frame_exclusive: Frame
    expected_revision: Revision


CaptionWarning=Literal['NO_NONBLANK_CUES','BLANK_CUES_EXCLUDED','MUTED_CUES_INCLUDED_IN_SRT',
                       'WINDOW_CROSSES_CUES','OVERLAPPING_CUES']


class CaptionDiagnostics(TypedDict):
    schemaVersion: Literal[1]
    projectId: str
    revision: str
    fps: int
    range: TimelineRange
    captionTrackCount: int
    cueCount: int
    nonblankCueCount: int
    mutedNonblankCueCount: int
    windowCrossingCueCount: int
    overlappingCuePairCount: int
    warningCodes: list[CaptionWarning]


FrameSamples=Annotated[list[Frame],Field(min_length=1,max_length=MAX_FRAMES,strict=True)]


class MulticamFixedAudioArguments(TypedDict):
    project_id: ProjectId
    group_id: ProjectId
    audio_clip_id: ProjectId
    expected_revision: Revision


class ApprovedMulticamFixedAudio(TypedDict):
    kind: Literal['approved_multicam_fixed_audio']
    fps: int
    groupStartFrame: int
    groupEndFrameExclusive: int
    cutCount: int
    sourceInFrame: int
    sourceOutFrameExclusive: int
    sourceKind: Literal['video_audio','audio_asset']
    basis: Literal['saved_native_topology']
    pictureAudioMuted: Literal[True]
    mediaChecked: Literal[False]


class MulticamInsertAngle(TypedDict):
    assetId: ProjectId
    offsetFrame: Frame


class MulticamInsertSwitch(TypedDict):
    frame: Frame
    angle: Annotated[int,Field(ge=1,le=2,strict=True)]


class MulticamInsertPlan(TypedDict):
    startFrame: Frame
    durationFrames: Annotated[int,Field(ge=2,le=120,strict=True)]
    angles: Annotated[list[MulticamInsertAngle],Field(min_length=2,max_length=2)]
    switches: Annotated[list[MulticamInsertSwitch],Field(min_length=2,max_length=3)]


class MulticamInsertArguments(TypedDict):
    project_id: ProjectId
    track_id: ProjectId
    plan: MulticamInsertPlan
    expected_revision: Revision


class MulticamInsertCut(TypedDict):
    angle: int
    startFrame: int
    endFrameExclusive: int
    sourceInFrame: int
    sourceOutFrameExclusive: int


class MulticamInsertPreview(TypedDict):
    ok: Literal[True]
    kind: Literal['multicam_insert_preview']
    projectId: ProjectId
    revision: Revision
    trackId: ProjectId
    fps: int
    startFrame: int
    endFrameExclusive: int
    audioRouting: Literal['follow_selected_angle']
    cuts: list[MulticamInsertCut]


class MulticamInsertCopy(MulticamInsertPreview):
    kind: Literal['multicam_insert_copy']
    sourceProjectId: ProjectId
    sourceRevision: Revision
    groupId: ProjectId
    createdClipIds: list[ProjectId]


MulticamAngleIndex = Annotated[int,Field(ge=1,le=4,strict=True)]


class MulticamAngleArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    angle: MulticamAngleIndex
    expected_revision: Revision


class MulticamAnglePreview(TypedDict):
    ok: Literal[True]
    kind: Literal['multicam_angle_preview']
    projectId: ProjectId
    revision: Revision
    clipId: ProjectId
    trackId: ProjectId
    fps: int
    previousAngle: int
    newAngle: int
    startFrame: int
    endFrameExclusive: int
    sourceInFrame: int
    targetSourceInFrame: int
    targetSourceOutFrameExclusive: int


class MulticamAngleCopy(MulticamAnglePreview):
    kind: Literal['multicam_angle_copy']
    sourceProjectId: ProjectId
    sourceRevision: Revision


class ApprovedNativeHdrProof(TypedDict):
    kind: Literal['approved_native_hdr_proof']
    width: Literal[1280]
    height: Literal[720]
    fps: Literal[30]
    frameCount: int
    sourceProfile: Literal['BT.2020 PQ HDR10 Main10']
    copyProfile: Literal['Rec.709 SDR 8-bit']
    masteringPeakNits: int
    maxContentNits: int
    maxAverageNits: int
    referencePeakNits: int
    hasAudio: bool
    nativeCopyByteMatch: Literal[True]


class ApprovedIccProof(TypedDict):
    kind: Literal['approved_still_icc_proof']
    sourceProfile: Literal['Display P3','sRGB']
    destinationProfile: Literal['sRGB']
    width: int
    height: int
    bitDepth: Literal[8]
    nativeIntent: Literal['identity','relative_colorimetric']
    proofSha256: str


class ApprovedMulticamTimecodeSync(TypedDict):
    kind: Literal['approved_multicam_timecode_sync']
    fps: int
    offsetFrames: list[int]
    sourceEndFrames: list[int]
    commonStartFrame: int
    sharedFrames: int


class ApprovedMulticamAudioSyncArguments(TypedDict):
    project_id: ProjectId
    expected_revision: Revision


class ApprovedMulticamAudioSync(TypedDict):
    kind: Literal['approved_multicam_audio_sync']
    fps: int
    offsetFrames: list[int]
    confidence: float


class ApprovedMulticamAlignmentArguments(TypedDict):
    project_id: ProjectId
    group_id: ProjectId
    expected_revision: Revision


class MulticamAlignmentAngle(TypedDict):
    angle: int
    offsetFrame: int
    sourceFrameLimit: int


class MulticamAlignmentCut(TypedDict):
    angle: int
    startFrame: int
    endFrameExclusive: int
    sourceInFrame: int
    sourceOutFrameExclusive: int


class ApprovedMulticamAlignment(TypedDict):
    kind: Literal['approved_multicam_alignment']
    fps: int
    groupStartFrame: int
    groupEndFrameExclusive: int
    sharedCapacityFrames: int
    angles: list[MulticamAlignmentAngle]
    cuts: list[MulticamAlignmentCut]
    basis: Literal['saved_native_multicam_offsets']


class ApprovedRgbParade(TypedDict):
    kind: Literal['approved_frame_rgb_parade']
    timelineFrame: int
    fps: Literal[30]
    sampleWidth: Literal[180]
    sampleHeight: Literal[100]
    columnsPerChannel: Literal[58]
    levelCount: Literal[64]
    redColumns: list[list[tuple[int,int]]]
    greenColumns: list[list[tuple[int,int]]]
    blueColumns: list[list[tuple[int,int]]]
    basis: Literal['native_opaque_sdr_composite_8bit']


class ApprovedLumaWaveform(TypedDict):
    kind: Literal['approved_frame_luma_waveform']
    timelineFrame: int
    fps: Literal[30]
    sampleWidth: Literal[180]
    sampleHeight: Literal[100]
    levelCount: Literal[64]
    p1Percent: int
    p99Percent: int
    waveformColumns: list[list[tuple[int,int]]]
    basis: Literal['native_opaque_sdr_composite_rec709_display']


class ApprovedHistogramArguments(TypedDict):
    project_id: ProjectId
    timeline_frame: Frame
    expected_revision: Revision


class ApprovedHistogram(TypedDict):
    kind: Literal['approved_frame_rgb_histogram']
    timelineFrame: int
    fps: Literal[30]
    sampleWidth: Literal[180]
    sampleHeight: Literal[100]
    dominantRGB: list[int]
    rgbCounts: list[list[int]]
    basis: Literal['native_opaque_sdr_composite_8bit']


class ApprovedWaveformArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    start_frame: Frame
    end_frame_exclusive: Frame
    expected_revision: Revision


class ApprovedWaveform(TypedDict):
    kind: Literal['approved_clip_waveform']
    startFrame: int
    endFrameExclusive: int
    fps: int
    sourceStartSeconds: float
    durationSeconds: float
    binStepSeconds: float
    peaks: list[tuple[int,int]]
    basis: Literal['native_source_audio_envelope']


class ApprovedThumbnailArguments(TypedDict):
    project_id: ProjectId
    track_id: ProjectId
    timeline_frame: Frame
    expected_revision: Revision


AnalysisLimit=Annotated[int,Field(ge=1,le=MAX_ANALYSIS_ROWS,strict=True)]


class AnalysisWindowArguments(TypedDict):
    project_id: ProjectId
    start_frame: Frame
    end_frame_exclusive: Frame
    expected_revision: Revision
    limit: NotRequired[AnalysisLimit]
    offset: NotRequired[ClipOffset]


class FrameSourceAddressArguments(TypedDict):
    project_id: ProjectId
    track_id: ProjectId
    frames: FrameSamples
    expected_revision: Revision


class FrameSample(TypedDict):
    timelineFrame: int
    state: Literal['gap','muted','overlap','not_video','unsupported_clip','source_metadata_unavailable',
                   'source_metadata_out_of_range','source_frame']
    clipId: NotRequired[str]
    sourceFrame: NotRequired[int]


class FrameSourceAddress(TypedDict):
    schemaVersion: Literal[1]
    projectId: str
    revision: str
    fps: int
    trackId: str
    basis: Literal['saved_source_metadata']
    mediaOpened: Literal[False]
    frames: list[FrameSample]


class TrackGapsArguments(TypedDict):
    project_id: ProjectId
    track_id: ProjectId
    start_frame: Frame
    end_frame_exclusive: Frame
    min_gap_frames: PositiveFrame
    expected_revision: Revision


class TrackGap(TypedDict):
    startFrame: int
    endFrameExclusive: int
    durationFrames: int


class TrackGaps(TypedDict):
    schemaVersion: Literal[1]
    projectId: str
    revision: str
    fps: int
    trackId: str
    trackLocked: bool
    range: TimelineRange
    timelineDurationFrames: int
    gaps: list[TrackGap]
    totalMatchingGapCount: int
    truncated: bool


class TrackStates(TypedDict):
    schemaVersion: Literal[1]
    projectId: str
    revision: str
    audioSoloActive: bool
    tracks: list[TrackState]


class Clip(TypedDict):
    clipId: str
    trackId: str
    kind: Literal['video','audio','image','text']
    startFrame: int
    endFrameExclusive: int
    durationFrames: int
    sourceInFrame: int

class Timeline(TypedDict):
    schemaVersion: Literal[1]
    projectId: str
    revision: str
    fps: int
    width: int
    height: int
    durationFrames: int
    range: TimelineRange
    tracks: list[Track]
    clips: list[Clip]
    totalClipsInRange: int
    nextOffset: int | None

class SavedExportRange(TypedDict):
    startFrame: int | None
    endFrameExclusive: int | None
    status: Literal['unset','incomplete','invalid','ready']


def _strict_integer_rate(value):
    if type(value) is not int:raise ValueError('Expected an integer native speed')
    return value


class ApprovedSpeedSetting(TypedDict):
    __pydantic_config__=ConfigDict(extra='forbid')
    mode: Literal['speed']
    rate_percent: Annotated[Literal[50,75,125,150,200],BeforeValidator(_strict_integer_rate)]


class ApprovedFreezeSetting(TypedDict):
    __pydantic_config__=ConfigDict(extra='forbid')
    mode: Literal['freeze']
    timeline_frame: Frame


VideoRetimeSetting=Annotated[ApprovedSpeedSetting|ApprovedFreezeSetting,Field(discriminator='mode')]


class VideoRetimeArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    setting: VideoRetimeSetting
    expected_revision: Revision


class VideoRetimeFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    fps: int
    clipId: str
    trackId: str
    mode: Literal['speed','freeze']
    ratePercent: int|None
    freezeTimelineFrame: int|None
    freezeSourceFrame: int|None
    timelineInFrame: int
    timelineOutFrameExclusive: int
    sourceInFrame: int
    readInFrame: int
    readOutFrameExclusive: int
    audioPolicy: Literal['silent','native_tempo']
    filesVerified: Literal[False]


class VideoRetimePreview(VideoRetimeFields):
    kind: Literal['video_clip_retime_preview']


class VideoRetimeCopy(VideoRetimeFields):
    kind: Literal['video_clip_retime_copy']
    sourceProjectId: str
    sourceRevision: str


TrackInsertType = Literal['visual','audio']


class TrackInsertArguments(TypedDict):
    project_id: ProjectId
    track_type: TrackInsertType
    expected_revision: Revision


class TrackInsertFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    trackType: TrackInsertType
    insertIndex: int
    trackOrdinal: int
    trackCountBefore: int
    trackCountAfter: int
    sourceUnchanged: Literal[True]


class TrackInsertPreview(TrackInsertFields):
    kind: Literal['track_insert_preview']


class TrackInsertCopy(TrackInsertFields):
    kind: Literal['track_insert_copy']
    sourceProjectId: str
    sourceRevision: str
    trackId: str


SyncRippleTrackIds=Annotated[list[ProjectId],Field(min_length=1,max_length=3)]


class SyncRippleTrimArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    end_frame_exclusive: Frame
    sync_track_ids: SyncRippleTrackIds
    expected_revision: Revision


class RippleTrimArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    end_frame_exclusive: Frame
    expected_revision: Revision


class RippleDeleteArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    expected_revision: Revision


class RippleDeleteShift(TypedDict):
    clipId: str
    fromFrame: int
    toFrame: int
    endFrameExclusive: int
    sourceInFrame: int
    sourceOutFrameExclusive: int


class RippleTrimFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    fps: int
    startFrame: int
    previousEndFrameExclusive: int
    targetEndFrameExclusive: int
    sourceInFrame: int
    sourceOutFrameExclusive: int
    shiftByFrames: int
    shifted: list[RippleDeleteShift]
    sourceUnchanged: Literal[True]


class RippleTrimPreview(RippleTrimFields):
    kind: Literal['ripple_trim_preview']


class RippleTrimCopy(RippleTrimFields):
    kind: Literal['ripple_trim_copy']
    sourceProjectId: str
    sourceRevision: str


class SyncRippleShift(RippleDeleteShift):
    trackId: str


class SyncRippleTrimFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    fps: int
    startFrame: int
    previousEndFrameExclusive: int
    targetEndFrameExclusive: int
    sourceInFrame: int
    sourceOutFrameExclusive: int
    shiftByFrames: int
    shifted: list[SyncRippleShift]
    syncTrackIds: list[str]
    sourceUnchanged: Literal[True]


class SyncRippleTrimPreview(SyncRippleTrimFields):
    kind: Literal['sync_ripple_trim_preview']


class SyncRippleTrimCopy(SyncRippleTrimFields):
    kind: Literal['sync_ripple_trim_copy']
    sourceProjectId: str
    sourceRevision: str


class RippleDeleteFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    fps: int
    removeStartFrame: int
    removeEndFrameExclusive: int
    shiftByFrames: int
    shifted: list[RippleDeleteShift]
    sourceUnchanged: Literal[True]


class RippleDeletePreview(RippleDeleteFields):
    kind: Literal['ripple_delete_preview']


class RippleDeleteCopy(RippleDeleteFields):
    kind: Literal['ripple_delete_copy']
    sourceProjectId: str
    sourceRevision: str


class CrossTrackMoveArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    source_track_id: ProjectId
    target_track_id: ProjectId
    target_start_frame: Frame
    expected_revision: Revision


class CrossTrackMoveFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    sourceTrackId: str
    targetTrackId: str
    fps: int
    clipKind: Literal['audio','video']
    previousStartFrame: int
    targetStartFrame: int
    targetEndFrameExclusive: int
    sourceInFrame: int
    sourceOutFrameExclusive: int
    ripple: Literal[False]
    sourceUnchanged: Literal[True]


class CrossTrackMovePreview(CrossTrackMoveFields):
    kind: Literal['cross_track_move_preview']


class CrossTrackMoveCopy(CrossTrackMoveFields):
    kind: Literal['cross_track_move_copy']
    sourceProjectId: str
    sourceRevision: str


TrackOrderDirection = Literal['up','down']


class TrackOrderArguments(TypedDict):
    project_id: ProjectId
    track_id: ProjectId
    neighbor_id: ProjectId
    direction: TrackOrderDirection
    expected_revision: Revision


class TrackOrderFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    trackId: str
    neighborId: str
    trackType: TrackInsertType
    direction: TrackOrderDirection
    fromIndex: int
    toIndex: int
    trackCount: int
    sourceUnchanged: Literal[True]


class TrackOrderPreview(TrackOrderFields):
    kind: Literal['track_order_preview']


class TrackOrderCopy(TrackOrderFields):
    kind: Literal['track_order_copy']
    sourceProjectId: str
    sourceRevision: str


AudioCrossfadeFrameCount=Annotated[int,Field(ge=1,le=7200,strict=True)]


class AudioCrossfadeArguments(TypedDict):
    project_id: ProjectId
    left_clip_id: ProjectId
    right_clip_id: ProjectId
    track_id: ProjectId
    overlap_frames: AudioCrossfadeFrameCount
    curve: Literal['gain','power']
    expected_revision: Revision


class AudioCrossfadeFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    fps: int
    clipId: str
    leftClipId: str
    trackId: str
    curve: Literal['gain','power']
    overlapFrames: int
    timelineInFrame: int
    timelineOutFrameExclusive: int
    sampleRate: Literal[48000]
    timelineInSample: int
    timelineOutSampleExclusive: int
    filesVerified: Literal[False]


class AudioCrossfadePreview(AudioCrossfadeFields):
    kind: Literal['audio_crossfade_preview']


class AudioCrossfadeCopy(AudioCrossfadeFields):
    kind: Literal['audio_crossfade_copy']
    sourceProjectId: str
    sourceRevision: str


class ClipDehumSetting(TypedDict):
    __pydantic_config__ = ConfigDict(extra='forbid')
    enabled: Annotated[bool,Field(strict=True)]
    frequency: Annotated[int,Field(ge=50,le=60,strict=True,json_schema_extra={'enum':[50,60]})]


class ClipDeesserSetting(TypedDict):
    __pydantic_config__ = ConfigDict(extra='forbid')
    enabled: Annotated[bool,Field(strict=True)]
    frequency: Annotated[float,Field(ge=4500,le=9500,strict=True,allow_inf_nan=False)]
    threshold: Annotated[float,Field(ge=-36,le=-8,strict=True,allow_inf_nan=False)]
    depth: Annotated[float,Field(ge=1,le=15,strict=True,allow_inf_nan=False)]


class ClipDialogueCleanupSetting(TypedDict):
    __pydantic_config__ = ConfigDict(extra='forbid')
    dehum: ClipDehumSetting
    deesser: ClipDeesserSetting


class ClipDialogueCleanupArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    setting: ClipDialogueCleanupSetting
    expected_revision: Revision


class ClipDialogueCleanupFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    savedDialogueCleanup: ClipDialogueCleanupSetting
    plannedDialogueCleanup: ClipDialogueCleanupSetting
    filesVerified: Literal[False]


class ClipDialogueCleanupPreview(ClipDialogueCleanupFields):
    kind: Literal['clip_dialogue_cleanup_preview']


class ClipDialogueCleanupCopy(ClipDialogueCleanupFields):
    kind: Literal['clip_dialogue_cleanup_copy']
    sourceProjectId: str
    sourceRevision: str


class ClipNoiseReductionSetting(TypedDict):
    __pydantic_config__ = ConfigDict(extra='forbid')
    enabled: Annotated[bool,Field(strict=True)]
    threshold: Annotated[float,Field(ge=-55,le=-20,strict=True,allow_inf_nan=False)]
    depth: Annotated[float,Field(ge=3,le=24,strict=True,allow_inf_nan=False)]


class ClipNoiseReductionArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    setting: ClipNoiseReductionSetting
    expected_revision: Revision


class ClipNoiseReductionFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    savedNoiseReduction: ClipNoiseReductionSetting
    plannedNoiseReduction: ClipNoiseReductionSetting
    filesVerified: Literal[False]


class ClipNoiseReductionPreview(ClipNoiseReductionFields):
    kind: Literal['clip_noise_reduction_preview']


class ClipNoiseReductionCopy(ClipNoiseReductionFields):
    kind: Literal['clip_noise_reduction_copy']
    sourceProjectId: str
    sourceRevision: str


class ClipLimiterSetting(TypedDict):
    __pydantic_config__ = ConfigDict(extra='forbid')
    enabled: Annotated[bool,Field(strict=True)]
    ceiling: Annotated[float,Field(ge=-18,le=0,strict=True,allow_inf_nan=False)]


class ClipLimiterArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    setting: ClipLimiterSetting
    expected_revision: Revision


class ClipLimiterFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    savedLimiter: ClipLimiterSetting
    plannedLimiter: ClipLimiterSetting
    filesVerified: Literal[False]


class ClipLimiterPreview(ClipLimiterFields):
    kind: Literal['clip_limiter_preview']


class ClipLimiterCopy(ClipLimiterFields):
    kind: Literal['clip_limiter_copy']
    sourceProjectId: str
    sourceRevision: str


class ClipCompressorSetting(TypedDict):
    __pydantic_config__ = ConfigDict(extra='forbid')
    enabled: Annotated[bool,Field(strict=True)]
    threshold: Annotated[float,Field(ge=-48,le=0,strict=True,allow_inf_nan=False)]
    ratio: Annotated[float,Field(ge=1,le=20,strict=True,allow_inf_nan=False)]
    attack: Annotated[float,Field(ge=1,le=100,strict=True,allow_inf_nan=False)]
    release: Annotated[float,Field(ge=20,le=1000,strict=True,allow_inf_nan=False)]


class ClipCompressorArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    setting: ClipCompressorSetting
    expected_revision: Revision


class ClipCompressorFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    savedCompressor: ClipCompressorSetting
    plannedCompressor: ClipCompressorSetting
    filesVerified: Literal[False]


class ClipCompressorPreview(ClipCompressorFields):
    kind: Literal['clip_compressor_preview']


class ClipCompressorCopy(ClipCompressorFields):
    kind: Literal['clip_compressor_copy']
    sourceProjectId: str
    sourceRevision: str


class ClipAudioEqBand(TypedDict):
    __pydantic_config__ = ConfigDict(extra='forbid')
    frequency: Annotated[float,Field(ge=30,le=16000,strict=True,allow_inf_nan=False)]
    q: Annotated[float,Field(ge=.2,le=10,strict=True,allow_inf_nan=False)]
    gain: Annotated[float,Field(ge=-18,le=18,strict=True,allow_inf_nan=False)]


class ClipAudioEqSetting(TypedDict):
    __pydantic_config__ = ConfigDict(extra='forbid')
    enabled: Annotated[bool,Field(strict=True)]
    bands: Annotated[list[ClipAudioEqBand],Field(min_length=3,max_length=3)]


class ClipAudioEqArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    setting: ClipAudioEqSetting
    expected_revision: Revision


class ClipAudioEqFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    savedEq: ClipAudioEqSetting
    plannedEq: ClipAudioEqSetting
    filesVerified: Literal[False]


class ClipAudioEqPreview(ClipAudioEqFields):
    kind: Literal['clip_audio_eq_preview']


class ClipAudioEqCopy(ClipAudioEqFields):
    kind: Literal['clip_audio_eq_copy']
    sourceProjectId: str
    sourceRevision: str


class ExportRangeMarksArguments(TypedDict):
    project_id: ProjectId
    start_frame: Frame
    end_frame_exclusive: Frame
    expected_revision: Revision


class ExportRangeMarksFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    fps: int
    programDurationFrames: int
    previousRange: SavedExportRange
    targetRange: SavedExportRange
    sourceUnchanged: Literal[True]


class ExportRangeMarksPreview(ExportRangeMarksFields):
    kind: Literal['export_range_marks_preview']


class ExportRangeMarksCopy(ExportRangeMarksFields):
    kind: Literal['export_range_marks_copy']
    sourceProjectId: str
    sourceRevision: str


class TimelineGuides(TypedDict):
    schemaVersion: Literal[1]
    projectId: str
    revision: str
    fps: int
    durationFrames: int
    markerFrames: list[int]
    exportRange: SavedExportRange


class TimelineGuidesArguments(TypedDict):
    project_id: ProjectId
    expected_revision: Revision


class ApprovedFrameBinReadinessArguments(TypedDict):
    project_id:ProjectId
    timeline_frame:Frame
    expected_revision:Revision


class ApprovedFrameBinReadiness(TypedDict):
    kind:Literal['approved_frame_bin_graph_readiness']
    width:Literal[1280]
    height:Literal[720]
    fps:Literal[24,25,30,50,60]
    frame:Frame
    activeLayerCount:Annotated[int,Field(ge=1,le=2,strict=True)]
    activeSourceCount:Annotated[int,Field(ge=1,le=2,strict=True)]
    graphPlanAccepted:Literal[True]
    copyOnly:Literal[True]
    readyForNativeValidation:Literal[True]
    registryRead:Literal[False]
    sourcePixelsRead:Literal[False]
    nativePreviewExecuted:Literal[False]
    captureAuthorized:Literal[False]
    projectWritten:Literal[False]


class ApprovedProjectNoteLink(TypedDict):
    ordinal:Annotated[int,Field(ge=1,le=50,strict=True)]
    frame:Frame
    afterLastClipEnd:bool


class ApprovedProjectNoteLinks(TypedDict):
    kind:Literal['approved_project_note_links']
    fps:Literal[24,25,30,50,60]
    lastClipEndFrameExclusive:Frame
    noteCount:Annotated[int,Field(ge=0,le=50,strict=True)]
    links:Annotated[list[ApprovedProjectNoteLink],Field(max_length=50)]
    noteTextReturned:Literal[False]
    mediaRead:Literal[False]
    projectWritten:Literal[False]


class SourceStatus(TypedDict):
    schemaVersion: Literal[1]
    projectId: str
    revision: str
    referencedOriginalCount: int
    availableOriginalCount: int
    unavailableOriginalCount: int
    mediaClipCount: int
    availableMediaClipCount: int
    unavailableMediaClipCount: int


class ClipDetails(TypedDict):
    schemaVersion: Literal[1]
    projectId: str
    revision: str
    fps: int
    clip: Clip
    track: Track
    priorClipEndFrameExclusive: int | None
    nextClipStartFrame: int | None
    overlappingClipsOnTrack: int

class PreviewRow(TypedDict):
    role: Literal['original','left','right']
    clipId: str | None
    kind: Literal['video','audio']
    trackId: str
    sequenceInFrame: int
    sequenceOutFrame: int
    sourceInFrame: int
    sourceOutFrame: int

class SplitPreview(TypedDict):
    ok: Literal[True]
    kind: Literal['split_preview']
    projectId: str
    revision: str
    clipId: str
    atFrame: int
    fps: int
    before: PreviewRow
    changes: list[PreviewRow]

class SplitCopyApprovalPreview(TypedDict):
    ok: Literal[True]
    kind: Literal['split_copy_approval_preview']
    projectId: str
    revision: str
    clipId: str
    atFrame: int
    fps: int
    before: PreviewRow
    changes: list[PreviewRow]
    operatorApprovalRequired: Literal[True]
    approvalGranted: Literal[False]
    destination: Literal['new_project_only']
    overwriteAllowed: Literal[False]
    sourceMutationAllowed: Literal[False]
    createdProject: Literal[False]


class SplitCopy(TypedDict):
    ok: Literal[True]
    kind: Literal['split_copy']
    sourceProjectId: str
    sourceRevision: str
    projectId: str
    revision: str
    clipId: str
    atFrame: int
    fps: int
    before: PreviewRow
    changes: list[PreviewRow]


class ApprovedCopyArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    at_frame: Frame
    expected_revision: Revision


RenderPreset=Literal['mp4','prores422']


class RangePlanArguments(TypedDict):
    project_id: ProjectId
    start_frame: Frame
    end_frame_exclusive: Frame
    preset: RenderPreset
    expected_revision: Revision


class RangeDuration(TypedDict):
    numerator: int
    denominator: int


class RangeCompatibilityArguments(TypedDict):
    project_id: ProjectId
    start_frame: Frame
    end_frame_exclusive: Frame
    expected_revision: Revision


RangeCompatibilityReason=Literal['EMPTY_RANGE','SAVED_SOURCE_REFERENCE_MISSING','SOURCE_WINDOW_INVALID',
                                'UNSUPPORTED_CLIP_FEATURE','UNSUPPORTED_TRANSITION_LAYOUT',
                                'INVALID_SAVED_LAYOUT','OUTSIDE_VALIDATED_FORMATS']


class RangeFormatCompatibility(TypedDict):
    format: Literal['mp4','prores422','hevc','prores4444Alpha']
    status: Literal['metadata_match','blocked','not_checked']
    reason: RangeCompatibilityReason|None


class RangeCompatibility(TypedDict):
    schemaVersion: Literal[1]
    kind: Literal['range_export_compatibility']
    projectId: str
    revision: str
    fps: int
    range: TimelineRange
    formats: list[RangeFormatCompatibility]
    sourceFilesChecked: Literal[False]
    codecAvailabilityChecked: Literal[False]
    createdJob: Literal[False]


class PlannedRange(TypedDict):
    startFrame: int
    endFrameExclusive: int
    frameCount: int
    duration: RangeDuration


class PlannedOutput(TypedDict):
    preset: RenderPreset
    extension: Literal['.mp4','.mov']
    mimeType: Literal['video/mp4','video/quicktime']
    videoCodec: Literal['h264','prores422']
    audioCodec: Literal['aac','pcm_s24le']
    width: int
    height: int
    fps: int
    hasAlpha: Literal[False]


class RangePlan(TypedDict):
    ok: Literal[True]
    kind: Literal['range_render_plan']
    schemaVersion: Literal[1]
    projectId: str
    revision: str
    range: PlannedRange
    output: PlannedOutput
    potentialClipCount: int
    potentialVisualClipCount: int
    potentialAudioClipCount: int
    readiness: Literal['metadata_only']
    createdJob: Literal[False]


class ApprovedRenderArguments(TypedDict):
    project_id: ProjectId
    start_frame: Frame
    end_frame_exclusive: Frame
    expected_revision: Revision
    preset: Literal['mp4']


class ApprovedRenderOutput(TypedDict):
    ok: Literal[True]
    kind: Literal['approved_range_render']
    projectId: str
    revision: str
    range: PlannedRange
    outputId: str
    output: PlannedOutput
    sizeBytes: int


class RenderPublicationReceipt(TypedDict):
    outputId: str
    sizeBytes: int


class ApprovedRenderStatus(TypedDict):
    ok: Literal[True]
    kind: Literal['approved_range_render_status']
    projectId: str
    revision: str
    startFrame: int
    endFrameExclusive: int
    preset: Literal['mp4']
    state: Literal['not_consumed','consumed_without_receipt','published']
    receipt: RenderPublicationReceipt|None


RenderJobId=Annotated[str,Field(min_length=32,max_length=32,pattern=r'^[a-f0-9]{32}$',strict=True)]


RenderJobPreset=Literal['mp4','wavPcm24','framePng','prores422','prores4444Alpha','mp4Hd1080']


class ApprovedRenderJobStart(TypedDict):
    project_id: ProjectId
    start_frame: Frame
    end_frame_exclusive: Frame
    expected_revision: Revision
    preset: RenderJobPreset


class ApprovedRenderJobArguments(ApprovedRenderJobStart):
    job_id: RenderJobId


class ApprovedRenderJob(TypedDict):
    ok: Literal[True]
    kind: Literal['approved_range_render_job']
    projectId: str
    revision: str
    startFrame: int
    endFrameExclusive: int
    preset: RenderJobPreset
    jobId: str
    state: Literal['queued','staging','encoding','verifying','published','cancelling','cancelled','failed']
    percent: int|None
    failureCode: str|None
    receipt: RenderPublicationReceipt|None
    loudnessTargetLUFS: NotRequired[int]
    maximumTruePeakDBTP: NotRequired[int]


class TrimArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    start_frame: Frame
    end_frame_exclusive: Frame
    expected_revision: Revision


class TrimRow(TypedDict):
    role: Literal['original','retained']
    clipId: str
    kind: Literal['video','audio']
    trackId: str
    sequenceInFrame: int
    sequenceOutFrame: int
    sourceInFrame: int
    sourceOutFrame: int


class TrimPreview(TypedDict):
    ok: Literal[True]
    kind: Literal['trim_preview']
    projectId: str
    revision: str
    clipId: str
    fps: int
    ripple: Literal[False]
    before: TrimRow
    changes: list[TrimRow]


class TrimCopy(TypedDict):
    ok: Literal[True]
    kind: Literal['trim_copy']
    sourceProjectId: str
    sourceRevision: str
    projectId: str
    revision: str
    clipId: str
    fps: int
    ripple: Literal[False]
    before: TrimRow
    changes: list[TrimRow]


VolumePercent=Annotated[int,Field(ge=VOLUME_PERCENT_MIN,le=VOLUME_PERCENT_MAX,strict=True)]


class ClipVolumeArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    volume_percent: VolumePercent
    expected_revision: Revision


class ClipVolumeFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    clipKind: Literal['audio','video']
    beforeVolumeScalar: float
    targetVolumePercent: int


class ClipVolumePreview(ClipVolumeFields):
    kind: Literal['clip_volume_preview']


class ClipVolumeCopy(ClipVolumeFields):
    kind: Literal['clip_volume_copy']
    sourceProjectId: str
    sourceRevision: str


OpacityPercent=Annotated[int,Field(ge=OPACITY_PERCENT_MIN,le=OPACITY_PERCENT_MAX,strict=True)]


class ClipOpacityArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    opacity_percent: OpacityPercent
    expected_revision: Revision


class ClipOpacityFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    clipKind: Literal['image','video']
    beforeOpacityScalar: float
    targetOpacityPercent: int


class ClipOpacityPreview(ClipOpacityFields):
    kind: Literal['clip_opacity_preview']


class ClipOpacityCopy(ClipOpacityFields):
    kind: Literal['clip_opacity_copy']
    sourceProjectId: str
    sourceRevision: str


BrightnessPercent=Annotated[int,Field(ge=BRIGHTNESS_PERCENT_MIN,le=BRIGHTNESS_PERCENT_MAX,strict=True)]


class ClipBrightnessArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    brightness_percent: BrightnessPercent
    expected_revision: Revision


class ClipBrightnessFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    clipKind: Literal['image','video']
    beforeBrightnessScalar: float
    targetBrightnessPercent: int


class ClipBrightnessPreview(ClipBrightnessFields):
    kind: Literal['clip_brightness_preview']


class ClipBrightnessCopy(ClipBrightnessFields):
    kind: Literal['clip_brightness_copy']
    sourceProjectId: str
    sourceRevision: str


ScalePercent=Annotated[int,Field(ge=SCALE_PERCENT_MIN,le=SCALE_PERCENT_MAX,strict=True)]


class ClipScaleArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    scale_percent: ScalePercent
    expected_revision: Revision


class ClipScaleFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    clipKind: Literal['image','video']
    beforeScaleScalar: float
    targetScalePercent: int


class ClipScalePreview(ClipScaleFields):
    kind: Literal['clip_scale_preview']


class ClipScaleCopy(ClipScaleFields):
    kind: Literal['clip_scale_copy']
    sourceProjectId: str
    sourceRevision: str


TitleSizePx=Annotated[int,Field(ge=FONT_SIZE_MIN,le=FONT_SIZE_MAX,strict=True)]


class TitleSizeArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    font_size_px: TitleSizePx
    expected_revision: Revision


class TitleSizeFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    beforeFontSizePx: int
    targetFontSizePx: int


class TitleSizePreview(TitleSizeFields):
    kind: Literal['title_size_preview']


class TitleSizeCopy(TitleSizeFields):
    kind: Literal['title_size_copy']
    sourceProjectId: str
    sourceRevision: str


FadeFrameCount=Annotated[int,Field(ge=0,le=MAX_FADE_FRAMES,strict=True)]


TitleColorHex=Annotated[str,Field(min_length=7,max_length=7,pattern=TITLE_COLOR_PATTERN,strict=True)]


SdrWhiteBalanceValue=Annotated[int,Field(ge=-100,le=100,strict=True)]


class SdrWhiteBalanceArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    temperature: SdrWhiteBalanceValue
    tint: SdrWhiteBalanceValue
    expected_revision: Revision


class SdrWhiteBalanceFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    beforeTemperature: SdrWhiteBalanceValue
    beforeTint: SdrWhiteBalanceValue
    targetTemperature: SdrWhiteBalanceValue
    targetTint: SdrWhiteBalanceValue
    filesVerified: Literal[False]


class SdrWhiteBalancePreview(SdrWhiteBalanceFields):
    kind: Literal['sdr_white_balance_preview']


class SdrWhiteBalanceCopy(SdrWhiteBalanceFields):
    kind: Literal['sdr_white_balance_copy']
    sourceProjectId: str
    sourceRevision: str


SharpenAmountValue=Annotated[int,Field(ge=0,le=200,strict=True)]


CurveChannel=Literal['red','green','blue']
CurveMidpoint=Annotated[int,Field(ge=5,le=95,strict=True)]


GroupBrightnessPercent = Annotated[int, Field(strict=True, ge=-50, le=50)]


class GroupBrightnessArguments(TypedDict):
    project_id: ProjectId
    owner_track_id: ProjectId
    first_target_id: ProjectId
    second_target_id: ProjectId
    brightness_percent: GroupBrightnessPercent
    expected_revision: Revision


class GroupBrightnessFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    ownerTrackId: str
    targetTrackIds: list[str]
    brightnessPercent: GroupBrightnessPercent
    filesVerified: Literal[False]


class GroupBrightnessPreview(GroupBrightnessFields):
    kind: Literal['group_brightness_preview']


class GroupBrightnessCopy(GroupBrightnessFields):
    kind: Literal['group_brightness_copy']
    sourceProjectId: str
    sourceRevision: str


GroupRgbValue=Annotated[int,Field(ge=-64,le=64,strict=True)]
GroupRgbTriplet=Annotated[list[GroupRgbValue],Field(min_length=3,max_length=3,strict=True)]


class GroupRgbArguments(TypedDict):
    project_id: ProjectId
    owner_track_id: ProjectId
    first_target_id: ProjectId
    second_target_id: ProjectId
    red: GroupRgbValue
    green: GroupRgbValue
    blue: GroupRgbValue
    expected_revision: Revision


class GroupRgbFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    ownerTrackId: str
    targetTrackIds: list[str]
    rgb: GroupRgbTriplet
    filesVerified: Literal[False]


class GroupRgbPreview(GroupRgbFields):
    kind: Literal['group_rgb_preview']


class GroupRgbCopy(GroupRgbFields):
    kind: Literal['group_rgb_copy']
    sourceProjectId: str
    sourceRevision: str


class RgbCurveMidpointArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    channel: CurveChannel
    midpoint: CurveMidpoint
    expected_revision: Revision


class RgbCurveMidpointFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    channel: CurveChannel
    beforeMidpoint: CurveMidpoint
    targetMidpoint: CurveMidpoint
    filesVerified: Literal[False]


class RgbCurveMidpointPreview(RgbCurveMidpointFields):
    kind: Literal['rgb_curve_midpoint_preview']


class RgbCurveMidpointCopy(RgbCurveMidpointFields):
    kind: Literal['rgb_curve_midpoint_copy']
    sourceProjectId: str
    sourceRevision: str


PosterizeLevelsValue=Annotated[int,Field(ge=2,le=32,strict=True)]


class PosterizeLevelsArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    levels: PosterizeLevelsValue
    expected_revision: Revision


class PosterizeLevelsFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    effectIndex: int
    beforeLevels: PosterizeLevelsValue
    targetLevels: PosterizeLevelsValue
    filesVerified: Literal[False]


class PosterizeLevelsPreview(PosterizeLevelsFields):
    kind: Literal['posterize_levels_preview']


class PosterizeLevelsCopy(PosterizeLevelsFields):
    kind: Literal['posterize_levels_copy']
    sourceProjectId: str
    sourceRevision: str


class SharpenAmountArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    amount: SharpenAmountValue
    expected_revision: Revision


class SharpenAmountFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    effectIndex: int
    beforeAmount: SharpenAmountValue
    targetAmount: SharpenAmountValue
    filesVerified: Literal[False]


class SharpenAmountPreview(SharpenAmountFields):
    kind: Literal['sharpen_amount_preview']


class SharpenAmountCopy(SharpenAmountFields):
    kind: Literal['sharpen_amount_copy']
    sourceProjectId: str
    sourceRevision: str


LutDetachId=Annotated[str,Field(pattern=r"^[0-9a-f]{64}$",min_length=64,max_length=64,strict=True)]


class LutDetachArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    expected_lut_id: LutDetachId
    expected_revision: Revision


class LutDetachFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    operation: Literal["detach"]
    filesVerified: Literal[False]


class LutDetachPreview(LutDetachFields):
    kind: Literal['lut_detach_preview']


class LutDetachCopy(LutDetachFields):
    kind: Literal['lut_detach_copy']
    sourceProjectId: str
    sourceRevision: str


LensAmountValue=Annotated[int,Field(ge=-30,le=30,strict=True)]


class LensAmountArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    amount: LensAmountValue
    expected_revision: Revision


class LensAmountFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    effectIndex: int
    beforeAmount: LensAmountValue
    targetAmount: LensAmountValue
    filesVerified: Literal[False]


class LensAmountPreview(LensAmountFields):
    kind: Literal['lens_amount_preview']


class LensAmountCopy(LensAmountFields):
    kind: Literal['lens_amount_copy']
    sourceProjectId: str
    sourceRevision: str


MaskFeatherValue=Annotated[int,Field(ge=0,le=120,strict=True)]


class EffectOrderArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    operation: Literal['swap_adjacent_pair']
    expected_revision: Revision


class EffectOrderFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    beforeOrder: list[Literal['sharpen','posterize']]
    targetOrder: list[Literal['sharpen','posterize']]
    filesVerified: Literal[False]


class EffectOrderPreview(EffectOrderFields):
    kind: Literal['effect_order_preview']


class EffectOrderCopy(EffectOrderFields):
    kind: Literal['effect_order_copy']
    sourceProjectId: str
    sourceRevision: str


class MaskFeatherArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    feather_px: MaskFeatherValue
    expected_revision: Revision


class MaskFeatherFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    beforeFeatherPx: MaskFeatherValue
    targetFeatherPx: MaskFeatherValue
    filesVerified: Literal[False]


class MaskFeatherPreview(MaskFeatherFields):
    kind: Literal['mask_feather_preview']


class MaskFeatherCopy(MaskFeatherFields):
    kind: Literal['mask_feather_copy']
    sourceProjectId: str
    sourceRevision: str


DirectionalBlurAngle=Annotated[int,Field(ge=0,le=179,strict=True)]
DirectionalBlurLength=Annotated[int,Field(ge=0,le=72,strict=True)]


class DirectionalBlurPair(TypedDict):
    angle: DirectionalBlurAngle
    length: DirectionalBlurLength


class DirectionalBlurArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    angle: DirectionalBlurAngle
    length: DirectionalBlurLength
    expected_revision: Revision


class DirectionalBlurFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    effectIndex: int
    before: DirectionalBlurPair
    target: DirectionalBlurPair
    filesVerified: Literal[False]


class DirectionalBlurPreview(DirectionalBlurFields):
    kind: Literal['directional_blur_preview']


class DirectionalBlurCopy(DirectionalBlurFields):
    kind: Literal['directional_blur_copy']
    sourceProjectId: str
    sourceRevision: str


StaticGrainAmount=Annotated[int,Field(ge=0,le=100,strict=True)]
StaticGrainSeed=Annotated[int,Field(ge=0,le=255,strict=True)]


class StaticGrainPair(TypedDict):
    amount: StaticGrainAmount
    seed: StaticGrainSeed


class StaticGrainArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    amount: StaticGrainAmount
    seed: StaticGrainSeed
    expected_revision: Revision


class StaticGrainFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    effectIndex: int
    before: StaticGrainPair
    target: StaticGrainPair
    filesVerified: Literal[False]


class StaticGrainPreview(StaticGrainFields):
    kind: Literal['static_grain_preview']


class StaticGrainCopy(StaticGrainFields):
    kind: Literal['static_grain_copy']
    sourceProjectId: str
    sourceRevision: str


GaussianBlurSigma=Annotated[int,Field(ge=0,le=24,strict=True)]


class GaussianBlurPair(TypedDict):
    x: GaussianBlurSigma
    y: GaussianBlurSigma


class GaussianBlurArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    x: GaussianBlurSigma
    y: GaussianBlurSigma
    expected_revision: Revision


class GaussianBlurStoredPair(TypedDict):
    x: float
    y: float


class GaussianBlurFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    effectIndex: int
    before: GaussianBlurStoredPair
    target: GaussianBlurPair
    filesVerified: Literal[False]


class GaussianBlurPreview(GaussianBlurFields):
    kind: Literal['gaussian_blur_preview']


class GaussianBlurCopy(GaussianBlurFields):
    kind: Literal['gaussian_blur_copy']
    sourceProjectId: str
    sourceRevision: str


ChromaKeyColor=Annotated[str,Field(pattern=r"^#[0-9a-f]{6}$",min_length=7,max_length=7,strict=True)]
ChromaKeyTolerance=Annotated[int,Field(ge=1,le=100,strict=True)]
ChromaKeyPercent=Annotated[int,Field(ge=0,le=100,strict=True)]


class ChromaKeySettings(TypedDict):
    keyColor: ChromaKeyColor
    tolerance: ChromaKeyTolerance
    softness: ChromaKeyPercent
    spill: ChromaKeyPercent


class ChromaKeyArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    key_color: ChromaKeyColor
    tolerance: ChromaKeyTolerance
    softness: ChromaKeyPercent
    spill: ChromaKeyPercent
    expected_revision: Revision


class ChromaKeyFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    effectIndex: int
    before: ChromaKeySettings
    target: ChromaKeySettings
    filesVerified: Literal[False]


class ChromaKeyPreview(ChromaKeyFields):
    kind: Literal['chroma_key_preview']


class ChromaKeyCopy(ChromaKeyFields):
    kind: Literal['chroma_key_copy']
    sourceProjectId: str
    sourceRevision: str


MaskGeometryCenter=Annotated[int,Field(ge=0,le=100,strict=True)]
MaskGeometryExtent=Annotated[int,Field(ge=5,le=100,strict=True)]


class MaskGeometryPercent(TypedDict):
    centerX: MaskGeometryCenter
    centerY: MaskGeometryCenter
    width: MaskGeometryExtent
    height: MaskGeometryExtent


class MaskGeometryScalars(TypedDict):
    centerX: float
    centerY: float
    width: float
    height: float


class MaskGeometryArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    center_x: MaskGeometryCenter
    center_y: MaskGeometryCenter
    width: MaskGeometryExtent
    height: MaskGeometryExtent
    expected_revision: Revision


class MaskGeometryFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    shape: Literal['rectangle','ellipse']
    beforeScalars: MaskGeometryScalars
    targetPercent: MaskGeometryPercent
    filesVerified: Literal[False]


class MaskGeometryPreview(MaskGeometryFields):
    kind: Literal['mask_geometry_preview']


class MaskGeometryCopy(MaskGeometryFields):
    kind: Literal['mask_geometry_copy']
    sourceProjectId: str
    sourceRevision: str


EdgeCropValue=Annotated[int,Field(ge=0,le=45,strict=True)]


class EdgeCropPercent(TypedDict):
    left: EdgeCropValue
    right: EdgeCropValue
    top: EdgeCropValue
    bottom: EdgeCropValue


class EdgeCropScalars(TypedDict):
    left: float
    right: float
    top: float
    bottom: float


class EdgeCropArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    left: EdgeCropValue
    right: EdgeCropValue
    top: EdgeCropValue
    bottom: EdgeCropValue
    expected_revision: Revision


class EdgeCropFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    beforeScalars: EdgeCropScalars
    targetPercent: EdgeCropPercent
    filesVerified: Literal[False]


class EdgeCropPreview(EdgeCropFields):
    kind: Literal['edge_crop_preview']


class EdgeCropCopy(EdgeCropFields):
    kind: Literal['edge_crop_copy']
    sourceProjectId: str
    sourceRevision: str



PrivacyMosaicOffset=Annotated[int,Field(ge=0,le=95,strict=True)]
PrivacyMosaicExtent=Annotated[int,Field(ge=5,le=100,strict=True)]
PrivacyMosaicSize=Annotated[int,Field(ge=3,le=50,strict=True)]


class PrivacyMosaicAddPercent(TypedDict):
    left: PrivacyMosaicOffset
    top: PrivacyMosaicOffset
    width: PrivacyMosaicExtent
    height: PrivacyMosaicExtent
    size: PrivacyMosaicSize


class PrivacyMosaicAddArguments(PrivacyMosaicAddPercent):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    expected_revision: Revision


class PrivacyMosaicAddFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    operation: Literal['add_enabled_privacy_mosaic']
    targetPercent: PrivacyMosaicAddPercent
    filesVerified: Literal[False]


class PrivacyMosaicAddPreview(PrivacyMosaicAddFields):
    kind: Literal['privacy_mosaic_add_preview']


class PrivacyMosaicAddCopy(PrivacyMosaicAddFields):
    kind: Literal['privacy_mosaic_add_copy']
    sourceProjectId: str
    sourceRevision: str



PolygonMaskCoordinate=Annotated[int,Field(ge=1,le=99,strict=True)]
PolygonMaskPoint=Annotated[list[PolygonMaskCoordinate],Field(min_length=2,max_length=2,strict=True)]
PolygonMaskPoints=Annotated[list[PolygonMaskPoint],Field(min_length=3,max_length=6,strict=True)]


class PolygonMaskAddArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    points: PolygonMaskPoints
    expected_revision: Revision


class PolygonMaskAddFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    operation: Literal['add_static_polygon_mask']
    pointsPercent: PolygonMaskPoints
    filesVerified: Literal[False]


class PolygonMaskAddPreview(PolygonMaskAddFields):
    kind: Literal['polygon_mask_add_preview']


class PolygonMaskAddCopy(PolygonMaskAddFields):
    kind: Literal['polygon_mask_add_copy']
    sourceProjectId: str
    sourceRevision: str



CompoundMaskCoordinate=Annotated[int,Field(ge=0,le=100,strict=True)]
CompoundMaskPoint=Annotated[list[CompoundMaskCoordinate],Field(min_length=6,max_length=6,strict=True)]
CompoundMaskPath=Annotated[list[CompoundMaskPoint],Field(min_length=3,max_length=6,strict=True)]
CompoundMaskPaths=Annotated[list[CompoundMaskPath],Field(min_length=2,max_length=2,strict=True)]


class CompoundMaskAddArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    paths: CompoundMaskPaths
    expected_revision: Revision


class CompoundMaskAddFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    operation: Literal['add_compound_intersection']
    pathsPercent: CompoundMaskPaths
    filesVerified: Literal[False]


class CompoundMaskAddPreview(CompoundMaskAddFields):
    kind: Literal['compound_mask_add_preview']


class CompoundMaskAddCopy(CompoundMaskAddFields):
    kind: Literal['compound_mask_add_copy']
    sourceProjectId: str
    sourceRevision: str



class TrackAlphaAddArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    matte_clip_id: ProjectId
    matte_track_id: ProjectId
    expected_revision: Revision


class TrackAlphaAddFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    matteClipId: str
    matteTrackId: str
    durationFrames: int
    channel: Literal['alpha']
    filesVerified: Literal[False]


class TrackAlphaAddPreview(TrackAlphaAddFields):
    kind: Literal['track_alpha_add_preview']


class TrackAlphaAddCopy(TrackAlphaAddFields):
    kind: Literal['track_alpha_add_copy']
    sourceProjectId: str
    sourceRevision: str



ScaleKeyPercent=Annotated[int,Field(ge=5,le=100,strict=True)]


class ScaleKeysArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    start_scale_percent: ScaleKeyPercent
    end_scale_percent: ScaleKeyPercent
    expected_revision: Revision


class ScaleKeysFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    startScalePercent: ScaleKeyPercent
    endScalePercent: ScaleKeyPercent
    interpolation: Literal['linear']
    durationFrames: Annotated[int,Field(ge=2,le=60,strict=True)]


class ScaleKeysPreview(ScaleKeysFields):
    kind: Literal['scale_keys_preview']


class ScaleKeysCopy(ScaleKeysFields):
    kind: Literal['scale_keys_copy']
    sourceProjectId: str
    sourceRevision: str



NativeStabilizationDigest=Annotated[str,Field(min_length=64,max_length=64,pattern=r'^[0-9a-f]{64}$',strict=True)]


class NativeStabilizationArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    expected_revision: Revision
    source_sha256: NativeStabilizationDigest


class NativeStabilizationCopy(TypedDict):
    ok: Literal[True]
    kind: Literal['native_stabilization_copy']
    projectId: str
    revision: str
    sourceProjectId: str
    sourceRevision: str
    clipId: str
    trackId: str
    fps: Literal[24,25,30]
    frames: Annotated[int,Field(ge=12,le=60)]
    offsets: Annotated[list[Annotated[list[int],Field(min_length=2,max_length=2)]],Field(min_length=12,max_length=60)]
    analysisWidth: Literal[120]
    analysisHeight: Literal[72]
    sourceVerified: Literal[True]


NativeMaskTrackDigest=Annotated[str,Field(min_length=64,max_length=64,pattern=r'^[0-9a-f]{64}$',strict=True)]


class NativeMaskTrackArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    expected_revision: Revision
    source_sha256: NativeMaskTrackDigest


class NativeMaskTrackKey(TypedDict):
    t: Annotated[float,Field(ge=0,le=1)]
    x: Annotated[float,Field(ge=0,le=1)]
    y: Annotated[float,Field(ge=0,le=1)]
    ease: Literal['linear']


class NativeMaskTrackCopy(TypedDict):
    ok: Literal[True]
    kind: Literal['native_mask_track_copy']
    projectId: str
    revision: str
    sourceProjectId: str
    sourceRevision: str
    clipId: str
    trackId: str
    fps: Literal[24,25,30]
    frames: Annotated[int,Field(ge=12,le=60)]
    keys: Annotated[list[NativeMaskTrackKey],Field(min_length=3,max_length=12)]
    sampleRate: Literal[6]
    sourceVerified: Literal[True]


class NativeSimilarityTrackArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    expected_revision: Revision
    source_sha256: NativeMaskTrackDigest


class NativeSimilarityPose(TypedDict):
    t: Annotated[float,Field(ge=0,le=1)]
    angle: Annotated[float,Field(ge=-90,le=90)]
    scale: Annotated[float,Field(ge=.65,le=1.65)]


class NativeSimilarityTrackCopy(TypedDict):
    ok: Literal[True]
    kind: Literal['native_similarity_track_copy']
    projectId: str
    revision: str
    sourceProjectId: str
    sourceRevision: str
    clipId: str
    trackId: str
    fps: Literal[24,25,30]
    frames: Annotated[int,Field(ge=12,le=60)]
    keys: Annotated[list[NativeMaskTrackKey],Field(min_length=3,max_length=12)]
    sampleRate: Literal[6]
    sourceVerified: Literal[True]
    similarity: Annotated[list[NativeSimilarityPose],Field(min_length=4,max_length=12)]


class NativePolygonTrackArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    expected_revision: Revision
    source_sha256: NativeMaskTrackDigest
    points: PolygonMaskPoints


class NativePolygonTrackCopy(TypedDict):
    ok: Literal[True]
    kind: Literal['native_polygon_track_copy']
    projectId: str
    revision: str
    sourceProjectId: str
    sourceRevision: str
    clipId: str
    trackId: str
    fps: Literal[24,25,30]
    frames: Annotated[int,Field(ge=12,le=60)]
    keys: Annotated[list[NativeMaskTrackKey],Field(min_length=3,max_length=12)]
    sampleRate: Literal[6]
    sourceVerified: Literal[True]
    pointsPercent: PolygonMaskPoints


class SilentReverseArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    expected_revision: Revision


class SilentReverseFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    fps: int
    audioPolicy: Literal['silent']
    timelineInFrame: int
    timelineOutFrameExclusive: int
    sourceInFrame: int
    sourceOutFrameExclusive: int
    firstDisplayedSourceFrame: int
    lastDisplayedSourceFrame: int
    filesVerified: Literal[False]


class SilentReversePreview(SilentReverseFields):
    kind: Literal['silent_reverse_preview']


class SilentReverseCopy(SilentReverseFields):
    kind: Literal['silent_reverse_copy']
    sourceProjectId: str
    sourceRevision: str


RotationKeyDegrees=Annotated[int,Field(ge=-90,le=90,strict=True)]


class RotationKeysArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    start_rotation_degrees: RotationKeyDegrees
    end_rotation_degrees: RotationKeyDegrees
    expected_revision: Revision


class RotationKeysFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    startRotationDegrees: RotationKeyDegrees
    endRotationDegrees: RotationKeyDegrees
    interpolation: Literal['linear']
    durationFrames: Annotated[int,Field(ge=2,le=60,strict=True)]


class RotationKeysPreview(RotationKeysFields):
    kind: Literal['rotation_keys_preview']


class RotationKeysCopy(RotationKeysFields):
    kind: Literal['rotation_keys_copy']
    sourceProjectId: str
    sourceRevision: str



BezierHandlePercent=Annotated[int,Field(ge=0,le=100,strict=True)]


class PositionBezierArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    time1_percent: BezierHandlePercent
    time2_percent: BezierHandlePercent
    progress1_percent: BezierHandlePercent
    progress2_percent: BezierHandlePercent
    expected_revision: Revision


class PositionBezierTarget(TypedDict):
    time1: BezierHandlePercent
    time2: BezierHandlePercent
    progress1: BezierHandlePercent
    progress2: BezierHandlePercent


class PositionBezierPrevious(TypedDict):
    ease: Literal['linear','bezier']
    time1: NotRequired[float]
    time2: NotRequired[float]
    progress1: NotRequired[float]
    progress2: NotRequired[float]


class PositionBezierFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    durationFrames: Annotated[int,Field(ge=2,le=60,strict=True)]
    before: PositionBezierPrevious
    targetPercent: PositionBezierTarget


class PositionBezierPreview(PositionBezierFields):
    kind: Literal['position_bezier_preview']


class PositionBezierCopy(PositionBezierFields):
    kind: Literal['position_bezier_copy']
    sourceProjectId: str
    sourceRevision: str


HighlightGlowThreshold=Annotated[int,Field(ge=0,le=100,strict=True)]
HighlightGlowRadius=Annotated[int,Field(ge=1,le=24,strict=True)]
HighlightGlowStrength=Annotated[int,Field(ge=0,le=200,strict=True)]


class HighlightGlowSettings(TypedDict):
    glowThreshold: HighlightGlowThreshold
    glowRadius: HighlightGlowRadius
    glowStrength: HighlightGlowStrength


class HighlightGlowArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    glow_threshold: HighlightGlowThreshold
    glow_radius: HighlightGlowRadius
    glow_strength: HighlightGlowStrength
    expected_revision: Revision


class HighlightGlowFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    effectIndex: int
    before: HighlightGlowSettings
    target: HighlightGlowSettings
    filesVerified: Literal[False]


class HighlightGlowPreview(HighlightGlowFields):
    kind: Literal['highlight_glow_preview']


class HighlightGlowCopy(HighlightGlowFields):
    kind: Literal['highlight_glow_copy']
    sourceProjectId: str
    sourceRevision: str


ColorContrastPercent=Annotated[int,Field(ge=50,le=150,strict=True)]
ColorSaturationPercent=Annotated[int,Field(ge=0,le=200,strict=True)]


class ColorControlPercents(TypedDict):
    contrast: ColorContrastPercent
    saturation: ColorSaturationPercent


class ColorControlScalars(TypedDict):
    contrast: float
    saturation: float


class ColorControlsArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    contrast_percent: ColorContrastPercent
    saturation_percent: ColorSaturationPercent
    expected_revision: Revision


class ColorControlsFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    beforeScalars: ColorControlScalars
    targetPercent: ColorControlPercents
    filesVerified: Literal[False]


class ColorControlsPreview(ColorControlsFields):
    kind: Literal['color_controls_preview']


class ColorControlsCopy(ColorControlsFields):
    kind: Literal['color_controls_copy']
    sourceProjectId: str
    sourceRevision: str


SdrExposureTenths=Annotated[int,Field(ge=-30,le=30,strict=True)]


class SdrExposureArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    exposure_tenths: SdrExposureTenths
    expected_revision: Revision


class SdrExposureFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    beforeExposureTenths: SdrExposureTenths
    targetExposureTenths: SdrExposureTenths
    filesVerified: Literal[False]


class SdrExposurePreview(SdrExposureFields):
    kind: Literal['sdr_exposure_preview']


class SdrExposureCopy(SdrExposureFields):
    kind: Literal['sdr_exposure_copy']
    sourceProjectId: str
    sourceRevision: str


TitleAlignment=Literal['left','center','right']


class TitleAlignmentArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    text_align: TitleAlignment
    expected_revision: Revision


class TitleAlignmentFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    beforeTextAlign: TitleAlignment
    targetTextAlign: TitleAlignment


class TitleAlignmentPreview(TitleAlignmentFields):
    kind: Literal['title_alignment_preview']


class TitleAlignmentCopy(TitleAlignmentFields):
    kind: Literal['title_alignment_copy']
    sourceProjectId: str
    sourceRevision: str


class CaptionTrackStyle(TypedDict):
    __pydantic_config__=ConfigDict(extra='forbid')
    font_size_px: Annotated[int,Field(ge=16,le=240,strict=True)]
    x_percent: Annotated[int,Field(ge=0,le=100,strict=True)]
    y_percent: Annotated[int,Field(ge=0,le=100,strict=True)]
    line_spacing_px: Annotated[int,Field(ge=0,le=120,strict=True)]
    color_hex: Annotated[str,Field(min_length=7,max_length=7,pattern=CAPTION_COLOR_PATTERN,strict=True)]
    alignment: TitleAlignment


class SrtImportArguments(TypedDict):
    project_id: ProjectId
    scope: Literal['new_caption_track']
    srt_text: Annotated[str,Field(min_length=1,max_length=196608,strict=True)]
    expected_revision: Revision


class SrtImportFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    scope: Literal['new_caption_track']
    cueCount: int


class SrtImportPreview(SrtImportFields):
    kind: Literal['srt_import_preview']


class SrtImportCopy(SrtImportFields):
    kind: Literal['srt_import_copy']
    trackId: str
    sourceProjectId: str
    sourceRevision: str


NativeVisualPresetImportToken = Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')]


class NativeVisualPresetImportArguments(TypedDict):
    approval_id: NativeVisualPresetImportToken
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    expected_revision: Revision


class KdenliveStockStackFields(TypedDict):
    ok: Literal[True]
    projectId: ProjectId
    revision: Revision
    clipId: ProjectId
    trackId: ProjectId
    effectCount: Literal[3]
    format: Literal['kdenlive_stock_data_xml']


class KdenliveStockStackPreview(KdenliveStockStackFields):
    kind: Literal['kdenlive_stock_stack_preview']


class KdenliveStockStackCopy(KdenliveStockStackFields):
    kind: Literal['kdenlive_stock_stack_copy']
    sourceProjectId: ProjectId
    sourceRevision: Revision


class NativeVisualPresetImportFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    effectCount: Literal[1]
    formatVersion: Literal[1]


class NativeVisualPresetImportPreview(NativeVisualPresetImportFields):
    kind: Literal['visual_preset_import_preview']


class NativeVisualPresetImportCopy(NativeVisualPresetImportFields):
    kind: Literal['visual_preset_import_copy']
    sourceProjectId: str
    sourceRevision: str


NativeVisualPresetRelease = Annotated[int,Field(strict=True,ge=1,le=9999)]


class NativeVisualPresetArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    expected_revision: Revision
    release: NotRequired[NativeVisualPresetRelease | None]


class NativeVisualPresetFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    effectCount: int
    formatVersion: Literal[1]
    release: NotRequired[NativeVisualPresetRelease]


class NativeVisualPresetPreview(NativeVisualPresetFields):
    kind: Literal['visual_preset_export_preview']


class NativeVisualPresetReceipt(NativeVisualPresetFields):
    kind: Literal['visual_preset_export_receipt']
    exportId: str


StillPsdFrame = Annotated[int, Field(strict=True, ge=0, le=1800)]
StillPsdDigest = Annotated[str, Field(min_length=64,max_length=64,pattern='^[0-9a-f]{64}$',strict=True)]
StillPsdDigests = Annotated[list[StillPsdDigest], Field(min_length=1,max_length=2)]


ThreePsdDigests=Annotated[list[StillPsdDigest],Field(min_length=3,max_length=3)]
class ThreePsdArguments(TypedDict):
    project_id:ProjectId
    frame:StillPsdFrame
    source_sha256:ThreePsdDigests
    expected_revision:Revision

class ThreePsdFields(TypedDict):
    ok:Literal[True]
    projectId:str
    revision:str
    frame:StillPsdFrame
    layerCount:int
    width:int
    height:int
    hiddenOmitted:int

class ThreePsdPreview(ThreePsdFields):
    kind:Literal['three_psd_export_preview']

class ThreePsdReceipt(ThreePsdFields):
    kind:Literal['three_psd_export_receipt']
    exportId:str
    format:Literal['psd']

class HiddenPsdFields(TypedDict):
    ok:Literal[True]
    projectId:str
    revision:str
    frame:StillPsdFrame
    layerCount:Literal[3]
    width:Literal[1280]
    height:Literal[720]
    hiddenIncluded:Literal[1]
    hiddenPixelsRemainInFile:Literal[True]


class HiddenPsdPreview(HiddenPsdFields):
    kind:Literal['hidden_psd_export_preview']


class HiddenPsdReceipt(HiddenPsdFields):
    kind:Literal['hidden_psd_export_receipt']
    exportId:str
    format:Literal['psd']


class StillPsdExportArguments(TypedDict):
    project_id: ProjectId
    frame: StillPsdFrame
    source_sha256: StillPsdDigests
    expected_revision: Revision


class StillPsdExportFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    frame: StillPsdFrame
    layerCount: int
    width: int
    height: int


class StillPsdExportPreview(StillPsdExportFields):
    kind: Literal['still_psd_export_preview']


class StillPsdExportReceipt(StillPsdExportFields):
    kind: Literal['still_psd_export_receipt']
    exportId: str
    format: Literal['psd']


class SrtExportArguments(TypedDict):
    project_id: ProjectId
    scope: Literal['all_caption_tracks']
    expected_revision: Revision


class SrtExportFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    scope: Literal['all_caption_tracks']
    captionTrackCount: int
    cueCount: int


class SrtExportPreview(SrtExportFields):
    kind: Literal['srt_export_preview']


class SrtExportReceipt(SrtExportFields):
    kind: Literal['srt_export_receipt']
    exportId: str
    format: Literal['srt']


class CaptionStyleArguments(TypedDict):
    project_id: ProjectId
    track_id: ProjectId
    style: CaptionTrackStyle
    expected_revision: Revision


class CaptionStyleFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    trackId: str
    cueCount: int
    changedCueCount: int
    targetStyle: CaptionTrackStyle


class CaptionStylePreview(CaptionStyleFields):
    kind: Literal['caption_style_preview']


class CaptionStyleCopy(CaptionStyleFields):
    kind: Literal['caption_style_copy']
    sourceProjectId: str
    sourceRevision: str


ReplacementTitleText=Annotated[str,Field(min_length=1,max_length=240,strict=True)]


TitleMotionRecipe=Literal['title','lower','intro']
TitleMotionDuration=Annotated[int,Field(ge=1,le=600,strict=True)]


class TitleMotionRecipeArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    recipe: TitleMotionRecipe
    duration_frames: TitleMotionDuration
    expected_revision: Revision


class TitleMotionRecipeFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    beforeRecipe: TitleMotionRecipe
    targetRecipe: TitleMotionRecipe
    beforeDurationFrames: int
    targetDurationFrames: TitleMotionDuration


class TitleMotionRecipePreview(TitleMotionRecipeFields):
    kind: Literal['title_motion_recipe_preview']


class TitleMotionRecipeCopy(TitleMotionRecipeFields):
    kind: Literal['title_motion_recipe_copy']
    sourceProjectId: str
    sourceRevision: str


SolidFillColorHex=Annotated[str,Field(min_length=7,max_length=7,pattern=r'^#[0-9a-f]{6}$',strict=True)]


LinkedRasterDigest=Annotated[str,Field(min_length=64,max_length=64,pattern='^[0-9a-f]{64}$',strict=True)]


class LinkedRasterSourceArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    target_asset_id: ProjectId
    target_sha256: LinkedRasterDigest
    expected_revision: Revision


class LinkedRasterSourceFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    targetAssetId: str
    restoresOriginal: bool
    width: int
    height: int
    filesVerified: bool


class LinkedRasterSourcePreview(LinkedRasterSourceFields):
    kind: Literal['linked_raster_source_preview']


class LinkedRasterSourceCopy(LinkedRasterSourceFields):
    kind: Literal['linked_raster_source_copy']
    sourceProjectId: str
    sourceRevision: str


VectorRectGrid=Annotated[int,Field(ge=0,le=10000,strict=True)]


class VectorRectBounds(TypedDict):
    __pydantic_config__=ConfigDict(extra='forbid')
    x: VectorRectGrid
    y: VectorRectGrid
    width: VectorRectGrid
    height: VectorRectGrid


class VectorRectangleArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    bounds: VectorRectBounds
    expected_revision: Revision


class VectorRectangleFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    beforeBounds: VectorRectBounds
    targetBounds: VectorRectBounds
    width: int
    height: int


class VectorRectanglePreview(VectorRectangleFields):
    kind: Literal['vector_rectangle_bounds_preview']


class VectorRectangleCopy(VectorRectangleFields):
    kind: Literal['vector_rectangle_bounds_copy']
    sourceProjectId: str
    sourceRevision: str


BrushDabCenter = Annotated[int, Field(strict=True, ge=26, le=1254)]
BrushDabColor = Literal['#ff0000','#00ff00','#0000ff']


StampCloneCoordinate = Annotated[int, Field(strict=True, ge=0, le=511)]
StampCloneRadius = Annotated[int, Field(strict=True, ge=2, le=32)]


class StampCloneArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    source_x: StampCloneCoordinate
    source_y: StampCloneCoordinate
    target_x: StampCloneCoordinate
    target_y: StampCloneCoordinate
    radius: StampCloneRadius
    source_sha256: LinkedRasterDigest
    expected_revision: Revision


class StampCloneFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    radius: StampCloneRadius
    filesVerified: bool


class StampClonePreview(StampCloneFields):
    kind: Literal['stamp_clone_preview']


class StampCloneCopy(StampCloneFields):
    kind: Literal['stamp_clone_copy']
    sourceProjectId: str
    sourceRevision: str


class BrushDabAddArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    x: BrushDabCenter
    y: BrushDabCenter
    color_hex: BrushDabColor
    diameter: Literal[48]
    source_sha256: LinkedRasterDigest
    expected_revision: Revision


class BrushDabAddFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    strokeCount: int
    filesVerified: bool


class BrushDabAddPreview(BrushDabAddFields):
    kind: Literal['brush_dab_add_preview']


class BrushDabAddCopy(BrushDabAddFields):
    kind: Literal['brush_dab_add_copy']
    sourceProjectId: str
    sourceRevision: str


BrushDabNumber = Annotated[int, Field(strict=True, ge=1, le=8)]


class BrushDabRemoveArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    stroke_number: BrushDabNumber
    source_sha256: LinkedRasterDigest
    expected_revision: Revision


class BrushDabRemoveFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    strokeNumber: int
    remainingStrokeCount: int
    filesVerified: bool


class BrushDabRemovePreview(BrushDabRemoveFields):
    kind: Literal['brush_dab_remove_preview']


class BrushDabRemoveCopy(BrushDabRemoveFields):
    kind: Literal['brush_dab_remove_copy']
    sourceProjectId: str
    sourceRevision: str


class RegionRectangleFillArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    bounds: VectorRectBounds
    color_hex: SolidFillColorHex
    source_sha256: LinkedRasterDigest
    expected_revision: Revision


class RegionRectangleFillFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    bounds: VectorRectBounds
    beforeColorHex: SolidFillColorHex
    targetColorHex: SolidFillColorHex
    width: int
    height: int
    filesVerified: bool


class RegionRectangleFillPreview(RegionRectangleFillFields):
    kind: Literal['region_rectangle_fill_preview']


class RegionRectangleFillCopy(RegionRectangleFillFields):
    kind: Literal['region_rectangle_fill_copy']
    sourceProjectId: str
    sourceRevision: str


class SolidFillColorArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    color_hex: SolidFillColorHex
    expected_revision: Revision


class SolidFillColorFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    beforeColorHex: SolidFillColorHex
    targetColorHex: SolidFillColorHex
    width: int
    height: int


class SolidFillColorPreview(SolidFillColorFields):
    kind: Literal['solid_fill_color_preview']


class SolidFillColorCopy(SolidFillColorFields):
    kind: Literal['solid_fill_color_copy']
    sourceProjectId: str
    sourceRevision: str


class TitleTextArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    replacement_text: ReplacementTitleText
    expected_revision: Revision


class TitleTextFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    targetUtf16Units: int
    targetLineCount: int


class TitleTextPreview(TitleTextFields):
    kind: Literal['title_text_preview']


class TitleTextCopy(TitleTextFields):
    kind: Literal['title_text_copy']
    sourceProjectId: str
    sourceRevision: str


TitleSpacing=Annotated[int,Field(ge=0,le=120,strict=True)]


class TitleSpacingArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    line_spacing: TitleSpacing
    expected_revision: Revision


class TitleSpacingFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    beforeLineSpacing: TitleSpacing
    targetLineSpacing: TitleSpacing


class TitleSpacingPreview(TitleSpacingFields):
    kind: Literal['title_spacing_preview']


class TitleSpacingCopy(TitleSpacingFields):
    kind: Literal['title_spacing_copy']
    sourceProjectId: str
    sourceRevision: str


ImageOutlineWidth=Annotated[int,Field(ge=1,le=16,strict=True)]


class ImageOutlineWidthArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    width_px: ImageOutlineWidth
    expected_revision: Revision


class ImageOutlineWidthFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    beforeOutlineWidthPx: ImageOutlineWidth
    targetOutlineWidthPx: ImageOutlineWidth
    filesVerified: Literal[False]


class ImageOutlineWidthPreview(ImageOutlineWidthFields):
    kind: Literal['image_outline_width_preview']


class ImageOutlineWidthCopy(ImageOutlineWidthFields):
    kind: Literal['image_outline_width_copy']
    sourceProjectId: str
    sourceRevision: str


TitleFont=Literal[*BUILTIN_TITLE_FONTS]
LayerBlendMode=Literal[*LAYER_BLEND_MODES]


class LayerBlendModeArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    blend_mode: LayerBlendMode
    expected_revision: Revision


class LayerBlendModeFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    beforeBlendMode: LayerBlendMode
    targetBlendMode: LayerBlendMode
    filesVerified: Literal[False]


class LayerBlendModePreview(LayerBlendModeFields):
    kind: Literal['layer_blend_mode_preview']


class LayerBlendModeCopy(LayerBlendModeFields):
    kind: Literal['layer_blend_mode_copy']
    sourceProjectId: str
    sourceRevision: str




class TitleFontAvailabilityArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    expected_revision: Revision


class TitleFontAvailability(TypedDict):
    ok: Literal[True]
    kind: Literal['approved_title_font_availability']
    projectId: str
    revision: str
    clipId: str
    trackId: str
    status: Literal['available','outside_native_catalog','native_font_file_missing']
    previewWhenVisible: Literal['requested_family','temporary_native_fallback']
    outputWhenVisible: Literal['available_for_this_title','requires_explicit_replacement']
    fontFileImported: Literal[False]
    rendered: Literal[False]


class TitleFontArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    font_family: TitleFont
    expected_revision: Revision


class TitleFontFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    beforeFontFamily: TitleFont
    targetFontFamily: TitleFont


class TitleFontPreview(TitleFontFields):
    kind: Literal['title_font_preview']


class TitleFontCopy(TitleFontFields):
    kind: Literal['title_font_copy']
    sourceProjectId: str
    sourceRevision: str


class TitleColorArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    color_hex: TitleColorHex
    expected_revision: Revision


class TitleColorFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    beforeColorHex: str
    targetColorHex: str


class TitleColorPreview(TitleColorFields):
    kind: Literal['title_color_preview']


class TitleColorCopy(TitleColorFields):
    kind: Literal['title_color_copy']
    sourceProjectId: str
    sourceRevision: str


FadeFrameCount=Annotated[int,Field(ge=0,le=MAX_FADE_FRAMES,strict=True)]


class AudioFadesArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    fade_in_frames: FadeFrameCount
    fade_out_frames: FadeFrameCount
    expected_revision: Revision


class AudioFadesFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    fps: int
    durationFrames: int
    maxFadeFrames: int
    beforeFadeInSeconds: float
    beforeFadeOutSeconds: float
    targetFadeInFrames: int
    targetFadeOutFrames: int


class AudioFadesPreview(AudioFadesFields):
    kind: Literal['audio_fades_preview']


class AudioFadesCopy(AudioFadesFields):
    kind: Literal['audio_fades_copy']
    sourceProjectId: str
    sourceRevision: str


class VideoFadesFields(AudioFadesFields):
    clipKind: Literal['video','image']


class VideoFadesPreview(VideoFadesFields):
    kind: Literal['video_fades_preview']


class VideoFadesCopy(VideoFadesFields):
    kind: Literal['video_fades_copy']
    sourceProjectId: str
    sourceRevision: str


DissolveFrameCount=Annotated[int,Field(ge=1,le=MAX_DISSOLVE_FRAMES,strict=True)]


class DissolveArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    from_clip_id: ProjectId
    duration_frames: DissolveFrameCount
    expected_revision: Revision


class DissolveFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    fromClipId: str
    trackId: str
    fps: int
    durationFrames: int
    overlapFrames: int
    startFrame: int


class DissolvePreview(DissolveFields):
    kind: Literal['dissolve_preview']


class DissolveCopy(DissolveFields):
    kind: Literal['dissolve_copy']
    sourceProjectId: str
    sourceRevision: str


WipeKind=Literal['wipeLeft','wipeRight','wipeUp','wipeDown']


class WipeArguments(DissolveArguments):
    transition_kind: WipeKind


class WipeFields(DissolveFields):
    transitionKind: WipeKind


class WipePreview(WipeFields):
    kind: Literal['wipe_preview']


class WipeCopy(WipeFields):
    kind: Literal['wipe_copy']
    sourceProjectId: str
    sourceRevision: str


SpatialTransitionKind=Literal['pushLeft','pushRight','pushUp','pushDown','slideLeft','slideRight','slideUp','slideDown']


class SpatialTransitionArguments(DissolveArguments):
    transition_kind: SpatialTransitionKind


class SpatialTransitionFields(DissolveFields):
    transitionKind: SpatialTransitionKind


class SpatialTransitionPreview(SpatialTransitionFields):
    kind: Literal['spatial_transition_preview']


class SpatialTransitionCopy(SpatialTransitionFields):
    kind: Literal['spatial_transition_copy']
    sourceProjectId: str
    sourceRevision: str


ColorDipKind=Literal['dipBlack','dipWhite']


class ColorDipArguments(DissolveArguments):
    transition_kind: ColorDipKind


class ColorDipFields(DissolveFields):
    transitionKind: ColorDipKind


class ColorDipPreview(ColorDipFields):
    kind: Literal['color_dip_preview']


class ColorDipCopy(ColorDipFields):
    kind: Literal['color_dip_copy']
    sourceProjectId: str
    sourceRevision: str


MotionMatchPercent=Annotated[int,Field(ge=-MATCH_OFFSET_PERCENT,le=MATCH_OFFSET_PERCENT,strict=True)]
MotionMatchFrames=Annotated[int,Field(ge=1,le=MATCH_MCP_MAX_FRAMES,strict=True)]


class MotionMatchArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    from_clip_id: ProjectId
    duration_frames: MotionMatchFrames
    dx_percent: MotionMatchPercent
    dy_percent: MotionMatchPercent
    expected_revision: Revision


class MotionMatchFields(DissolveFields):
    dxPercent: MotionMatchPercent
    dyPercent: MotionMatchPercent


class MotionMatchPreview(MotionMatchFields):
    kind: Literal['motion_match_preview']


class MotionMatchCopy(MotionMatchFields):
    kind: Literal['motion_match_copy']
    sourceProjectId: str
    sourceRevision: str


PositionPercent=Annotated[int,Field(ge=POSITION_PERCENT_MIN,le=POSITION_PERCENT_MAX,strict=True)]


class ClipPositionArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    x_percent: PositionPercent
    y_percent: PositionPercent
    expected_revision: Revision


class ClipPositionFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    clipKind: Literal['image','video']
    beforeXScalar: float
    beforeYScalar: float
    targetXPercent: int
    targetYPercent: int


class ClipPositionPreview(ClipPositionFields):
    kind: Literal['clip_position_preview']


class ClipPositionCopy(ClipPositionFields):
    kind: Literal['clip_position_copy']
    sourceProjectId: str
    sourceRevision: str


class PositionKeysArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    start_x_percent: PositionPercent
    start_y_percent: PositionPercent
    end_x_percent: PositionPercent
    end_y_percent: PositionPercent
    expected_revision: Revision


class PositionKeysFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    durationFrames: int
    interpolation: Literal['linear']
    startXPercent: int
    startYPercent: int
    endXPercent: int
    endYPercent: int


class PositionKeysPreview(PositionKeysFields):
    kind: Literal['position_keys_preview']


class PositionKeysCopy(PositionKeysFields):
    kind: Literal['position_keys_copy']
    sourceProjectId: str
    sourceRevision: str


class OpacityKeysArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    start_opacity_percent: PositionPercent
    end_opacity_percent: PositionPercent
    expected_revision: Revision


class OpacityKeysFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    durationFrames: int
    interpolation: Literal['linear']
    startOpacityPercent: int
    endOpacityPercent: int


class OpacityKeysPreview(OpacityKeysFields):
    kind: Literal['opacity_keys_preview']


class OpacityKeysCopy(OpacityKeysFields):
    kind: Literal['opacity_keys_copy']
    sourceProjectId: str
    sourceRevision: str


class BrightnessKeysArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    start_brightness_percent: BrightnessPercent
    end_brightness_percent: BrightnessPercent
    expected_revision: Revision


class BrightnessKeysFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    durationFrames: int
    interpolation: Literal['linear']
    startBrightnessPercent: int
    endBrightnessPercent: int


class BrightnessKeysPreview(BrightnessKeysFields):
    kind: Literal['brightness_keys_preview']


class BrightnessKeysCopy(BrightnessKeysFields):
    kind: Literal['brightness_keys_copy']
    sourceProjectId: str
    sourceRevision: str


PositionEaseMode=Literal['linear','easeIn','easeOut','smooth','hold']


class PositionEaseArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    easing: PositionEaseMode
    expected_revision: Revision


class PositionEaseFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    durationFrames: int
    beforeEasing: PositionEaseMode
    targetEasing: PositionEaseMode


class PositionEasePreview(PositionEaseFields):
    kind: Literal['position_ease_preview']


class PositionEaseCopy(PositionEaseFields):
    kind: Literal['position_ease_copy']
    sourceProjectId: str
    sourceRevision: str


class MotionSplitArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    at_frame: Frame
    expected_revision: Revision


class MotionSplitFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    fps: int
    atFrame: int
    leftFrames: int
    rightFrames: int


class MotionSplitPreview(MotionSplitFields):
    kind: Literal['motion_split_preview']


class MotionSplitCopy(MotionSplitFields):
    kind: Literal['motion_split_copy']
    sourceProjectId: str
    sourceRevision: str
    rightClipId: str


RotationDegrees=Annotated[int,Field(ge=ROTATION_MIN,le=ROTATION_MAX,strict=True)]


class ClipRotationArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    rotation_degrees: RotationDegrees
    expected_revision: Revision


class ClipRotationFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    clipKind: Literal['image','video']
    beforeRotationDegrees: float
    targetRotationDegrees: int


class ClipRotationPreview(ClipRotationFields):
    kind: Literal['clip_rotation_preview']


class ClipRotationCopy(ClipRotationFields):
    kind: Literal['clip_rotation_copy']
    sourceProjectId: str
    sourceRevision: str


ExactBoolean=Annotated[bool,Field(strict=True)]


class TrackSoloArguments(TypedDict):
    project_id: ProjectId
    track_id: ProjectId
    audio_solo: ExactBoolean
    expected_revision: Revision


class TrackSoloFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    trackId: str
    trackKind: Literal['audio','visual']
    beforeAudioSolo: bool
    targetAudioSolo: bool


class TrackSoloPreview(TrackSoloFields):
    kind: Literal['track_solo_preview']


class TrackSoloCopy(TrackSoloFields):
    kind: Literal['track_solo_copy']
    sourceProjectId: str
    sourceRevision: str


TrackRenameLabel=Annotated[str,Field(strict=True,min_length=1,max_length=80)]


class TrackRenameArguments(TypedDict):
    project_id: ProjectId
    track_id: ProjectId
    label: TrackRenameLabel
    expected_revision: Revision


class TrackRenameFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    trackId: str
    trackKind: Literal['audio','visual']
    sourceUnchanged: Literal[True]


class TrackRenamePreview(TrackRenameFields):
    kind: Literal['track_rename_preview']


class TrackRenameCopy(TrackRenameFields):
    kind: Literal['track_rename_copy']
    sourceProjectId: str
    sourceRevision: str


class TrackLockArguments(TypedDict):
    project_id: ProjectId
    track_id: ProjectId
    locked: ExactBoolean
    expected_revision: Revision


class TrackLockFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    trackId: str
    trackKind: Literal['audio','visual']
    beforeLocked: bool
    targetLocked: bool
    sourceUnchanged: Literal[True]


class TrackLockPreview(TrackLockFields):
    kind: Literal['track_lock_preview']


class MediaBinAssignArguments(TypedDict):
    project_id: ProjectId
    asset_id: ProjectId
    folder_id: ProjectId
    expected_revision: Revision


class MediaBinAssignReceipt(TypedDict):
    ok: Literal[True]
    kind: Literal['media_bin_assign_copy']
    projectId: ProjectId
    revision: Revision
    sourceProjectId: ProjectId
    sourceRevision: Revision
    assetId: ProjectId
    folderId: ProjectId


class TrackLockCopy(TrackLockFields):
    kind: Literal['track_lock_copy']
    sourceProjectId: str
    sourceRevision: str


class TrackMuteArguments(TypedDict):
    project_id: ProjectId
    track_id: ProjectId
    muted: ExactBoolean
    expected_revision: Revision


class TrackMuteFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    trackId: str
    trackKind: Literal['audio','visual','caption']
    beforeMuted: bool
    targetMuted: bool


class TrackMutePreview(TrackMuteFields):
    kind: Literal['track_mute_preview']


class TrackMuteCopy(TrackMuteFields):
    kind: Literal['track_mute_copy']
    sourceProjectId: str
    sourceRevision: str


GainTenthsDb=Annotated[int,Field(ge=MIN_GAIN_TENTHS,le=MAX_GAIN_TENTHS,strict=True)]


class TrackGainArguments(TypedDict):
    project_id: ProjectId
    track_id: ProjectId
    gain_tenths_db: GainTenthsDb
    expected_revision: Revision


class TrackGainFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    trackId: str
    trackKind: Literal['audio','visual']
    beforeGainTenthsDb: int
    targetGainTenthsDb: int


class TrackGainPreview(TrackGainFields):
    kind: Literal['track_gain_preview']


class TrackGainCopy(TrackGainFields):
    kind: Literal['track_gain_copy']
    sourceProjectId: str
    sourceRevision: str


class SlideArguments(TypedDict):
    project_id: ProjectId
    left_clip_id: ProjectId
    center_clip_id: ProjectId
    right_clip_id: ProjectId
    track_id: ProjectId
    delta_frames: SignedFrame
    expected_revision: Revision


class SlideRow(TypedDict):
    role: Literal['original','slide_left','slide_center','slide_right']
    clipId: str
    kind: Literal['video','audio']
    trackId: str
    sequenceInFrame: int
    sequenceOutFrame: int
    sourceInFrame: int
    sourceOutFrame: int


class SlideFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    trackId: str
    fps: int
    deltaFrames: int
    before: Annotated[list[SlideRow],Field(min_length=3,max_length=3)]
    changes: Annotated[list[SlideRow],Field(min_length=3,max_length=3)]


class SlidePreview(SlideFields):
    kind: Literal['slide_clip_preview']


class SlideCopy(SlideFields):
    kind: Literal['slide_copy']
    sourceProjectId: str
    sourceRevision: str


class RollArguments(TypedDict):
    project_id: ProjectId
    left_clip_id: ProjectId
    right_clip_id: ProjectId
    track_id: ProjectId
    delta_frames: SignedFrame
    expected_revision: Revision


class RollRow(TypedDict):
    role: Literal['original','rolled_left','rolled_right']
    clipId: str
    kind: Literal['video','audio']
    trackId: str
    sequenceInFrame: int
    sequenceOutFrame: int
    sourceInFrame: int
    sourceOutFrame: int


class RollFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    trackId: str
    fps: int
    deltaFrames: int
    beforeCutFrame: int
    targetCutFrame: int
    before: Annotated[list[RollRow],Field(min_length=2,max_length=2)]
    changes: Annotated[list[RollRow],Field(min_length=2,max_length=2)]


class RollPreview(RollFields):
    kind: Literal['roll_cut_preview']


class RollCopy(RollFields):
    kind: Literal['roll_copy']
    sourceProjectId: str
    sourceRevision: str


class SlipArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    delta_frames: SignedFrame
    expected_revision: Revision


class SlipCopyArguments(SlipArguments):
    track_id: ProjectId


class SlipRow(TypedDict):
    role: Literal['original','slipped']
    clipId: str
    kind: Literal['video','audio']
    trackId: str
    sequenceInFrame: int
    sequenceOutFrame: int
    sourceInFrame: int
    sourceOutFrame: int


class SlipFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    fps: int
    ripple: Literal[False]
    deltaFrames: int
    before: SlipRow
    changes: list[SlipRow]


class SlipPreview(SlipFields):
    kind: Literal['slip_clip_preview']


class SlipCopy(SlipFields):
    kind: Literal['slip_copy']
    sourceProjectId: str
    sourceRevision: str


class MoveClipArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    target_start_frame: Frame
    expected_revision: Revision


class MoveCopyArguments(MoveClipArguments):
    track_id: ProjectId


class MoveClipRow(TypedDict):
    role: Literal['original','moved']
    clipId: str
    kind: Literal['video','audio']
    trackId: str
    sequenceInFrame: int
    sequenceOutFrame: int
    sourceInFrame: int
    sourceOutFrame: int


class MoveClipPreview(TypedDict):
    ok: Literal[True]
    kind: Literal['move_clip_preview']
    projectId: str
    revision: str
    clipId: str
    fps: int
    ripple: Literal[False]
    before: MoveClipRow
    changes: list[MoveClipRow]
    durationFramesBefore: int
    plannedDurationFrames: int


class MoveCopy(TypedDict):
    ok: Literal[True]
    kind: Literal['move_copy']
    sourceProjectId: str
    sourceRevision: str
    projectId: str
    revision: str
    clipId: str
    fps: int
    ripple: Literal[False]
    before: MoveClipRow
    changes: list[MoveClipRow]


class DuplicateClipRow(TypedDict):
    role: Literal['original','copied']
    clipId: str|None
    kind: Literal['video','audio']
    trackId: str
    sequenceInFrame: int
    sequenceOutFrame: int
    sourceInFrame: int
    sourceOutFrame: int


class DuplicateCopy(TypedDict):
    ok: Literal[True]
    kind: Literal['duplicate_copy']
    sourceProjectId: str
    sourceRevision: str
    projectId: str
    revision: str
    clipId: str
    fps: int
    ripple: Literal[False]
    before: DuplicateClipRow
    changes: list[DuplicateClipRow]


class DuplicateClipStepPreview(TypedDict):
    ok: Literal[True]
    kind: Literal['duplicate_clip_preview']
    projectId: str
    revision: str
    clipId: str
    fps: int
    ripple: Literal[False]
    before: DuplicateClipRow
    changes: list[DuplicateClipRow]



class DuplicateClipPreview(DuplicateClipStepPreview):
    clipCountBefore: int
    plannedClipCount: int
    durationFramesBefore: int
    plannedDurationFrames: int


class DuplicateClipBatchStep(TypedDict):
    __pydantic_config__ = ConfigDict(extra='forbid')
    clip_id: ProjectId
    target_start_frame: Frame


DuplicateClipBatchSteps=Annotated[list[DuplicateClipBatchStep],Field(min_length=1,max_length=8)]


class DuplicateClipBatchArguments(TypedDict):
    project_id: ProjectId
    copies: DuplicateClipBatchSteps
    expected_revision: Revision


class DuplicateClipBatchPreview(TypedDict):
    ok: Literal[True]
    kind: Literal['duplicate_clip_batch_preview']
    projectId: str
    revision: str
    fps: int
    ripple: Literal[False]
    plans: list[DuplicateClipStepPreview]
    clipCountBefore: int
    plannedClipCount: int
    durationFramesBefore: int
    plannedDurationFrames: int


class MarkerPlacementArguments(TypedDict):
    project_id: ProjectId
    frame: Frame
    marker_kind: Literal['plain']
    expected_revision: Revision


class MarkerPlacementFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    fps: int
    frame: int
    markerKind: Literal['plain']
    markerCountBefore: int
    plannedMarkerCount: int
    sameFrameMarkerCount: int


class MarkerPlacementPreview(MarkerPlacementFields):
    kind: Literal['marker_placement_preview']


class MarkerCopy(MarkerPlacementFields):
    kind: Literal['marker_copy']
    sourceProjectId: str
    sourceRevision: str
    markerId: str


class MarkerMoveArguments(TypedDict):
    project_id: ProjectId
    marker_id: ProjectId
    target_frame: Frame
    expected_revision: Revision


class MarkerMoveFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    markerId: str
    fps: int
    fromFrame: int
    targetFrame: int
    markerCount: int
    targetPeerCount: int


class MarkerMovePreview(MarkerMoveFields):
    kind: Literal['marker_move_preview']


class MarkerMoveCopy(MarkerMoveFields):
    kind: Literal['marker_move_copy']
    sourceProjectId: str
    sourceRevision: str


class MarkerOmissionArguments(TypedDict):
    project_id: ProjectId
    marker_id: ProjectId
    expected_revision: Revision


class MarkerOmitCopyArguments(MarkerOmissionArguments):
    frame: Frame


class MarkerOmissionFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    markerId: str
    fps: int
    frame: int
    markerCountBefore: int
    plannedMarkerCount: int
    remainingSameFrameMarkerCount: int


class MarkerOmissionPreview(MarkerOmissionFields):
    kind: Literal['marker_omission_preview']


class MarkerOmitCopy(MarkerOmissionFields):
    kind: Literal['marker_omit_copy']
    sourceProjectId: str
    sourceRevision: str


class DeleteClipArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    expected_revision: Revision


class DeleteCopyArguments(DeleteClipArguments):
    track_id: ProjectId


class DeleteCopy(TypedDict):
    ok: Literal[True]
    kind: Literal['delete_copy']
    sourceProjectId: str
    sourceRevision: str
    projectId: str
    revision: str
    clipId: str
    fps: int
    ripple: Literal[False]
    before: TrimRow
    changes: Annotated[list[TrimRow],Field(max_length=0)]


class DeleteClipStepPreview(TypedDict):
    ok: Literal[True]
    kind: Literal['delete_clip_preview']
    projectId: str
    revision: str
    clipId: str
    fps: int
    ripple: Literal[False]
    before: TrimRow
    changes: list[TrimRow]


class DeleteClipPreview(DeleteClipStepPreview):
    clipCountBefore: int
    plannedClipCount: int
    durationFramesBefore: int
    plannedDurationFrames: int
    remainingSameTrackOverlapCount: int


class PropertyStep(TypedDict):
    __pydantic_config__=ConfigDict(extra='forbid')
    clip_id: ProjectId
    track_id: ProjectId


class BatchPosition(PropertyStep):
    op: Literal['position']
    x_percent: PositionPercent
    y_percent: PositionPercent


class BatchScale(PropertyStep):
    op: Literal['scale']
    scale_percent: ScalePercent


class BatchRotation(PropertyStep):
    op: Literal['rotation']
    rotation_degrees: RotationDegrees


class BatchOpacity(PropertyStep):
    op: Literal['opacity']
    opacity_percent: OpacityPercent


class BatchVolume(PropertyStep):
    op: Literal['volume']
    volume_percent: VolumePercent


class BatchAudioFades(PropertyStep):
    op: Literal['audio_fades']
    fade_in_frames: FadeFrameCount
    fade_out_frames: FadeFrameCount


class BatchTitleAlignment(PropertyStep):
    op: Literal['title_alignment']
    text_align: TitleAlignment


class BatchTitleColor(PropertyStep):
    op: Literal['title_color']
    color_hex: TitleColorHex


PropertyBatchStep=Annotated[BatchPosition|BatchScale|BatchRotation|BatchOpacity|BatchVolume|BatchAudioFades|BatchTitleAlignment|BatchTitleColor,
                            Field(discriminator='op')]
PropertySteps=Annotated[list[PropertyBatchStep],Field(min_length=1,max_length=MAX_PROPERTY_STEPS)]


class PropertyBatchArguments(TypedDict):
    project_id: ProjectId
    edits: PropertySteps
    expected_revision: Revision


class PropertyChange(TypedDict):
    op: Literal['position','scale','rotation','opacity','volume','audio_fades','title_alignment','title_color']
    clipId: str
    trackId: str
    previous: dict[str,int|float|str|None]
    target: dict[str,int|float|str]


class PropertyBatchFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    changes: list[PropertyChange]
    affectedClipCount: int
    sourceUnchanged: Literal[True]


class PropertyBatchPreview(PropertyBatchFields):
    kind: Literal['property_batch_preview']


class PropertyBatchCopy(PropertyBatchFields):
    kind: Literal['property_batch_copy']
    sourceProjectId: str
    sourceRevision: str


class ReduceTrimStep(TypedDict):
    __pydantic_config__ = ConfigDict(extra='forbid')
    op: Literal['trim']
    clip_id: ProjectId
    start_frame: Frame
    end_frame_exclusive: Frame


class ReduceDeleteStep(TypedDict):
    __pydantic_config__ = ConfigDict(extra='forbid')
    op: Literal['delete']
    clip_id: ProjectId


ReduceStep=Annotated[ReduceTrimStep|ReduceDeleteStep,Field(discriminator='op')]
ReduceSteps=Annotated[list[ReduceStep],Field(min_length=1,max_length=MAX_REDUCE_BATCH)]


class ReduceBatchArguments(TypedDict):
    project_id: ProjectId
    edits: ReduceSteps
    expected_revision: Revision


class ReduceBatchFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    fps: int
    ripple: Literal[False]
    plans: list[TrimPreview|DeleteClipStepPreview]
    clipCountBefore: int
    plannedClipCount: int
    durationFramesBefore: int
    plannedDurationFrames: int


class ReduceBatchPreview(ReduceBatchFields):
    kind: Literal['reduce_edit_batch_preview']


class ReduceBatchCopy(ReduceBatchFields):
    kind: Literal['reduce_batch_copy']
    sourceProjectId: str
    sourceRevision: str


ShotSourceSlot=Annotated[int,Field(ge=1,le=MAX_SOURCE_SLOTS,strict=True)]
ShotSourceFrame=Annotated[int,Field(ge=0,le=999_999_999,strict=True)]
ShotCatalogLimit=Annotated[int,Field(ge=1,le=MAX_CATALOG_PAGE,strict=True)]
ShotCatalogOffset=Annotated[int,Field(ge=0,le=MAX_SOURCE_SLOTS,strict=True)]


PcmSourceSample=Annotated[int,Field(ge=0,le=MAX_SOURCE_SAMPLES,strict=True)]


class PcmPlacementArguments(TypedDict):
    project_id: ProjectId
    track_id: ProjectId
    source_slot: ShotSourceSlot
    source_in_sample: PcmSourceSample
    source_out_sample_exclusive: PcmSourceSample
    destination_start_frame: Frame
    expected_revision: Revision


class PcmCatalogRow(TypedDict):
    sourceSlot: int
    sampleRate: Literal[48000]
    channels: Literal[1,2]
    codec: Literal['pcm_s16le','pcm_s24le','pcm_s32le','pcm_f32le','pcm_u8']
    storedSamples: int
    addressableSamplesExclusive: int
    samplesPerTimelineFrame: int


class PcmCatalog(TypedDict):
    schemaVersion: Literal[1]
    projectId: str
    revision: str
    fps: int
    sources: list[PcmCatalogRow]
    eligibleSourceCount: int
    filesVerified: Literal[False]
    nextOffset: int|None


class PcmPlacementFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    trackId: str
    sourceSlot: int
    fps: int
    sampleRate: Literal[48000]
    samplesPerTimelineFrame: int
    sourceInSample: int
    sourceOutSampleExclusive: int
    timelineInFrame: int
    timelineOutFrameExclusive: int
    plannedDurationFrames: int
    plannedClipCount: int
    filesVerified: Literal[False]
    ripple: Literal[False]


class PcmPlacementPreview(PcmPlacementFields):
    kind: Literal['pcm_placement_preview']


class PcmPlacementCopy(PcmPlacementFields):
    kind: Literal['pcm_placement_copy']
    sourceProjectId: str
    sourceRevision: str
    createdClipId: str


class ShotInput(TypedDict):
    __pydantic_config__=ConfigDict(extra='forbid')
    source_slot: ShotSourceSlot
    source_in_frame: ShotSourceFrame
    source_out_frame_exclusive: ShotSourceFrame


ShotInputs=Annotated[list[ShotInput],Field(min_length=1,max_length=MAX_SHOTS)]


class ShotPlanArguments(TypedDict):
    project_id: ProjectId
    track_id: ProjectId
    destination_start_frame: Frame
    shots: ShotInputs
    expected_revision: Revision


class ShotCatalogArguments(TypedDict):
    project_id: ProjectId
    expected_revision: Revision
    limit: NotRequired[ShotCatalogLimit]
    offset: NotRequired[ShotCatalogOffset]


class ShotCatalogRow(TypedDict):
    sourceSlot: int
    availableSourceFrames: int
    width: int
    height: int
    savedSilent: Literal[True]


class ShotCatalog(TypedDict):
    schemaVersion: Literal[1]
    projectId: str
    revision: str
    fps: int
    eligibleSourceCount: int
    sources: list[ShotCatalogRow]
    filesVerified: Literal[False]
    nextOffset: int|None


class ShotPlanRow(TypedDict):
    sourceSlot: int
    sourceInFrame: int
    sourceOutFrameExclusive: int
    timelineInFrame: int
    timelineOutFrameExclusive: int


NativeNestedRevision=Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{64}$')]


FractionalProjectId=Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')]
FractionalFrame=Annotated[int,Field(strict=True,ge=0,le=120)]


class FractionalClockArguments(TypedDict):
    project_id: FractionalProjectId
    snapshot: NativeNestedRevision
    frame: FractionalFrame


class FractionalClock(TypedDict):
    schemaVersion: Literal[1]
    projectId: FractionalProjectId
    revision: int
    snapshot: NativeNestedRevision
    frameRate: Literal['24000/1001','30000/1001','60000/1001']
    clockMode: Literal['23976-ndf','2997-df','5994-df']
    frame: FractionalFrame
    timecode: str
    startTimecode: str
    endFrameExclusive: FractionalFrame
    endTimecodeExclusive: str
    isExclusiveOut: bool


class NestedStructureArguments(TypedDict):
    project_id: ProjectId
    expected_revision: NativeNestedRevision


class NestedStructureRange(TypedDict):
    startFrame: int
    endFrameExclusive: int
    sourceInFrame: int
    sourceOutFrameExclusive: int


class NestedStructure(TypedDict):
    schemaVersion: Literal[1]
    projectId: str
    revision: NativeNestedRevision
    graphRevision: NativeNestedRevision
    scope: Literal['protected_native_structure_only']
    fps: int
    ordinaryClipCount: int
    childSequenceCount: int
    placementCount: int
    resolvedLeafCount: int
    maximumExpandedLeafDepth: int
    placements: list[NestedStructureRange]
    physicalSourcesChecked: Literal[False]


RecoverySlot=Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}-[A-Za-z0-9_-]{1,64}$')]


class NativeRecoveryArguments(TypedDict):
    project_id: ProjectId
    slot: RecoverySlot
    expected_revision: Revision
    draft_revision: Revision


class NativeRecoveryFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    draftRevision: str
    clipCount: int
    trackCount: int
    durationFrames: int
    fps: int
    registeredSourcesChecked: Literal[True]
    mediaDecoded: Literal[False]
    sourceUnchanged: Literal[True]


class NativeRecoveryPreview(NativeRecoveryFields):
    kind: Literal['native_recovery_preview']


class NativeRecoveryCopy(NativeRecoveryFields):
    kind: Literal['native_recovery_copy']
    sourceProjectId: str
    sourceRevision: str


class AppleAUCapabilityArguments(TypedDict):
    project_id: ProjectId
    expected_revision: Revision
    effect: Literal['eq','highpass','dynamics']


class AppleAUCapability(TypedDict):
    kind: Literal['approved_apple_au_capability']
    eligibleSourceCount: Annotated[int,Field(strict=True,ge=0,le=500)]
    effect: Literal['eq','highpass','dynamics']
    subtype: Literal['nbeq','hpas','dcmp']
    manufacturer: Literal['appl']
    systemManifestVersion: int | None
    registration: Literal['missing','rejected','verified']
    isolationPolicy: Literal['legacy-required','process-only','invalid']
    legacySandboxPrerequisitesPresent: bool
    available: bool
    workerExecuted: Literal[False]
    sandboxEnforcementVerified: Literal[False]
    thirdPartyHosting: Literal[False]
    mediaInspected: Literal[False]
    projectWritten: Literal[False]


class PortraitOutputPlanArguments(TypedDict):
    project_id: ProjectId
    expected_revision: Revision
    format: Literal['mp4','hevc','prores422','prores4444Alpha']
    output_fps: Literal[30,60]


class PortraitOutputPlan(TypedDict):
    kind: Literal['portrait_output_profile']
    format: Literal['mp4','hevc','prores422','prores4444Alpha']
    size: Literal['2160x3840']
    outputWidth: Literal[2160]
    outputHeight: Literal[3840]
    projectWidth: int
    projectHeight: int
    projectFps: Literal[24,25,30,50,60]
    projectFrames: Annotated[int,Field(strict=True,ge=1,le=36000)]
    outputFps: Literal[30,60]
    outputFrames: int | None
    scaledWidth: int
    scaledHeight: int
    padLeft: int
    padTop: int
    padding: Literal['transparent','black']
    status: Literal['geometry_cadence_compatible','inexact_duration']
    mediaInspected: Literal[False]
    encoderChecked: Literal[False]
    rendered: Literal[False]


class ProjectEffectReviewArguments(TypedDict):
    project_id: ProjectId
    expected_revision: Revision


class ProjectEffectReviewCounts(TypedDict):
    malformed_effect_entry: int
    unsupported_effect_type: int
    malformed_effect_stack: int
    unavailable_plugin_reference: int


class ProjectEffectReview(TypedDict):
    schemaVersion: Literal[1]
    projectId: str
    revision: str
    scope: Literal['native_open_effect_findings']
    resourceAvailabilityChecked: Literal[False]
    examinedClipCount: int
    affectedClipCount: int
    effectFindingCount: int
    counts: ProjectEffectReviewCounts


class MissingRelinkArguments(TypedDict):
    project_id: ProjectId
    missing_asset_id: ProjectId
    replacement_asset_id: ProjectId
    expected_revision: Revision


class MissingRelinkClip(TypedDict):
    clipId: str
    trackId: str
    timelineInFrame: int
    timelineOutFrameExclusive: int
    sourceInFrame: int
    sourceOutFrameExclusive: int


class MissingRelinkFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    fps: int
    affected: list[MissingRelinkClip]
    registrationVerified: Literal[True]
    mediaDecoded: Literal[False]
    sourceUnchanged: Literal[True]


class MissingRelinkPreview(MissingRelinkFields):
    kind: Literal['missing_media_relink_preview']


class MissingRelinkCopy(MissingRelinkFields):
    kind: Literal['missing_media_relink_copy']
    sourceProjectId: str
    sourceRevision: str


class AVDetachWindow(TypedDict):
    __pydantic_config__=ConfigDict(extra='forbid')
    timeline_start_frame: Frame
    source_in_frame: Frame
    source_out_frame_exclusive: Frame


class AVDetachArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    window: AVDetachWindow
    expected_revision: Revision


class AVDetachFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    clipId: str
    trackId: str
    fps: int
    timelineStartFrame: int
    timelineEndFrameExclusive: int
    sourceInFrame: int
    sourceOutFrameExclusive: int
    newAudioTrackIndex: int
    embeddedAudioDisabled: Literal[True]
    sourceUnchanged: Literal[True]
    filesVerified: Literal[False]


class AVDetachPreview(AVDetachFields):
    kind: Literal['av_detach_preview']


class AVDetachCopy(AVDetachFields):
    kind: Literal['av_detach_copy']
    sourceProjectId: str
    sourceRevision: str
    audioTrackId: str
    audioClipId: str


class ThreePointMarks(TypedDict):
    __pydantic_config__=ConfigDict(extra='forbid')
    source_in_frame: ShotSourceFrame|None
    source_out_frame_exclusive: ShotSourceFrame|None
    sequence_in_frame: Frame|None
    sequence_out_frame_exclusive: Frame|None


class ThreePointInsertArguments(TypedDict):
    project_id: ProjectId
    track_id: ProjectId
    source_slot: ShotSourceSlot
    marks: ThreePointMarks
    expected_revision: Revision


class SourceInsertArguments(TypedDict):
    project_id: ProjectId
    track_id: ProjectId
    destination_start_frame: Frame
    shot: ShotInput
    expected_revision: Revision


class SourceInsertFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    trackId: str
    fps: int
    inserted: ShotPlanRow
    shiftByFrames: int
    shifted: list[RippleDeleteShift]
    filesVerified: Literal[False]
    sourceUnchanged: Literal[True]


class ThreePointInsertFields(SourceInsertFields):
    computedMark: Literal['source_in_frame','source_out_frame_exclusive','sequence_in_frame','sequence_out_frame_exclusive']


class ThreePointInsertPreview(ThreePointInsertFields):
    kind: Literal['three_point_insert_preview']


class ThreePointInsertCopy(ThreePointInsertFields):
    kind: Literal['three_point_insert_copy']
    sourceProjectId: str
    sourceRevision: str
    createdClipId: str


class SourceInsertPreview(SourceInsertFields):
    kind: Literal['source_insert_preview']


class SourceInsertCopy(SourceInsertFields):
    kind: Literal['source_insert_copy']
    sourceProjectId: str
    sourceRevision: str
    createdClipId: str


class ShotSequenceFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    trackId: str
    fps: int
    shots: list[ShotPlanRow]
    plannedClipCount: int
    timelineInFrame: int
    timelineOutFrameExclusive: int
    plannedDurationFrames: int
    filesVerified: Literal[False]
    ripple: Literal[False]


class ShotSequencePreview(ShotSequenceFields):
    kind: Literal['shot_sequence_preview']


class ShotSequenceCopy(ShotSequenceFields):
    kind: Literal['shot_sequence_copy']
    sourceProjectId: str
    sourceRevision: str
    createdClipIds: list[str]


class AvAssemblyPlan(TypedDict):
    __pydantic_config__=ConfigDict(extra='forbid')
    video_track_id: ProjectId
    audio_track_id: ProjectId
    destination_start_frame: Frame
    shots: ShotInputs
    pcm_source_slot: ShotSourceSlot
    pcm_source_in_sample: PcmSourceSample
    pcm_source_out_sample_exclusive: PcmSourceSample


class AvAssemblyArguments(TypedDict):
    project_id: ProjectId
    assembly: AvAssemblyPlan
    expected_revision: Revision


class AvAssemblyFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    video: ShotSequencePreview
    audio: PcmPlacementPreview
    fps: int
    timelineInFrame: int
    timelineOutFrameExclusive: int
    plannedDurationFrames: int
    plannedClipCount: int
    filesVerified: Literal[False]
    ripple: Literal[False]


class AvAssemblyPreview(AvAssemblyFields):
    kind: Literal['av_assembly_preview']


class AvAssemblyCopy(AvAssemblyFields):
    kind: Literal['av_assembly_copy']
    sourceProjectId: str
    sourceRevision: str
    createdVideoClipIds: list[str]
    createdAudioClipId: str


class MixedEditPlan(TypedDict):
    __pydantic_config__=ConfigDict(extra='forbid')
    cuts: ReduceSteps
    properties: PropertySteps


class SplitTailArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    split_frame: Frame
    end_frame_exclusive: Frame
    expected_revision: Revision


class SplitTailSpan(TypedDict):
    sequenceInFrame: int
    sequenceOutFrame: int
    sourceInFrame: int
    sourceOutFrame: int


class SplitTailStep(TypedDict):
    operation: Literal['split', 'shorten_right']
    before: SplitTailSpan
    after: list[SplitTailSpan]


class SplitTailFields(TypedDict):
    ok: Literal[True]
    sourceProjectId: str
    sourceRevision: str
    clipId: str
    fps: int
    steps: list[SplitTailStep]


class SplitTailPreview(SplitTailFields):
    kind: Literal['split_tail_preview']
    createdProject: Literal[False]


class SplitTailCopy(SplitTailFields):
    kind: Literal['split_tail_copy']
    createdProject: Literal[True]
    projectId: str
    revision: str
    rightClipId: str


class TrimHistoryArguments(TypedDict):
    before_project_id: ProjectId
    after_project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    before_revision: Revision
    after_revision: Revision
    direction: Literal['undo','redo']


class TrimHistoryFields(TypedDict):
    ok: Literal[True]
    direction: Literal['undo','redo']
    beforeProjectId: ProjectId
    afterProjectId: ProjectId
    beforeRevision: Revision
    afterRevision: Revision
    clipId: ProjectId
    trackId: ProjectId
    fps: int
    before: SplitTailSpan
    after: SplitTailSpan
    nativeBrowserHistoryAccessed: Literal[False]
    filesVerified: Literal[False]


class TrimHistoryPreview(TrimHistoryFields):
    kind: Literal['trim_history_preview']
    createdProject: Literal[False]


class TrimHistoryCopy(TrimHistoryFields):
    kind: Literal['trim_history_copy']
    createdProject: Literal[True]
    projectId: ProjectId
    revision: Revision


class SplitHistoryArguments(TypedDict):
    before_project_id: ProjectId
    after_project_id: ProjectId
    clip_id: ProjectId
    right_clip_id: ProjectId
    track_id: ProjectId
    split_frame: Frame
    before_revision: Revision
    after_revision: Revision
    direction: Literal['undo','redo']


class SplitHistoryFields(TypedDict):
    ok: Literal[True]
    direction: Literal['undo','redo']
    beforeProjectId: ProjectId
    afterProjectId: ProjectId
    beforeRevision: Revision
    afterRevision: Revision
    clipId: ProjectId
    rightClipId: ProjectId
    trackId: ProjectId
    atFrame: int
    fps: int
    before: SplitTailSpan
    after: list[SplitTailSpan]
    nativeBrowserHistoryAccessed: Literal[False]
    filesVerified: Literal[False]


class SplitHistoryPreview(SplitHistoryFields):
    kind: Literal['split_history_preview']
    createdProject: Literal[False]


class SplitHistoryCopy(SplitHistoryFields):
    kind: Literal['split_history_copy']
    createdProject: Literal[True]
    projectId: ProjectId
    revision: Revision


class MixedTransactionArguments(TypedDict):
    project_id: ProjectId
    plan: MixedEditPlan
    expected_revision: Revision


class MixedTransactionFields(TypedDict):
    ok: Literal[True]
    projectId: str
    revision: str
    stepCount: int
    cutPlan: ReduceBatchPreview
    propertyPlan: PropertyBatchPreview
    sourceUnchanged: Literal[True]


class MixedTransactionPreview(MixedTransactionFields):
    kind: Literal['mixed_transaction_preview']


class MixedTransactionCopy(MixedTransactionFields):
    kind: Literal['mixed_transaction_copy']
    sourceProjectId: str
    sourceRevision: str


class TrimBatchStep(TypedDict):
    __pydantic_config__ = ConfigDict(extra='forbid')

    clip_id: ProjectId
    start_frame: Frame
    end_frame_exclusive: Frame


TrimSteps=Annotated[list[TrimBatchStep],Field(min_length=1,max_length=MAX_TRIM_BATCH)]


class TrimBatchArguments(TypedDict):
    project_id: ProjectId
    trims: TrimSteps
    expected_revision: Revision


class TrimBatchPreview(TypedDict):
    ok: Literal[True]
    kind: Literal['trim_batch_preview']
    projectId: str
    revision: str
    fps: int
    ripple: Literal[False]
    plans: list[TrimPreview]
    clipCount: int
    durationFramesBefore: int
    plannedDurationFrames: int


class SplitBatchStep(TypedDict):
    __pydantic_config__ = ConfigDict(extra='forbid')

    clip_id: ProjectId
    at_frame: Frame


SplitSteps=Annotated[list[SplitBatchStep],Field(min_length=1,max_length=MAX_SPLIT_BATCH)]


class SplitBatchArguments(TypedDict):
    project_id: ProjectId
    splits: SplitSteps
    expected_revision: Revision


class SplitBatchPreview(TypedDict):
    ok: Literal[True]
    kind: Literal['split_batch_preview']
    projectId: str
    revision: str
    fps: int
    plans: list[SplitPreview]
    clipCountBefore: int
    plannedClipCount: int


class ApprovedPngSequenceReceipt(TypedDict):
    id: ProjectId
    frames: int
    fps: Literal[24,30]
    width: int
    height: int


class ApprovedPsdVisibleTitleCopyReceipt(TypedDict):
    ok: Literal[True]
    kind: Literal['approved_psd_visible_title_copy']
    projectId: ProjectId
    revision: Revision
    layerCount: Literal[2]
    sourceWidth: Literal[1280]
    sourceHeight: Literal[720]
    titleInitiallyMuted: Literal[True]
    originalTypographyRetained: Literal[False]


class ApprovedPsdVectorRectangleReceipt(TypedDict):
    ok: Literal[True]
    kind: Literal['approved_psd_vector_rectangle']
    projectId: ProjectId
    revision: Revision
    layerCount: Literal[1]
    sourceWidth: Literal[1280]
    sourceHeight: Literal[720]
    maskShape: Literal['rectangle']
    maskX: Annotated[float,Field(ge=0,le=1)]
    maskY: Annotated[float,Field(ge=0,le=1)]
    maskWidth: Annotated[float,Field(ge=.25,le=1)]
    maskHeight: Annotated[float,Field(ge=.25,le=1)]
    maskFeather: Literal[0]
    maskInvert: Literal[False]


class ApprovedPsdRasterLayersReceipt(TypedDict):
    ok: Literal[True]
    kind: Literal['approved_psd_pixel_layers']
    projectId: ProjectId
    revision: Revision
    layerCount: int
    sourceWidth: int
    sourceHeight: int


class ApprovedPsd16LayerReceipt(TypedDict):
    ok: Literal[True]
    kind: Literal['approved_original_psd16_layer']
    outputId: ProjectId
    layerIndex: int
    bitDepth: Literal[16]
    profile: Literal['srgb','display_p3']
    width: int
    height: int
    left: int
    top: int
    opacityByte: int
    visible: bool


class ApprovedPngImportReceipt(TypedDict):
    id: ProjectId
    width: int
    height: int


VFRMapFrame=Annotated[int,Field(strict=True,ge=0,le=108000)]
VFRMapQuery=Annotated[list[VFRMapFrame],Field(min_length=1,max_length=8)]
VFRMapTime=Annotated[str,Field(strict=True,pattern=r'^[0-9]{1,13}(?:/[1-9][0-9]{0,12})?$',max_length=27)]


class VFRFrameMapArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    asset_id: ProjectId
    expected_revision: Revision
    query_frames: VFRMapQuery


class VFRFrameMapPoint(TypedDict):
    timelineFrame: VFRMapFrame
    sourceTime: VFRMapTime
    sourceFrameIndex: Annotated[int,Field(strict=True,ge=0,le=1799)]
    videoPts: VFRMapTime
    videoNext: VFRMapTime


class VFRFrameMapReceipt(TypedDict):
    kind: Literal['approved_vfr_frame_map']
    fps: int
    videoPresentationSamples: Annotated[int,Field(strict=True,ge=2,le=1800)]
    videoInitialOffset: VFRMapTime
    videoDuration: VFRMapTime
    variableIntervals: Literal[True]
    points: Annotated[list[VFRFrameMapPoint],Field(min_length=1,max_length=8)]
    sourceDigestVerified: Literal[True]
    containerTimingOnly: Literal[True]
    mediaDecoded: Literal[False]
    audioSyncCertified: Literal[False]
    physicalContactGroundTruth: Literal[False]
    renderSubmitted: Literal[False]


LongOutputFormat=Literal['mp4','hevc','prores422','prores4444Alpha']
LongOutputSize=Literal['native','1280x720','720x1280','720x720','1920x1080','1080x1920','1080x1080','2560x1440','3840x2160','2160x3840']
LongOutputRate=Literal['native','24','25','30','50','60','24000/1001','30000/1001','60000/1001']

class LongOutputArguments(TypedDict):
    project_id: ProjectId
    expected_revision: Revision
    format: LongOutputFormat
    output_size: LongOutputSize
    output_rate: LongOutputRate

class LongOutputReceipt(TypedDict):
    kind: Literal['approved_long_output_plan']
    basis: Literal['saved_native_timing_only']
    format: LongOutputFormat
    outputSize: LongOutputSize
    outputRate: LongOutputRate
    projectFps: int
    programFrames: int
    durationNumerator: int
    durationDenominator: int
    outputWidth: int
    outputHeight: int
    outputFrames: int
    outputFps: str
    nominalAudioSamples: int
    rasterPixelFrames: int
    maxProgramSeconds: int
    maxNativeRenderWallSeconds: int
    maxImportFileBytes: int
    maxTracks: int
    maxClips: int
    maxAssets: int
    sourceFilesChecked: Literal[False]
    codecAvailabilityChecked: Literal[False]
    effectResourceChecked: Literal[False]
    renderCreated: Literal[False]
class ExtentPlanKey(TypedDict):
    t: int
    x: float
    y: float
    width: float
    height: float


class ChunkCheckpointReceipt(TypedDict):
    kind: Literal['native_chunk_checkpoint_receipt']
    profile: Literal['experimental-chunked-hevc-v1']
    action: Literal['status','step','finalize']
    completedSegments: int
    segmentCount: Literal[3]
    state: Literal['paused','ready','complete']
    downloadReady: bool
    sourceBindingRechecked: Literal[True]
    stateHashChecked: Literal[True]
    pixelIdentical: Literal[False]
    rawOutputReturned: Literal[False]
    automaticRetry: Literal[False]


class ExtentPlanReceipt(TypedDict):
    kind: Literal['mask_extent_workbench_plan']
    schema: Literal['cut-studio.mask-extent.v1']
    basis: Literal['validated_geometry_only']
    width: int
    height: int
    fps: Literal[30]
    shape: Literal['rectangle','ellipse']
    sourceInFrame: int
    durationFrames: int
    keyCount: int
    maxKeys: int
    maxDurationFrames: int
    pixelFrames: int
    automaticTracking: Literal[False]
    sourceFileChecked: Literal[False]
    renderCreated: Literal[False]
    revision: int
    geometryKeys: list[ExtentPlanKey]
    sourceBindingRechecked: Literal[False]


class SourceTechnicalArguments(TypedDict):
    project_id: ProjectId
    asset_id: ProjectId
    expected_revision: Revision


class SourceTechnicalFields(TypedDict):
    container: Literal['mov','mp4','mxf','unknown']
    videoCodec: Literal['h264','hevc','prores','mpeg2video','unknown']
    videoProfile: str
    declaredRate: str | None
    clockStatus: Literal['timescale_reported','unknown']
    audioTrackCount: int
    audioCodecs: list[str]


class SourceTechnicalReceipt(TypedDict):
    projectId: ProjectId
    assetId: ProjectId
    revision: Revision
    width: int
    height: int
    hasAudio: bool
    basis: Literal['registration_metadata_only']
    technical: SourceTechnicalFields | None



class SpeedCurveMapArguments(TypedDict):
    project_id: ProjectId
    clip_id: ProjectId
    track_id: ProjectId
    expected_revision: Revision


class SpeedCurveMapReceipt(TypedDict):
    projectId: str
    revision: str
    clipId: str
    trackId: str
    basis: Literal['saved_native_clock']
    profile: str
    fps: int
    startSpeedPercent: int
    endSpeedPercent: int
    timelineInFrame: int
    timelineOutFrameExclusive: int
    sourceInFrame: int
    sourceOutFrameExclusive: int
    sourceFramesByTimelineOffset: Annotated[list[int],Field(min_length=8,max_length=180)]
    filesVerified: Literal[False]


class MaskTrackReportArguments(SpeedCurveMapArguments):
    pass


class SavedMaskReportKey(TypedDict):
    t: float
    x: float
    y: float
    ease: Literal['linear']


class SavedMaskReportCorrection(TypedDict):
    frame: int
    x: float
    y: float


class SavedMaskReportFrame(TypedDict):
    clipFrame: int
    timelineFrame: int
    pathX: float
    pathY: float
    effectiveX: float
    effectiveY: float
    basis: Literal['saved_path','manual_correction']


class MaskTrackReportReceipt(TypedDict):
    projectId: ProjectId
    revision: Revision
    clipId: ProjectId
    trackId: ProjectId
    basis: Literal['saved_native_mask_metadata']
    fps: int
    maskWidth: float
    maskHeight: float
    trackingKeys: list[SavedMaskReportKey]
    manualCorrections: list[SavedMaskReportCorrection]
    frames: list[SavedMaskReportFrame]
    filesVerified: Literal[False]


SnapMilliFrame=Annotated[int,Field(ge=-108000000,le=108000000,strict=True)]
SnapPlayhead=Annotated[int,Field(ge=0,le=108000000,strict=True)]
SnapZoom=Annotated[int,Field(ge=25,le=200,strict=True)]


class SnapPlacementArguments(SpeedCurveMapArguments):
    candidate_milli_frame: SnapMilliFrame
    playhead_milli_frame: SnapPlayhead
    zoom_pixels_per_second: SnapZoom
    snap_enabled: ExactBoolean
    shift_bypass: ExactBoolean


class SnapPlacementMatch(TypedDict):
    kind: Literal['origin','playhead','clip_start','clip_end']
    clipId: str | None
    frame: int


class SnapPlacementReceipt(TypedDict):
    projectId: ProjectId
    revision: Revision
    clipId: ProjectId
    trackId: ProjectId
    fps: int
    candidateMilliFrame: SnapMilliFrame
    playheadMilliFrame: SnapPlayhead
    zoomPixelsPerSecond: SnapZoom
    snapEnabled: bool
    shiftBypass: bool
    toleranceSeconds: float
    boundaryCount: int
    snappedFrame: int
    plannedStartFrame: int
    match: SnapPlacementMatch | None
    basis: Literal['saved_timeline_explicit_view_inputs']


ShuttleFrame=Annotated[int,Field(strict=True,ge=0,le=108000)]
ShuttleElapsed=Annotated[int,Field(strict=True,ge=0,le=300000)]
ShuttleRate=Annotated[Literal[-8,-4,-2,-1,0,1,2,4,8],BeforeValidator(_strict_integer_rate)]
ShuttleKey=Literal['j','k','l']


BoundedCutProfile=Literal['hevc_full_native','hevc_range','hevc_custom_output','other']


class BoundedCutPreflightArguments(TypedDict):
    project_id: ProjectId
    expected_revision: Revision
    output_profile: BoundedCutProfile


class BoundedCutPreflightReceipt(TypedDict):
    kind: Literal['approved_bounded_cut_preflight']
    outputProfile: BoundedCutProfile
    structuralCandidate: Annotated[bool,Field(strict=True)]
    reason: Literal['none','output_profile','saved_structure']
    candidateSourceCount: Annotated[int,Field(strict=True,ge=0,le=60)]
    candidateDurationFrames: Annotated[int,Field(strict=True,ge=0,le=27000)]
    candidateScaledVideoBranches: Literal[0,1]
    candidateContiguousAudioBranches: Literal[0,1]
    unoptimizedClipBranches: Annotated[int,Field(strict=True,ge=0,le=60)]
    requiresMediaCertification: Annotated[bool,Field(strict=True)]
    mediaFilesOpened: Literal[False]
    mediaCertified: Literal[False]
    resourceGuardEvaluated: Literal[False]
    renderSubmitted: Literal[False]


class ShuttlePlanArguments(TypedDict):
    project_id: ProjectId
    expected_revision: Revision
    current_frame: ShuttleFrame
    previous_rate: ShuttleRate
    key: ShuttleKey
    elapsed_millis: ShuttleElapsed


class ShuttlePlanReceipt(TypedDict):
    projectId: ProjectId
    revision: Revision
    fps: int
    endFrameExclusive: ShuttleFrame
    inputFrame: ShuttleFrame
    previousRate: ShuttleRate
    key: ShuttleKey
    elapsedMillis: ShuttleElapsed
    startFrame: ShuttleFrame
    keyRate: ShuttleRate
    projectedFrame: ShuttleFrame
    projectedRate: ShuttleRate
    stoppedAtBoundary: bool
    basis: Literal['saved_timeline_explicit_clock']
    filesVerified: Literal[False]


class ApprovedAafImportReceipt(TypedDict):
    ok: Literal[True]
    kind: Literal['approved_aaf_offline_import']
    projectId: ProjectId
    revision: Revision
    pictureCuts: Literal[1]
    audioCuts: Literal[1]
    fps: Literal[25]


class ApprovedAafExportReceipt(TypedDict):
    ok: Literal[True]
    kind: Literal['approved_aaf_offline_export']
    outputId: ProjectId
    pictureCuts: Literal[1]
    audioCuts: Literal[1]
    fps: Literal[25]
    manualRelink: Literal[True]


class ApprovedFcp7ImportReceipt(TypedDict):
    ok: Literal[True]
    kind: Literal['approved_fcp7_relink_import']
    projectId: ProjectId
    revision: Revision
    cutCount: int
    linkedAudioCount: int


class ApprovedFcp7TitleGainReceipt(TypedDict):
    ok: Literal[True]
    kind: Literal['approved_fcp7_title_gain_export']
    outputId: ProjectId
    format: Literal['xmeml_v5']
    titleCount: Literal[1]
    audioGainCount: Literal[1]
    manualRelink: Literal[True]


class ApprovedFcp7Receipt(TypedDict):
    ok: Literal[True]
    kind: Literal['approved_fcp7_relink_export']
    outputId: ProjectId
    cutCount: int
    format: Literal['xmeml_v5']
    manualRelink: Literal[True]


class ApprovedProxySelectionArguments(TypedDict):
    project_id:ProjectId
    asset_id:ProjectId
    expected_revision:Revision
    proxy_enabled:ExactBoolean


class ApprovedProxySelectionPlan(TypedDict):
    kind:Literal['approved_proxy_selection_plan']
    projectId:ProjectId
    assetId:ProjectId
    requestedProxyEnabled:ExactBoolean
    selectedSource:Literal['original','proxy']
    originalAndProxyShaVerified:Literal[True]
    registeredOriginalWidth:Literal[1280]
    registeredOriginalHeight:Literal[720]
    decodesMedia:Literal[False]
    changesPlaybackOrSettings:Literal[False]


class ApprovedPackageRoundtripAudit(TypedDict):
    kind:Literal['approved_native_package_roundtrip_audit']
    packageVersion:Literal[1]
    sourceCount:int
    trackCount:int
    clipCount:int
    manifestMatchesOriginal:ExactBoolean
    dependencyCheckPassed:ExactBoolean
    replacementIdsDistinct:ExactBoolean
    registeredMetadataMatches:ExactBoolean
    authoredCopyMatches:ExactBoolean
    allStructuralChecksPassed:ExactBoolean
    archiveMediaExtracted:Literal[False]
    archiveMediaCrcChecked:Literal[False]
    decodedOutputVerified:Literal[False]


class ApprovedProxyOriginalArguments(TypedDict):
    project_id: ProjectId
    start_frame: Frame
    end_frame_exclusive: Frame
    expected_revision: Revision


class ApprovedOutputPresetReceipt(TypedDict):
    ok: Literal[True]
    kind: Literal['approved_native_output_preset']
    outputId: ProjectId
    sizeBytes: int
    frameCount: int
    format: Literal['mp4']
    width: Literal[1280]
    height: Literal[720]
    fps: Literal[30]
    encoder: Literal['libx264']
    videoTargetKbps: int
    audioTargetKbps: int


class ApprovedProxyOriginalReceipt(TypedDict):
    ok: Literal[True]
    kind: Literal['approved_proxy_original_render']
    outputId: ProjectId
    sizeBytes: int
    frameCount: int
    sourceBasis: Literal['approved_original_only']


class ApprovedShortProxyArguments(TypedDict):
    project_id: ProjectId
    asset_id: ProjectId
    expected_revision: Revision


class ApprovedProxyBatchQueueArguments(TypedDict):
    project_id: ProjectId
    expected_revision: Revision


class ApprovedProxyBatchIdArguments(TypedDict):
    batch_id: ProjectId


class ApprovedProxyBatchCancelArguments(TypedDict):
    batch_id: ProjectId
    asset_id: ProjectId


class ApprovedProxyBatchItem(TypedDict):
    assetId: ProjectId
    state: Literal['queued','running','complete','cancelled','failed']


class ApprovedProxyBatchReceipt(TypedDict):
    ok: Literal[True]
    kind: Literal['approved_proxy_batch']
    batchId: ProjectId
    phase: Literal['held','running','complete']
    items: list[ApprovedProxyBatchItem]


class ApprovedShortProxyReceipt(TypedDict):
    ok: Literal[True]
    kind: Literal['approved_short_proxy']
    assetId: ProjectId
    width: Literal[320]
    height: Literal[180]
    frames: int
    published: Literal[True]

class ApprovedPreviewRecoveryReceipt(TypedDict):
    ok: Literal[True]
    kind: Literal['approved_preview_recovery']
    assetId: ProjectId
    width: Literal[320]
    height: Literal[180]
    frames: int
    published: Literal[True]


class ApprovedVideoImportArguments(TypedDict):
    approval_id: Annotated[str,Field(pattern=r'^[0-9a-f]{32}$',strict=True)]


class ApprovedPsdBottomFirstPairPreview(TypedDict):
    kind:Literal['approved_psd_bottom_first_pair_preview']
    profile:Literal['bottom-first-pair-v1']
    width:Annotated[int,Field(strict=True,ge=1,le=512)]
    height:Annotated[int,Field(strict=True,ge=1,le=512)]
    layerCount:Literal[2]
    smartTop:bool
    confirmationDigest:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{64}$')]
    sourceNamesReturned:Literal[False]
    sourceBytesReturned:Literal[False]
    projectMutated:Literal[False]
    published:Literal[False]


class ApprovedPsdBottomFirstPairExport(TypedDict):
    kind:Literal['approved_psd_bottom_first_pair_export']
    profile:Literal['bottom-first-pair-v1']
    width:Annotated[int,Field(strict=True,ge=1,le=512)]
    height:Annotated[int,Field(strict=True,ge=1,le=512)]
    layerCount:Literal[2]
    smartTop:bool
    artifactId:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')]
    sha256:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{64}$')]
    byteSize:Annotated[int,Field(strict=True,ge=1,le=8*1024**2)]
    sourceNamesReturned:Literal[False]
    sourceBytesReturned:Literal[False]
    projectMutated:Literal[False]
    published:Literal[True]


class ApprovedPsdBottomFirstPairExportArguments(TypedDict):
    approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')]
    confirmation_digest:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{64}$')]


class PremiereUXPManifestAssessment(TypedDict):
    kind: Literal['premiere_uxp_manifest_assessment']
    host: Literal['premierepro']
    manifestVersion: Literal[5]
    directCompatibility: Literal['unsupported']
    minimumHostVersion: Annotated[str,Field(strict=True,pattern=r'^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}$')]
    panelCount: Annotated[int,Field(strict=True,ge=0,le=4)]
    commandCount: Annotated[int,Field(strict=True,ge=0,le=4)]
    localFilesDeclared: Literal['not_declared','plugin','request','fullAccess']
    networkDeclared: Literal['not_declared','all','listed']
    listedDomainCount: Annotated[int,Field(strict=True,ge=0,le=8)]
    alternative: Literal['saved_native_timeline_read_only']
    executionAttempted: Literal[False]
    permissionsGranted: Literal[False]


class MltDeclaredSource(TypedDict):
    sourceOrdinal: Annotated[int,Field(strict=True,ge=1,le=4)]
    declaredFrames: Annotated[int,Field(strict=True,ge=1,le=10800)]


class MltElementaryPlan(TypedDict):
    kind: Literal['mlt_elementary_declared_clock_plan']
    profile: Literal['cut-studio-mlt-elementary-v1']
    planSha256: Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{64}$')]
    width: Literal[1280,1920]
    height: Literal[720,1080]
    fps: Literal[24,25,30]
    sourceCount: Annotated[int,Field(strict=True,ge=1,le=4)]
    declaredSources: Annotated[list[MltDeclaredSource],Field(min_length=1,max_length=4)]
    cutCount: Annotated[int,Field(strict=True,ge=1,le=64)]
    cutFrames: Annotated[int,Field(strict=True,ge=1,le=54000)]
    gapCount: Annotated[int,Field(strict=True,ge=0,le=64)]
    gapFrames: Annotated[int,Field(strict=True,ge=0,le=54000)]
    totalFrames: Annotated[int,Field(strict=True,ge=1,le=54000)]
    declarationsOnly: Literal[True]
    originalPathsUsed: Literal[False]
    sourceIdentityVerified: Literal[False]
    selectedSourceClockVerified: Literal[False]
    hostVerified: Literal[False]
    renderParityVerified: Literal[False]
    projectWritten: Literal[False]


class MltNativeProfilePlan(TypedDict):
    kind: Literal['mlt_native_profile_declared_clock_plan']
    profile: Literal['cut-studio-mlt-elementary-native-profiles-v2']
    planSha256: Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{64}$')]
    width: Literal[720,1080,1280,1920,2160,2560,3840]
    height: Literal[720,1080,1280,1440,1920,2160,3840]
    fps: Literal[24,25,30,50,60]
    declaredDisplayAspectNumerator: Literal[1,9,16]
    declaredDisplayAspectDenominator: Literal[1,9,16]
    declaredSquarePixels: Literal[True]
    declaredProgressive: Literal[True]
    sourceCount: Annotated[int,Field(strict=True,ge=1,le=4)]
    declaredSources: Annotated[list[MltDeclaredSource],Field(min_length=1,max_length=4)]
    cutCount: Annotated[int,Field(strict=True,ge=1,le=64)]
    cutFrames: Annotated[int,Field(strict=True,ge=1,le=108000)]
    gapCount: Annotated[int,Field(strict=True,ge=0,le=64)]
    gapFrames: Annotated[int,Field(strict=True,ge=0,le=108000)]
    totalFrames: Annotated[int,Field(strict=True,ge=1,le=108000)]
    declarationsOnly: Literal[True]
    originalPathsUsed: Literal[False]
    sourceIdentityVerified: Literal[False]
    selectedSourceClockVerified: Literal[False]
    hostVerified: Literal[False]
    renderParityVerified: Literal[False]
    projectWritten: Literal[False]


class PremiereDeclaredPlanCut(TypedDict):
    mediaObjectOrdinal:Annotated[int,Field(strict=True,ge=1,le=8)]
    startFrame:Annotated[int,Field(strict=True,ge=0,le=108000)]
    endFrameExclusive:Annotated[int,Field(strict=True,ge=1,le=108000)]
    declaredSourceInFrame:Annotated[int,Field(strict=True,ge=0,le=10800)]
    declaredSourceOutFrameExclusive:Annotated[int,Field(strict=True,ge=1,le=10800)]


class ApprovedPremiereDeclaredPlan(TypedDict):
    kind:Literal['premiere_declared_clock_plan']
    profile:Literal['cut-studio-premiere-declared-clock-plan-v1']
    projectRevision:Literal[38,45]
    fps:Literal[24,25,30,50,60]
    mediaObjectCount:Annotated[int,Field(strict=True,ge=1,le=8)]
    cutCount:Annotated[int,Field(strict=True,ge=1,le=64)]
    cuts:Annotated[list[PremiereDeclaredPlanCut],Field(min_length=1,max_length=64)]
    planDigest:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{64}$')]
    originAndCapacityOperatorDeclared:Literal[True]
    sourceOffsetArithmeticOnly:Literal[True]
    sourcePathsIgnored:Literal[True]
    sourceIdentityVerified:Literal[False]
    mediaOpened:Literal[False]
    effectsOrHostVerified:Literal[False]
    nativeImportSupported:Literal[False]
    projectModified:Literal[False]


class MogrtDeclarationAssessment(TypedDict):
    kind: Literal['mogrt_declaration_assessment']
    apiVersion: Literal['1.5','1.7']
    controlCount: Annotated[int,Field(strict=True,ge=0,le=64)]
    nativePlainTitleCount: Annotated[int,Field(strict=True,ge=0,le=64)]
    opaqueSwatchCount: Annotated[int,Field(strict=True,ge=0,le=64)]
    unsupportedControlCount: Annotated[int,Field(strict=True,ge=0,le=64)]
    sliderCount: Annotated[int,Field(strict=True,ge=0,le=64)]
    declaredFontCount: int
    declaredEffectCount: int
    declaredFileTypeCount: int
    declaredRendererCount: int
    directCompatibility: Literal['unsupported']
    executionAttempted: Literal[False]
    projectWritten: Literal[False]


class PsdStructureCounts(TypedDict):
    text: Annotated[int,Field(strict=True,ge=0,le=16)]
    smartObject: Annotated[int,Field(strict=True,ge=0,le=16)]
    rasterMask: Annotated[int,Field(strict=True,ge=0,le=16)]
    vectorMask: Annotated[int,Field(strict=True,ge=0,le=16)]


class PsdStructureAssessment(TypedDict):
    kind: Literal['psd_structure_assessment']
    scope: Literal['primary_checked','partial']
    layersChecked: Annotated[int,Field(strict=True,ge=0,le=16)]
    counts: PsdStructureCounts
    editableImportBlocked: bool
    compositePotentiallyAvailable: bool
    projectWritten: Literal[False]
    externalDereferenceAttempted: Literal[False]
    adobeHostVerified: Literal[False]


class PhotoshopUXPManifestAssessment(TypedDict):
    kind: Literal['photoshop_uxp_manifest_assessment']
    host: Literal['PS']
    manifestVersion: Literal[4,5]
    apiVersionDeclared: Literal['not_declared','1','2']
    directCompatibility: Literal['unsupported']
    minimumHostVersion: Annotated[str,Field(strict=True,pattern=r'^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}$')]
    panelCount: Annotated[int,Field(strict=True,ge=0,le=4)]
    commandCount: Annotated[int,Field(strict=True,ge=0,le=4)]
    localFilesDeclared: Literal['not_declared','plugin','request','fullAccess']
    networkDeclared: Literal['not_declared','all','listed']
    listedDomainCount: Annotated[int,Field(strict=True,ge=0,le=8)]
    alternative: Literal['native_track_layers_manual']
    executionAttempted: Literal[False]
    permissionsGranted: Literal[False]


class ValidVisualPresetBatchRow(TypedDict):
    slot: Annotated[int,Field(strict=True,ge=1,le=6)]
    status: Literal['valid']
    selectableByNativePicker: bool
    effectCount: int
    motionCount: int
    transformCount: int
    hasEmbeddedLut: bool
    release: int | None


class RejectedVisualPresetBatchRow(TypedDict):
    slot: Annotated[int,Field(strict=True,ge=1,le=6)]
    status: Literal['invalid']
    reason: Literal['invalid_json','unsupported_format','missing_embedded_lut','invalid_embedded_lut','native_validation_rejected']


class ApprovedVisualPresetBatch(TypedDict):
    kind: Literal['approved_native_visual_preset_batch_check']
    version: Literal[1]
    rows: Annotated[list[Annotated[ValidVisualPresetBatchRow|RejectedVisualPresetBatchRow,Field(discriminator='status')]],
                    Field(min_length=1,max_length=6)]
    validCount: int
    rejectedCount: int
    installed: Literal[False]
    libraryChecked: Literal[False]


class NativeEffectPackagePolicy(TypedDict):
    kind: Literal['native_effect_package_permission_preflight']
    schemaVersion: Literal[1]
    accepted: bool
    reason: Literal['accepted','invalid-manifest','permission-declaration','execution-declaration','external-reference-declaration','missing-builtin']
    grantsPermissions: Literal[False]
    supportsExecutablePlugins: Literal[False]
    requiresExplicitInstallApproval: Literal[True]
    installsPackage: Literal[False]
    executesCode: Literal[False]
    checksSandboxEnforcement: Literal[False]


NativeEffectPackageId=Annotated[str,Field(strict=True,max_length=64,pattern=r'^[a-z][a-z0-9]*(?:[.-][a-z0-9]+)*$')]


FixedVst3AssetId=Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')]

class ApprovedFixedVst3CopyArguments(TypedDict):
    source_id:FixedVst3AssetId
    previous_id:FixedVst3AssetId|None

FixedVst3Step=Annotated[int,Field(strict=True,ge=0,le=3)]

class ApprovedFixedVst3ParameterCopyArguments(TypedDict):
    source_id:FixedVst3AssetId
    step_index:FixedVst3Step
    previous_id:FixedVst3AssetId|None

class ApprovedFixedVst3ParameterCopyReceipt(TypedDict):
    id:FixedVst3AssetId
    sourceId:FixedVst3AssetId
    frames:Literal[24000]
    channels:Literal[2]
    sampleRate:Literal[48000]
    bitsPerSample:Literal[24]
    stepIndex:FixedVst3Step
    strictSeatbeltRequired:Literal[True]
    stateVerified:Literal[True]
    replay:bool


class ApprovedFixedVst3ExtendedCopyArguments(TypedDict):
    source_id:FixedVst3AssetId
    step_index:FixedVst3Step
    previous_id:FixedVst3AssetId|None


class FixedVst3RetentionReceipt(TypedDict):
    status:Literal['retained']
    count:Annotated[int,Field(strict=True,ge=1,le=12)]
    bytes:Annotated[int,Field(strict=True,ge=1,le=100663296)]
    limitCount:Literal[12]
    limitBytes:Literal[100663296]
    stageReservationBytes:Literal[8388608]


class ApprovedFixedVst3ExtendedCopyReceipt(TypedDict):
    id:FixedVst3AssetId
    sourceId:FixedVst3AssetId
    frames:Annotated[int,Field(strict=True,ge=1,le=192000)]
    channels:Literal[2]
    sampleRate:Literal[48000]
    bitsPerSample:Literal[24]
    stepIndex:FixedVst3Step
    strictSeatbeltRequired:Literal[True]
    stateVerified:Literal[True]
    replay:bool
    retention:FixedVst3RetentionReceipt


class ApprovedFixedVst3CopyReceipt(TypedDict):
    id:FixedVst3AssetId
    sourceId:FixedVst3AssetId
    frames:Literal[24000]
    channels:Literal[2]
    sampleRate:Literal[48000]
    bitsPerSample:Literal[24]
    strictSeatbeltRequired:Literal[True]
    stateVerified:Literal[True]
    replay:bool


class ApprovedFrei0rVideoCopyReceipt(TypedDict):
    ok:Literal[True]
    kind:Literal['approved_strict_frei0r_video_copy']
    sourceProjectId:ProjectId
    sourceRevision:Revision
    projectId:ProjectId
    revision:Revision
    clipId:ProjectId
    trackId:ProjectId
    sourceFrameCount:int
    strictSeatbeltRequired:Literal[True]
    sourceDigestPinned:Literal[True]
    workerVerified:Literal[True]
    createsDerivedMedia:Literal[False]


class ApprovedFrei0rVideoCopyArguments(TypedDict):
    project_id:ProjectId
    clip_id:ProjectId
    track_id:ProjectId
    expected_revision:Revision


class Frei0rVideoCapabilityArguments(TypedDict):
    effect_id: Literal['frei0r-invert0r']


class Frei0rVideoCapability(TypedDict):
    effectId: Literal['frei0r-invert0r']
    providerVersion: Literal['2.3.3']
    registration: Literal['missing','rejected','verified']
    isolationPolicy: Literal['process-only','legacy-required','invalid']
    legacySandboxPrerequisitesPresent: bool
    preflightReady: bool
    inputFormats: Annotated[list[Literal['mp4','m4v']],Field(min_length=2,max_length=2)]
    inputCodec: Literal['h264']
    videoColor: Literal['bt709-limited-sdr']
    pixelFormat: Literal['yuv420p']
    scanMode: Literal['progressive']
    sampleAspectRatio: Literal['1:1']
    cadence: Literal['contiguous-integer-cfr']
    frameRates: Annotated[list[Literal[24,25,30,50,60]],Field(min_length=5,max_length=5)]
    maxInputBytes: Literal[8388608]
    maxRawRgbaBytes: Literal[25165824]
    maxDurationSeconds: Literal[2]
    minFrames: Literal[2]
    minDimension: Literal[8]
    maxDimension: Literal[512]
    dimensionMultiple: Literal[8]
    audioPolicy: Literal['none-or-aligned-aac-lc-48khz-stereo']
    workerExecuted: Literal[False]
    sandboxEnforcementVerified: Literal[False]
    mediaInspected: Literal[False]


class EffectPackageManifestArguments(TypedDict):
    package_id: NativeEffectPackageId
    expected_revision: NativeNestedRevision


class EffectPackageIntegerControl(TypedDict):
    slot: Annotated[int,Field(strict=True,ge=1,le=6)]
    min: int
    max: int
    default: int


class NativeMigrationCounts(TypedDict):
    missingSources:int
    reportedBlockingIssues:int
    omittedFields:int
    changedFields:int
    otherIssues:int


MigrationAcceptanceLossCode=Literal['other-clips','video-effects','source-audio','audio-edits','markers','export-range']
MigrationAcceptanceCount=Annotated[int,Field(strict=True,ge=0,le=8)]


class MigrationAcceptanceCounts(TypedDict):
    originalCuts: MigrationAcceptanceCount
    reopenedCuts: MigrationAcceptanceCount
    originalSources: MigrationAcceptanceCount
    reopenedSources: MigrationAcceptanceCount
    originalEffectCuts: MigrationAcceptanceCount
    reopenedEffectCuts: MigrationAcceptanceCount


class MigrationAcceptanceLoss(TypedDict):
    code: MigrationAcceptanceLossCode
    count: Annotated[int,Field(strict=True,ge=1,le=100)]


class ApprovedMigrationAcceptance(TypedDict):
    kind: Literal['approved_native_migration_acceptance_preflight']
    format: Literal['edl','fcpxml']
    counts: MigrationAcceptanceCounts
    nativePreflightStatus: Literal['ready','review','blocked']
    unsupportedLosses: Annotated[list[MigrationAcceptanceLoss],Field(max_length=6)]
    cutTimingAndSourceBindingMatch: ExactBoolean
    registeredSourceMetadataMatch: ExactBoolean
    missingRequirements: Annotated[list[Literal['native_preflight','cut_count','source_count','effect_cut_count',
        'cut_timing_source_binding','registered_source_metadata','sequence_profile','reopened_unexpected_changes',
        'required_loss_absence']],Field(max_length=9)]
    decision: Literal['requirements_missing','needs_user_approval']
    userAcceptanceRecorded: Literal[False]
    externalHostVerified: Literal[False]
    mediaOpened: Literal[False]
    exported: Literal[False]


class ApprovedProjectMigrationSummary(TypedDict):
    kind:Literal['cut-studio-native-migration-summary']
    version:Literal[1]
    sourceFormat:int|None
    targetFormat:Literal[1]
    canCopy:ExactBoolean
    authoredComparison:Literal['not-run','complete','limited']
    counts:NativeMigrationCounts
    addedDefaults:list[Literal['markers','exportRange']]


class ApprovedEffectPackageManifest(TypedDict):
    kind: Literal['approved_native_effect_package_manifest']
    schemaVersion: Literal[1]
    contract: Literal['visual-clip','audio-clip']
    release: int | None
    enabled: bool
    filters: Annotated[list[Literal['photoGray','gaussianBlur','posterize','sharpen','eq','compressor','limiter']],
                       Field(min_length=1,max_length=3)]
    integerControls: Annotated[list[EffectPackageIntegerControl],Field(min_length=1,max_length=6)]
    builtinOnly: Literal[True]
    signatureVerified: Literal[False]
    executed: Literal[False]


CubeChannel=Annotated[int,Field(strict=True,ge=0,le=255)]
CubeTriplet=Annotated[list[CubeChannel],Field(min_length=3,max_length=3)]


class ApprovedCubeDiagnosticsArguments(TypedDict):
    approval_id: Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')]
    red: CubeChannel
    green: CubeChannel
    blue: CubeChannel


class ApprovedCubeDiagnostics(TypedDict):
    kind: Literal['approved_3d_cube_diagnostics']
    gridSize: Literal[2,3,4]
    gridPointCount: Literal[8,27,64]
    interpolation: Literal['trilinear']
    inputRgb8: CubeTriplet
    outputRgb8: CubeTriplet
    registeredInEditor: Literal[False]
    namesIncluded: Literal[False]


GRDSide=Annotated[int,Field(strict=True,ge=1,le=1920)]
GRDAngle=Annotated[int,Field(strict=True,ge=0,le=359)]
GRDOpacity=Annotated[int,Field(strict=True,ge=0,le=100)]
GRDEndpoint=Literal[0,4096]


class ApprovedGRDPreviewArguments(TypedDict):
    approval_id: Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')]
    width: GRDSide
    height: GRDSide
    angle: GRDAngle
    opacity_percent: GRDOpacity


class GRDColorStop(TypedDict):
    at: GRDEndpoint
    value: Annotated[str,Field(strict=True,pattern=r'^#[0-9a-f]{6}$')]


class GRDAlphaStop(TypedDict):
    at: GRDEndpoint
    value: Annotated[float,Field(ge=0,le=100)]


class ApprovedGRDPreview(TypedDict):
    kind: Literal['approved_grd_two_endpoint_preview']
    width: GRDSide
    height: GRDSide
    angle: GRDAngle
    opacityPercent: GRDOpacity
    colors: Annotated[list[GRDColorStop],Field(min_length=2,max_length=2)]
    alphas: Annotated[list[GRDAlphaStop],Field(min_length=2,max_length=2)]
    namesIncluded: Literal[False]
    registeredInEditor: Literal[False]


class ApprovedAudioPluginSelection(TypedDict):
    kind: Literal['approved_audio_plugin_selection']
    format: Literal['au','vst3']
    fileCount: Annotated[int,Field(strict=True,ge=1,le=1024)]
    totalFileBytes: Annotated[int,Field(strict=True,ge=1,le=67108864)]
    architectures: Annotated[list[Literal['arm64','x86_64']],Field(min_length=1,max_length=2)]
    arm64HeaderPresent: Annotated[bool,Field(strict=True)]
    inventoryMatched: Literal[True]
    privateStaging: Literal[True]
    workerExecuted: Literal[False]
    signatureVerified: Literal[False]
    runtimeDependenciesVerified: Literal[False]
    extendedAttributesIncluded: Literal[False]
    hostingEnabled: Literal[False]
    projectWritten: Literal[False]


class ApprovedOfflineAssemblyReadiness(TypedDict):
    kind: Literal['approved_offline_assembly_readiness']
    sourceFiles: Annotated[int,Field(strict=True,ge=1,le=599)]
    runtimeFiles: Annotated[int,Field(strict=True,ge=1,le=1200)]
    machOFiles: Annotated[int,Field(strict=True,ge=1,le=1200)]
    receiptStaticEdges: Annotated[int,Field(strict=True,ge=0,le=1440000)]
    components: Annotated[int,Field(strict=True,ge=1,le=50)]
    fileInventoryVerified: Literal[True]
    currentCommittedTreeMatched: Literal[True]
    nativeStaticReceiptMatched: Literal[True]
    staticClosureReverified: Literal[False]
    runtimeExecuted: Literal[False]
    independentRuntimeVerified: Literal[False]
    redistributionRightsVerified: Literal[False]
    publisherSignatureVerified: Literal[False]


class ApprovedOfflineSourceReadiness(TypedDict):
    kind: Literal['approved_offline_source_readiness']
    sourceFormat: Literal[2]
    sourceFiles: Annotated[int,Field(strict=True,ge=1,le=599)]
    fixedWorkerSources: Annotated[int,Field(strict=True,ge=1,le=50)]
    nativeDataAdapters: Annotated[int,Field(strict=True,ge=0,le=50)]
    archiveIntegrityVerified: Literal[True]
    currentCommittedTreeMatched: Literal[True]
    publisherSignatureVerified: Literal[False]
    bundledRuntime: Literal[False]
    installed: Literal[False]
    runtimeTested: Literal[False]
    requiresPython310Plus: Literal[True]
    requiresPreparedFFmpegFFprobe: Literal[True]
    optionalNodeForDataAdapters: Annotated[bool,Field(strict=True)]
    optionalCompilerForNativeImageWorker: Literal[True]


PremiereTickString = Annotated[str,Field(strict=True,pattern=r'^(0|[1-9][0-9]{0,18})$')]
PremiereFrameIndex = Annotated[int,Field(strict=True,ge=0,le=1000000000)]


class PremiereNativeTimingItem(TypedDict):
    itemOrdinal: Annotated[int,Field(strict=True,ge=1,le=256)]
    timelineStartTicks: PremiereTickString
    timelineEndTicks: PremiereTickString
    timelineStartFrame: PremiereFrameIndex|None
    timelineEndFrame: PremiereFrameIndex|None
    declaredSourceInTicks: PremiereTickString
    declaredSourceOutTicks: PremiereTickString
    sourceState: Literal['unresolved_media_object','adjustment_layer_requires_recreation']
    mediaObjectOrdinal: Annotated[int,Field(strict=True,ge=1,le=10000)]|None
    timelineOnSequenceAudioSampleGrid: bool|None


class PremiereNativeTimingTrack(TypedDict):
    trackKind: Literal['video','audio']
    trackOrdinal: Annotated[int,Field(strict=True,ge=1,le=64)]
    items: Annotated[list[PremiereNativeTimingItem],Field(max_length=256)]


class PremiereNativeTimingSequence(TypedDict):
    sequenceOrdinal: Annotated[int,Field(strict=True,ge=1,le=8)]
    videoRateNumerator: Annotated[int,Field(strict=True,ge=1,le=60000)]
    videoRateDenominator: Literal[1,1001]
    audioRateHz: Literal[32000,44100,48000,88200,96000,192000]|None
    tracks: Annotated[list[PremiereNativeTimingTrack],Field(max_length=64)]


class ApprovedPremiereNativeTiming(TypedDict):
    kind: Literal['approved_premiere_native_timing']
    scope: Literal['declared_unit_duration_av_timing_only']
    projectRevision: Literal[38,40,42,43,45]
    ticksPerSecond: Literal[254016000000]
    sequences: Annotated[list[PremiereNativeTimingSequence],Field(min_length=1,max_length=8)]
    unresolvedMediaItems: Annotated[int,Field(strict=True,ge=0,le=256)]
    adjustmentLayerItems: Annotated[int,Field(strict=True,ge=0,le=256)]
    sourceOffsetNormalized: Literal[False]
    sourceAssignmentsVerified: Literal[False]
    effectsVerified: Literal[False]
    hostRunVerified: Literal[False]
    actualRenderParityVerified: Literal[False]
    mediaOpened: Literal[False]
    pathsReturned: Literal[False]
    nativeImportSupported: Literal[False]
    projectModified: Literal[False]


class ApprovedPremiereNativeInventory(TypedDict):
    kind: Literal['approved_premiere_native_inventory']
    scope: Literal['documented_ordinary_av_membership_only']
    compression: Literal['gzip','plain']
    premiereDataVersion: Literal[3]
    projectRevision: Literal[38,40,42,43,45]
    sequenceCount: Annotated[int,Field(strict=True,ge=0,le=10000)]
    videoTracks: Annotated[int,Field(strict=True,ge=0,le=10000)]
    audioTracks: Annotated[int,Field(strict=True,ge=0,le=10000)]
    videoItems: Annotated[int,Field(strict=True,ge=0,le=10000)]
    audioItems: Annotated[int,Field(strict=True,ge=0,le=10000)]
    topLevelMediaObjects: Annotated[int,Field(strict=True,ge=0,le=10000)]
    timelineTimingVerified: Literal[False]
    sourceAssignmentsVerified: Literal[False]
    effectsVerified: Literal[False]
    nativeImportSupported: Literal[False]
    hostRunVerified: Literal[False]
    mediaOpened: Literal[False]
    pathsReturned: Literal[False]
    projectModified: Literal[False]


class ApprovedPremiereXmlComparison(TypedDict):
    kind: Literal['approved_premiere_xml_metadata_comparison']
    scope: Literal['picture_only_integer_fps_ndf']
    beforeCutCount: Annotated[int,Field(strict=True,ge=1,le=32)]
    afterCutCount: Annotated[int,Field(strict=True,ge=1,le=32)]
    beforeTrackCount: Annotated[int,Field(strict=True,ge=1,le=4)]
    afterTrackCount: Annotated[int,Field(strict=True,ge=1,le=4)]
    beforeMarkerCount: Annotated[int,Field(strict=True,ge=0,le=32)]
    afterMarkerCount: Annotated[int,Field(strict=True,ge=0,le=32)]
    sequenceFormatMatches: bool
    sequenceDurationMatches: bool
    trackLayoutMatches: bool
    cutTimingMatches: bool
    sourceAssignmentsMatch: bool
    sourceMetadataMatches: bool
    pointMarkersMatch: bool
    allComparedMetadataMatches: bool
    hostRunVerified: Literal[False]
    actualRenderParityVerified: Literal[False]
    mediaOpened: Literal[False]
    pathsReturned: Literal[False]
    projectModified: Literal[False]


class ApprovedPremierePresetDiagnostic(TypedDict):
    kind:Literal['approved_premiere_preset_diagnostic']
    presetCount:int
    knownMotionCount:int
    knownSpherizeCount:int
    otherVideoEffectCount:int
    unsupportedEffectCount:int
    parameterCount:int
    animatedParameterCount:int
    unsupportedParameterCount:int
    opaqueEffectCount:int
    rawUnitsUnverified:Literal[True]
    applied:Literal[False]


class ApprovedPremierePresetReferenceCoverage(TypedDict):
    unrepresentedNodes:Annotated[int,Field(strict=True,ge=0,le=4096)]
    unrepresentedFields:Annotated[int,Field(strict=True,ge=0,le=4096)]
    unsupportedKinds:Annotated[int,Field(strict=True,ge=0,le=4096)]
    opaqueEffects:Annotated[int,Field(strict=True,ge=0,le=4096)]


class ApprovedPremierePresetReference(TypedDict):
    kind:Literal['approved_premiere_preset_reference']
    status:Literal['recorded-different','recorded-match','inconclusive']
    differenceCount:Annotated[int,Field(strict=True,ge=0,le=8192)]
    beforeCoverage:ApprovedPremierePresetReferenceCoverage
    afterCoverage:ApprovedPremierePresetReferenceCoverage
    unrepresentedContent:bool
    recordedFieldsOnly:Literal[True]
    wholePresetEquivalenceVerified:Literal[False]
    rawUnitsUnverified:Literal[True]
    applied:Literal[False]
    valuesReturned:Literal[False]
    pathsReturned:Literal[False]
    actualHostVerified:Literal[False]


class ApprovedPremiereCopyCapturePreflight(TypedDict):
    kind:Literal['approved_premiere_copy_capture_preflight']
    originalBeforeMetadataMatches:bool
    copyBeforeEditMetadataMatches:bool
    fixedCaptureMetadataMatches:bool
    manualIdentityCheckStillRequired:Literal[True]
    hostRunIndependentlyVerified:Literal[False]
    copyFileIdentityVerified:Literal[False]
    nativeProjectFormatImplemented:Literal[False]
    editAuthorized:Literal[False]
    editApplied:Literal[False]
    mediaRead:Literal[False]
    pathsReturned:Literal[False]


class ApprovedATNPosterize(TypedDict):
    kind: Literal['approved_atn_posterize_preflight']
    version: Literal[16]
    nativeEffect: Literal['posterize']
    levels: Annotated[int, Field(strict=True, ge=2, le=32)]
    applied: Literal[False]


class ApprovedABRLayout(TypedDict):
    kind: Literal['approved_abr_geometric_layout']
    tipWidth: Annotated[int, Field(strict=True, ge=1, le=32)]
    tipHeight: Annotated[int, Field(strict=True, ge=1, le=32)]
    diameterPx: Annotated[int, Field(strict=True, ge=2, le=64)]
    spacingPercent: Annotated[int, Field(strict=True, ge=5, le=100)]
    dabWidth: Annotated[int, Field(strict=True, ge=1, le=64)]
    dabHeight: Annotated[int, Field(strict=True, ge=1, le=64)]
    visibleWidth: Annotated[int, Field(strict=True, ge=1, le=32)]
    visibleHeight: Annotated[int, Field(strict=True, ge=1, le=32)]
    installedInEditor: Literal[False]


PATScale=Annotated[int,Field(strict=True,ge=1,le=8)]
PATRepeat=Annotated[int,Field(strict=True,ge=1,le=16)]


class ApprovedPATLayoutArguments(TypedDict):
    approval_id: Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')]
    scale: PATScale
    columns: PATRepeat
    rows: PATRepeat


class ApprovedPATLayout(TypedDict):
    kind: Literal['approved_pat_raw_rgb8_layout']
    tileWidth: Annotated[int,Field(strict=True,ge=1,le=64)]
    tileHeight: Annotated[int,Field(strict=True,ge=1,le=64)]
    scale: PATScale
    columns: PATRepeat
    rows: PATRepeat
    outputWidth: Annotated[int,Field(strict=True,ge=1,le=8192)]
    outputHeight: Annotated[int,Field(strict=True,ge=1,le=8192)]
    acceptedByNativeLayout: bool
    opaque: Literal[True]
    registeredInEditor: Literal[False]


ASERGBColor=Annotated[str,Field(strict=True,pattern=r'^#[0-9a-f]{6}$')]


class ApprovedASEPalette(TypedDict):
    kind: Literal['approved_ase_fixed_rgb_palette']
    version: Literal['1.0']
    colors: Annotated[list[ASERGBColor],Field(min_length=1,max_length=16)]
    colorCount: Annotated[int,Field(strict=True,ge=1,le=16)]
    namesIncluded: Literal[False]
    storedInEditor: Literal[False]


class ApprovedAudioImportReceipt(TypedDict):
    id: ProjectId
    duration: float
    channels: Literal[1,2]
    sampleRate: Literal[48000]
    bitsPerSample: Literal[16,24]


class ApprovedVideoImportReceipt(TypedDict):
    id: ProjectId
    duration: float
    width: int
    height: int


class ApprovedOfflineFCPXMLResult(TypedDict):
    ok: Literal[True]
    kind: Literal['approved_native_offline_fcpxml']
    projectId: ProjectId
    revision: Revision
    artifactId: FractionalProjectId
    sha256: NativeNestedRevision
    fps: Literal[24,25,30,50,60]
    cutCount: int
    published: Literal[True]
    redactedLabels: Literal[True]
    fcpxmlVersion: Literal['1.14']
    requiresManualRelink: Literal[True]
    physicalSourcesProbed: Literal[False]


class ApprovedEDLResult(TypedDict):
    ok: Literal[True]
    kind: Literal['approved_native_ndf_edl']
    projectId: ProjectId
    revision: Revision
    artifactId: FractionalProjectId
    sha256: NativeNestedRevision
    fps: Literal[24,25,30]
    cutCount: int
    published: Literal[True]
    redactedLabels: Literal[True]


class ApprovedPackageArguments(TypedDict):
    project_id: ProjectId
    expected_revision: Revision


class ApprovedPackageResult(TypedDict):
    ok: Literal[True]
    kind: Literal['approved_native_project_package']
    projectId: ProjectId
    revision: Revision
    packageVersion: Literal[1]
    originalCount: Literal[1]
    published: Literal[True]


class NewProjectArguments(TypedDict):
    profile: str


class NewProjectResult(TypedDict):
    ok: Literal[True]
    kind: Literal['new_native_project']
    profile: Literal['720p30']
    projectId: ProjectId
    revision: Revision
    width: Literal[1280]
    height: Literal[720]
    fps: Literal[30]
    trackCount: Literal[3]
    clipCount: Literal[0]


class ScopedToolServer(MCPServer):
    """Reject unknown fields and keep SDK validation from echoing arguments."""
    _contracts = {
        'get_approved_frame_bin_readiness': (TypeAdapter(ApprovedFrameBinReadinessArguments),
            ApprovedFrameBinReadinessArguments.__required_keys__, 'INVALID_FRAME_BIN_READINESS_ARGUMENTS'),
        'get_approved_project_note_links': (TypeAdapter(TimelineGuidesArguments),
            TimelineGuidesArguments.__required_keys__, 'INVALID_PROJECT_NOTE_LINKS_ARGUMENTS'),
        'export_approved_aaf_offline': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_AAF_EXPORT_ARGUMENTS'),
        'import_approved_aaf_offline': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_AAF_IMPORT_ARGUMENTS'),
        'import_approved_fcp7_relink': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_FCP7_IMPORT_ARGUMENTS'),
        'export_approved_fcp7_title_gain': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_FCP7_TITLE_GAIN_ARGUMENTS'),
        'export_approved_fcp7_relink': (TypeAdapter(ApprovedShortProxyArguments),
            ApprovedShortProxyArguments.__required_keys__, 'INVALID_FCP7_ARGUMENTS'),
        'render_approved_output_preset': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_OUTPUT_PRESET_ARGUMENTS'),
        'inspect_approved_proxy_selection': (TypeAdapter(ApprovedProxySelectionArguments),
            ApprovedProxySelectionArguments.__required_keys__, 'INVALID_PROXY_SELECTION_ARGUMENTS'),
        'get_approved_package_roundtrip_audit': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_PACKAGE_AUDIT_ARGUMENTS'),
        'render_approved_proxy_original': (TypeAdapter(ApprovedProxyOriginalArguments),
            ApprovedProxyOriginalArguments.__required_keys__, 'INVALID_PROXY_ORIGINAL_ARGUMENTS'),
        'apply_approved_png_sequence': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_PNG_SEQUENCE_ARGUMENTS'),
        'inspect_approved_vfr_frame_map': (TypeAdapter(VFRFrameMapArguments),
            VFRFrameMapArguments.__required_keys__, 'INVALID_VFR_FRAME_MAP_ARGUMENTS'),
        'inspect_approved_long_output_plan': (TypeAdapter(LongOutputArguments),LongOutputArguments.__required_keys__, 'INVALID_LONG_OUTPUT_ARGUMENTS'),
        'preview_approved_psd_bottom_first_pair': (TypeAdapter(ApprovedVideoImportArguments), ApprovedVideoImportArguments.__required_keys__, 'INVALID_PSD_BOTTOM_FIRST_PAIR_PREVIEW_ARGUMENTS'),
        'export_approved_psd_bottom_first_pair': (TypeAdapter(ApprovedPsdBottomFirstPairExportArguments), ApprovedPsdBottomFirstPairExportArguments.__required_keys__, 'INVALID_PSD_BOTTOM_FIRST_PAIR_EXPORT_ARGUMENTS'),
        'inspect_approved_mask_extent_plan': (TypeAdapter(ApprovedVideoImportArguments),ApprovedVideoImportArguments.__required_keys__, 'INVALID_EXTENT_PLAN_ARGUMENTS'),
        'inspect_approved_chunk_checkpoint': (TypeAdapter(ApprovedVideoImportArguments),ApprovedVideoImportArguments.__required_keys__, 'INVALID_CHUNK_CHECKPOINT_ARGUMENTS'),
        'apply_approved_chunk_checkpoint_action': (TypeAdapter(ApprovedVideoImportArguments),ApprovedVideoImportArguments.__required_keys__, 'INVALID_CHUNK_CHECKPOINT_ARGUMENTS'),
        'inspect_approved_source_technical': (TypeAdapter(SourceTechnicalArguments),
            SourceTechnicalArguments.__required_keys__, 'INVALID_SOURCE_TECHNICAL_ARGUMENTS'),
        'inspect_approved_speed_curve_map': (TypeAdapter(SpeedCurveMapArguments),
            SpeedCurveMapArguments.__required_keys__, 'INVALID_SPEED_CURVE_MAP_ARGUMENTS'),
        'inspect_approved_brush_pressure': (TypeAdapter(BrushPressureArguments),BrushPressureArguments.__required_keys__, 'INVALID_BRUSH_PRESSURE_ARGUMENTS'),
        'inspect_approved_bounded_cut_preflight': (TypeAdapter(BoundedCutPreflightArguments),
            BoundedCutPreflightArguments.__required_keys__, 'INVALID_BOUNDED_CUT_ARGUMENTS'),
        'inspect_approved_4k_output_plan': (TypeAdapter(Output4kArguments),Output4kArguments.__required_keys__, 'INVALID_4K_PLAN_ARGUMENTS'),
        'inspect_approved_shuttle_plan': (TypeAdapter(ShuttlePlanArguments),
            ShuttlePlanArguments.__required_keys__, 'INVALID_SHUTTLE_PLAN_ARGUMENTS'),
        'inspect_approved_mask_track_report': (TypeAdapter(MaskTrackReportArguments),
            MaskTrackReportArguments.__required_keys__, 'INVALID_MASK_TRACK_REPORT_ARGUMENTS'),
        'inspect_approved_snap_placement': (TypeAdapter(SnapPlacementArguments),
            SnapPlacementArguments.__required_keys__, 'INVALID_SNAP_PLACEMENT_ARGUMENTS'),
        'queue_approved_proxy_batch': (TypeAdapter(ApprovedProxyBatchQueueArguments),
            ApprovedProxyBatchQueueArguments.__required_keys__, 'INVALID_PROXY_BATCH_ARGUMENTS'),
        'start_approved_proxy_batch': (TypeAdapter(ApprovedProxyBatchIdArguments),
            ApprovedProxyBatchIdArguments.__required_keys__, 'INVALID_PROXY_BATCH_ARGUMENTS'),
        'get_approved_proxy_batch_status': (TypeAdapter(ApprovedProxyBatchIdArguments),
            ApprovedProxyBatchIdArguments.__required_keys__, 'INVALID_PROXY_BATCH_ARGUMENTS'),
        'cancel_approved_proxy_batch_item': (TypeAdapter(ApprovedProxyBatchCancelArguments),
            ApprovedProxyBatchCancelArguments.__required_keys__, 'INVALID_PROXY_BATCH_ARGUMENTS'),
        'apply_approved_short_proxy': (TypeAdapter(ApprovedShortProxyArguments),
            ApprovedShortProxyArguments.__required_keys__, 'INVALID_SHORT_PROXY_ARGUMENTS'),
        'apply_approved_preview_recovery': (TypeAdapter(ApprovedShortProxyArguments),
            ApprovedShortProxyArguments.__required_keys__, 'INVALID_PREVIEW_RECOVERY_ARGUMENTS'),
        'apply_approved_media_bin_assign_copy': (TypeAdapter(MediaBinAssignArguments),
            MediaBinAssignArguments.__required_keys__, 'INVALID_MEDIA_BIN_ASSIGN_ARGUMENTS'),
        'apply_approved_psd_visible_title_copy': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_PSD_VISIBLE_TITLE_COPY_ARGUMENTS'),
        'apply_approved_psd_vector_rectangle': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_PSD_VECTOR_RECTANGLE_ARGUMENTS'),
        'import_approved_psd_pixel_layers': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_PSD_RASTER_LAYERS_ARGUMENTS'),
        'export_approved_psd16_source_layer': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_PSD16_LAYER_ARGUMENTS'),
        'import_approved_psb_composite': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_PSB_COMPOSITE_ARGUMENTS'),
        'import_approved_psd_composite': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_PSD_COMPOSITE_ARGUMENTS'),
        'apply_approved_png_import': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_PNG_IMPORT_ARGUMENTS'),
        'get_approved_migration_acceptance_preflight': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_MIGRATION_ACCEPTANCE_ARGUMENTS'),
        'get_approved_project_migration_summary': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_PROJECT_MIGRATION_ARGUMENTS'),
        'get_approved_premiere_uxp_manifest': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_PREMIERE_UXP_MANIFEST_ARGUMENTS'),
        'get_approved_mlt_elementary_plan': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_MLT_ELEMENTARY_PLAN_ARGUMENTS'),
        'get_approved_mlt_native_profile_plan': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_MLT_NATIVE_PROFILE_PLAN_ARGUMENTS'),
        'get_approved_premiere_declared_plan': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_PREMIERE_DECLARED_PLAN_ARGUMENTS'),
        'get_approved_mogrt_declarations': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_MOGRT_DECLARATIONS_ARGUMENTS'),
        'get_approved_psd_structure': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_PSD_STRUCTURE_ARGUMENTS'),
        'get_approved_photoshop_uxp_manifest': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_PHOTOSHOP_UXP_MANIFEST_ARGUMENTS'),
        'get_approved_visual_preset_batch': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_VISUAL_PRESET_BATCH_ARGUMENTS'),
        'apply_approved_fixed_vst3_extended_copy': (TypeAdapter(ApprovedFixedVst3ExtendedCopyArguments),
            ApprovedFixedVst3ExtendedCopyArguments.__required_keys__, 'INVALID_FIXED_VST3_EXTENDED_ARGUMENTS'),
        'apply_approved_fixed_vst3_parameter_copy': (TypeAdapter(ApprovedFixedVst3ParameterCopyArguments),
            ApprovedFixedVst3ParameterCopyArguments.__required_keys__, 'INVALID_FIXED_VST3_PARAMETER_ARGUMENTS'),
        'apply_approved_fixed_vst3_copy': (TypeAdapter(ApprovedFixedVst3CopyArguments),
            ApprovedFixedVst3CopyArguments.__required_keys__, 'INVALID_FIXED_VST3_ARGUMENTS'),
        'apply_approved_strict_frei0r_video_copy': (TypeAdapter(ApprovedFrei0rVideoCopyArguments),
            ApprovedFrei0rVideoCopyArguments.__required_keys__, 'INVALID_FREI0R_COPY_ARGUMENTS'),
        'get_frei0r_video_capability': (TypeAdapter(Frei0rVideoCapabilityArguments),
            Frei0rVideoCapabilityArguments.__required_keys__, 'INVALID_FREI0R_CAPABILITY_ARGUMENTS'),
        'get_approved_effect_package_policy': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_EFFECT_PACKAGE_POLICY_ARGUMENTS'),
        'get_approved_effect_package_manifest': (TypeAdapter(EffectPackageManifestArguments),
            EffectPackageManifestArguments.__required_keys__, 'INVALID_EFFECT_PACKAGE_MANIFEST_ARGUMENTS'),
        'get_approved_cube_diagnostics': (TypeAdapter(ApprovedCubeDiagnosticsArguments),
            ApprovedCubeDiagnosticsArguments.__required_keys__, 'INVALID_CUBE_DIAGNOSTICS_ARGUMENTS'),
        'get_approved_grd_preview': (TypeAdapter(ApprovedGRDPreviewArguments),
            ApprovedGRDPreviewArguments.__required_keys__, 'INVALID_GRD_PREVIEW_ARGUMENTS'),
        'preview_native_shortcut_route': (TypeAdapter(ShortcutRouteArguments), ShortcutRouteArguments.__required_keys__, 'INVALID_SHORTCUT_ROUTE_ARGUMENTS'),
        'preview_native_dirty_guard': (TypeAdapter(DirtyGuardArguments), DirtyGuardArguments.__required_keys__, 'INVALID_DIRTY_GUARD_ARGUMENTS'),
        'inspect_native_shortcut_profile': (TypeAdapter(ShortcutArguments),ShortcutArguments.__required_keys__, 'INVALID_SHORTCUT_PROFILE_ARGUMENTS'),
        'get_native_locale': (TypeAdapter(LocaleArguments), LocaleArguments.__required_keys__, 'INVALID_LOCALE_ARGUMENTS'),
        'search_native_effects': (TypeAdapter(EffectBrowserArguments),
            EffectBrowserArguments.__required_keys__, 'INVALID_EFFECT_BROWSER_ARGUMENTS'),
        'inspect_native_workspace_topology': (TypeAdapter(TopologyArguments),TopologyArguments.__required_keys__, 'INVALID_WORKSPACE_TOPOLOGY_ARGUMENTS'),
        'plan_native_workspace': (TypeAdapter(WorkspacePlanArguments),
            WorkspacePlanArguments.__required_keys__, 'INVALID_WORKSPACE_PLAN_ARGUMENTS'),
        'inspect_native_workspace_resize': (TypeAdapter(ResizeArguments),ResizeArguments.__required_keys__, 'INVALID_WORKSPACE_RESIZE_ARGUMENTS'),
        'search_native_commands': (TypeAdapter(CommandSearchArguments),
            CommandSearchArguments.__required_keys__, 'INVALID_COMMAND_SEARCH_ARGUMENTS'),
        'get_approved_audio_plugin_selection': (TypeAdapter(ApprovedVideoImportArguments), ApprovedVideoImportArguments.__required_keys__, 'INVALID_AUDIO_PLUGIN_SELECTION_ARGUMENTS'),
        'get_approved_offline_assembly_readiness': (TypeAdapter(ApprovedVideoImportArguments), ApprovedVideoImportArguments.__required_keys__, 'INVALID_OFFLINE_ASSEMBLY_ARGUMENTS'),
        'get_approved_offline_source_readiness': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_OFFLINE_SOURCE_ARGUMENTS'),
        'get_approved_premiere_native_timing': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_PREMIERE_NATIVE_TIMING_ARGUMENTS'),
        'get_approved_premiere_native_inventory': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_PREMIERE_NATIVE_INVENTORY_ARGUMENTS'),
        'get_approved_premiere_xml_comparison': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_PREMIERE_XML_COMPARISON_ARGUMENTS'),
        'get_approved_premiere_preset_diagnostic': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_PREMIERE_PRESET_ARGUMENTS'),
        'get_approved_premiere_preset_reference': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_PREMIERE_PRESET_REFERENCE_ARGUMENTS'),
        'get_approved_premiere_copy_capture_preflight': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_PREMIERE_COPY_CAPTURE_ARGUMENTS'),
        'get_approved_atn_posterize': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_ATN_POSTERIZE_ARGUMENTS'),
        'get_approved_abr_layout': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_ABR_LAYOUT_ARGUMENTS'),
        'get_approved_pat_layout': (TypeAdapter(ApprovedPATLayoutArguments),
            ApprovedPATLayoutArguments.__required_keys__, 'INVALID_PAT_LAYOUT_ARGUMENTS'),
        'get_approved_ase_palette': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_ASE_PALETTE_ARGUMENTS'),
        'apply_approved_audio_import': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_AUDIO_IMPORT_ARGUMENTS'),
        'apply_approved_video_import': (TypeAdapter(ApprovedVideoImportArguments),
            ApprovedVideoImportArguments.__required_keys__, 'INVALID_VIDEO_IMPORT_ARGUMENTS'),
        'apply_approved_offline_fcpxml_export': (TypeAdapter(ApprovedPackageArguments),
            ApprovedPackageArguments.__required_keys__, 'INVALID_OFFLINE_FCPXML_ARGUMENTS'),
        'apply_approved_edl_export': (TypeAdapter(ApprovedPackageArguments),
            ApprovedPackageArguments.__required_keys__, 'INVALID_EDL_ARGUMENTS'),
        'apply_approved_project_package': (TypeAdapter(ApprovedPackageArguments),
            ApprovedPackageArguments.__required_keys__, 'INVALID_PACKAGE_ARGUMENTS'),
        'apply_approved_new_project': (TypeAdapter(NewProjectArguments),
            NewProjectArguments.__required_keys__, 'INVALID_NEW_PROJECT_ARGUMENTS'),
        'get_timeline_source_status': (TypeAdapter(TimelineGuidesArguments),
            TimelineGuidesArguments.__required_keys__, 'INVALID_SOURCE_STATUS_ARGUMENTS'),
        'preview_duplicate_clip_batch': (TypeAdapter(DuplicateClipBatchArguments),
            DuplicateClipBatchArguments.__required_keys__, 'INVALID_DUPLICATE_BATCH_ARGUMENTS'),
        'preview_duplicate_clip': (TypeAdapter(MoveClipArguments),
            MoveClipArguments.__required_keys__, 'INVALID_DUPLICATE_PREVIEW_ARGUMENTS'),
        'preview_track_solo': (TypeAdapter(TrackSoloArguments),TrackSoloArguments.__required_keys__, 'INVALID_TRACK_SOLO_PREVIEW_ARGUMENTS'),
        'apply_approved_track_solo_copy': (TypeAdapter(TrackSoloArguments),TrackSoloArguments.__required_keys__, 'INVALID_TRACK_SOLO_COPY_ARGUMENTS'),
        'preview_clip_volume': (TypeAdapter(ClipVolumeArguments),ClipVolumeArguments.__required_keys__, 'INVALID_CLIP_VOLUME_PREVIEW_ARGUMENTS'),
        'apply_approved_clip_volume_copy': (TypeAdapter(ClipVolumeArguments),ClipVolumeArguments.__required_keys__, 'INVALID_CLIP_VOLUME_COPY_ARGUMENTS'),
        'preview_clip_opacity': (TypeAdapter(ClipOpacityArguments),ClipOpacityArguments.__required_keys__, 'INVALID_CLIP_OPACITY_PREVIEW_ARGUMENTS'),
        'apply_approved_clip_opacity_copy': (TypeAdapter(ClipOpacityArguments),ClipOpacityArguments.__required_keys__, 'INVALID_CLIP_OPACITY_COPY_ARGUMENTS'),
        'preview_clip_brightness': (TypeAdapter(ClipBrightnessArguments),ClipBrightnessArguments.__required_keys__, 'INVALID_CLIP_BRIGHTNESS_PREVIEW_ARGUMENTS'),
        'apply_approved_clip_brightness_copy': (TypeAdapter(ClipBrightnessArguments),ClipBrightnessArguments.__required_keys__, 'INVALID_CLIP_BRIGHTNESS_COPY_ARGUMENTS'),
        'preview_clip_scale': (TypeAdapter(ClipScaleArguments),ClipScaleArguments.__required_keys__, 'INVALID_CLIP_SCALE_PREVIEW_ARGUMENTS'),
        'apply_approved_clip_scale_copy': (TypeAdapter(ClipScaleArguments),ClipScaleArguments.__required_keys__, 'INVALID_CLIP_SCALE_COPY_ARGUMENTS'),
        'preview_title_size': (TypeAdapter(TitleSizeArguments),TitleSizeArguments.__required_keys__, 'INVALID_TITLE_SIZE_PREVIEW_ARGUMENTS'),
        'preview_sdr_white_balance': (TypeAdapter(SdrWhiteBalanceArguments),SdrWhiteBalanceArguments.__required_keys__, 'INVALID_SDR_WHITE_BALANCE_PREVIEW_ARGUMENTS'),
        'apply_approved_sdr_white_balance_copy': (TypeAdapter(SdrWhiteBalanceArguments),SdrWhiteBalanceArguments.__required_keys__, 'INVALID_SDR_WHITE_BALANCE_COPY_ARGUMENTS'),
        'preview_effect_order': (TypeAdapter(EffectOrderArguments),EffectOrderArguments.__required_keys__, 'INVALID_EFFECT_ORDER_PREVIEW_ARGUMENTS'),
        'apply_approved_effect_order_copy': (TypeAdapter(EffectOrderArguments),EffectOrderArguments.__required_keys__, 'INVALID_EFFECT_ORDER_COPY_ARGUMENTS'),
        'preview_group_brightness': (TypeAdapter(GroupBrightnessArguments),GroupBrightnessArguments.__required_keys__, 'INVALID_GROUP_BRIGHTNESS_ARGUMENTS'),
        'preview_group_rgb': (TypeAdapter(GroupRgbArguments),GroupRgbArguments.__required_keys__, 'INVALID_GROUP_RGB_ARGUMENTS'),
        'apply_approved_group_brightness_copy': (TypeAdapter(GroupBrightnessArguments),GroupBrightnessArguments.__required_keys__, 'INVALID_GROUP_BRIGHTNESS_ARGUMENTS'),
        'apply_approved_group_rgb_copy': (TypeAdapter(GroupRgbArguments),GroupRgbArguments.__required_keys__, 'INVALID_GROUP_RGB_ARGUMENTS'),
        'preview_rgb_curve_midpoint': (TypeAdapter(RgbCurveMidpointArguments),RgbCurveMidpointArguments.__required_keys__, 'INVALID_RGB_CURVE_MIDPOINT_PREVIEW_ARGUMENTS'),
        'apply_approved_rgb_curve_midpoint_copy': (TypeAdapter(RgbCurveMidpointArguments),RgbCurveMidpointArguments.__required_keys__, 'INVALID_RGB_CURVE_MIDPOINT_COPY_ARGUMENTS'),
        'preview_sharpen_amount': (TypeAdapter(SharpenAmountArguments),SharpenAmountArguments.__required_keys__, 'INVALID_SHARPEN_AMOUNT_PREVIEW_ARGUMENTS'),
        'apply_approved_sharpen_amount_copy': (TypeAdapter(SharpenAmountArguments),SharpenAmountArguments.__required_keys__, 'INVALID_SHARPEN_AMOUNT_COPY_ARGUMENTS'),
        'preview_lut_detach': (TypeAdapter(LutDetachArguments),LutDetachArguments.__required_keys__, 'INVALID_LUT_DETACH_PREVIEW_ARGUMENTS'),
        'apply_approved_lut_detach_copy': (TypeAdapter(LutDetachArguments),LutDetachArguments.__required_keys__, 'INVALID_LUT_DETACH_COPY_ARGUMENTS'),
        'preview_posterize_levels': (TypeAdapter(PosterizeLevelsArguments),PosterizeLevelsArguments.__required_keys__, 'INVALID_POSTERIZE_LEVELS_PREVIEW_ARGUMENTS'),
        'apply_approved_posterize_levels_copy': (TypeAdapter(PosterizeLevelsArguments),PosterizeLevelsArguments.__required_keys__, 'INVALID_POSTERIZE_LEVELS_COPY_ARGUMENTS'),
        'preview_lens_amount': (TypeAdapter(LensAmountArguments),LensAmountArguments.__required_keys__, 'INVALID_LENS_AMOUNT_PREVIEW_ARGUMENTS'),
        'apply_approved_lens_amount_copy': (TypeAdapter(LensAmountArguments),LensAmountArguments.__required_keys__, 'INVALID_LENS_AMOUNT_COPY_ARGUMENTS'),
        'preview_mask_feather': (TypeAdapter(MaskFeatherArguments),MaskFeatherArguments.__required_keys__, 'INVALID_MASK_FEATHER_PREVIEW_ARGUMENTS'),
        'apply_approved_mask_feather_copy': (TypeAdapter(MaskFeatherArguments),MaskFeatherArguments.__required_keys__, 'INVALID_MASK_FEATHER_COPY_ARGUMENTS'),
        'preview_directional_blur': (TypeAdapter(DirectionalBlurArguments),DirectionalBlurArguments.__required_keys__, 'INVALID_DIRECTIONAL_BLUR_PREVIEW_ARGUMENTS'),
        'apply_approved_directional_blur_copy': (TypeAdapter(DirectionalBlurArguments),DirectionalBlurArguments.__required_keys__, 'INVALID_DIRECTIONAL_BLUR_COPY_ARGUMENTS'),
        'preview_static_grain': (TypeAdapter(StaticGrainArguments),StaticGrainArguments.__required_keys__, 'INVALID_STATIC_GRAIN_PREVIEW_ARGUMENTS'),
        'apply_approved_static_grain_copy': (TypeAdapter(StaticGrainArguments),StaticGrainArguments.__required_keys__, 'INVALID_STATIC_GRAIN_COPY_ARGUMENTS'),
        'preview_gaussian_blur': (TypeAdapter(GaussianBlurArguments),GaussianBlurArguments.__required_keys__, 'INVALID_GAUSSIAN_BLUR_PREVIEW_ARGUMENTS'),
        'apply_approved_gaussian_blur_copy': (TypeAdapter(GaussianBlurArguments),GaussianBlurArguments.__required_keys__, 'INVALID_GAUSSIAN_BLUR_COPY_ARGUMENTS'),
        'preview_chroma_key': (TypeAdapter(ChromaKeyArguments),ChromaKeyArguments.__required_keys__, 'INVALID_CHROMA_KEY_PREVIEW_ARGUMENTS'),
        'apply_approved_chroma_key_copy': (TypeAdapter(ChromaKeyArguments),ChromaKeyArguments.__required_keys__, 'INVALID_CHROMA_KEY_COPY_ARGUMENTS'),
        'preview_mask_geometry': (TypeAdapter(MaskGeometryArguments),MaskGeometryArguments.__required_keys__, 'INVALID_MASK_GEOMETRY_PREVIEW_ARGUMENTS'),
        'apply_approved_mask_geometry_copy': (TypeAdapter(MaskGeometryArguments),MaskGeometryArguments.__required_keys__, 'INVALID_MASK_GEOMETRY_COPY_ARGUMENTS'),
        'preview_edge_crop': (TypeAdapter(EdgeCropArguments),EdgeCropArguments.__required_keys__, 'INVALID_EDGE_CROP_PREVIEW_ARGUMENTS'),
        'apply_approved_edge_crop_copy': (TypeAdapter(EdgeCropArguments),EdgeCropArguments.__required_keys__, 'INVALID_EDGE_CROP_COPY_ARGUMENTS'),
        'preview_privacy_mosaic_add': (TypeAdapter(PrivacyMosaicAddArguments),PrivacyMosaicAddArguments.__required_keys__, 'INVALID_PRIVACY_MOSAIC_ADD_PREVIEW_ARGUMENTS'),
        'apply_approved_privacy_mosaic_add_copy': (TypeAdapter(PrivacyMosaicAddArguments),PrivacyMosaicAddArguments.__required_keys__, 'INVALID_PRIVACY_MOSAIC_ADD_COPY_ARGUMENTS'),
        'preview_polygon_mask_add': (TypeAdapter(PolygonMaskAddArguments),PolygonMaskAddArguments.__required_keys__, 'INVALID_POLYGON_MASK_ADD_PREVIEW_ARGUMENTS'),
        'preview_compound_mask_add': (TypeAdapter(CompoundMaskAddArguments),CompoundMaskAddArguments.__required_keys__, 'INVALID_COMPOUND_MASK_ADD_PREVIEW_ARGUMENTS'),
        'preview_track_alpha_add': (TypeAdapter(TrackAlphaAddArguments),TrackAlphaAddArguments.__required_keys__, 'INVALID_TRACK_ALPHA_ADD_PREVIEW_ARGUMENTS'),
        'apply_approved_polygon_mask_add_copy': (TypeAdapter(PolygonMaskAddArguments),PolygonMaskAddArguments.__required_keys__, 'INVALID_POLYGON_MASK_ADD_COPY_ARGUMENTS'),
        'apply_approved_compound_mask_add_copy': (TypeAdapter(CompoundMaskAddArguments),CompoundMaskAddArguments.__required_keys__, 'INVALID_COMPOUND_MASK_ADD_COPY_ARGUMENTS'),
        'apply_approved_track_alpha_add_copy': (TypeAdapter(TrackAlphaAddArguments),TrackAlphaAddArguments.__required_keys__, 'INVALID_TRACK_ALPHA_ADD_COPY_ARGUMENTS'),
        'preview_scale_keys': (TypeAdapter(ScaleKeysArguments),ScaleKeysArguments.__required_keys__, 'INVALID_SCALE_KEYS_PREVIEW_ARGUMENTS'),
        'apply_approved_scale_keys_copy': (TypeAdapter(ScaleKeysArguments),ScaleKeysArguments.__required_keys__, 'INVALID_SCALE_KEYS_COPY_ARGUMENTS'),
        'apply_approved_native_stabilization': (TypeAdapter(NativeStabilizationArguments),NativeStabilizationArguments.__required_keys__, 'INVALID_NATIVE_STABILIZATION_ARGUMENTS'),
        'apply_approved_native_mask_track': (TypeAdapter(NativeMaskTrackArguments),NativeMaskTrackArguments.__required_keys__, 'INVALID_NATIVE_MASK_TRACK_ARGUMENTS'),
        'apply_approved_native_similarity_track': (TypeAdapter(NativeSimilarityTrackArguments),NativeSimilarityTrackArguments.__required_keys__, 'INVALID_NATIVE_SIMILARITY_TRACK_ARGUMENTS'),
        'apply_approved_native_polygon_track': (TypeAdapter(NativePolygonTrackArguments),NativePolygonTrackArguments.__required_keys__, 'INVALID_NATIVE_POLYGON_TRACK_ARGUMENTS'),
        'preview_silent_reverse': (TypeAdapter(SilentReverseArguments),SilentReverseArguments.__required_keys__, 'INVALID_SILENT_REVERSE_PREVIEW_ARGUMENTS'),
        'apply_approved_silent_reverse_copy': (TypeAdapter(SilentReverseArguments),SilentReverseArguments.__required_keys__, 'INVALID_SILENT_REVERSE_COPY_ARGUMENTS'),
        'preview_rotation_keys': (TypeAdapter(RotationKeysArguments),RotationKeysArguments.__required_keys__, 'INVALID_ROTATION_KEYS_PREVIEW_ARGUMENTS'),
        'apply_approved_rotation_keys_copy': (TypeAdapter(RotationKeysArguments),RotationKeysArguments.__required_keys__, 'INVALID_ROTATION_KEYS_COPY_ARGUMENTS'),
        'preview_position_bezier': (TypeAdapter(PositionBezierArguments),PositionBezierArguments.__required_keys__, 'INVALID_POSITION_BEZIER_PREVIEW_ARGUMENTS'),
        'apply_approved_position_bezier_copy': (TypeAdapter(PositionBezierArguments),PositionBezierArguments.__required_keys__, 'INVALID_POSITION_BEZIER_COPY_ARGUMENTS'),
        'preview_highlight_glow': (TypeAdapter(HighlightGlowArguments),HighlightGlowArguments.__required_keys__, 'INVALID_HIGHLIGHT_GLOW_PREVIEW_ARGUMENTS'),
        'apply_approved_highlight_glow_copy': (TypeAdapter(HighlightGlowArguments),HighlightGlowArguments.__required_keys__, 'INVALID_HIGHLIGHT_GLOW_COPY_ARGUMENTS'),
        'preview_color_controls': (TypeAdapter(ColorControlsArguments),ColorControlsArguments.__required_keys__, 'INVALID_COLOR_CONTROLS_PREVIEW_ARGUMENTS'),
        'apply_approved_color_controls_copy': (TypeAdapter(ColorControlsArguments),ColorControlsArguments.__required_keys__, 'INVALID_COLOR_CONTROLS_COPY_ARGUMENTS'),
        'preview_sdr_exposure': (TypeAdapter(SdrExposureArguments),SdrExposureArguments.__required_keys__, 'INVALID_SDR_EXPOSURE_PREVIEW_ARGUMENTS'),
        'apply_approved_sdr_exposure_copy': (TypeAdapter(SdrExposureArguments),SdrExposureArguments.__required_keys__, 'INVALID_SDR_EXPOSURE_COPY_ARGUMENTS'),
        'preview_title_alignment': (TypeAdapter(TitleAlignmentArguments),TitleAlignmentArguments.__required_keys__, 'INVALID_TITLE_ALIGNMENT_PREVIEW_ARGUMENTS'),
        'apply_approved_title_alignment_copy': (TypeAdapter(TitleAlignmentArguments),TitleAlignmentArguments.__required_keys__, 'INVALID_TITLE_ALIGNMENT_COPY_ARGUMENTS'),
        'preview_srt_import': (TypeAdapter(SrtImportArguments),SrtImportArguments.__required_keys__, 'INVALID_SRT_IMPORT_PREVIEW_ARGUMENTS'),
        'apply_approved_srt_import_copy': (TypeAdapter(SrtImportArguments),SrtImportArguments.__required_keys__, 'INVALID_SRT_IMPORT_ARGUMENTS'),
        'preview_kdenlive_stock_stack': (TypeAdapter(NativeVisualPresetImportArguments),NativeVisualPresetImportArguments.__required_keys__, 'INVALID_KDENLIVE_STACK_ARGUMENTS'),
        'apply_approved_kdenlive_stock_stack_copy': (TypeAdapter(NativeVisualPresetImportArguments),NativeVisualPresetImportArguments.__required_keys__, 'INVALID_KDENLIVE_STACK_ARGUMENTS'),
        'preview_native_visual_preset_import': (TypeAdapter(NativeVisualPresetImportArguments),NativeVisualPresetImportArguments.__required_keys__, 'INVALID_VISUAL_PRESET_IMPORT_ARGUMENTS'),
        'apply_approved_native_visual_preset_import_copy': (TypeAdapter(NativeVisualPresetImportArguments),NativeVisualPresetImportArguments.__required_keys__, 'INVALID_VISUAL_PRESET_IMPORT_ARGUMENTS'),
        'preview_native_visual_preset': (TypeAdapter(NativeVisualPresetArguments),NativeVisualPresetArguments.__required_keys__, 'INVALID_VISUAL_PRESET_PREVIEW_ARGUMENTS'),
        'apply_approved_native_visual_preset': (TypeAdapter(NativeVisualPresetArguments),NativeVisualPresetArguments.__required_keys__, 'INVALID_VISUAL_PRESET_EXPORT_ARGUMENTS'),
        'preview_approved_hidden_layer_psd': (TypeAdapter(ThreePsdArguments),ThreePsdArguments.__required_keys__, 'INVALID_HIDDEN_PSD_ARGUMENTS'),
        'export_approved_hidden_layer_psd': (TypeAdapter(ThreePsdArguments),ThreePsdArguments.__required_keys__, 'INVALID_HIDDEN_PSD_ARGUMENTS'),
        'preview_approved_three_layer_psd': (TypeAdapter(ThreePsdArguments),ThreePsdArguments.__required_keys__, 'INVALID_THREE_PSD_ARGUMENTS'),
        'export_approved_three_layer_psd': (TypeAdapter(ThreePsdArguments),ThreePsdArguments.__required_keys__, 'INVALID_THREE_PSD_ARGUMENTS'),
        'preview_still_psd_export': (TypeAdapter(StillPsdExportArguments),StillPsdExportArguments.__required_keys__, 'INVALID_STILL_PSD_ARGUMENTS'),
        'apply_approved_still_psd_export': (TypeAdapter(StillPsdExportArguments),StillPsdExportArguments.__required_keys__, 'INVALID_STILL_PSD_ARGUMENTS'),
        'preview_srt_export': (TypeAdapter(SrtExportArguments),SrtExportArguments.__required_keys__, 'INVALID_SRT_EXPORT_PREVIEW_ARGUMENTS'),
        'apply_approved_srt_export': (TypeAdapter(SrtExportArguments),SrtExportArguments.__required_keys__, 'INVALID_SRT_EXPORT_ARGUMENTS'),
        'preview_caption_style': (TypeAdapter(CaptionStyleArguments),CaptionStyleArguments.__required_keys__, 'INVALID_CAPTION_STYLE_PREVIEW_ARGUMENTS'),
        'apply_approved_caption_style_copy': (TypeAdapter(CaptionStyleArguments),CaptionStyleArguments.__required_keys__, 'INVALID_CAPTION_STYLE_COPY_ARGUMENTS'),
        'preview_title_motion_recipe': (TypeAdapter(TitleMotionRecipeArguments),TitleMotionRecipeArguments.__required_keys__, 'INVALID_TITLE_MOTION_PREVIEW_ARGUMENTS'),
        'apply_approved_title_motion_recipe_copy': (TypeAdapter(TitleMotionRecipeArguments),TitleMotionRecipeArguments.__required_keys__, 'INVALID_TITLE_MOTION_COPY_ARGUMENTS'),
        'preview_linked_raster_source': (TypeAdapter(LinkedRasterSourceArguments),LinkedRasterSourceArguments.__required_keys__, 'INVALID_LINKED_RASTER_PREVIEW_ARGUMENTS'),
        'apply_approved_linked_raster_source_copy': (TypeAdapter(LinkedRasterSourceArguments),LinkedRasterSourceArguments.__required_keys__, 'INVALID_LINKED_RASTER_COPY_ARGUMENTS'),
        'preview_vector_rectangle_bounds': (TypeAdapter(VectorRectangleArguments),VectorRectangleArguments.__required_keys__, 'INVALID_VECTOR_RECT_PREVIEW_ARGUMENTS'),
        'apply_approved_vector_rectangle_bounds_copy': (TypeAdapter(VectorRectangleArguments),VectorRectangleArguments.__required_keys__, 'INVALID_VECTOR_RECT_COPY_ARGUMENTS'),
        'preview_stamp_clone': (TypeAdapter(StampCloneArguments),StampCloneArguments.__required_keys__, 'INVALID_STAMP_CLONE_ARGUMENTS'),
        'apply_approved_stamp_clone_copy': (TypeAdapter(StampCloneArguments),StampCloneArguments.__required_keys__, 'INVALID_STAMP_CLONE_ARGUMENTS'),
        'preview_brush_dab_add': (TypeAdapter(BrushDabAddArguments),BrushDabAddArguments.__required_keys__, 'INVALID_BRUSH_DAB_ADD_ARGUMENTS'),
        'apply_approved_brush_dab_add_copy': (TypeAdapter(BrushDabAddArguments),BrushDabAddArguments.__required_keys__, 'INVALID_BRUSH_DAB_ADD_ARGUMENTS'),
        'preview_brush_dab_remove': (TypeAdapter(BrushDabRemoveArguments),BrushDabRemoveArguments.__required_keys__, 'INVALID_BRUSH_DAB_ARGUMENTS'),
        'apply_approved_brush_dab_remove_copy': (TypeAdapter(BrushDabRemoveArguments),BrushDabRemoveArguments.__required_keys__, 'INVALID_BRUSH_DAB_ARGUMENTS'),
        'preview_region_rectangle_fill': (TypeAdapter(RegionRectangleFillArguments),RegionRectangleFillArguments.__required_keys__, 'INVALID_REGION_RECT_PREVIEW_ARGUMENTS'),
        'apply_approved_region_rectangle_fill_copy': (TypeAdapter(RegionRectangleFillArguments),RegionRectangleFillArguments.__required_keys__, 'INVALID_REGION_RECT_COPY_ARGUMENTS'),
        'preview_solid_fill_color': (TypeAdapter(SolidFillColorArguments),SolidFillColorArguments.__required_keys__, 'INVALID_SOLID_FILL_COLOR_PREVIEW_ARGUMENTS'),
        'apply_approved_solid_fill_color_copy': (TypeAdapter(SolidFillColorArguments),SolidFillColorArguments.__required_keys__, 'INVALID_SOLID_FILL_COLOR_COPY_ARGUMENTS'),
        'preview_title_text': (TypeAdapter(TitleTextArguments),TitleTextArguments.__required_keys__, 'INVALID_TITLE_TEXT_PREVIEW_ARGUMENTS'),
        'apply_approved_title_text_copy': (TypeAdapter(TitleTextArguments),TitleTextArguments.__required_keys__, 'INVALID_TITLE_TEXT_COPY_ARGUMENTS'),
        'preview_title_spacing': (TypeAdapter(TitleSpacingArguments),TitleSpacingArguments.__required_keys__, 'INVALID_TITLE_SPACING_PREVIEW_ARGUMENTS'),
        'apply_approved_title_spacing_copy': (TypeAdapter(TitleSpacingArguments),TitleSpacingArguments.__required_keys__, 'INVALID_TITLE_SPACING_COPY_ARGUMENTS'),
        'preview_image_outline_width': (TypeAdapter(ImageOutlineWidthArguments),ImageOutlineWidthArguments.__required_keys__, 'INVALID_IMAGE_OUTLINE_WIDTH_PREVIEW_ARGUMENTS'),
        'apply_approved_image_outline_width_copy': (TypeAdapter(ImageOutlineWidthArguments),ImageOutlineWidthArguments.__required_keys__, 'INVALID_IMAGE_OUTLINE_WIDTH_COPY_ARGUMENTS'),
        'preview_layer_blend_mode': (TypeAdapter(LayerBlendModeArguments),LayerBlendModeArguments.__required_keys__, 'INVALID_LAYER_BLEND_MODE_PREVIEW_ARGUMENTS'),
        'apply_approved_layer_blend_mode_copy': (TypeAdapter(LayerBlendModeArguments),LayerBlendModeArguments.__required_keys__, 'INVALID_LAYER_BLEND_MODE_COPY_ARGUMENTS'),
        'inspect_approved_title_font_availability': (TypeAdapter(TitleFontAvailabilityArguments),TitleFontAvailabilityArguments.__required_keys__, 'INVALID_TITLE_FONT_AVAILABILITY_ARGUMENTS'),
        'preview_title_font': (TypeAdapter(TitleFontArguments),TitleFontArguments.__required_keys__, 'INVALID_TITLE_FONT_PREVIEW_ARGUMENTS'),
        'apply_approved_title_font_copy': (TypeAdapter(TitleFontArguments),TitleFontArguments.__required_keys__, 'INVALID_TITLE_FONT_COPY_ARGUMENTS'),
        'preview_title_color': (TypeAdapter(TitleColorArguments),TitleColorArguments.__required_keys__, 'INVALID_TITLE_COLOR_PREVIEW_ARGUMENTS'),
        'apply_approved_title_size_copy': (TypeAdapter(TitleSizeArguments),TitleSizeArguments.__required_keys__, 'INVALID_TITLE_SIZE_COPY_ARGUMENTS'),
        'apply_approved_title_color_copy': (TypeAdapter(TitleColorArguments),TitleColorArguments.__required_keys__, 'INVALID_TITLE_COLOR_COPY_ARGUMENTS'),
        'preview_audio_fades': (TypeAdapter(AudioFadesArguments),AudioFadesArguments.__required_keys__, 'INVALID_AUDIO_FADES_PREVIEW_ARGUMENTS'),
        'preview_video_fades': (TypeAdapter(AudioFadesArguments),AudioFadesArguments.__required_keys__, 'INVALID_VIDEO_FADES_PREVIEW_ARGUMENTS'),
        'preview_dissolve': (TypeAdapter(DissolveArguments),DissolveArguments.__required_keys__, 'INVALID_DISSOLVE_PREVIEW_ARGUMENTS'),
        'preview_wipe': (TypeAdapter(WipeArguments),WipeArguments.__required_keys__, 'INVALID_WIPE_PREVIEW_ARGUMENTS'),
        'preview_spatial_transition': (TypeAdapter(SpatialTransitionArguments),SpatialTransitionArguments.__required_keys__, 'INVALID_SPATIAL_TRANSITION_PREVIEW_ARGUMENTS'),
        'preview_color_dip': (TypeAdapter(ColorDipArguments),ColorDipArguments.__required_keys__, 'INVALID_COLOR_DIP_PREVIEW_ARGUMENTS'),
        'preview_motion_match': (TypeAdapter(MotionMatchArguments),MotionMatchArguments.__required_keys__, 'INVALID_MOTION_MATCH_PREVIEW_ARGUMENTS'),
        'apply_approved_audio_fades_copy': (TypeAdapter(AudioFadesArguments),AudioFadesArguments.__required_keys__, 'INVALID_AUDIO_FADES_COPY_ARGUMENTS'),
        'apply_approved_video_fades_copy': (TypeAdapter(AudioFadesArguments),AudioFadesArguments.__required_keys__, 'INVALID_VIDEO_FADES_COPY_ARGUMENTS'),
        'apply_approved_dissolve_copy': (TypeAdapter(DissolveArguments),DissolveArguments.__required_keys__, 'INVALID_DISSOLVE_COPY_ARGUMENTS'),
        'apply_approved_wipe_copy': (TypeAdapter(WipeArguments),WipeArguments.__required_keys__, 'INVALID_WIPE_COPY_ARGUMENTS'),
        'apply_approved_spatial_transition_copy': (TypeAdapter(SpatialTransitionArguments),SpatialTransitionArguments.__required_keys__, 'INVALID_SPATIAL_TRANSITION_COPY_ARGUMENTS'),
        'apply_approved_color_dip_copy': (TypeAdapter(ColorDipArguments),ColorDipArguments.__required_keys__, 'INVALID_COLOR_DIP_COPY_ARGUMENTS'),
        'apply_approved_motion_match_copy': (TypeAdapter(MotionMatchArguments),MotionMatchArguments.__required_keys__, 'INVALID_MOTION_MATCH_COPY_ARGUMENTS'),
        'preview_clip_position': (TypeAdapter(ClipPositionArguments),ClipPositionArguments.__required_keys__, 'INVALID_CLIP_POSITION_PREVIEW_ARGUMENTS'),
        'preview_position_keys': (TypeAdapter(PositionKeysArguments),PositionKeysArguments.__required_keys__, 'INVALID_POSITION_KEYS_PREVIEW_ARGUMENTS'),
        'preview_opacity_keys': (TypeAdapter(OpacityKeysArguments),OpacityKeysArguments.__required_keys__, 'INVALID_OPACITY_KEYS_PREVIEW_ARGUMENTS'),
        'preview_brightness_keys': (TypeAdapter(BrightnessKeysArguments),BrightnessKeysArguments.__required_keys__, 'INVALID_BRIGHTNESS_KEYS_PREVIEW_ARGUMENTS'),
        'preview_position_ease': (TypeAdapter(PositionEaseArguments),PositionEaseArguments.__required_keys__, 'INVALID_POSITION_EASE_PREVIEW_ARGUMENTS'),
        'preview_motion_split': (TypeAdapter(MotionSplitArguments),MotionSplitArguments.__required_keys__, 'INVALID_MOTION_SPLIT_PREVIEW_ARGUMENTS'),
        'apply_approved_clip_position_copy': (TypeAdapter(ClipPositionArguments),ClipPositionArguments.__required_keys__, 'INVALID_CLIP_POSITION_COPY_ARGUMENTS'),
        'apply_approved_position_keys_copy': (TypeAdapter(PositionKeysArguments),PositionKeysArguments.__required_keys__, 'INVALID_POSITION_KEYS_COPY_ARGUMENTS'),
        'apply_approved_opacity_keys_copy': (TypeAdapter(OpacityKeysArguments),OpacityKeysArguments.__required_keys__, 'INVALID_OPACITY_KEYS_COPY_ARGUMENTS'),
        'apply_approved_brightness_keys_copy': (TypeAdapter(BrightnessKeysArguments),BrightnessKeysArguments.__required_keys__, 'INVALID_BRIGHTNESS_KEYS_COPY_ARGUMENTS'),
        'apply_approved_position_ease_copy': (TypeAdapter(PositionEaseArguments),PositionEaseArguments.__required_keys__, 'INVALID_POSITION_EASE_COPY_ARGUMENTS'),
        'apply_approved_motion_split_copy': (TypeAdapter(MotionSplitArguments),MotionSplitArguments.__required_keys__, 'INVALID_MOTION_SPLIT_COPY_ARGUMENTS'),
        'preview_clip_rotation': (TypeAdapter(ClipRotationArguments),ClipRotationArguments.__required_keys__, 'INVALID_CLIP_ROTATION_PREVIEW_ARGUMENTS'),
        'apply_approved_clip_rotation_copy': (TypeAdapter(ClipRotationArguments),ClipRotationArguments.__required_keys__, 'INVALID_CLIP_ROTATION_COPY_ARGUMENTS'),
        'preview_track_rename': (TypeAdapter(TrackRenameArguments),TrackRenameArguments.__required_keys__, 'INVALID_TRACK_RENAME_ARGUMENTS'),
        'apply_approved_track_rename_copy': (TypeAdapter(TrackRenameArguments),TrackRenameArguments.__required_keys__, 'INVALID_TRACK_RENAME_ARGUMENTS'),
        'preview_track_lock': (TypeAdapter(TrackLockArguments),TrackLockArguments.__required_keys__, 'INVALID_TRACK_LOCK_ARGUMENTS'),
        'preview_track_mute': (TypeAdapter(TrackMuteArguments),TrackMuteArguments.__required_keys__, 'INVALID_TRACK_MUTE_PREVIEW_ARGUMENTS'),
        'apply_approved_track_lock_copy': (TypeAdapter(TrackLockArguments),TrackLockArguments.__required_keys__, 'INVALID_TRACK_LOCK_ARGUMENTS'),
        'apply_approved_track_mute_copy': (TypeAdapter(TrackMuteArguments),TrackMuteArguments.__required_keys__, 'INVALID_TRACK_MUTE_COPY_ARGUMENTS'),
        'preview_track_gain': (TypeAdapter(TrackGainArguments),TrackGainArguments.__required_keys__, 'INVALID_TRACK_GAIN_PREVIEW_ARGUMENTS'),
        'apply_approved_track_gain_copy': (TypeAdapter(TrackGainArguments),TrackGainArguments.__required_keys__, 'INVALID_TRACK_GAIN_COPY_ARGUMENTS'),
        'preview_slide_clip': (TypeAdapter(SlideArguments),SlideArguments.__required_keys__, 'INVALID_SLIDE_PREVIEW_ARGUMENTS'),
        'apply_approved_slide_copy': (TypeAdapter(SlideArguments),SlideArguments.__required_keys__, 'INVALID_SLIDE_COPY_ARGUMENTS'),
        'preview_roll_cut': (TypeAdapter(RollArguments),RollArguments.__required_keys__, 'INVALID_ROLL_PREVIEW_ARGUMENTS'),
        'apply_approved_roll_copy': (TypeAdapter(RollArguments),RollArguments.__required_keys__, 'INVALID_ROLL_COPY_ARGUMENTS'),
        'preview_slip_clip': (TypeAdapter(SlipArguments),SlipArguments.__required_keys__, 'INVALID_SLIP_PREVIEW_ARGUMENTS'),
        'apply_approved_slip_copy': (TypeAdapter(SlipCopyArguments),SlipCopyArguments.__required_keys__, 'INVALID_SLIP_COPY_ARGUMENTS'),
        'preview_move_clip': (TypeAdapter(MoveClipArguments),
            MoveClipArguments.__required_keys__, 'INVALID_MOVE_PREVIEW_ARGUMENTS'),
        'preview_delete_clip': (TypeAdapter(DeleteClipArguments),
            DeleteClipArguments.__required_keys__, 'INVALID_DELETE_PREVIEW_ARGUMENTS'),
        'preview_sync_ripple_trim': (TypeAdapter(SyncRippleTrimArguments),
            SyncRippleTrimArguments.__required_keys__, 'INVALID_SYNC_RIPPLE_ARGUMENTS'),
        'apply_approved_sync_ripple_trim_copy': (TypeAdapter(SyncRippleTrimArguments),
            SyncRippleTrimArguments.__required_keys__, 'INVALID_SYNC_RIPPLE_ARGUMENTS'),
        'preview_ripple_trim': (TypeAdapter(RippleTrimArguments),
            RippleTrimArguments.__required_keys__, 'INVALID_RIPPLE_TRIM_ARGUMENTS'),
        'apply_approved_ripple_trim_copy': (TypeAdapter(RippleTrimArguments),
            RippleTrimArguments.__required_keys__, 'INVALID_RIPPLE_TRIM_ARGUMENTS'),
        'preview_ripple_delete': (TypeAdapter(RippleDeleteArguments),
            RippleDeleteArguments.__required_keys__, 'INVALID_RIPPLE_DELETE_ARGUMENTS'),
        'apply_approved_ripple_delete_copy': (TypeAdapter(RippleDeleteArguments),
            RippleDeleteArguments.__required_keys__, 'INVALID_RIPPLE_DELETE_ARGUMENTS'),
        'preview_cross_track_move': (TypeAdapter(CrossTrackMoveArguments),
            CrossTrackMoveArguments.__required_keys__, 'INVALID_CROSS_TRACK_ARGUMENTS'),
        'apply_approved_cross_track_move_copy': (TypeAdapter(CrossTrackMoveArguments),
            CrossTrackMoveArguments.__required_keys__, 'INVALID_CROSS_TRACK_ARGUMENTS'),
        'preview_track_order': (TypeAdapter(TrackOrderArguments),
            TrackOrderArguments.__required_keys__, 'INVALID_TRACK_ORDER_ARGUMENTS'),
        'apply_approved_track_order_copy': (TypeAdapter(TrackOrderArguments),
            TrackOrderArguments.__required_keys__, 'INVALID_TRACK_ORDER_ARGUMENTS'),
        'preview_track_insert': (TypeAdapter(TrackInsertArguments),
            TrackInsertArguments.__required_keys__, 'INVALID_TRACK_INSERT_ARGUMENTS'),
        'apply_approved_track_insert_copy': (TypeAdapter(TrackInsertArguments),
            TrackInsertArguments.__required_keys__, 'INVALID_TRACK_INSERT_ARGUMENTS'),
        'preview_audio_crossfade': (TypeAdapter(AudioCrossfadeArguments),
            AudioCrossfadeArguments.__required_keys__, 'INVALID_AUDIO_CROSSFADE_ARGUMENTS'),
        'apply_approved_audio_crossfade_copy': (TypeAdapter(AudioCrossfadeArguments),
            AudioCrossfadeArguments.__required_keys__, 'INVALID_AUDIO_CROSSFADE_ARGUMENTS'),
        'preview_clip_dialogue_cleanup': (TypeAdapter(ClipDialogueCleanupArguments),
            ClipDialogueCleanupArguments.__required_keys__, 'INVALID_CLIP_DIALOGUE_CLEANUP_ARGUMENTS'),
        'apply_approved_clip_dialogue_cleanup_copy': (TypeAdapter(ClipDialogueCleanupArguments),
            ClipDialogueCleanupArguments.__required_keys__, 'INVALID_CLIP_DIALOGUE_CLEANUP_ARGUMENTS'),
        'preview_clip_noise_reduction': (TypeAdapter(ClipNoiseReductionArguments),
            ClipNoiseReductionArguments.__required_keys__, 'INVALID_CLIP_NOISE_REDUCTION_ARGUMENTS'),
        'apply_approved_clip_noise_reduction_copy': (TypeAdapter(ClipNoiseReductionArguments),
            ClipNoiseReductionArguments.__required_keys__, 'INVALID_CLIP_NOISE_REDUCTION_ARGUMENTS'),
        'preview_clip_limiter': (TypeAdapter(ClipLimiterArguments),
            ClipLimiterArguments.__required_keys__, 'INVALID_CLIP_LIMITER_ARGUMENTS'),
        'apply_approved_clip_limiter_copy': (TypeAdapter(ClipLimiterArguments),
            ClipLimiterArguments.__required_keys__, 'INVALID_CLIP_LIMITER_ARGUMENTS'),
        'preview_clip_compressor': (TypeAdapter(ClipCompressorArguments),
            ClipCompressorArguments.__required_keys__, 'INVALID_CLIP_COMPRESSOR_ARGUMENTS'),
        'apply_approved_clip_compressor_copy': (TypeAdapter(ClipCompressorArguments),
            ClipCompressorArguments.__required_keys__, 'INVALID_CLIP_COMPRESSOR_ARGUMENTS'),
        'preview_clip_audio_eq': (TypeAdapter(ClipAudioEqArguments),
            ClipAudioEqArguments.__required_keys__, 'INVALID_CLIP_AUDIO_EQ_ARGUMENTS'),
        'apply_approved_clip_audio_eq_copy': (TypeAdapter(ClipAudioEqArguments),
            ClipAudioEqArguments.__required_keys__, 'INVALID_CLIP_AUDIO_EQ_ARGUMENTS'),
        'preview_video_clip_retime': (TypeAdapter(VideoRetimeArguments),
            VideoRetimeArguments.__required_keys__, 'INVALID_CLIP_RETIME_ARGUMENTS'),
        'apply_approved_video_clip_retime_copy': (TypeAdapter(VideoRetimeArguments),
            VideoRetimeArguments.__required_keys__, 'INVALID_CLIP_RETIME_ARGUMENTS'),
        'preview_export_range_marks': (TypeAdapter(ExportRangeMarksArguments),
            ExportRangeMarksArguments.__required_keys__, 'INVALID_EXPORT_RANGE_MARKS_ARGUMENTS'),
        'apply_approved_export_range_marks_copy': (TypeAdapter(ExportRangeMarksArguments),
            ExportRangeMarksArguments.__required_keys__, 'INVALID_EXPORT_RANGE_MARKS_ARGUMENTS'),
        'preview_av_assembly': (TypeAdapter(AvAssemblyArguments),
            AvAssemblyArguments.__required_keys__, 'INVALID_AV_ASSEMBLY_ARGUMENTS'),
        'apply_approved_av_assembly_copy': (TypeAdapter(AvAssemblyArguments),
            AvAssemblyArguments.__required_keys__, 'INVALID_AV_ASSEMBLY_ARGUMENTS'),
        'list_pcm_placement_sources': (TypeAdapter(ShotCatalogArguments),
            ShotCatalogArguments.__required_keys__, 'INVALID_PCM_SOURCE_ARGUMENTS'),
        'preview_pcm_placement': (TypeAdapter(PcmPlacementArguments),
            PcmPlacementArguments.__required_keys__, 'INVALID_PCM_PLACEMENT_ARGUMENTS'),
        'apply_approved_pcm_placement_copy': (TypeAdapter(PcmPlacementArguments),
            PcmPlacementArguments.__required_keys__, 'INVALID_PCM_PLACEMENT_ARGUMENTS'),
        'list_shot_sources': (TypeAdapter(ShotCatalogArguments),
            ShotCatalogArguments.__required_keys__, 'INVALID_SHOT_SOURCE_ARGUMENTS'),
        'inspect_native_fractional_clock': (TypeAdapter(FractionalClockArguments),
            FractionalClockArguments.__required_keys__, 'INVALID_FRACTIONAL_CLOCK_ARGUMENTS'),
        'inspect_native_nested_structure': (TypeAdapter(NestedStructureArguments),
            NestedStructureArguments.__required_keys__, 'INVALID_NESTED_STRUCTURE_ARGUMENTS'),
        'preview_native_recovery': (TypeAdapter(NativeRecoveryArguments),
            NativeRecoveryArguments.__required_keys__, 'INVALID_NATIVE_RECOVERY_ARGUMENTS'),
        'apply_approved_native_recovery_copy': (TypeAdapter(NativeRecoveryArguments),
            NativeRecoveryArguments.__required_keys__, 'INVALID_NATIVE_RECOVERY_ARGUMENTS'),
        'get_approved_apple_au_capability': (TypeAdapter(AppleAUCapabilityArguments),
            AppleAUCapabilityArguments.__required_keys__, 'INVALID_APPLE_AU_CAPABILITY_ARGUMENTS'),
        'get_approved_portrait_output_plan': (TypeAdapter(PortraitOutputPlanArguments),
            PortraitOutputPlanArguments.__required_keys__, 'INVALID_PORTRAIT_PROFILE_ARGUMENTS'),
        'inspect_project_effect_recovery': (TypeAdapter(ProjectEffectReviewArguments),
            ProjectEffectReviewArguments.__required_keys__, 'INVALID_PROJECT_EFFECT_REVIEW_ARGUMENTS'),
        'preview_missing_media_relink': (TypeAdapter(MissingRelinkArguments),
            MissingRelinkArguments.__required_keys__, 'INVALID_MISSING_RELINK_ARGUMENTS'),
        'apply_approved_missing_media_relink_copy': (TypeAdapter(MissingRelinkArguments),
            MissingRelinkArguments.__required_keys__, 'INVALID_MISSING_RELINK_ARGUMENTS'),
        'preview_av_detach': (TypeAdapter(AVDetachArguments),
            AVDetachArguments.__required_keys__, 'INVALID_AV_DETACH_ARGUMENTS'),
        'apply_approved_av_detach_copy': (TypeAdapter(AVDetachArguments),
            AVDetachArguments.__required_keys__, 'INVALID_AV_DETACH_ARGUMENTS'),
        'preview_three_point_insert': (TypeAdapter(ThreePointInsertArguments),
            ThreePointInsertArguments.__required_keys__, 'INVALID_THREE_POINT_INSERT_ARGUMENTS'),
        'apply_approved_three_point_insert_copy': (TypeAdapter(ThreePointInsertArguments),
            ThreePointInsertArguments.__required_keys__, 'INVALID_THREE_POINT_INSERT_ARGUMENTS'),
        'preview_source_insert': (TypeAdapter(SourceInsertArguments),
            SourceInsertArguments.__required_keys__, 'INVALID_SOURCE_INSERT_ARGUMENTS'),
        'apply_approved_source_insert_copy': (TypeAdapter(SourceInsertArguments),
            SourceInsertArguments.__required_keys__, 'INVALID_SOURCE_INSERT_ARGUMENTS'),
        'preview_shot_sequence': (TypeAdapter(ShotPlanArguments),
            ShotPlanArguments.__required_keys__, 'INVALID_SHOT_SEQUENCE_ARGUMENTS'),
        'apply_approved_shot_sequence_copy': (TypeAdapter(ShotPlanArguments),
            ShotPlanArguments.__required_keys__, 'INVALID_SHOT_SEQUENCE_ARGUMENTS'),
        'preview_trim_history': (TypeAdapter(TrimHistoryArguments),
            TrimHistoryArguments.__required_keys__, 'INVALID_TRIM_HISTORY_ARGUMENTS'),
        'apply_approved_trim_history_copy': (TypeAdapter(TrimHistoryArguments),
            TrimHistoryArguments.__required_keys__, 'INVALID_TRIM_HISTORY_ARGUMENTS'),
        'preview_split_history': (TypeAdapter(SplitHistoryArguments),
            SplitHistoryArguments.__required_keys__, 'INVALID_SPLIT_HISTORY_ARGUMENTS'),
        'apply_approved_split_history_copy': (TypeAdapter(SplitHistoryArguments),
            SplitHistoryArguments.__required_keys__, 'INVALID_SPLIT_HISTORY_ARGUMENTS'),
        'preview_split_tail_plan': (TypeAdapter(SplitTailArguments),
            SplitTailArguments.__required_keys__, 'INVALID_SPLIT_TAIL_ARGUMENTS'),
        'apply_approved_split_tail_copy': (TypeAdapter(SplitTailArguments),
            SplitTailArguments.__required_keys__, 'INVALID_SPLIT_TAIL_ARGUMENTS'),
        'preview_mixed_transaction': (TypeAdapter(MixedTransactionArguments),
            MixedTransactionArguments.__required_keys__, 'INVALID_MIXED_TRANSACTION_ARGUMENTS'),
        'apply_approved_mixed_transaction_copy': (TypeAdapter(MixedTransactionArguments),
            MixedTransactionArguments.__required_keys__, 'INVALID_MIXED_TRANSACTION_ARGUMENTS'),
        'preview_property_batch': (TypeAdapter(PropertyBatchArguments),
            PropertyBatchArguments.__required_keys__, 'INVALID_PROPERTY_BATCH_ARGUMENTS'),
        'apply_approved_property_batch_copy': (TypeAdapter(PropertyBatchArguments),
            PropertyBatchArguments.__required_keys__, 'INVALID_PROPERTY_BATCH_COPY_ARGUMENTS'),
        'apply_approved_reduce_batch_copy': (TypeAdapter(ReduceBatchArguments),
            ReduceBatchArguments.__required_keys__, 'INVALID_REDUCE_BATCH_COPY_ARGUMENTS'),
        'preview_reduce_edit_batch': (TypeAdapter(ReduceBatchArguments),
            ReduceBatchArguments.__required_keys__, 'INVALID_REDUCE_BATCH_ARGUMENTS'),
        'preview_trim_batch': (TypeAdapter(TrimBatchArguments),
            TrimBatchArguments.__required_keys__, 'INVALID_TRIM_BATCH_ARGUMENTS'),
        'preview_marker_omission': (TypeAdapter(MarkerOmissionArguments),MarkerOmissionArguments.__required_keys__, 'INVALID_MARKER_OMISSION_PREVIEW_ARGUMENTS'),
        'apply_approved_marker_omit_copy': (TypeAdapter(MarkerOmitCopyArguments),MarkerOmitCopyArguments.__required_keys__, 'INVALID_MARKER_OMIT_COPY_ARGUMENTS'),
        'preview_marker_move': (TypeAdapter(MarkerMoveArguments),MarkerMoveArguments.__required_keys__, 'INVALID_MARKER_MOVE_PREVIEW_ARGUMENTS'),
        'apply_approved_marker_move_copy': (TypeAdapter(MarkerMoveArguments),MarkerMoveArguments.__required_keys__, 'INVALID_MARKER_MOVE_COPY_ARGUMENTS'),
        'preview_marker_placement': (TypeAdapter(MarkerPlacementArguments),MarkerPlacementArguments.__required_keys__, 'INVALID_MARKER_PREVIEW_ARGUMENTS'),
        'apply_approved_marker_copy': (TypeAdapter(MarkerPlacementArguments),MarkerPlacementArguments.__required_keys__, 'INVALID_MARKER_COPY_ARGUMENTS'),
        'apply_approved_delete_copy': (TypeAdapter(DeleteCopyArguments),DeleteCopyArguments.__required_keys__, 'INVALID_DELETE_COPY_ARGUMENTS'),
        'apply_approved_duplicate_copy': (TypeAdapter(MoveCopyArguments),MoveCopyArguments.__required_keys__, 'INVALID_DUPLICATE_COPY_ARGUMENTS'),
        'apply_approved_move_copy': (TypeAdapter(MoveCopyArguments),MoveCopyArguments.__required_keys__, 'INVALID_MOVE_COPY_ARGUMENTS'),
        'apply_approved_trim_copy': (TypeAdapter(TrimArguments),TrimArguments.__required_keys__, 'INVALID_TRIM_COPY_ARGUMENTS'),
        'preview_trim': (TypeAdapter(TrimArguments),TrimArguments.__required_keys__, 'INVALID_TRIM_ARGUMENTS'),
        'get_caption_export_diagnostics': (TypeAdapter(CaptionDiagnosticsArguments),
            CaptionDiagnosticsArguments.__required_keys__, 'INVALID_CAPTION_DIAGNOSTICS_ARGUMENTS'),
        'get_approved_multicam_fixed_audio': (TypeAdapter(MulticamFixedAudioArguments),
            MulticamFixedAudioArguments.__required_keys__, 'INVALID_MULTICAM_FIXED_AUDIO_ARGUMENTS'),
        'preview_multicam_insert': (TypeAdapter(MulticamInsertArguments),
            MulticamInsertArguments.__required_keys__, 'INVALID_MULTICAM_INSERT_ARGUMENTS'),
        'apply_approved_multicam_insert_copy': (TypeAdapter(MulticamInsertArguments),
            MulticamInsertArguments.__required_keys__, 'INVALID_MULTICAM_INSERT_ARGUMENTS'),
        'preview_multicam_angle': (TypeAdapter(MulticamAngleArguments),
            MulticamAngleArguments.__required_keys__, 'INVALID_MULTICAM_ANGLE_ARGUMENTS'),
        'apply_approved_multicam_angle_copy': (TypeAdapter(MulticamAngleArguments),
            MulticamAngleArguments.__required_keys__, 'INVALID_MULTICAM_ANGLE_ARGUMENTS'),
        'get_approved_native_hdr_proof': (TypeAdapter(ApprovedMulticamAudioSyncArguments),
            ApprovedMulticamAudioSyncArguments.__required_keys__, 'INVALID_HDR_PROOF_ARGUMENTS'),
        'get_approved_still_icc_proof': (TypeAdapter(ApprovedMulticamAudioSyncArguments),
            ApprovedMulticamAudioSyncArguments.__required_keys__, 'INVALID_ICC_PROOF_ARGUMENTS'),
        'get_approved_multicam_timecode_sync': (TypeAdapter(ApprovedMulticamAudioSyncArguments),
            ApprovedMulticamAudioSyncArguments.__required_keys__, 'INVALID_MULTICAM_TIMECODE_ARGUMENTS'),
        'get_approved_multicam_audio_sync': (TypeAdapter(ApprovedMulticamAudioSyncArguments),
            ApprovedMulticamAudioSyncArguments.__required_keys__, 'INVALID_MULTICAM_AUDIO_SYNC_ARGUMENTS'),
        'get_approved_multicam_alignment': (TypeAdapter(ApprovedMulticamAlignmentArguments),
            ApprovedMulticamAlignmentArguments.__required_keys__, 'INVALID_MULTICAM_ALIGNMENT_ARGUMENTS'),
        'get_approved_rgb_parade': (TypeAdapter(ApprovedHistogramArguments),
            ApprovedHistogramArguments.__required_keys__, 'INVALID_RGB_PARADE_ARGUMENTS'),
        'get_approved_luma_waveform': (TypeAdapter(ApprovedHistogramArguments),
            ApprovedHistogramArguments.__required_keys__, 'INVALID_LUMA_SCOPE_ARGUMENTS'),
        'get_approved_frame_histogram': (TypeAdapter(ApprovedHistogramArguments),
            ApprovedHistogramArguments.__required_keys__, 'INVALID_HISTOGRAM_ARGUMENTS'),
        'get_approved_clip_waveform': (TypeAdapter(ApprovedWaveformArguments),
            ApprovedWaveformArguments.__required_keys__, 'INVALID_WAVEFORM_ARGUMENTS'),
        'get_approved_source_thumbnail': (TypeAdapter(ApprovedThumbnailArguments),
            ApprovedThumbnailArguments.__required_keys__, 'INVALID_THUMBNAIL_ARGUMENTS'),
        'inspect_saved_analysis_window': (TypeAdapter(AnalysisWindowArguments),
            AnalysisWindowArguments.__required_keys__, 'INVALID_ANALYSIS_WINDOW_ARGUMENTS'),
        'get_frame_source_addresses': (TypeAdapter(FrameSourceAddressArguments),
            FrameSourceAddressArguments.__required_keys__, 'INVALID_FRAME_SOURCE_ADDRESS_ARGUMENTS'),
        'get_track_gaps': (TypeAdapter(TrackGapsArguments),
            TrackGapsArguments.__required_keys__, 'INVALID_TRACK_GAPS_ARGUMENTS'),
        'get_track_states': (TypeAdapter(TimelineGuidesArguments),
            TimelineGuidesArguments.__required_keys__, 'INVALID_TRACK_STATES_ARGUMENTS'),
        'get_timeline_guides': (TypeAdapter(TimelineGuidesArguments),
            TimelineGuidesArguments.__required_keys__, 'INVALID_GUIDES_ARGUMENTS'),
        'preview_split_batch': (TypeAdapter(SplitBatchArguments),
            SplitBatchArguments.__required_keys__, 'INVALID_SPLIT_BATCH_ARGUMENTS'),
        'preview_split_copy_approval': (TypeAdapter(ApprovedCopyArguments),
            ApprovedCopyArguments.__required_keys__, 'INVALID_COPY_APPROVAL_PREVIEW_ARGUMENTS'),
        'apply_approved_split_copy': (TypeAdapter(ApprovedCopyArguments),
            ApprovedCopyArguments.__required_keys__, 'INVALID_COPY_ARGUMENTS'),
        'get_approved_range_render_status': (TypeAdapter(ApprovedRenderArguments),
            ApprovedRenderArguments.__required_keys__, 'INVALID_RENDER_STATUS_ARGUMENTS'),
        'start_approved_range_render_job': (TypeAdapter(ApprovedRenderJobStart),
            ApprovedRenderJobStart.__required_keys__, 'INVALID_RENDER_JOB_ARGUMENTS'),
        'get_approved_range_render_job': (TypeAdapter(ApprovedRenderJobArguments),
            ApprovedRenderJobArguments.__required_keys__, 'INVALID_RENDER_JOB_ARGUMENTS'),
        'cancel_approved_range_render_job': (TypeAdapter(ApprovedRenderJobArguments),
            ApprovedRenderJobArguments.__required_keys__, 'INVALID_RENDER_JOB_ARGUMENTS'),
        'render_approved_range': (TypeAdapter(ApprovedRenderArguments),
            ApprovedRenderArguments.__required_keys__, 'INVALID_RENDER_ARGUMENTS'),
        'inspect_range_export_compatibility': (TypeAdapter(RangeCompatibilityArguments),
            RangeCompatibilityArguments.__required_keys__, 'INVALID_RANGE_COMPATIBILITY_ARGUMENTS'),
        'preview_range_render': (TypeAdapter(RangePlanArguments),
            RangePlanArguments.__required_keys__, 'INVALID_RANGE_PLAN_ARGUMENTS'),
    }

    _optional_contract_keys={'preview_native_visual_preset':NativeVisualPresetArguments.__optional_keys__,
                             'apply_approved_native_visual_preset':NativeVisualPresetArguments.__optional_keys__,
                             'inspect_saved_analysis_window':AnalysisWindowArguments.__optional_keys__,
                             'list_shot_sources':ShotCatalogArguments.__optional_keys__,
                             'list_pcm_placement_sources':ShotCatalogArguments.__optional_keys__}

    async def call_tool(self, name, arguments, context=None):
        if name=='list_native_transitions' and (not isinstance(arguments,dict) or arguments):
            raise ToolError('INVALID_TRANSITION_CATALOG_ARGUMENTS')
        if name in ('get_local_mcp_capabilities','list_feature_mcp_routes') and (not isinstance(arguments,dict) or arguments):
            raise ToolError('INVALID_CAPABILITY_REPORT_ARGUMENTS')
        if name=='get_feature_mcp_route':
            if not isinstance(arguments,dict) or set(arguments)!={'feature_id'} or not isinstance(arguments['feature_id'],str) or not re.fullmatch(r'[A-Z]{2,3}-[0-9]{2}',arguments['feature_id']):
                raise ToolError('INVALID_FEATURE_ROUTE_ARGUMENTS')
        if name in self._contracts:
            adapter, keys, error = self._contracts[name]
            optional=self._optional_contract_keys.get(name,frozenset())
            if not isinstance(arguments, dict) or not keys<=arguments.keys()<=keys|optional:
                raise ToolError(error)
            try:
                arguments = adapter.validate_python(arguments)
            except ValidationError:
                raise ToolError(error) from None
        return await super().call_tool(name, arguments, context)


def create_server(
    store:ProjectStore,
    *,
    allow_split_copy=False,
    allow_range_plan=False,
    allow_render=False,
    allow_source_status=False,
    allow_copy_approval_preview=False,
    allow_range_compatibility=False,
    allow_frame_addresses=False,
    allow_multicam_fixed_audio=False,
    allow_multicam_insert_preview=False,
    allow_multicam_insert_copy=False,
    allow_multicam_angle_preview=False,
    allow_multicam_angle_copy=False,
    allow_hdr_proof=False,
    allow_icc_proof=False,
    allow_multicam_timecode=False,
    allow_multicam_audio_sync=False,
    allow_multicam_alignment=False,
    allow_rgb_parade=False,
    allow_luma_scope=False,
    allow_histogram=False,
    allow_waveform=False,
    allow_thumbnail=False,
    allow_trim_copy=False,
    allow_move_copy=False,
    allow_delete_copy=False,
    allow_duplicate_copy=False,
    allow_capability_report=False,
    allow_transition_catalog=False,
    allow_shortcut_route=False,
    allow_dirty_guard=False,
    allow_shortcut_profile=False,
    allow_workspace_resize=False,
    allow_command_catalog=False,
    allow_locale_catalog=False,
    allow_effect_browser=False,
    allow_workspace_topology=False,
    allow_workspace_plan=False,
    allow_marker_preview=False,
    allow_marker_copy=False,
    allow_marker_move_preview=False,
    allow_marker_move_copy=False,
    allow_marker_omit_preview=False,
    allow_marker_omit_copy=False,
    allow_slip_preview=False,
    allow_slip_copy=False,
    allow_roll_preview=False,
    allow_roll_copy=False,
    allow_slide_preview=False,
    allow_slide_copy=False,
    allow_track_gain_preview=False,
    allow_track_gain_copy=False,
    allow_track_solo_preview=False,
    allow_track_solo_copy=False,
    allow_track_mute_preview=False,
    allow_track_mute_copy=False,
    allow_clip_volume_preview=False,
    allow_clip_volume_copy=False,
    allow_clip_opacity_preview=False,
    allow_clip_opacity_copy=False,
    allow_clip_brightness_preview=False,
    allow_clip_brightness_copy=False,
    allow_clip_scale_preview=False,
    allow_clip_scale_copy=False,
    allow_clip_rotation_preview=False,
    allow_clip_rotation_copy=False,
    allow_clip_position_preview=False,
    allow_position_keys_preview=False,
    allow_opacity_keys_preview=False,
    allow_brightness_keys_preview=False,
    allow_position_ease_preview=False,
    allow_motion_split_preview=False,
    allow_clip_position_copy=False,
    allow_position_keys_copy=False,
    allow_opacity_keys_copy=False,
    allow_brightness_keys_copy=False,
    allow_position_ease_copy=False,
    allow_motion_split_copy=False,
    allow_audio_fades_preview=False,
    allow_video_fades_preview=False,
    allow_dissolve_preview=False,
    allow_wipe_preview=False,
    allow_spatial_transition_preview=False,
    allow_color_dip_preview=False,
    allow_motion_match_preview=False,
    allow_audio_fades_copy=False,
    allow_video_fades_copy=False,
    allow_dissolve_copy=False,
    allow_wipe_copy=False,
    allow_spatial_transition_copy=False,
    allow_color_dip_copy=False,
    allow_motion_match_copy=False,
    allow_title_size_preview=False,
    allow_title_size_copy=False,
    allow_title_color_preview=False,
    allow_title_color_copy=False,
    allow_reduce_batch_copy=False,
    allow_render_job=False,
    allow_property_batch_preview=False,
    allow_property_batch_copy=False,
    allow_trim_history_copy=False,
    allow_split_history_copy=False,
    allow_split_tail_copy=False,
    allow_mixed_transaction_preview=False,
    allow_mixed_transaction_copy=False,
    allow_analysis_window=False,
    allow_fractional_clock=False,
    allow_nested_structure=False,
    allow_native_recovery_copy=False,
    allow_apple_au_capability=False,
    allow_portrait_output_plan=False,
    allow_project_effect_review=False,
    allow_missing_relink_copy=False,
    allow_av_detach_preview=False,
    allow_av_detach_copy=False,
    allow_three_point_insert_preview=False,
    allow_three_point_insert_copy=False,
    allow_source_insert_preview=False,
    allow_source_insert_copy=False,
    allow_shot_preview=False,
    allow_shot_copy=False,
    allow_pcm_preview=False,
    allow_pcm_copy=False,
    allow_av_preview=False,
    allow_av_copy=False,
    allow_export_marks_preview=False,
    allow_export_marks_copy=False,
    allow_video_retime_preview=False,
    allow_video_retime_copy=False,
    allow_track_insert_preview=False,
    allow_track_insert_copy=False,
    allow_track_order_preview=False,
    allow_track_order_copy=False,
    allow_cross_track_preview=False,
    allow_cross_track_copy=False,
    allow_clip_audio_eq_preview=False,
    allow_clip_audio_eq_copy=False,
    allow_clip_compressor_preview=False,
    allow_clip_compressor_copy=False,
    allow_clip_limiter_preview=False,
    allow_clip_noise_reduction_preview=False,
    allow_clip_dialogue_cleanup_preview=False,
    allow_clip_limiter_copy=False,
    allow_clip_noise_reduction_copy=False,
    allow_clip_dialogue_cleanup_copy=False,
    allow_title_alignment_preview=False,
    allow_title_alignment_copy=False,
    allow_srt_import_preview=False,
    allow_srt_import_copy=False,
    allow_kdenlive_stock_stack_copy=False,
    allow_native_visual_preset_import_copy=False,
    allow_native_visual_preset_preview=False,
    allow_native_visual_preset=False,
    allow_still_psd_export_preview=False,
    allow_hidden_psd=False,
    allow_three_psd=False,
    allow_still_psd_export=False,
    allow_srt_export_preview=False,
    allow_srt_export=False,
    allow_caption_style_preview=False,
    allow_caption_style_copy=False,
    allow_title_motion_recipe_preview=False,
    allow_title_motion_recipe_copy=False,
    allow_linked_raster_source_preview=False,
    allow_linked_raster_source_copy=False,
    allow_vector_rectangle_bounds_preview=False,
    allow_vector_rectangle_bounds_copy=False,
    allow_stamp_clone_preview=False,
    allow_stamp_clone_copy=False,
    allow_brush_dab_add_preview=False,
    allow_brush_dab_add_copy=False,
    allow_brush_dab_remove_preview=False,
    allow_brush_dab_remove_copy=False,
    allow_region_rectangle_fill_preview=False,
    allow_region_rectangle_fill_copy=False,
    allow_solid_fill_color_preview=False,
    allow_solid_fill_color_copy=False,
    allow_title_text_preview=False,
    allow_title_text_copy=False,
    allow_title_spacing_preview=False,
    allow_title_spacing_copy=False,
    allow_sdr_exposure_preview=False,
    allow_sdr_exposure_copy=False,
    allow_title_font_availability=False,
    allow_title_font_preview=False,
    allow_title_font_copy=False,
    allow_sdr_white_balance_preview=False,
    allow_sdr_white_balance_copy=False,
    allow_new_project=False,
    allow_offline_fcpxml=False,
    allow_edl=False,
    allow_package=False,
    allow_premiere_uxp_manifest=False,
    allow_mogrt_declarations=False,
    allow_psd_structure=False,
    allow_migration_acceptance=False,
    allow_project_migration_summary=False,
    allow_photoshop_uxp_manifest=False,
    allow_visual_preset_batch=False,
    allow_frei0r_video_capability=False,
    allow_fixed_vst3_extended_copy=False,
    allow_fixed_vst3_parameter_copy=False,
    allow_fixed_vst3_copy=False,
    allow_strict_frei0r_video_copy=False,
    allow_effect_package_policy=False,
    allow_effect_package_manifest=False,
    allow_cube_diagnostics=False,
    allow_grd_preview=False,
    allow_audio_plugin_selection=False,
    allow_offline_assembly_readiness=False,
    allow_offline_source_readiness=False,
    allow_atn_posterize=False,
    allow_premiere_native_timing=False,
    allow_premiere_native_inventory=False,
    allow_premiere_xml_comparison=False,
    allow_premiere_preset_diagnostic=False,
    allow_premiere_preset_reference=False,
    allow_premiere_copy_capture=False,
    allow_abr_layout=False,
    allow_pat_layout=False,
    allow_ase_palette=False,
    allow_audio_import=False,
    allow_video_import=False,
    allow_proxy_batch=False,
    allow_short_proxy=False,
    allow_aaf_import=False,
    allow_aaf_export=False,
    allow_fcp7_import=False,
    allow_fcp7_title_gain=False,
    allow_fcp7=False,
    allow_output_preset=False,
    allow_proxy_original=False,
    allow_proxy_selection=False,
    allow_package_roundtrip_audit=False,
    allow_preview_recovery=False,
    allow_vfr_frame_map=False,
    allow_source_technical=False,
    allow_long_output_plan=False,
    allow_speed_curve_map=False,
    allow_brush_pressure=False,
    allow_bounded_cut_preflight=False,
    allow_4k_plan=False,
    allow_shuttle_plan=False,
    allow_mask_track_report=False,
    allow_snap_placement=False,
    allow_psd_visible_title_copy=False,
    allow_psd_vector_rectangle=False,
    allow_psd_raster_layers=False,
    allow_psd16_layer=False,
    allow_psb_composite=False,
    allow_psd_composite=False,
    allow_png_import=False,
    allow_png_sequence=False,
    allow_media_bin_assign=False,
    allow_sync_ripple_preview=False,
    allow_sync_ripple_copy=False,
    allow_ripple_trim_preview=False,
    allow_ripple_trim_copy=False,
    allow_ripple_delete_preview=False,
    allow_ripple_delete_copy=False,
    allow_effect_order_preview=False,
    allow_effect_order_copy=False,
    allow_group_brightness_preview=False,
    allow_group_rgb_preview=False,
    allow_group_brightness_copy=False,
    allow_group_rgb_copy=False,
    allow_rgb_curve_midpoint_preview=False,
    allow_rgb_curve_midpoint_copy=False,
    allow_sharpen_amount_preview=False,
    allow_sharpen_amount_copy=False,
    allow_lut_detach_preview=False,
    allow_lut_detach_copy=False,
    allow_posterize_levels_preview=False,
    allow_posterize_levels_copy=False,
    allow_lens_amount_preview=False,
    allow_lens_amount_copy=False,
    allow_track_rename_preview=False,
    allow_track_rename_copy=False,
    allow_mask_feather_preview=False,
    allow_mask_feather_copy=False,
    allow_track_lock_preview=False,
    allow_track_lock_copy=False,
    allow_audio_crossfade_preview=False,
    allow_audio_crossfade_copy=False,
    allow_image_outline_width_preview=False,
    allow_image_outline_width_copy=False,
    allow_layer_blend_mode_preview=False,
    allow_layer_blend_mode_copy=False,
    allow_directional_blur_preview=False,
    allow_directional_blur_copy=False,
    allow_static_grain_preview=False,
    allow_static_grain_copy=False,
    allow_gaussian_blur_preview=False,
    allow_gaussian_blur_copy=False,
    allow_chroma_key_preview=False,
    allow_chroma_key_copy=False,
    allow_mask_geometry_preview=False,
    allow_mask_geometry_copy=False,
    allow_edge_crop_preview=False,
    allow_edge_crop_copy=False,
    allow_privacy_mosaic_add_preview=False,
    allow_privacy_mosaic_add_copy=False,
    allow_polygon_mask_add_preview=False,
    allow_compound_mask_add_preview=False,
    allow_track_alpha_add_preview=False,
    allow_polygon_mask_add_copy=False,
    allow_compound_mask_add_copy=False,
    allow_track_alpha_add_copy=False,
    allow_scale_keys_preview=False,
    allow_scale_keys_copy=False,
    allow_native_stabilization=False,
    allow_native_mask_track=False,
    allow_native_similarity_track=False,
    allow_native_polygon_track=False,
    allow_silent_reverse_preview=False,
    allow_silent_reverse_copy=False,
    allow_rotation_keys_preview=False,
    allow_rotation_keys_copy=False,
    allow_position_bezier_preview=False,
    allow_position_bezier_copy=False,
    allow_highlight_glow_preview=False,
    allow_highlight_glow_copy=False,
    allow_color_controls_preview=False,
    allow_color_controls_copy=False,
):
    if sum((
        allow_split_copy,
        allow_range_plan,
        allow_render,
        allow_source_status,
        allow_copy_approval_preview,
        allow_range_compatibility,
        allow_frame_addresses,
        allow_multicam_fixed_audio,
        allow_multicam_insert_preview,
        allow_multicam_insert_copy,
        allow_multicam_angle_preview,
        allow_multicam_angle_copy,
        allow_hdr_proof,
        allow_icc_proof,
        allow_multicam_timecode,
        allow_multicam_audio_sync,
        allow_multicam_alignment,
        allow_rgb_parade,
        allow_luma_scope,
        allow_histogram,
        allow_waveform,
        allow_thumbnail,
        allow_trim_copy,
        allow_move_copy,
        allow_delete_copy,
        allow_duplicate_copy,
        allow_capability_report,
        allow_transition_catalog,
        allow_shortcut_route,
        allow_dirty_guard,
        allow_shortcut_profile,
        allow_workspace_resize,
        allow_command_catalog,
        allow_locale_catalog,
        allow_effect_browser,
        allow_workspace_topology,
        allow_workspace_plan,
        allow_marker_preview,
        allow_marker_copy,
        allow_marker_move_preview,
        allow_marker_move_copy,
        allow_marker_omit_preview,
        allow_marker_omit_copy,
        allow_slip_preview,
        allow_slip_copy,
        allow_roll_preview,
        allow_roll_copy,
        allow_slide_preview,
        allow_slide_copy,
        allow_track_gain_preview,
        allow_track_gain_copy,
        allow_track_solo_preview,
        allow_track_solo_copy,
        allow_track_mute_preview,
        allow_track_mute_copy,
        allow_clip_volume_preview,
        allow_clip_volume_copy,
        allow_clip_opacity_preview,
        allow_clip_opacity_copy,
        allow_clip_brightness_preview,
        allow_clip_brightness_copy,
        allow_clip_scale_preview,
        allow_clip_scale_copy,
        allow_clip_rotation_preview,
        allow_clip_rotation_copy,
        allow_clip_position_preview,
        allow_position_keys_preview,
        allow_opacity_keys_preview,
        allow_brightness_keys_preview,
        allow_position_ease_preview,
        allow_motion_split_preview,
        allow_clip_position_copy,
        allow_position_keys_copy,
        allow_opacity_keys_copy,
        allow_brightness_keys_copy,
        allow_position_ease_copy,
        allow_motion_split_copy,
        allow_audio_fades_preview,
        allow_video_fades_preview,
        allow_dissolve_preview,
        allow_wipe_preview,
        allow_spatial_transition_preview,
        allow_color_dip_preview,
        allow_motion_match_preview,
        allow_audio_fades_copy,
        allow_video_fades_copy,
        allow_dissolve_copy,
        allow_wipe_copy,
        allow_spatial_transition_copy,
        allow_color_dip_copy,
        allow_motion_match_copy,
        allow_title_size_preview,
        allow_title_size_copy,
        allow_title_color_preview,
        allow_title_color_copy,
        allow_reduce_batch_copy,
        allow_render_job,
        allow_property_batch_preview,
        allow_property_batch_copy,
        allow_trim_history_copy,
        allow_split_history_copy,
        allow_split_tail_copy,
        allow_mixed_transaction_preview,
        allow_mixed_transaction_copy,
        allow_analysis_window,
        allow_fractional_clock,
        allow_nested_structure,
        allow_native_recovery_copy,
        allow_apple_au_capability,
        allow_portrait_output_plan,
        allow_project_effect_review,
        allow_missing_relink_copy,
        allow_av_detach_preview,
        allow_av_detach_copy,
        allow_three_point_insert_preview,
        allow_three_point_insert_copy,
        allow_source_insert_preview,
        allow_source_insert_copy,
        allow_shot_preview,
        allow_shot_copy,
        allow_pcm_preview,
        allow_pcm_copy,
        allow_av_preview,
        allow_av_copy,
        allow_export_marks_preview,
        allow_export_marks_copy,
        allow_video_retime_preview,
        allow_video_retime_copy,
        allow_track_insert_preview,
        allow_track_insert_copy,
        allow_track_order_preview,
        allow_track_order_copy,
        allow_cross_track_preview,
        allow_cross_track_copy,
        allow_clip_audio_eq_preview,
        allow_clip_audio_eq_copy,
        allow_clip_compressor_preview,
        allow_clip_compressor_copy,
        allow_clip_limiter_preview,
        allow_clip_noise_reduction_preview,
        allow_clip_dialogue_cleanup_preview,
        allow_clip_limiter_copy,
        allow_clip_noise_reduction_copy,
        allow_clip_dialogue_cleanup_copy,
        allow_title_alignment_preview,
        allow_title_alignment_copy,
        allow_srt_import_preview,
        allow_srt_import_copy,
        allow_kdenlive_stock_stack_copy,
        allow_native_visual_preset_import_copy,
        allow_native_visual_preset_preview,
        allow_native_visual_preset,
        allow_still_psd_export_preview,
        allow_hidden_psd,
        allow_three_psd,
        allow_still_psd_export,
        allow_srt_export_preview,
        allow_srt_export,
        allow_caption_style_preview,
        allow_caption_style_copy,
        allow_title_motion_recipe_preview,
        allow_title_motion_recipe_copy,
        allow_linked_raster_source_preview,
        allow_linked_raster_source_copy,
        allow_vector_rectangle_bounds_preview,
        allow_vector_rectangle_bounds_copy,
        allow_stamp_clone_preview,
        allow_stamp_clone_copy,
        allow_brush_dab_add_preview,
        allow_brush_dab_add_copy,
        allow_brush_dab_remove_preview,
        allow_brush_dab_remove_copy,
        allow_region_rectangle_fill_preview,
        allow_region_rectangle_fill_copy,
        allow_solid_fill_color_preview,
        allow_solid_fill_color_copy,
        allow_title_text_preview,
        allow_title_text_copy,
        allow_title_spacing_preview,
        allow_title_spacing_copy,
        allow_sdr_exposure_preview,
        allow_sdr_exposure_copy,
        allow_title_font_availability,
        allow_title_font_preview,
        allow_title_font_copy,
        allow_sdr_white_balance_preview,
        allow_sdr_white_balance_copy,
        allow_new_project,
        allow_offline_fcpxml,
        allow_edl,
        allow_package,
        allow_premiere_uxp_manifest,
        allow_mogrt_declarations,
        allow_psd_structure,
        allow_migration_acceptance,
        allow_project_migration_summary,
        allow_photoshop_uxp_manifest,
        allow_visual_preset_batch,
        allow_frei0r_video_capability,
        allow_fixed_vst3_extended_copy,
        allow_fixed_vst3_parameter_copy,
        allow_fixed_vst3_copy,
        allow_strict_frei0r_video_copy,
        allow_effect_package_policy,
        allow_effect_package_manifest,
        allow_cube_diagnostics,
        allow_grd_preview,
        allow_audio_plugin_selection,
        allow_offline_assembly_readiness,
        allow_offline_source_readiness,
        allow_atn_posterize,
        allow_premiere_native_timing,
        allow_premiere_native_inventory,
        allow_premiere_xml_comparison,
        allow_premiere_preset_diagnostic,
        allow_premiere_preset_reference,
        allow_premiere_copy_capture,
        allow_abr_layout,
        allow_pat_layout,
        allow_ase_palette,
        allow_audio_import,
        allow_video_import,
        allow_proxy_batch,
        allow_short_proxy,
        allow_aaf_import,
        allow_aaf_export,
        allow_fcp7_import,
        allow_fcp7_title_gain,
        allow_fcp7,
        allow_output_preset,
        allow_proxy_original,
        allow_proxy_selection,
        allow_package_roundtrip_audit,
        allow_preview_recovery,
        allow_vfr_frame_map,
        allow_source_technical,
        allow_long_output_plan,
        allow_speed_curve_map,
        allow_brush_pressure,
        allow_bounded_cut_preflight,
        allow_4k_plan,
        allow_shuttle_plan,
        allow_mask_track_report,
        allow_snap_placement,
        allow_psd_visible_title_copy,
        allow_psd_vector_rectangle,
        allow_psd_raster_layers,
        allow_psd16_layer,
        allow_psb_composite,
        allow_psd_composite,
        allow_png_import,
        allow_png_sequence,
        allow_media_bin_assign,
        allow_sync_ripple_preview,
        allow_sync_ripple_copy,
        allow_ripple_trim_preview,
        allow_ripple_trim_copy,
        allow_ripple_delete_preview,
        allow_ripple_delete_copy,
        allow_effect_order_preview,
        allow_effect_order_copy,
        allow_group_brightness_preview,
        allow_group_rgb_preview,
        allow_group_brightness_copy,
        allow_group_rgb_copy,
        allow_rgb_curve_midpoint_preview,
        allow_rgb_curve_midpoint_copy,
        allow_sharpen_amount_preview,
        allow_sharpen_amount_copy,
        allow_lut_detach_preview,
        allow_lut_detach_copy,
        allow_posterize_levels_preview,
        allow_posterize_levels_copy,
        allow_lens_amount_preview,
        allow_lens_amount_copy,
        allow_track_rename_preview,
        allow_track_rename_copy,
        allow_mask_feather_preview,
        allow_mask_feather_copy,
        allow_track_lock_preview,
        allow_track_lock_copy,
        allow_audio_crossfade_preview,
        allow_audio_crossfade_copy,
        allow_image_outline_width_preview,
        allow_image_outline_width_copy,
        allow_layer_blend_mode_preview,
        allow_layer_blend_mode_copy,
        allow_directional_blur_preview,
        allow_directional_blur_copy,
        allow_static_grain_preview,
        allow_static_grain_copy,
        allow_gaussian_blur_preview,
        allow_gaussian_blur_copy,
        allow_chroma_key_preview,
        allow_chroma_key_copy,
        allow_mask_geometry_preview,
        allow_mask_geometry_copy,
        allow_edge_crop_preview,
        allow_edge_crop_copy,
        allow_privacy_mosaic_add_preview,
        allow_privacy_mosaic_add_copy,
        allow_polygon_mask_add_preview,
        allow_compound_mask_add_preview,
        allow_track_alpha_add_preview,
        allow_polygon_mask_add_copy,
        allow_compound_mask_add_copy,
        allow_track_alpha_add_copy,
        allow_scale_keys_preview,
        allow_scale_keys_copy,
        allow_native_stabilization,
        allow_native_mask_track,
        allow_native_similarity_track,
        allow_native_polygon_track,
        allow_silent_reverse_preview,
        allow_silent_reverse_copy,
        allow_rotation_keys_preview,
        allow_rotation_keys_copy,
        allow_position_bezier_preview,
        allow_position_bezier_copy,
        allow_highlight_glow_preview,
        allow_highlight_glow_copy,
        allow_color_controls_preview,
        allow_color_controls_copy,
    )) > 1:
        raise TypeError('Choose one isolated opt-in mode')
    if allow_premiere_copy_capture:
        from mcp_approved_premiere_copy_capture import ApprovedPremiereCopyCaptureStore
        if not isinstance(store,ApprovedPremiereCopyCaptureStore):raise TypeError('Explicit operator approval required')
        # This exact staged pair approval never permits ordinary project
        # reads. Return the sole tool before the shared server/decorators.
        server=ScopedToolServer('Cut Studio Approved Premiere Before-Edit Capture Checkpoint',
            instructions='Read one exact operator-staged synthetic capture pair; metadata check booleans only. No ordinary projects, media, paths, host identity, edit authorization or writes.')
        safety=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False)

        @server.tool(annotations=safety)
        def get_approved_premiere_copy_capture_preflight(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')])->ApprovedPremiereCopyCapturePreflight:
            """Compare two approved fixed synthetic before-edit capture metadata documents; never verify copy identity, host, media or authorize an edit."""
            try:return store.get_approved_premiere_copy_capture_preflight(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None
        return server

    server=ScopedToolServer(
        'Cut Studio Approved Directional Blur Copy' if allow_directional_blur_copy else
        'Cut Studio Approved Static Grain Copy' if allow_static_grain_copy else
        'Cut Studio Approved Gaussian Blur Copy' if allow_gaussian_blur_copy else
        'Cut Studio Approved Chroma Key Copy' if allow_chroma_key_copy else
        'Cut Studio Approved Mask Geometry Copy' if allow_mask_geometry_copy else
        'Cut Studio Approved Edge Crop Copy' if allow_edge_crop_copy else
        'Cut Studio Approved Privacy Mosaic Add Copy' if allow_privacy_mosaic_add_copy else
        'Cut Studio Approved Polygon Mask Add Copy' if allow_polygon_mask_add_copy else
        'Cut Studio Approved Compound Mask Add Copy' if allow_compound_mask_add_copy else
        'Cut Studio Approved Track Alpha Add Copy' if allow_track_alpha_add_copy else
        'Cut Studio Approved Scale Keys Copy' if allow_scale_keys_copy else
        'Cut Studio Approved Native Stabilization Copy' if allow_native_stabilization else
        'Cut Studio Approved Native Mask Track Copy' if allow_native_mask_track else
        'Cut Studio Approved Native Similarity Track Copy' if allow_native_similarity_track else
        'Cut Studio Approved Native Polygon Track Copy' if allow_native_polygon_track else
        'Cut Studio Approved Silent Reverse Copy' if allow_silent_reverse_copy else
        'Cut Studio Approved Rotation Keys Copy' if allow_rotation_keys_copy else
        'Cut Studio Approved Position Bézier Copy' if allow_position_bezier_copy else
        'Cut Studio Approved Highlight Glow Copy' if allow_highlight_glow_copy else
        'Cut Studio Approved Color Controls Copy' if allow_color_controls_copy else
        'Cut Studio Approved Layer Blend Mode Copy' if allow_layer_blend_mode_copy else
        'Cut Studio Approved Image Outline Width Copy' if allow_image_outline_width_copy else
        'Cut Studio Approved Audio Crossfade Copy' if allow_audio_crossfade_copy else
        'Cut Studio Approved Track Rename Copy' if allow_track_rename_copy else
        'Cut Studio Approved Track Lock Copy' if allow_track_lock_copy else
        'Cut Studio Approved Effect Order Copy' if allow_effect_order_copy else
        'Cut Studio Approved Group Brightness Copy' if allow_group_brightness_copy else
        'Cut Studio Approved Group RGB Copy' if allow_group_rgb_copy else
        'Cut Studio Approved RGB Curve Midpoint Copy' if allow_rgb_curve_midpoint_copy else
        'Cut Studio Approved Sharpen Amount Copy' if allow_sharpen_amount_copy else
        'Cut Studio Approved LUT Detach Copy' if allow_lut_detach_copy else
        'Cut Studio Approved Posterize Levels Copy' if allow_posterize_levels_copy else
        'Cut Studio Approved Lens Amount Copy' if allow_lens_amount_copy else
        'Cut Studio Approved Mask Feather Copy' if allow_mask_feather_copy else
        'Cut Studio Approved Sync Ripple Trim Copy' if allow_sync_ripple_copy else
        'Cut Studio Approved Ripple Trim Copy' if allow_ripple_trim_copy else
        'Cut Studio Approved Ripple Delete Copy' if allow_ripple_delete_copy else
        'Cut Studio Approved Media Bin Assignment' if allow_media_bin_assign else
        'Cut Studio Approved PNG Sequence' if allow_png_sequence else
        'Cut Studio Approved PSD Visible Title Copy' if allow_psd_visible_title_copy else
        'Cut Studio Approved PSD Vector Rectangle Import' if allow_psd_vector_rectangle else
        'Cut Studio Approved PSD Raster Layer Import' if allow_psd_raster_layers else
        'Cut Studio Approved Original PSD16 Layer' if allow_psd16_layer else
        'Cut Studio Approved PSB Composite Import' if allow_psb_composite else
        'Cut Studio Approved PSD Composite Import' if allow_psd_composite else
        'Cut Studio Approved PNG Import' if allow_png_import else
        'Cut Studio Approved Migration Acceptance Preflight' if allow_migration_acceptance else
        'Cut Studio Approved Premiere UXP Manifest' if allow_premiere_uxp_manifest else
        'Cut Studio Approved MOGRT Declarations' if allow_mogrt_declarations else
        'Cut Studio Approved PSD Structure' if allow_psd_structure else
        'Cut Studio Approved Photoshop UXP Manifest' if allow_photoshop_uxp_manifest else
        'Cut Studio Approved Visual Preset Batch Check' if allow_visual_preset_batch else
        'Cut Studio Approved Fixed VST3 Extended Copy' if allow_fixed_vst3_extended_copy else
        'Cut Studio Approved Fixed VST3 Parameter Copy' if allow_fixed_vst3_parameter_copy else
        'Cut Studio Approved Fixed VST3 Copy' if allow_fixed_vst3_copy else
        'Cut Studio Fixed Frei0r Video Capability' if allow_frei0r_video_capability else
        'Cut Studio Approved Effect Package Policy Preflight' if allow_effect_package_policy else
        'Cut Studio Approved Effect Package Manifest' if allow_effect_package_manifest else
        'Cut Studio Approved Cube Diagnostics' if allow_cube_diagnostics else
        'Cut Studio Approved GRD Preview' if allow_grd_preview else
        'Cut Studio Approved Audio Plugin Selection' if allow_audio_plugin_selection else
        'Cut Studio Approved Offline Assembly Readiness' if allow_offline_assembly_readiness else
        'Cut Studio Approved Offline Source Readiness' if allow_offline_source_readiness else
        'Cut Studio Approved ATN Posterize' if allow_atn_posterize else
        'Cut Studio Approved ABR Layout' if allow_abr_layout else
        'Cut Studio Approved PAT Layout' if allow_pat_layout else
        'Cut Studio Approved ASE Palette' if allow_ase_palette else
        'Cut Studio Approved Audio Import' if allow_audio_import else
        'Cut Studio Approved VFR Frame Map' if allow_vfr_frame_map else
        'Cut Studio Approved Long Output Plan' if allow_long_output_plan else
        'Cut Studio Approved Source Technical Report' if allow_source_technical else
        'Cut Studio Approved Speed Curve Map' if allow_speed_curve_map else
        'Cut Studio Approved Brush Pressure' if allow_brush_pressure else
        'Cut Studio Approved Bounded Cut Preflight' if allow_bounded_cut_preflight else
        'Cut Studio Approved 4K Output Plan' if allow_4k_plan else
        'Cut Studio Approved Shuttle Plan' if allow_shuttle_plan else
        'Cut Studio Approved Mask Track Report' if allow_mask_track_report else
        'Cut Studio Approved Snap Placement' if allow_snap_placement else
        'Cut Studio Approved Offline AAF Export' if allow_aaf_export else
        'Cut Studio Approved Offline AAF Import' if allow_aaf_import else
        'Cut Studio Approved FCP 7 Relink Import' if allow_fcp7_import else
        'Cut Studio Approved FCP 7 Title/Gain Export' if allow_fcp7_title_gain else
        'Cut Studio Approved FCP 7 Relink Export' if allow_fcp7 else
        'Cut Studio Approved Native Output Preset' if allow_output_preset else
        'Cut Studio Approved Original Only While Proxy Exists' if allow_proxy_original else
        'Cut Studio Approved Proxy Batch' if allow_proxy_batch else
        'Cut Studio Approved Short Proxy' if allow_short_proxy else
        'Cut Studio Approved Preview Recovery' if allow_preview_recovery else
        'Cut Studio Approved Video Import' if allow_video_import else
        'Cut Studio Approved Offline FCPXML' if allow_offline_fcpxml else
        'Cut Studio Approved Private EDL' if allow_edl else
        'Cut Studio Approved Native Package' if allow_package else
        'Cut Studio Approved New Project' if allow_new_project else
        'Cut Studio Approved SDR White Balance Copy' if allow_sdr_white_balance_copy else
        'Cut Studio Approved Title Font Availability' if allow_title_font_availability else
        'Cut Studio Approved Title Font Copy' if allow_title_font_copy else
        'Cut Studio Approved SDR Exposure Copy' if allow_sdr_exposure_copy else
        'Cut Studio Approved SRT Import Copy' if allow_srt_import_copy else
        'Cut Studio Approved Native Visual Preset Import Copy' if allow_native_visual_preset_import_copy else
        'Cut Studio Approved Native Visual Preset' if allow_native_visual_preset else
        'Cut Studio Approved Hidden Layer PSD' if allow_hidden_psd else
        'Cut Studio Approved Three Layer PSD' if allow_three_psd else
        'Cut Studio Approved Still PSD Export' if allow_still_psd_export else
        'Cut Studio Approved SRT Export' if allow_srt_export else
        'Cut Studio Approved Caption Style Copy' if allow_caption_style_copy else
        'Cut Studio Approved Title Motion Recipe Copy' if allow_title_motion_recipe_copy else
        'Cut Studio Approved Linked Raster Source Copy' if allow_linked_raster_source_copy else
        'Cut Studio Approved Vector Rectangle Bounds Copy' if allow_vector_rectangle_bounds_copy else
        'Cut Studio Approved Stamp Clone Copy' if allow_stamp_clone_copy else
        'Cut Studio Approved Brush Dab Add Copy' if allow_brush_dab_add_copy else
        'Cut Studio Approved Brush Dab Remove Copy' if allow_brush_dab_remove_copy else
        'Cut Studio Approved Region Rectangle Fill Copy' if allow_region_rectangle_fill_copy else
        'Cut Studio Approved Solid Fill Color Copy' if allow_solid_fill_color_copy else
        'Cut Studio Approved Title Text Copy' if allow_title_text_copy else
        'Cut Studio Approved Title Spacing Copy' if allow_title_spacing_copy else
        'Cut Studio Approved Title Alignment Copy' if allow_title_alignment_copy else
        'Cut Studio Approved Clip Audio EQ Copy' if allow_clip_audio_eq_copy else
        'Cut Studio Approved Clip Compressor Copy' if allow_clip_compressor_copy else
        'Cut Studio Approved Clip Limiter Copy' if allow_clip_limiter_copy else
        'Cut Studio Approved Clip Noise Reduction Copy' if allow_clip_noise_reduction_copy else
        'Cut Studio Approved Clip Dialogue Cleanup Copy' if allow_clip_dialogue_cleanup_copy else
        'Cut Studio Approved Cross Track Move Copy' if allow_cross_track_copy else
        'Cut Studio Approved Track Order Copy' if allow_track_order_copy else
        'Cut Studio Approved Track Insert Copy' if allow_track_insert_copy else
        'Cut Studio Approved Video Retime Copy' if allow_video_retime_copy else
        'Cut Studio Approved Export Range Marks Copy' if allow_export_marks_copy else
        'Cut Studio Approved AV Assembly Copy' if allow_av_copy else
        'Cut Studio Approved PCM Placement Copy' if allow_pcm_copy else
        'Cut Studio Scoped Native Fractional Clock' if allow_fractional_clock else
        'Cut Studio Scoped Protected Nested Structure' if allow_nested_structure else
        'Cut Studio Approved Native Recovery Copy' if allow_native_recovery_copy else
        'Cut Studio Scoped Apple AU Capability' if allow_apple_au_capability else
        'Cut Studio Scoped Portrait Output Plan' if allow_portrait_output_plan else
        'Cut Studio Scoped Project Effect Review' if allow_project_effect_review else
        'Cut Studio Approved Missing Media Relink Copy' if allow_missing_relink_copy else
        'Cut Studio Approved AV Detach Copy' if allow_av_detach_copy else
        'Cut Studio Approved Three Point Insert Copy' if allow_three_point_insert_copy else
        'Cut Studio Approved Source Insert Copy' if allow_source_insert_copy else
        'Cut Studio Approved Shot Sequence Copy' if allow_shot_copy else
        'Cut Studio Approved Trim History Copy' if allow_trim_history_copy else
        'Cut Studio Approved Split History Copy' if allow_split_history_copy else
        'Cut Studio Approved Split Tail Copy' if allow_split_tail_copy else
        'Cut Studio Approved Mixed Transaction Copy' if allow_mixed_transaction_copy else
        'Cut Studio Approved Property Batch Copy' if allow_property_batch_copy else
        'Cut Studio Approved Reduce Batch Copy' if allow_reduce_batch_copy else
        'Cut Studio Approved Split Copy' if allow_split_copy else
        'Cut Studio Approved Title Color Copy' if allow_title_color_copy else
        'Cut Studio Approved Title Size Copy' if allow_title_size_copy else
        'Cut Studio Approved Audio Fades Copy' if allow_audio_fades_copy else
        'Cut Studio Approved Video Fades Copy' if allow_video_fades_copy else
        'Cut Studio Approved Dissolve Copy' if allow_dissolve_copy else
        'Cut Studio Approved Wipe Copy' if allow_wipe_copy else
        'Cut Studio Approved SpatialTransition Copy' if allow_spatial_transition_copy else
        'Cut Studio Approved Color Dip Copy' if allow_color_dip_copy else
        'Cut Studio Approved Motion Match Copy' if allow_motion_match_copy else
        'Cut Studio Approved Clip Position Copy' if allow_clip_position_copy else
        'Cut Studio Approved Position Keys Copy' if allow_position_keys_copy else
        'Cut Studio Approved Opacity Keys Copy' if allow_opacity_keys_copy else
        'Cut Studio Approved Brightness Keys Copy' if allow_brightness_keys_copy else
        'Cut Studio Approved Position Ease Copy' if allow_position_ease_copy else
        'Cut Studio Approved Motion Split Copy' if allow_motion_split_copy else
        'Cut Studio Approved Clip Rotation Copy' if allow_clip_rotation_copy else
        'Cut Studio Approved Clip Scale Copy' if allow_clip_scale_copy else
        'Cut Studio Approved Clip Brightness Copy' if allow_clip_brightness_copy else
        'Cut Studio Approved Clip Opacity Copy' if allow_clip_opacity_copy else
        'Cut Studio Approved Clip Volume Copy' if allow_clip_volume_copy else
        'Cut Studio Approved Track Mute Copy' if allow_track_mute_copy else
        'Cut Studio Approved Track Solo Copy' if allow_track_solo_copy else
        'Cut Studio Approved Track Gain Copy' if allow_track_gain_copy else
        'Cut Studio Approved Slide Copy' if allow_slide_copy else
        'Cut Studio Approved Roll Copy' if allow_roll_copy else
        'Cut Studio Approved Slip Copy' if allow_slip_copy else
        'Cut Studio Approved Marker Omit Copy' if allow_marker_omit_copy else
        'Cut Studio Approved Marker Move Copy' if allow_marker_move_copy else
        'Cut Studio Approved Marker Copy' if allow_marker_copy else
        'Cut Studio Approved Duplicate Copy' if allow_duplicate_copy else
        'Cut Studio Approved Delete Copy' if allow_delete_copy else
        'Cut Studio Approved Move Copy' if allow_move_copy else
        'Cut Studio Approved Trim Copy' if allow_trim_copy else
        'Cut Studio Approved Render Job' if allow_render_job else
        'Cut Studio Approved Render' if allow_render else
        'Cut Studio Read Only',
        version='1.0',log_level=None,
        instructions='Read approved local Cut Studio project IDs. Tools return only technical timeline metadata, not names, media, or project contents.'
          + (' One explicitly approved empty 720p30 project may be created locally.' if allow_new_project else '')
          + (' One operator-approved split of an exact saved revision can create a new project; it never updates the source.' if allow_split_copy else '')
          + (' One operator-approved same-track duplication can create a new project without changing the source.' if allow_duplicate_copy else '')
          + (' One exact synchronized ripple end shortening may be saved in a private copy only.' if allow_sync_ripple_copy else '')
          + (' One exact same-track ripple end shortening may be saved in a private copy only.' if allow_ripple_trim_copy else '')
          + (' One exact same-track ripple deletion may be saved in a private copy only.' if allow_ripple_delete_copy else '')
          + (' One exact cross-track clip move may be saved to a private copy only.' if allow_cross_track_copy else '')
          + (' One exact empty-track swap may be saved to a private copy only.' if allow_track_order_copy else '')
          + (' One exact empty track may be inserted into a private copy only.' if allow_track_insert_copy else '')
          + (' One exact ordinary video speed or silent freeze may change a private copy only.' if allow_video_retime_copy else '')
          + (' One exact export In/Out mark pair can change a new private project copy only.' if allow_export_marks_copy else '')
          + (' One exact synchronized A/V assembly can publish a new private copy only.' if allow_av_copy else '')
          + (' One exact PCM audio placement may produce a private new project only.' if allow_pcm_copy else '')
          + (' One exact silent shot assembly may produce a private new project only.' if allow_shot_copy else '')
          + (' One exact independent cut/transform/mix transaction can produce a new project copy only.' if allow_mixed_transaction_copy else '')
          + (' One reviewed transform/mix batch can change a new project copy only.' if allow_property_batch_copy else '')
          + (' One reviewed ordered trim/omission batch may be applied to a new project only.' if allow_reduce_batch_copy else '')
          + (' One reviewed title color may change in a new project only; text is never disclosed.' if allow_title_color_copy else '')
          + (' One reviewed title size may change in a new project only; text is never disclosed.' if allow_title_size_copy else '')
          + (' One reviewed audio fade pair may change in a new project only.' if allow_audio_fades_copy else '')
          + (' One reviewed picture fade pair may change in a new project only.' if allow_video_fades_copy else '')
          + (' One reviewed opaque dissolve may change in a new project only.' if allow_dissolve_copy else '')
          + (' One reviewed directional wipe may change in a new project only.' if allow_wipe_copy else '')
          + (' One reviewed push or slide may change in a new project only.' if allow_spatial_transition_copy else '')
          + (' One reviewed dip to black or white may change in a new project only.' if allow_color_dip_copy else '')
          + (' One reviewed motion match may change in a new project only.' if allow_motion_match_copy else '')
          + (' One reviewed paired clip position may change in a new project only.' if allow_clip_position_copy else '')
          + (' One reviewed position endpoint key pair may change in a new project only.' if allow_position_keys_copy else '')
          + (' One reviewed opacity endpoint key pair may change in a new project only.' if allow_opacity_keys_copy else '')
          + (' One reviewed brightness endpoint key pair may change in a new project only.' if allow_brightness_keys_copy else '')
          + (' One reviewed position easing mode may change in a new project only.' if allow_position_ease_copy else '')
          + (' One reviewed animation split may change in a new project only.' if allow_motion_split_copy else '')
          + (' One reviewed clip rotation may change in a new project only.' if allow_clip_rotation_copy else '')
          + (' One reviewed clip uniform scale may change in a new project only.' if allow_clip_scale_copy else '')
          + (' One reviewed clip brightness may change in a new project only.' if allow_clip_brightness_copy else '')
          + (' One reviewed clip opacity may change in a new project only.' if allow_clip_opacity_copy else '')
          + (' One reviewed clip volume may change in a new project only.' if allow_clip_volume_copy else '')
          + (' One exact operator-supplied track label may change in a private copy only.' if allow_track_rename_copy else '')
          + (' One exact native track editor lock may change in a private copy only.' if allow_track_lock_copy else '')
          + (' One reviewed track mute/visibility flag may change in a new project only.' if allow_track_mute_copy else '')
          + (' One reviewed track solo flag may change in a new project only.' if allow_track_solo_copy else '')
          + (' One reviewed track gain may change in a new project only.' if allow_track_gain_copy else '')
          + (' One exact adjacent three-clip slide may be applied to a new project only.' if allow_slide_copy else '')
          + (' One exact adjacent two-clip roll may be applied to a new project only.' if allow_roll_copy else '')
          + (' One approved source-only slip may be applied to a new project only.' if allow_slip_copy else '')
          + (' One reviewed marker may be omitted in a new project only.' if allow_marker_omit_copy else '')
          + (' One exact existing marker can move in a new project only.' if allow_marker_move_copy else '')
          + (' One fixed-label marker can be added in a new project only.' if allow_marker_copy else '')
          + (' One operator-approved clip removal can create a new project without changing the source.' if allow_delete_copy else '')
          + (' One operator-approved same-track move can create a new project without changing the source.' if allow_move_copy else '')
          + (' One operator-approved shortening trim can create a new project; source files and project are untouched.' if allow_trim_copy else '')
          + (' Range render preview checks local metadata only; no jobs, decoding or output.' if allow_range_plan else '')
          + (' One approved short local 720p MP4/WAV, 1080p MP4, ProRes MOV or single PNG job may be started, observed or cancelled before publication.' if allow_render_job else '')
          + (f' This approval fixes MP4 normalization to {store.target} LUFS and {store.true_peak} dBTP; library clients cannot alter that policy.' if allow_render_job and hasattr(store,'true_peak') else '')
          + (' One explicitly approved short synthetic MP4 range can be rendered to a private local directory.' if allow_render else '')
          + (' One explicitly approved synthetic source frame can be returned as a small image via the local stdio host.' if allow_thumbnail else ''))
    safety=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False)

    if allow_fixed_vst3_extended_copy:
        from mcp_fixed_vst3_extended_copy import ApprovedFixedVst3ExtendedCopyStore
        if not isinstance(store,ApprovedFixedVst3ExtendedCopyStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_fixed_vst3_extended_copy(source_id:FixedVst3AssetId,step_index:FixedVst3Step,previous_id:FixedVst3AssetId|None)->ApprovedFixedVst3ExtendedCopyReceipt:
            """One separately approved bounded retained-stage app-owned gain copy, 1–192000 frames except 24000; no generic host."""
            try:return store.apply(source_id,step_index,previous_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None
        return server

    if allow_fixed_vst3_parameter_copy:
        from mcp_fixed_vst3_parameter_copy import ApprovedFixedVst3ParameterCopyStore
        if not isinstance(store,ApprovedFixedVst3ParameterCopyStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_fixed_vst3_parameter_copy(source_id:FixedVst3AssetId,step_index:FixedVst3Step,previous_id:FixedVst3AssetId|None)->ApprovedFixedVst3ParameterCopyReceipt:
            """Create one approved PCM24 copy using the exact pre-approved discrete step and isolated app-owned VST3 queue; optional exact previous replay."""
            try:return store.apply(source_id,step_index,previous_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None
        return server

    if allow_fixed_vst3_copy:
        from mcp_fixed_vst3_copy import ApprovedFixedVst3CopyStore
        if not isinstance(store,ApprovedFixedVst3CopyStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_fixed_vst3_copy(source_id:FixedVst3AssetId,previous_id:FixedVst3AssetId|None)->ApprovedFixedVst3CopyReceipt:
            """Create one exact approved synthetic PCM24 copy from fixed certified isolated VST3 gain; optional exact previous recipe replay."""
            try:return store.apply(source_id,previous_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None
        return server

    if allow_audio_plugin_selection:
        from mcp_approved_audio_plugin_selection import ApprovedAudioPluginSelectionStore
        if not isinstance(store,ApprovedAudioPluginSelectionStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def get_approved_audio_plugin_selection(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')])->ApprovedAudioPluginSelection:
            """Read only one private staged, exact prior-pinned package inventory; never load a plug-in."""
            try:return store.assess(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None
        return server

    if allow_offline_assembly_readiness:
        from mcp_approved_offline_assembly import ApprovedOfflineAssemblyStore
        if not isinstance(store,ApprovedOfflineAssemblyStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def get_approved_offline_assembly_readiness(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')])->ApprovedOfflineAssemblyReadiness:
            """Verify one private owner-pinned assembled package inventory and prior static receipt; never execute or disclose contents."""
            try:return store.get_approved_offline_assembly_readiness(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None
        return server

    @server.tool(annotations=safety)
    def list_projects(limit:ListLimit=10,after_project_id:ProjectId|None=None)->ProjectPage:
        """List a bounded page of saved projects in lexical project-ID order. No titles or files."""
        try:return store.list_projects(limit,after_project_id)
        except ReadFault as exc:raise ToolError(str(exc)) from None

    @server.tool(annotations=safety)
    def get_timeline(project_id:ProjectId,start_frame:Frame=0,end_frame_exclusive:Frame|None=None,
                     limit:ClipLimit=50,offset:ClipOffset=0,expected_revision:Revision|None=None)->Timeline:
        """Read saved tracks and time windows. Frames are zero-based and ranges are [start, end)."""
        try:return store.get_timeline(project_id,start_frame,end_frame_exclusive,limit,offset,expected_revision)
        except ReadFault as exc:raise ToolError(str(exc)) from None

    @server.tool(annotations=safety)
    def get_caption_export_diagnostics(project_id:ProjectId,start_frame:Frame,end_frame_exclusive:Frame,
                                       expected_revision:Revision)->CaptionDiagnostics:
        """Summarize saved caption timing and SRT warnings without returning captions or exporting."""
        try:return store.get_caption_export_diagnostics(project_id,start_frame,end_frame_exclusive,expected_revision)
        except ReadFault as exc:raise ToolError(str(exc)) from None

    @server.tool(annotations=safety)
    def get_track_gaps(project_id:ProjectId,track_id:ProjectId,start_frame:Frame,end_frame_exclusive:Frame,
                       min_gap_frames:PositiveFrame,expected_revision:Revision)->TrackGaps:
        """Find empty saved ranges on one track; no edit authorization, media reads, or writes."""
        try:return store.get_track_gaps(project_id,track_id,start_frame,end_frame_exclusive,min_gap_frames,expected_revision)
        except ReadFault as exc:raise ToolError(str(exc)) from None

    @server.tool(annotations=safety)
    def get_track_states(project_id:ProjectId,expected_revision:Revision)->TrackStates:
        """Read saved track controls and effective audio/visual gates at an exact revision. No media or writes."""
        try:return store.get_track_states(project_id,expected_revision)
        except ReadFault as exc:raise ToolError(str(exc)) from None

    @server.tool(annotations=safety)
    def get_timeline_guides(project_id:ProjectId,expected_revision:Revision)->TimelineGuides:
        """Read saved marker positions and export In/Out at an exact revision. No labels, media or writes."""
        try:return store.get_timeline_guides(project_id,expected_revision)
        except ReadFault as exc:raise ToolError(str(exc)) from None

    @server.tool(annotations=safety)
    def get_clip_details(project_id:ProjectId,clip_id:ProjectId,expected_revision:Revision)->ClipDetails:
        """Read one saved clip, track flags and neighboring boundaries at an exact revision. No media is opened."""
        try:return store.get_clip_details(project_id,clip_id,expected_revision)
        except ReadFault as exc:raise ToolError(str(exc)) from None

    @server.tool(annotations=safety)
    def preview_split(project_id:ProjectId,clip_id:ProjectId,at_frame:Frame,
                      expected_revision:Revision)->SplitPreview:
        """Preview a guarded split of saved local media. Does not write or apply an edit."""
        try:result=store.preview_split(project_id,clip_id,at_frame,expected_revision)
        except ReadFault as exc:raise ToolError(str(exc)) from None
        if not result['ok']:
            error=result['error']  # Fixed, non-sensitive planner contract.
            raise ToolError(error['code']+': '+error['message'])
        return result

    @server.tool(annotations=safety)
    def preview_trim(project_id:ProjectId,clip_id:ProjectId,start_frame:Frame,
                     end_frame_exclusive:Frame,expected_revision:Revision)->TrimPreview:
        """Preview a shortening single-clip non-ripple trim in integer timeline frames; no writes."""
        try:result=store.preview_trim(project_id,clip_id,start_frame,end_frame_exclusive,expected_revision)
        except ReadFault as exc:raise ToolError(str(exc)) from None
        if not result['ok']:raise ToolError(result['error']['code'])
        return result

    @server.tool(annotations=safety)
    def preview_move_clip(project_id:ProjectId,clip_id:ProjectId,target_start_frame:Frame,
                          expected_revision:Revision)->MoveClipPreview:
        """Preview a same-track move that cannot overlap other clips. No edits, media opens, cross-track moves or writes."""
        try:result=store.preview_move_clip(project_id,clip_id,target_start_frame,expected_revision)
        except ReadFault as exc:raise ToolError(str(exc)) from None
        if not result['ok']:raise ToolError(result['error']['code'])
        return result

    @server.tool(annotations=safety)
    def preview_duplicate_clip(project_id:ProjectId,clip_id:ProjectId,target_start_frame:Frame,
                               expected_revision:Revision)->DuplicateClipPreview:
        """Preview a collision-free same-track clip copy. No overwrite, ID allocation, edits, or media opens."""
        try:result=store.preview_duplicate_clip(project_id,clip_id,target_start_frame,expected_revision)
        except ReadFault as exc:raise ToolError(str(exc)) from None
        if not result['ok']:raise ToolError(result['error']['code'])
        return result

    @server.tool(annotations=safety)
    def preview_duplicate_clip_batch(project_id:ProjectId,copies:DuplicateClipBatchSteps,
                                     expected_revision:Revision)->DuplicateClipBatchPreview:
        """Preview 1–8 noncolliding same-track copies at an exact revision. No edits, IDs or media opens."""
        try:return store.preview_duplicate_clip_batch(project_id,copies,expected_revision)
        except ReadFault as exc:raise ToolError(str(exc)) from None

    @server.tool(annotations=safety)
    def preview_delete_clip(project_id:ProjectId,clip_id:ProjectId,expected_revision:Revision)->DeleteClipPreview:
        """Preview removing one saved clip instance without shifting peers. Never removes clips, files or media."""
        try:result=store.preview_delete_clip(project_id,clip_id,expected_revision)
        except ReadFault as exc:raise ToolError(str(exc)) from None
        if not result['ok']:raise ToolError(result['error']['code'])
        return result

    @server.tool(annotations=safety)
    def preview_split_batch(project_id:ProjectId,splits:SplitSteps,
                            expected_revision:Revision)->SplitBatchPreview:
        """Validate one split per clip for 1–8 distinct saved clips at one exact revision. No edits, media opens, or partial plans."""
        try:return store.preview_split_batch(project_id,splits,expected_revision)
        except ReadFault as exc:raise ToolError(str(exc)) from None

    @server.tool(annotations=safety)
    def preview_trim_batch(project_id:ProjectId,trims:TrimSteps,expected_revision:Revision)->TrimBatchPreview:
        """Validate 1–8 distinct shortening trims on one saved snapshot. No writes, media opens or partial plans."""
        try:return store.preview_trim_batch(project_id,trims,expected_revision)
        except ReadFault as exc:raise ToolError(str(exc)) from None

    @server.tool(annotations=safety)
    def preview_reduce_edit_batch(project_id:ProjectId,edits:ReduceSteps,expected_revision:Revision)->ReduceBatchPreview:
        """Preview 1–8 independent shorten/remove edits on one revision. Never applies or chains operations."""
        try:return store.preview_reduce_edit_batch(project_id,edits,expected_revision)
        except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_capability_report:
        @server.tool(annotations=safety)
        def get_local_mcp_capabilities()->CapabilityReport:
            """Describe the implemented local MCP modes and gaps. No project reads or permissions."""
            return capability_report()

        @server.tool(annotations=safety)
        def list_feature_mcp_routes()->FeatureRoutingList:
            """List public 1.0 feature IDs and bounded/unlinked routing coverage. No permission or live project reads."""
            return feature_index()

        @server.tool(annotations=safety)
        def get_feature_mcp_route(feature_id:Annotated[str,Field(strict=True,pattern=r'^[A-Z]{2,3}-[0-9]{2}$')])->FeatureRoutingResult:
            """Resolve one exact 1.0 feature ID to registered local modes and ordered startup approval fields. Never executes or approves."""
            try:return feature_route(feature_id,startup_mode_arguments())
            except ValueError as exc:raise ToolError(str(exc)) from None

    if allow_shortcut_route:
        @server.tool(annotations=safety)
        def preview_native_shortcut_route(event:KeyEvent,context:KeyContext)->ShortcutRouteResult:
            """Predict the native global keydown route for default bindings and explicitly declared focus; never execute or read live settings."""
            try:return preview_native_route(event,context)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_dirty_guard:
        @server.tool(annotations=safety)
        def preview_native_dirty_guard(events:DirtyEvents)->DirtyGuardResult:
            """Project the event-latched native unsaved-change guard from a clean synthetic state; no live reads or changes."""
            try:return preview_dirty_guard(events)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_shortcut_profile:
        @server.tool(annotations=safety)
        def inspect_native_shortcut_profile(language:CommandLanguage,query:CommandQuery,profile:ProfileInput,
                                            action:ShortcutAction,proposed_key:ProposedKey,has_modifiers:ExactBoolean)->ShortcutResult:
            """Search fixed bilingual shortcut rows and validate one proposed binding against an explicit profile. No live settings or command execution."""
            try:return inspect_shortcut_profile(language,query,profile,action,proposed_key,has_modifiers)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_locale_catalog:
        @server.tool(annotations=safety)
        def get_native_locale(language:LocaleLanguage)->LocaleCatalog:
            """Inspect shipped Korean/English UI locale and stable labels; no live browser preference reads or writes."""
            try:return native_locale(language)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_effect_browser:
        @server.tool(annotations=safety)
        def search_native_effects(language:CommandLanguage,query:CommandQuery,declared_favorites:EffectFavorites,
                                  favorites_only:ExactBoolean)->EffectBrowserResult:
            """Search fixed built-in effect panel labels and aliases with supplied favorites, not actual editor settings; no action execution."""
            try:return native_effect_search(language,query,declared_favorites,favorites_only)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_workspace_topology:
        @server.tool(annotations=safety)
        def inspect_native_workspace_topology(preset:WorkspacePreset,custom:WorkspacePreferences|None,
              viewport_width:WorkspaceGeometry,viewport_height:WorkspaceGeometry,deck_width:WorkspaceGeometry,
              workspace_height:WorkspaceGeometry,language:TopologyLanguage)->Topology:
            """Return fixed native workspace panel roles, DOM/visual rows and splitter exposure from explicit geometry; no live state."""
            try:return inspect_workspace_topology(preset=preset,custom=custom,viewport_width=viewport_width,viewport_height=viewport_height,
                deck_width=deck_width,workspace_height=workspace_height,language=language)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_workspace_plan:
        @server.tool(annotations=safety)
        def plan_native_workspace(preset:WorkspacePreset,custom:WorkspacePreferences|None,
                                  viewport_width:WorkspaceGeometry,viewport_height:WorkspaceGeometry,
                                  deck_width:WorkspaceGeometry,workspace_height:WorkspaceGeometry)->WorkspacePlan:
            """Calculate read-only layout overrides for declared preset and geometry; no live layout or settings access."""
            try:return workspace_plan(preset=preset,custom=custom,viewport_width=viewport_width,
                                      viewport_height=viewport_height,deck_width=deck_width,workspace_height=workspace_height)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_workspace_resize:
        @server.tool(annotations=safety)
        def inspect_native_workspace_resize(viewport_width:WorkspaceDimension,viewport_height:WorkspaceDimension,deck_width:WorkspaceDimension,
             workspace_height:WorkspaceDimension,preset:WorkspaceResizePreset,panel:WorkspacePanel,delta:WorkspaceDelta)->ResizeResult:
            """Project one drag on a freshly selected built-in preset using explicit integer viewport/content sizes; no local settings or live editor access."""
            try:return inspect_workspace_resize(viewport_width,viewport_height,deck_width,workspace_height,preset,panel,delta)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_command_catalog:
        @server.tool(annotations=safety)
        def search_native_commands(language:CommandLanguage,query:CommandQuery,available_controls:CommandControls,
                                   include_effects:ExactBoolean)->CommandSearchResult:
            """Search fixed native commands/effect labels using caller-declared availability; no project or live editor state, no action execution."""
            try:return native_command_search(language,query,available_controls,include_effects)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_transition_catalog:
        @server.tool(annotations=safety)
        def list_native_transitions()->TransitionCatalog:
            """List native transition types, bilingual labels, and constraints, without project or media reads."""
            return transition_catalog()

    if allow_track_solo_preview or allow_track_solo_copy:
        @server.tool(annotations=safety)
        def preview_track_solo(project_id:ProjectId,track_id:ProjectId,audio_solo:ExactBoolean,
                               expected_revision:Revision)->TrackSoloPreview:
            """Preview one exact saved track's solo boolean, not playback or meter state."""
            try:return store.preview_track_solo(project_id,track_id,audio_solo,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_track_solo_copy:
        from mcp_split_copy_store import ApprovedTrackSoloCopyStore
        if not isinstance(store,ApprovedTrackSoloCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_track_solo_copy(project_id:ProjectId,track_id:ProjectId,audio_solo:ExactBoolean,
                                           expected_revision:Revision)->TrackSoloCopy:
            """Set one reviewed solo boolean in a new native project only; never touch media."""
            try:return store.apply_approved_track_solo_copy(project_id,track_id,audio_solo,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_clip_volume_preview or allow_clip_volume_copy:
        @server.tool(annotations=safety)
        def preview_clip_volume(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                volume_percent:VolumePercent,expected_revision:Revision)->ClipVolumePreview:
            """Preview one exact saved clip's stored volume value without analysing audio."""
            try:return store.preview_clip_volume(project_id,clip_id,track_id,volume_percent,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_clip_volume_copy:
        from mcp_split_copy_store import ApprovedClipVolumeCopyStore
        if not isinstance(store,ApprovedClipVolumeCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_clip_volume_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            volume_percent:VolumePercent,expected_revision:Revision)->ClipVolumeCopy:
            """Set one reviewed volume value in a new native project only; never touch media."""
            try:return store.apply_approved_clip_volume_copy(project_id,clip_id,track_id,volume_percent,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_clip_opacity_preview or allow_clip_opacity_copy:
        @server.tool(annotations=safety)
        def preview_clip_opacity(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                opacity_percent:OpacityPercent,expected_revision:Revision)->ClipOpacityPreview:
            """Preview one exact saved clip's stored opacity value without compositing frames."""
            try:return store.preview_clip_opacity(project_id,clip_id,track_id,opacity_percent,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_clip_opacity_copy:
        from mcp_split_copy_store import ApprovedClipOpacityCopyStore
        if not isinstance(store,ApprovedClipOpacityCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_clip_opacity_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            opacity_percent:OpacityPercent,expected_revision:Revision)->ClipOpacityCopy:
            """Set one reviewed opacity value in a new native project only; never touch media."""
            try:return store.apply_approved_clip_opacity_copy(project_id,clip_id,track_id,opacity_percent,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_clip_brightness_preview or allow_clip_brightness_copy:
        @server.tool(annotations=safety)
        def preview_clip_brightness(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                brightness_percent:BrightnessPercent,expected_revision:Revision)->ClipBrightnessPreview:
            """Preview one exact saved clip's stored brightness value without processing frames."""
            try:return store.preview_clip_brightness(project_id,clip_id,track_id,brightness_percent,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_clip_brightness_copy:
        from mcp_split_copy_store import ApprovedClipBrightnessCopyStore
        if not isinstance(store,ApprovedClipBrightnessCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_clip_brightness_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            brightness_percent:BrightnessPercent,expected_revision:Revision)->ClipBrightnessCopy:
            """Set one reviewed brightness value in a new native project only; never touch media."""
            try:return store.apply_approved_clip_brightness_copy(project_id,clip_id,track_id,brightness_percent,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_clip_scale_preview or allow_clip_scale_copy:
        @server.tool(annotations=safety)
        def preview_clip_scale(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                scale_percent:ScalePercent,expected_revision:Revision)->ClipScalePreview:
            """Preview one exact saved clip's stored uniform scale value without processing frames."""
            try:return store.preview_clip_scale(project_id,clip_id,track_id,scale_percent,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_clip_scale_copy:
        from mcp_split_copy_store import ApprovedClipScaleCopyStore
        if not isinstance(store,ApprovedClipScaleCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_clip_scale_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            scale_percent:ScalePercent,expected_revision:Revision)->ClipScaleCopy:
            """Set one reviewed uniform scale value in a new native project only; never touch media."""
            try:return store.apply_approved_clip_scale_copy(project_id,clip_id,track_id,scale_percent,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_title_size_preview or allow_title_size_copy:
        @server.tool(annotations=safety)
        def preview_title_size(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                               font_size_px:TitleSizePx,expected_revision:Revision)->TitleSizePreview:
            """Preview a saved ordinary title's exact native pixel size; no text or media reads in the response."""
            try:return store.preview_title_size(project_id,clip_id,track_id,font_size_px,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_title_size_copy:
        from mcp_split_copy_store import ApprovedTitleSizeCopyStore
        if not isinstance(store,ApprovedTitleSizeCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_title_size_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                           font_size_px:TitleSizePx,expected_revision:Revision)->TitleSizeCopy:
            """Set one reviewed ordinary title size in a new native copy, without exposing or changing text."""
            try:return store.apply_approved_title_size_copy(project_id,clip_id,track_id,font_size_px,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_sync_ripple_preview or allow_sync_ripple_copy:
        from mcp_sync_ripple import SyncRippleTrimStore
        if not isinstance(store,SyncRippleTrimStore):raise TypeError('Explicit sync ripple preview opt-in required')

        @server.tool(annotations=safety)
        def preview_sync_ripple_trim(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                     end_frame_exclusive:Frame,sync_track_ids:SyncRippleTrackIds,
                                     expected_revision:Revision)->SyncRippleTrimPreview:
            """Preview a right-edge trim and shifts on explicitly opted-in native peer tracks."""
            try:return store.preview_sync_ripple_trim(project_id,clip_id,track_id,end_frame_exclusive,sync_track_ids,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_sync_ripple_copy:
        from mcp_sync_ripple import ApprovedSyncRippleTrimStore
        if not isinstance(store,ApprovedSyncRippleTrimStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_sync_ripple_trim_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                                 end_frame_exclusive:Frame,sync_track_ids:SyncRippleTrackIds,
                                                 expected_revision:Revision)->SyncRippleTrimCopy:
            """Save one exact synchronized right-edge trim to a distinct private project."""
            try:return store.apply_approved_sync_ripple_trim_copy(project_id,clip_id,track_id,end_frame_exclusive,sync_track_ids,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_ripple_trim_preview or allow_ripple_trim_copy:
        from mcp_ripple_trim import RippleTrimStore
        if not isinstance(store,RippleTrimStore):raise TypeError('Explicit ripple trim preview opt-in required')

        @server.tool(annotations=safety)
        def preview_ripple_trim(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                end_frame_exclusive:Frame,expected_revision:Revision)->RippleTrimPreview:
            """Preview exact end-only shortening and same-track ripple offsets."""
            try:return store.preview_ripple_trim(project_id,clip_id,track_id,end_frame_exclusive,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_ripple_trim_copy:
        from mcp_ripple_trim import ApprovedRippleTrimStore
        if not isinstance(store,ApprovedRippleTrimStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_ripple_trim_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            end_frame_exclusive:Frame,expected_revision:Revision)->RippleTrimCopy:
            """Copy the saved project with one shortened right edge and same-track shifts."""
            try:return store.apply_approved_ripple_trim_copy(project_id,clip_id,track_id,end_frame_exclusive,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_ripple_delete_preview or allow_ripple_delete_copy:
        from mcp_ripple_delete import RippleDeleteStore
        if not isinstance(store,RippleDeleteStore):raise TypeError('Explicit ripple delete preview opt-in required')

        @server.tool(annotations=safety)
        def preview_ripple_delete(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                  expected_revision:Revision)->RippleDeletePreview:
            """Preview bounded one-track ripple deletion without modifying the project."""
            try:return store.preview_ripple_delete(project_id,clip_id,track_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_ripple_delete_copy:
        from mcp_ripple_delete import ApprovedRippleDeleteStore
        if not isinstance(store,ApprovedRippleDeleteStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_ripple_delete_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                              expected_revision:Revision)->RippleDeleteCopy:
            """Copy the saved project with one clip omitted and its downstream same-track clips shifted."""
            try:return store.apply_approved_ripple_delete_copy(project_id,clip_id,track_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_cross_track_preview or allow_cross_track_copy:
        from mcp_cross_track_move import CrossTrackMoveStore
        if not isinstance(store,CrossTrackMoveStore):raise TypeError('Explicit cross-track preview opt-in required')

        @server.tool(annotations=safety)
        def preview_cross_track_move(project_id:ProjectId,clip_id:ProjectId,source_track_id:ProjectId,
                                     target_track_id:ProjectId,target_start_frame:Frame,expected_revision:Revision)->CrossTrackMovePreview:
            """Preview a non-ripple plain A/V clip move between compatible saved tracks."""
            try:return store.preview_cross_track_move(project_id,clip_id,source_track_id,target_track_id,target_start_frame,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_cross_track_copy:
        from mcp_cross_track_move import ApprovedCrossTrackMoveStore
        if not isinstance(store,ApprovedCrossTrackMoveStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_cross_track_move_copy(project_id:ProjectId,clip_id:ProjectId,source_track_id:ProjectId,
                                                 target_track_id:ProjectId,target_start_frame:Frame,expected_revision:Revision)->CrossTrackMoveCopy:
            """Move one exact approved clip to its given track/frame in a private project copy."""
            try:return store.apply_approved_cross_track_move_copy(project_id,clip_id,source_track_id,target_track_id,target_start_frame,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_track_order_preview or allow_track_order_copy:
        from mcp_track_order import TrackOrderStore
        if not isinstance(store,TrackOrderStore):raise TypeError('Explicit track order opt-in required')

        @server.tool(annotations=safety)
        def preview_track_order(project_id:ProjectId,track_id:ProjectId,neighbor_id:ProjectId,
                                direction:TrackOrderDirection,expected_revision:Revision)->TrackOrderPreview:
            """Preview swapping one empty track with its exact same-kind native UI neighbor."""
            try:return store.preview_track_order(project_id,track_id,neighbor_id,direction,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_track_order_copy:
        from mcp_track_order import ApprovedTrackOrderStore
        if not isinstance(store,ApprovedTrackOrderStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_track_order_copy(project_id:ProjectId,track_id:ProjectId,neighbor_id:ProjectId,
                                            direction:TrackOrderDirection,expected_revision:Revision)->TrackOrderCopy:
            """Apply one operator-approved empty-track swap to a separate private project."""
            try:return store.apply_approved_track_order_copy(project_id,track_id,neighbor_id,direction,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_media_bin_assign:
        from mcp_media_bin_assign import ApprovedMediaBinAssignStore
        if not isinstance(store,ApprovedMediaBinAssignStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_media_bin_assign_copy(project_id:ProjectId,asset_id:ProjectId,folder_id:ProjectId,
                                                 expected_revision:Revision)->MediaBinAssignReceipt:
            """Move one exact saved asset into one existing folder in a private copy, without reading media."""
            try:return store.apply_approved_media_bin_assign_copy(project_id,asset_id,folder_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_png_sequence:
        from mcp_approved_png_sequence import ApprovedPngSequenceStore
        if not isinstance(store,ApprovedPngSequenceStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_png_sequence(approval_id: Annotated[str,Field(pattern=r'^[0-9a-f]{32}$',strict=True)])->ApprovedPngSequenceReceipt:
            """Register one exact operator-staged native numbered PNG sequence without returning media."""
            try:return store.apply_approved_png_sequence(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_psd_visible_title_copy:
        from mcp_approved_psd_visible_title_copy import ApprovedPSDVisibleTitleCopyStore
        if not isinstance(store,ApprovedPSDVisibleTitleCopyStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_psd_visible_title_copy(approval_id: Annotated[str,Field(pattern=r'^[0-9a-f]{32}$',strict=True)])->ApprovedPsdVisibleTitleCopyReceipt:
            """Create a private new project with verified visible synthetic PSD raster and hidden editable native title copy; original typography not carried over."""
            try:return store.apply(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_psd_vector_rectangle:
        from mcp_approved_psd_vector_rectangle import ApprovedPSDVectorRectangleStore
        if not isinstance(store,ApprovedPSDVectorRectangleStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_psd_vector_rectangle(approval_id: Annotated[str,Field(pattern=r'^[0-9a-f]{32}$',strict=True)])->ApprovedPsdVectorRectangleReceipt:
            """Import one exact staged safe PSD vector rectangle as a new private editable masked image project."""
            try:return store.apply(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_psd_raster_layers:
        from mcp_approved_psd_raster_layers import ApprovedPsdRasterLayersStore
        if not isinstance(store,ApprovedPsdRasterLayersStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def import_approved_psd_pixel_layers(approval_id: Annotated[str,Field(pattern=r'^[0-9a-f]{32}$',strict=True)])->ApprovedPsdRasterLayersReceipt:
            """Open one exact staged plain RGB8 PSD as a private editable native layer project."""
            try:return store.apply(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_psd16_layer:
        from mcp_approved_psd16_layer import ApprovedPsd16LayerStore
        if not isinstance(store,ApprovedPsd16LayerStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def export_approved_psd16_source_layer(approval_id: Annotated[str,Field(pattern=r'^[0-9a-f]{32}$',strict=True)])->ApprovedPsd16LayerReceipt:
            """Write one original profile-tagged RGBA16 raster from an exact approved PSD layer."""
            try:return store.apply(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_psb_composite:
        from mcp_approved_psb_composite import ApprovedPsbCompositeStore
        if not isinstance(store,ApprovedPsbCompositeStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def import_approved_psb_composite(approval_id: Annotated[str,Field(pattern=r'^[0-9a-f]{32}$',strict=True)])->ApprovedPngImportReceipt:
            """Decode one approved small raw or RLE PSB composite into a private PNG asset."""
            try:return store.apply(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_psd_composite:
        from mcp_approved_psd_composite import ApprovedPsdCompositeStore
        if not isinstance(store,ApprovedPsdCompositeStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def import_approved_psd_composite(approval_id: Annotated[str,Field(pattern=r'^[0-9a-f]{32}$',strict=True)])->ApprovedPngImportReceipt:
            """Decode one approved simple PSD composite into a new private registered PNG."""
            try:return store.apply(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_png_import:
        from mcp_approved_png_import import ApprovedPngImportStore
        if not isinstance(store,ApprovedPngImportStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_png_import(approval_id: Annotated[str,Field(pattern=r'^[0-9a-f]{32}$',strict=True)])->ApprovedPngImportReceipt:
            """Register one explicit operator-staged translucent PNG without returning contents."""
            try:return store.apply_approved_png_import(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_migration_acceptance:
        from mcp_migration_acceptance import ApprovedMigrationAcceptanceStore
        if not isinstance(store,ApprovedMigrationAcceptanceStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def get_approved_migration_acceptance_preflight(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')])->ApprovedMigrationAcceptance:
            """Compare approved operator requirements, native EDL or silent same-rate FCPXML omission flags and two saved snapshots; never accept a migration or open media."""
            try:return store.get_approved_migration_acceptance_preflight(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_project_migration_summary:
        from mcp_approved_project_migration import ApprovedProjectMigrationStore
        if not isinstance(store,ApprovedProjectMigrationStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def get_approved_project_migration_summary(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')])->ApprovedProjectMigrationSummary:
            """Native count-only migration review for an exact staged old asset-free title snapshot; never creates a copy."""
            try:return store.get_approved_project_migration_summary(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_premiere_uxp_manifest:
        from mcp_premiere_uxp_manifest import ApprovedPremiereUXPManifestStore
        if not isinstance(store,ApprovedPremiereUXPManifestStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def get_approved_premiere_uxp_manifest(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')])->PremiereUXPManifestAssessment:
            """Inspect one exact staged Premiere v5 manifest declaration without granting permissions or running UXP."""
            try:return store.get_approved_premiere_uxp_manifest(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_mogrt_declarations:
        from mcp_mogrt_declarations import ApprovedMogrtDeclarationStore
        if not isinstance(store,ApprovedMogrtDeclarationStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def get_approved_mogrt_declarations(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')])->MogrtDeclarationAssessment:
            """Inspect one approved tiny MOGRT definition; return native plain-title and swatch eligibility counts, never text or code."""
            try:return store.get_approved_mogrt_declarations(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_psd_structure:
        from mcp_psd_structure import ApprovedPsdStructureStore
        if not isinstance(store,ApprovedPsdStructureStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def get_approved_psd_structure(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')])->PsdStructureAssessment:
            """Inspect exact staged tiny PSD layer-header structure; no names, text, linked media, or project changes."""
            try:return store.get_approved_psd_structure(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_photoshop_uxp_manifest:
        from mcp_photoshop_uxp_manifest import ApprovedPhotoshopUXPManifestStore
        if not isinstance(store,ApprovedPhotoshopUXPManifestStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def get_approved_photoshop_uxp_manifest(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')])->PhotoshopUXPManifestAssessment:
            """Inspect one exact staged Photoshop v4/v5 manifest declaration without granting permissions or running UXP."""
            try:return store.get_approved_photoshop_uxp_manifest(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_visual_preset_batch:
        from mcp_visual_preset_batch import ApprovedVisualPresetBatchStore
        if not isinstance(store,ApprovedVisualPresetBatchStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def get_approved_visual_preset_batch(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')])->ApprovedVisualPresetBatch:
            """Validate one exact staged native visual preset batch in file order, without library reads or project writes."""
            try:return store.get_approved_visual_preset_batch(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_strict_frei0r_video_copy:
        from mcp_approved_frei0r_video_copy import ApprovedFrei0rVideoCopyStore
        if not isinstance(store,ApprovedFrei0rVideoCopyStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_strict_frei0r_video_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                expected_revision:Revision)->ApprovedFrei0rVideoCopyReceipt:
            """Apply only the pinned Invert0r effect to an exact short approved copy with persistent strict policy and source guard."""
            try:return store.apply(project_id,clip_id,track_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_frei0r_video_capability:
        from frei0r_capability import report

        @server.tool(annotations=safety)
        def get_frei0r_video_capability(effect_id:Literal['frei0r-invert0r'])->Frei0rVideoCapability:
            """Inspect the one fixed video-effect registration and this process's policy; does not run the worker."""
            if effect_id!='frei0r-invert0r':raise ToolError('INVALID_FREI0R_CAPABILITY_ARGUMENTS')
            return report()

    if allow_effect_package_policy:
        from mcp_effect_package_policy import ApprovedEffectPackagePolicyStore
        if not isinstance(store,ApprovedEffectPackagePolicyStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def get_approved_effect_package_policy(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')])->NativeEffectPackagePolicy:
            """Inspect exact staged native data-only effect recipe permissions or code declarations."""
            try:return store.get_approved_effect_package_policy(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_effect_package_manifest:
        from mcp_effect_package_manifest import ApprovedEffectPackageManifestStore
        if not isinstance(store,ApprovedEffectPackageManifestStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def get_approved_effect_package_manifest(package_id:NativeEffectPackageId,
                                                 expected_revision:NativeNestedRevision)->ApprovedEffectPackageManifest:
            """Inspect one exact installed allowlisted native manifest; no installation or execution."""
            try:return store.get_approved_effect_package_manifest(package_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_cube_diagnostics:
        from mcp_cube_diagnostics import ApprovedCubeDiagnosticsStore
        if not isinstance(store,ApprovedCubeDiagnosticsStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def get_approved_cube_diagnostics(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')],
                                          red:CubeChannel,green:CubeChannel,blue:CubeChannel)->ApprovedCubeDiagnostics:
            """Read one native normalized staged small 3D cube and give one trilinear RGB8 sample without registering it."""
            try:return store.get_approved_cube_diagnostics(approval_id,red,green,blue)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_grd_preview:
        from mcp_grd_preview import ApprovedGRDPreviewStore
        if not isinstance(store,ApprovedGRDPreviewStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def get_approved_grd_preview(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')],
                                     width:GRDSide,height:GRDSide,angle:GRDAngle,
                                     opacity_percent:GRDOpacity)->ApprovedGRDPreview:
            """Inspect exact staged linear GRD endpoints and native application geometry without registering a layer."""
            try:return store.get_approved_grd_preview(approval_id,width,height,angle,opacity_percent)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_offline_source_readiness:
        from mcp_approved_offline_source import ApprovedOfflineSourceStore
        if not isinstance(store,ApprovedOfflineSourceStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def get_approved_offline_source_readiness(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')])->ApprovedOfflineSourceReadiness:
            """Check one approved native v2 source ZIP against current committed source; never install, launch or disclose contents."""
            try:return store.get_approved_offline_source_readiness(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_premiere_native_timing:
        from mcp_approved_premiere_timing import ApprovedPremiereTimingStore
        if not isinstance(store,ApprovedPremiereTimingStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def get_approved_premiere_native_timing(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')])->ApprovedPremiereNativeTiming:
            """Read declared unit-duration A/V timing and anonymous unresolved media references in one exact staged .prproj. No host, media, source offset, or native import proof."""
            try:return store.get_approved_premiere_native_timing(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_premiere_native_inventory:
        from mcp_approved_premiere_native import ApprovedPremiereNativeStore
        if not isinstance(store,ApprovedPremiereNativeStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def get_approved_premiere_native_inventory(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')])->ApprovedPremiereNativeInventory:
            """Count ordinary declared A/V membership in one exact staged .prproj. No media, paths, timing, import or host proof."""
            try:return store.get_approved_premiere_native_inventory(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_premiere_xml_comparison:
        from mcp_approved_premiere_xml import ApprovedPremiereXmlStore
        if not isinstance(store,ApprovedPremiereXmlStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def get_approved_premiere_xml_comparison(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')])->ApprovedPremiereXmlComparison:
            """Compare the declared metadata in two exact staged picture-only FCP 7 XML documents; never read media or infer Adobe host success."""
            try:return store.get_approved_premiere_xml_comparison(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_premiere_preset_diagnostic:
        from mcp_approved_premiere_preset import ApprovedPremierePresetStore
        if not isinstance(store,ApprovedPremierePresetStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def get_approved_premiere_preset_diagnostic(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')])->ApprovedPremierePresetDiagnostic:
            """Count known identifiers and unsupported kinds in one exact tiny staged preset, never apply or infer units."""
            try:return store.get_approved_premiere_preset_diagnostic(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_premiere_preset_reference:
        from mcp_approved_premiere_preset import ApprovedPremierePresetReferenceStore
        if not isinstance(store,ApprovedPremierePresetReferenceStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def get_approved_premiere_preset_reference(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')])->ApprovedPremierePresetReference:
            """Compare recorded fields in one exact approved pair of tiny presets; aggregate counts only, not whole equivalence or effect application."""
            try:return store.get_approved_premiere_preset_reference(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_atn_posterize:
        from mcp_approved_atn_posterize import ApprovedATNPosterizeStore
        if not isinstance(store,ApprovedATNPosterizeStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def get_approved_atn_posterize(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')])->ApprovedATNPosterize:
            """Report one exact approved private ATN's single safe native posterize translation without applying it."""
            try:return store.get_approved_atn_posterize(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_abr_layout:
        from mcp_approved_abr_layout import ApprovedABRLayoutStore
        if not isinstance(store,ApprovedABRLayoutStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def get_approved_abr_layout(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')])->ApprovedABRLayout:
            """Measure one exact approved private tiny geometric native ABR brush without installing it."""
            try:return store.get_approved_abr_layout(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_pat_layout:
        from mcp_approved_pat_layout import ApprovedPATLayoutStore
        if not isinstance(store,ApprovedPATLayoutStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def get_approved_pat_layout(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')],
                                    scale:PATScale,columns:PATRepeat,rows:PATRepeat)->ApprovedPATLayout:
            """Read geometry and native tiling bounds for one exact approved private tiny opaque RGB8 PAT."""
            try:return store.get_approved_pat_layout(approval_id,scale,columns,rows)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_ase_palette:
        from mcp_approved_ase_palette import ApprovedASEPaletteStore
        if not isinstance(store,ApprovedASEPaletteStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def get_approved_ase_palette(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')])->ApprovedASEPalette:
            """Read only hex colors from an exact locally staged flat ASE 1.0 RGB palette; never register or store it."""
            try:return store.get_approved_ase_palette(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_audio_import:
        from mcp_approved_audio_import import ApprovedAudioImportStore
        if not isinstance(store,ApprovedAudioImportStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_audio_import(approval_id: Annotated[str,Field(pattern=r'^[0-9a-f]{32}$',strict=True)])->ApprovedAudioImportReceipt:
            """Register one exact approved 48 kHz PCM16/24 WAV without returning audio contents."""
            try:return store.apply_approved_audio_import(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_vfr_frame_map:
        from mcp_approved_vfr_frame_map import ApprovedVFRFrameMapStore
        if not isinstance(store,ApprovedVFRFrameMapStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def inspect_approved_vfr_frame_map(project_id:ProjectId,clip_id:ProjectId,asset_id:ProjectId,
                                            expected_revision:Revision,query_frames:VFRMapQuery)->VFRFrameMapReceipt:
            """Map bounded saved timeline frames to independently parsed approved original MP4 presentation times; no decode or A/V sync proof."""
            try:return store.inspect_approved_vfr_frame_map(project_id,clip_id,asset_id,expected_revision,query_frames)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_long_output_plan:
        from mcp_long_output_plan import ApprovedLongOutputPlanStore
        if not isinstance(store,ApprovedLongOutputPlanStore):raise TypeError('Explicit operator approval required')
        @server.tool(annotations=safety)
        def inspect_approved_long_output_plan(project_id:ProjectId,expected_revision:Revision,format:LongOutputFormat,
                                              output_size:LongOutputSize,output_rate:LongOutputRate)->LongOutputReceipt:
            """Return only the exact approved whole-program native output timing and static ceilings; never render or inspect source files."""
            try:return store.inspect(project_id,expected_revision,format,output_size,output_rate)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_source_technical:
        from mcp_source_technical import ApprovedSourceTechnicalStore
        if not isinstance(store,ApprovedSourceTechnicalStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def inspect_approved_source_technical(project_id:ProjectId,asset_id:ProjectId,
                                              expected_revision:Revision)->SourceTechnicalReceipt:
            """Describe one approved registered source from saved native metadata, without opening the original."""
            try:return store.inspect_approved_source_technical(project_id,asset_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_speed_curve_map:
        from mcp_speed_curve_map import ApprovedSpeedCurveMapStore
        if not isinstance(store,ApprovedSpeedCurveMapStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def inspect_approved_speed_curve_map(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                              expected_revision:Revision)->SpeedCurveMapReceipt:
            """Read one approved saved native speed curve frame map without opening media."""
            try:return store.inspect_approved_speed_curve_map(project_id,clip_id,track_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_brush_pressure:
        from mcp_brush_pressure import ApprovedBrushPressureStore
        if not isinstance(store,ApprovedBrushPressureStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def inspect_approved_brush_pressure(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            stroke_number:BrushPressureNumber,expected_revision:Revision)->BrushPressureResult:
            """Inspect aggregate native geometry of one explicitly approved saved pressure stroke. No media reads, rendering or changes."""
            try:return store.inspect(project_id,clip_id,track_id,stroke_number,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_bounded_cut_preflight:
        from mcp_bounded_cut_preflight import ApprovedBoundedCutPreflightStore
        if not isinstance(store,ApprovedBoundedCutPreflightStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def inspect_approved_bounded_cut_preflight(project_id:ProjectId,expected_revision:Revision,
                                                   output_profile:BoundedCutProfile)->BoundedCutPreflightReceipt:
            """Check only approved saved hard-cut structure and explicit output profile; no media certification, resource check or render."""
            try:return store.inspect_approved_bounded_cut_preflight(project_id,expected_revision,output_profile)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_4k_plan:
        from mcp_4k_output_plan import Approved4kOutputPlanStore
        if not isinstance(store,Approved4kOutputPlanStore):raise TypeError('Explicit operator approval required')
        @server.tool(annotations=safety)
        def inspect_approved_4k_output_plan(project_id:ProjectId,expected_revision:Revision,scope:Output4kScope,
                                            output_fps:Output4kRate)->Output4kPlan:
            """Compute horizontal 4K MP4 fit/padding and exact output frames from approved saved timeline geometry. No rendering or media probe."""
            try:return store.inspect(project_id,expected_revision,scope,output_fps)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_shuttle_plan:
        from mcp_shuttle_plan import ApprovedShuttlePlanStore
        if not isinstance(store,ApprovedShuttlePlanStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def inspect_approved_shuttle_plan(project_id:ProjectId,expected_revision:Revision,current_frame:ShuttleFrame,
                                          previous_rate:ShuttleRate,key:ShuttleKey,
                                          elapsed_millis:ShuttleElapsed)->ShuttlePlanReceipt:
            """Project one J/K/L action and elapsed clock interval on an approved saved timeline; no playback."""
            try:return store.inspect_approved_shuttle_plan(project_id,expected_revision,current_frame,
                                                            previous_rate,key,elapsed_millis)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_mask_track_report:
        from mcp_mask_track_report import ApprovedMaskTrackReportStore
        if not isinstance(store,ApprovedMaskTrackReportStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def inspect_approved_mask_track_report(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                              expected_revision:Revision)->MaskTrackReportReceipt:
            """Read one approved saved native rectangle track path and manual corrections without opening media."""
            try:return store.inspect_approved_mask_track_report(project_id,clip_id,track_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_snap_placement:
        from mcp_snap_placement import ApprovedSnapPlacementStore
        if not isinstance(store,ApprovedSnapPlacementStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def inspect_approved_snap_placement(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                              expected_revision:Revision,candidate_milli_frame:SnapMilliFrame,
                                               playhead_milli_frame:SnapPlayhead,zoom_pixels_per_second:SnapZoom,
                                               snap_enabled:ExactBoolean,shift_bypass:ExactBoolean)->SnapPlacementReceipt:
            """Read one approved saved native same-track move snap geometry without opening media."""
            try:return store.inspect_approved_snap_placement(project_id,clip_id,track_id,expected_revision,candidate_milli_frame,
                                                                 zoom_pixels_per_second=zoom_pixels_per_second,playhead_milli_frame=playhead_milli_frame,
                                                                 snap_enabled=snap_enabled,shift_bypass=shift_bypass)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_aaf_export:
        from mcp_approved_aaf_export import ApprovedAafExportStore
        if not isinstance(store,ApprovedAafExportStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)
        @server.tool(annotations=writes)
        def export_approved_aaf_offline(approval_id: Annotated[str,Field(pattern=r'^[0-9a-f]{32}$',strict=True)])->ApprovedAafExportReceipt:
            """Write one exact approved offline AAF with anonymous source references, never media or paths."""
            try:return store.apply(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_aaf_import:
        from mcp_approved_aaf_import import ApprovedAafImportStore
        if not isinstance(store,ApprovedAafImportStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def import_approved_aaf_offline(approval_id: Annotated[str,Field(pattern=r'^[0-9a-f]{32}$',strict=True)])->ApprovedAafImportReceipt:
            """Relink one approved offline AAF to its two exact registered sources in a new private project."""
            try:return store.apply(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_fcp7_import:
        from mcp_approved_fcp7_import import ApprovedFcp7ImportStore
        if not isinstance(store,ApprovedFcp7ImportStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def import_approved_fcp7_relink(approval_id: Annotated[str,Field(pattern=r'^[0-9a-f]{32}$',strict=True)])->ApprovedFcp7ImportReceipt:
            """Import exact operator-staged canonical XML as a private new linked native project."""
            try:return store.apply(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_fcp7_title_gain:
        from mcp_approved_fcp7_title_audio import ApprovedFcp7TitleAudioStore
        if not isinstance(store,ApprovedFcp7TitleAudioStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def export_approved_fcp7_title_gain(approval_id: Annotated[str,Field(pattern=r'^[0-9a-f]{32}$',strict=True)])->ApprovedFcp7TitleGainReceipt:
            """Export an exact synthetic static title and PCM clip gain as private native XML."""
            try:return store.apply(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_fcp7:
        from mcp_approved_fcp7 import ApprovedFcp7Store
        if not isinstance(store,ApprovedFcp7Store):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def export_approved_fcp7_relink(project_id:ProjectId,asset_id:ProjectId,
                                        expected_revision:Revision)->ApprovedFcp7Receipt:
            """Write one approved native FCP 7 cut XML with a placeholder source to relink manually."""
            try:return store.apply(project_id,asset_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_output_preset:
        from mcp_approved_output_preset import ApprovedOutputPresetStore
        if not isinstance(store,ApprovedOutputPresetStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def render_approved_output_preset(approval_id: Annotated[str,Field(pattern=r'^[0-9a-f]{32}$',strict=True)])->ApprovedOutputPresetReceipt:
            """Render one approved tiny plain project using exact native v4 H.264 settings."""
            try:return store.apply(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_proxy_selection:
        from mcp_approved_proxy_selection import ApprovedProxySelectionStore
        if not isinstance(store,ApprovedProxySelectionStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def inspect_approved_proxy_selection(project_id:ProjectId,asset_id:ProjectId,
                expected_revision:Revision,proxy_enabled:ExactBoolean)->ApprovedProxySelectionPlan:
            """Project native original/proxy source choice from the explicit toggle; never read or change live settings."""
            try:return store.inspect_approved_proxy_selection(project_id,asset_id,expected_revision,proxy_enabled)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_package_roundtrip_audit:
        from mcp_package_roundtrip_audit import ApprovedPackageRoundtripAuditStore
        if not isinstance(store,ApprovedPackageRoundtripAuditStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def get_approved_package_roundtrip_audit(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')])->ApprovedPackageRoundtripAudit:
            """Audit exact native archive manifest and two private saved snapshots only; no media extraction or decoding."""
            try:return store.get_approved_package_roundtrip_audit(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_proxy_original:
        from mcp_approved_proxy_original import ApprovedProxyOriginalStore
        if not isinstance(store,ApprovedProxyOriginalStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def render_approved_proxy_original(project_id:ProjectId,start_frame:Frame,end_frame_exclusive:Frame,
                                           expected_revision:Revision)->ApprovedProxyOriginalReceipt:
            """Render a tiny approved range from the original only while a separately approved proxy exists."""
            try:return store.render_approved_proxy_original(project_id,start_frame,end_frame_exclusive,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_proxy_batch:
        from mcp_approved_proxy_batch import ApprovedProxyBatchStore
        if not isinstance(store,ApprovedProxyBatchStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def queue_approved_proxy_batch(project_id:ProjectId,expected_revision:Revision)->ApprovedProxyBatchReceipt:
            """Queue the exact two approved short sources and hold until explicit start."""
            try:return store.queue(project_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

        @server.tool(annotations=writes)
        def start_approved_proxy_batch(batch_id:ProjectId)->ApprovedProxyBatchReceipt:
            """Start one FIFO worker for the approved batch's remaining queued items."""
            try:return store.start(batch_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

        @server.tool(annotations=ToolAnnotations(readOnlyHint=True,openWorldHint=False))
        def get_approved_proxy_batch_status(batch_id:ProjectId)->ApprovedProxyBatchReceipt:
            """Return only states for the exact batch and its approved items."""
            try:return store.status(batch_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

        @server.tool(annotations=writes)
        def cancel_approved_proxy_batch_item(batch_id:ProjectId,asset_id:ProjectId)->ApprovedProxyBatchReceipt:
            """Cancel only a still-queued approved item, never running or completed work."""
            try:return store.cancel(batch_id,asset_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_short_proxy:
        from mcp_approved_short_proxy import ApprovedShortProxyStore
        if not isinstance(store,ApprovedShortProxyStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_short_proxy(project_id:ProjectId,asset_id:ProjectId,
                                       expected_revision:Revision)->ApprovedShortProxyReceipt:
            """Publish one approved native-only 320x180 short proxy without replacing files."""
            try:return store.apply_approved_short_proxy(project_id,asset_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_preview_recovery:
        from mcp_approved_preview_recovery import ApprovedPreviewRecoveryStore
        if not isinstance(store,ApprovedPreviewRecoveryStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_preview_recovery(project_id:ProjectId,asset_id:ProjectId,
                                       expected_revision:Revision)->ApprovedPreviewRecoveryReceipt:
            """Restore one missing native browser derivative without replacing any files."""
            try:return store.apply_approved_preview_recovery(project_id,asset_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_video_import:
        from mcp_approved_video_import import ApprovedVideoImportStore
        if not isinstance(store,ApprovedVideoImportStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_video_import(approval_id: Annotated[str,Field(pattern=r'^[0-9a-f]{32}$',strict=True)])->ApprovedVideoImportReceipt:
            """Register one explicit operator-staged browser-native MP4, without returning contents."""
            try:return store.apply_approved_video_import(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_offline_fcpxml:
        from mcp_approved_fcpxml import ApprovedOfflineFCPXMLStore
        if not isinstance(store,ApprovedOfflineFCPXMLStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_offline_fcpxml_export(project_id:ProjectId,expected_revision:Revision)->ApprovedOfflineFCPXMLResult:
            """Publish one private FCPXML 1.14 timing-only file with offline placeholder refs; manual relink is required."""
            try:return store.apply_approved_offline_fcpxml_export(project_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_edl:
        from mcp_approved_edl import ApprovedEDLStore
        if not isinstance(store,ApprovedEDLStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_edl_export(project_id:ProjectId,expected_revision:Revision)->ApprovedEDLResult:
            """Publish one exact saved cut-only NDF CMX3600 file privately with redacted labels."""
            try:return store.apply_approved_edl_export(project_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_package:
        from mcp_approved_package import ApprovedPackageStore
        if not isinstance(store,ApprovedPackageStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_project_package(project_id:ProjectId,expected_revision:Revision)->ApprovedPackageResult:
            """Package one exact saved project with one already approved private MP4 original."""
            try:return store.apply_approved_project_package(project_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_new_project:
        from mcp_new_project import ApprovedNewProjectStore
        if not isinstance(store, ApprovedNewProjectStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_new_project(profile: str)->NewProjectResult:
            """Create one exact operator-approved empty local 720p30 native project."""
            try:return store.apply_approved_new_project(profile)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_track_insert_preview or allow_track_insert_copy:
        from mcp_track_insert import TrackInsertStore
        if not isinstance(store,TrackInsertStore):raise TypeError('Explicit track insert opt-in required')

        @server.tool(annotations=safety)
        def preview_track_insert(project_id:ProjectId,track_type:TrackInsertType,expected_revision:Revision)->TrackInsertPreview:
            """Preview adding one empty audio or visual track to a saved native project revision."""
            try:return store.preview_track_insert(project_id,track_type,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_track_insert_copy:
        from mcp_track_insert import ApprovedTrackInsertStore
        if not isinstance(store,ApprovedTrackInsertStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_track_insert_copy(project_id:ProjectId,track_type:TrackInsertType,expected_revision:Revision)->TrackInsertCopy:
            """Insert one operator-approved empty native track into a separate private project."""
            try:return store.apply_approved_track_insert_copy(project_id,track_type,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_audio_crossfade_preview or allow_audio_crossfade_copy:
        from mcp_audio_crossfade import AudioCrossfadeStore
        if not isinstance(store,AudioCrossfadeStore):raise TypeError('Explicit saved audio crossfade opt-in required')

        @server.tool(annotations=safety)
        def preview_audio_crossfade(project_id:ProjectId,left_clip_id:ProjectId,right_clip_id:ProjectId,track_id:ProjectId,
                                    overlap_frames:AudioCrossfadeFrameCount,curve:Literal['gain','power'],
                                    expected_revision:Revision)->AudioCrossfadePreview:
            """Read exact gain/power fade bounds on a saved overlapping audio pair without media access."""
            try:return store.preview_audio_crossfade(project_id,left_clip_id,right_clip_id,track_id,overlap_frames,curve,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_audio_crossfade_copy:
        from mcp_audio_crossfade import ApprovedAudioCrossfadeStore
        if not isinstance(store,ApprovedAudioCrossfadeStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_audio_crossfade_copy(project_id:ProjectId,left_clip_id:ProjectId,right_clip_id:ProjectId,track_id:ProjectId,
                                                overlap_frames:AudioCrossfadeFrameCount,curve:Literal['gain','power'],
                                                expected_revision:Revision)->AudioCrossfadeCopy:
            """Set one exact approved native crossfade in a private new project; never move either clip."""
            try:return store.apply_approved_audio_crossfade_copy(project_id,left_clip_id,right_clip_id,track_id,overlap_frames,curve,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_clip_dialogue_cleanup_preview or allow_clip_dialogue_cleanup_copy:
        from mcp_clip_dialogue_cleanup import ClipDialogueCleanupStore
        if not isinstance(store,ClipDialogueCleanupStore):raise TypeError('Explicit saved clip de-esser/dehum opt-in required')

        @server.tool(annotations=safety)
        def preview_clip_dialogue_cleanup(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                  setting:ClipDialogueCleanupSetting,expected_revision:Revision)->ClipDialogueCleanupPreview:
            """Read an exact native hard peak limiter setting plan on one ordinary audio clip, without media access."""
            try:return store.preview_clip_dialogue_cleanup(project_id,clip_id,track_id,setting,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_clip_dialogue_cleanup_copy:
        from mcp_clip_dialogue_cleanup import ApprovedClipDialogueCleanupStore
        if not isinstance(store,ApprovedClipDialogueCleanupStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_clip_dialogue_cleanup_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                              setting:ClipDialogueCleanupSetting,expected_revision:Revision)->ClipDialogueCleanupCopy:
            """Set one exact approved de-esser and dehum blocks in a distinct private project; keep other effects unchanged."""
            try:return store.apply_approved_clip_dialogue_cleanup_copy(project_id,clip_id,track_id,setting,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_clip_noise_reduction_preview or allow_clip_noise_reduction_copy:
        from mcp_clip_noise_reduction import ClipNoiseReductionStore
        if not isinstance(store,ClipNoiseReductionStore):raise TypeError('Explicit saved clip noise reduction opt-in required')

        @server.tool(annotations=safety)
        def preview_clip_noise_reduction(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                  setting:ClipNoiseReductionSetting,expected_revision:Revision)->ClipNoiseReductionPreview:
            """Read an exact native hard peak limiter setting plan on one ordinary audio clip, without media access."""
            try:return store.preview_clip_noise_reduction(project_id,clip_id,track_id,setting,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_clip_noise_reduction_copy:
        from mcp_clip_noise_reduction import ApprovedClipNoiseReductionStore
        if not isinstance(store,ApprovedClipNoiseReductionStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_clip_noise_reduction_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                              setting:ClipNoiseReductionSetting,expected_revision:Revision)->ClipNoiseReductionCopy:
            """Set one exact approved low-level noise reduction block in a distinct private project; keep other effects unchanged."""
            try:return store.apply_approved_clip_noise_reduction_copy(project_id,clip_id,track_id,setting,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_clip_limiter_preview or allow_clip_limiter_copy:
        from mcp_clip_limiter import ClipLimiterStore
        if not isinstance(store,ClipLimiterStore):raise TypeError('Explicit saved clip limiter opt-in required')

        @server.tool(annotations=safety)
        def preview_clip_limiter(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                  setting:ClipLimiterSetting,expected_revision:Revision)->ClipLimiterPreview:
            """Read an exact native hard peak limiter setting plan on one ordinary audio clip, without media access."""
            try:return store.preview_clip_limiter(project_id,clip_id,track_id,setting,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_clip_limiter_copy:
        from mcp_clip_limiter import ApprovedClipLimiterStore
        if not isinstance(store,ApprovedClipLimiterStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_clip_limiter_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                              setting:ClipLimiterSetting,expected_revision:Revision)->ClipLimiterCopy:
            """Set one exact approved hard peak limiter block in a distinct private project; keep other effects unchanged."""
            try:return store.apply_approved_clip_limiter_copy(project_id,clip_id,track_id,setting,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_clip_compressor_preview or allow_clip_compressor_copy:
        from mcp_clip_compressor import ClipCompressorStore
        if not isinstance(store,ClipCompressorStore):raise TypeError('Explicit saved clip compressor opt-in required')

        @server.tool(annotations=safety)
        def preview_clip_compressor(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                  setting:ClipCompressorSetting,expected_revision:Revision)->ClipCompressorPreview:
            """Read an exact native compressor setting plan on one ordinary audio clip, without media access."""
            try:return store.preview_clip_compressor(project_id,clip_id,track_id,setting,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_clip_compressor_copy:
        from mcp_clip_compressor import ApprovedClipCompressorStore
        if not isinstance(store,ApprovedClipCompressorStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_clip_compressor_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                              setting:ClipCompressorSetting,expected_revision:Revision)->ClipCompressorCopy:
            """Set one exact approved compressor block in a distinct private project; keep other effects unchanged."""
            try:return store.apply_approved_clip_compressor_copy(project_id,clip_id,track_id,setting,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_clip_audio_eq_preview or allow_clip_audio_eq_copy:
        from mcp_clip_audio_eq import ClipAudioEqStore
        if not isinstance(store,ClipAudioEqStore):raise TypeError('Explicit saved clip EQ opt-in required')

        @server.tool(annotations=safety)
        def preview_clip_audio_eq(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                  setting:ClipAudioEqSetting,expected_revision:Revision)->ClipAudioEqPreview:
            """Read an exact 3-band peaking EQ setting plan on one ordinary audio clip, without media access."""
            try:return store.preview_clip_audio_eq(project_id,clip_id,track_id,setting,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_clip_audio_eq_copy:
        from mcp_clip_audio_eq import ApprovedClipAudioEqStore
        if not isinstance(store,ApprovedClipAudioEqStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_clip_audio_eq_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                              setting:ClipAudioEqSetting,expected_revision:Revision)->ClipAudioEqCopy:
            """Set one exact approved EQ block in a distinct private project; keep other effects unchanged."""
            try:return store.apply_approved_clip_audio_eq_copy(project_id,clip_id,track_id,setting,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_video_retime_preview or allow_video_retime_copy:
        from mcp_clip_retime import McpClipRetimeStore
        if not isinstance(store,McpClipRetimeStore):raise TypeError('Explicit saved video retime opt-in required')

        @server.tool(annotations=safety)
        def preview_video_clip_retime(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                      setting:VideoRetimeSetting,expected_revision:Revision)->VideoRetimePreview:
            """Read an exact ordinary video rate or silent freeze plan without opening original media."""
            try:return store.preview_video_clip_retime(project_id,clip_id,track_id,setting,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_video_retime_copy:
        from mcp_clip_retime import ApprovedVideoClipRetimeStore
        if not isinstance(store,ApprovedVideoClipRetimeStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_video_clip_retime_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                                   setting:VideoRetimeSetting,expected_revision:Revision)->VideoRetimeCopy:
            """Apply one exact reviewed video speed or freeze setting to a distinct private project."""
            try:return store.apply_approved_video_clip_retime_copy(project_id,clip_id,track_id,setting,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_export_marks_preview or allow_export_marks_copy:
        from mcp_export_range_marks import ExportRangeMarksStore
        if not isinstance(store,ExportRangeMarksStore):raise TypeError('Explicit local export range opt-in required')

        @server.tool(annotations=safety)
        def preview_export_range_marks(project_id:ProjectId,start_frame:Frame,end_frame_exclusive:Frame,
                                       expected_revision:Revision)->ExportRangeMarksPreview:
            """Preview exact saved In/Out marks against the native renderable program duration."""
            try:return store.preview_export_range_marks(project_id,start_frame,end_frame_exclusive,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_export_marks_copy:
        from mcp_export_range_marks import ApprovedExportRangeMarksStore
        if not isinstance(store,ApprovedExportRangeMarksStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_export_range_marks_copy(project_id:ProjectId,start_frame:Frame,end_frame_exclusive:Frame,
                                                   expected_revision:Revision)->ExportRangeMarksCopy:
            """Set one exact reviewed In/Out pair in a distinct private project without exporting."""
            try:return store.apply_approved_export_range_marks_copy(project_id,start_frame,end_frame_exclusive,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_av_preview or allow_av_copy:
        from mcp_av_assembly import AvAssemblyStore
        if not isinstance(store,AvAssemblyStore):raise TypeError('Explicit local A/V opt-in required')

        @server.tool(annotations=safety)
        def preview_av_assembly(project_id:ProjectId,assembly:AvAssemblyPlan,expected_revision:Revision)->AvAssemblyPreview:
            """Preview matched silent shots and PCM on separate free tracks for one saved revision."""
            try:return store.preview_av_assembly(project_id,assembly,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_av_copy:
        from mcp_av_assembly import ApprovedAvAssemblyStore
        if not isinstance(store,ApprovedAvAssemblyStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_av_assembly_copy(project_id:ProjectId,assembly:AvAssemblyPlan,
                                             expected_revision:Revision)->AvAssemblyCopy:
            """Apply one exact synchronized native video/PCM sequence to a new project atomically."""
            try:return store.apply_approved_av_assembly_copy(project_id,assembly,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_pcm_preview or allow_pcm_copy or allow_av_preview or allow_av_copy:
        from mcp_pcm_placement import PcmPlacementStore
        if not isinstance(store,PcmPlacementStore):raise TypeError('Explicit local PCM opt-in required')

        @server.tool(annotations=safety)
        def list_pcm_placement_sources(project_id:ProjectId,expected_revision:Revision,limit:ShotCatalogLimit=16,
                                       offset:ShotCatalogOffset=0)->PcmCatalog:
            """List saved 48 kHz PCM WAV source slots with frame-grid bounds; no media reads."""
            try:return store.list_pcm_placement_sources(project_id,expected_revision,limit,offset)
            except ReadFault as exc:raise ToolError(str(exc)) from None

        @server.tool(annotations=safety)
        def preview_pcm_placement(project_id:ProjectId,track_id:ProjectId,source_slot:ShotSourceSlot,
                                  source_in_sample:PcmSourceSample,source_out_sample_exclusive:PcmSourceSample,
                                  destination_start_frame:Frame,expected_revision:Revision)->PcmPlacementPreview:
            """Preview one exact frame-aligned PCM sample window in a free audio-track interval."""
            try:return store.preview_pcm_placement(project_id,track_id,source_slot,source_in_sample,
                source_out_sample_exclusive,destination_start_frame,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_pcm_copy:
        from mcp_pcm_placement import ApprovedPcmPlacementStore
        if not isinstance(store,ApprovedPcmPlacementStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_pcm_placement_copy(project_id:ProjectId,track_id:ProjectId,source_slot:ShotSourceSlot,
                                               source_in_sample:PcmSourceSample,source_out_sample_exclusive:PcmSourceSample,
                                               destination_start_frame:Frame,expected_revision:Revision)->PcmPlacementCopy:
            """Create one new native private project with an exact approved PCM placement."""
            try:return store.apply_approved_pcm_placement_copy(project_id,track_id,source_slot,source_in_sample,
                source_out_sample_exclusive,destination_start_frame,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_fractional_clock:
        from mcp_fractional_clock import FractionalClockStore
        if not isinstance(store,FractionalClockStore):raise TypeError('Explicit native fractional clock scope required')

        @server.tool(annotations=safety)
        def inspect_native_fractional_clock(project_id:FractionalProjectId,snapshot:NativeNestedRevision,
                                            frame:FractionalFrame)->FractionalClock:
            """Read the native program timecode at one saved frame or at its exclusive Out."""
            try:return store.inspect_native_fractional_clock(project_id,snapshot,frame)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_nested_structure:
        from mcp_nested_structure import ProtectedNestedStructureStore
        if not isinstance(store,ProtectedNestedStructureStore):raise TypeError('Explicit native nested structure scope required')

        @server.tool(annotations=safety)
        def inspect_native_nested_structure(project_id:ProjectId,expected_revision:NativeNestedRevision)->NestedStructure:
            """Return only native protected nested graph structure for one approved saved revision."""
            try:return store.inspect_native_nested_structure(project_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_native_recovery_copy:
        from mcp_native_recovery import ApprovedNativeRecoveryStore
        if not isinstance(store,ApprovedNativeRecoveryStore):raise TypeError('Exact recovery copy approval required')

        @server.tool(annotations=safety)
        def preview_native_recovery(project_id:ProjectId,slot:RecoverySlot,expected_revision:Revision,
                                    draft_revision:Revision)->NativeRecoveryPreview:
            """Check one exactly approved owner-private autosave slot without exposing its contents."""
            try:return store.preview_native_recovery(project_id,slot,expected_revision,draft_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)
        @server.tool(annotations=writes)
        def apply_approved_native_recovery_copy(project_id:ProjectId,slot:RecoverySlot,expected_revision:Revision,
                                                draft_revision:Revision)->NativeRecoveryCopy:
            """Restore one exactly approved native autosave as a separate saved private project."""
            try:return store.apply_approved_native_recovery_copy(project_id,slot,expected_revision,draft_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_apple_au_capability:
        from mcp_apple_au_capability import ApprovedAppleAUCapabilityStore
        if not isinstance(store,ApprovedAppleAUCapabilityStore):raise TypeError('Explicit fixed Apple AU scope required')

        @server.tool(annotations=safety)
        def get_approved_apple_au_capability(project_id:ProjectId,expected_revision:Revision,effect:Literal['eq','highpass','dynamics'])->AppleAUCapability:
            """Read exact saved project eligibility metadata and this process's fixed Apple AU preflight; no media or worker execution."""
            try:return store.assess(project_id,expected_revision,effect)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_portrait_output_plan:
        from mcp_portrait_output_plan import ApprovedPortraitOutputPlanStore
        if not isinstance(store,ApprovedPortraitOutputPlanStore):raise TypeError('Exact portrait profile scope required')

        @server.tool(annotations=safety)
        def get_approved_portrait_output_plan(project_id:ProjectId,expected_revision:Revision,format:Literal['mp4','hevc','prores422','prores4444Alpha'],output_fps:Literal[30,60])->PortraitOutputPlan:
            """Read whole-project portrait 4K fit and exact 30/60 cadence; no media, encoder check or rendering."""
            try:return store.assess(project_id,expected_revision,format,output_fps)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_project_effect_review:
        from mcp_project_effect_review import ProjectEffectReviewStore
        if not isinstance(store,ProjectEffectReviewStore):raise TypeError('Explicit project-effect review scope required')

        @server.tool(annotations=safety)
        def inspect_project_effect_recovery(project_id:ProjectId,expected_revision:Revision)->ProjectEffectReview:
            """Read only bounded counts of native open-effect findings on the exact operator-scoped revision."""
            try:return store.inspect_project_effect_recovery(project_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_missing_relink_copy:
        from mcp_missing_relink import ApprovedMissingRelinkStore
        if not isinstance(store,ApprovedMissingRelinkStore):raise TypeError('Exact operator approval required')

        @server.tool(annotations=safety)
        def preview_missing_media_relink(project_id:ProjectId,missing_asset_id:ProjectId,replacement_asset_id:ProjectId,
                                          expected_revision:Revision)->MissingRelinkPreview:
            """Verify an exact approved missing-video registration substitution without opening media."""
            try:return store.preview_missing_media_relink(project_id,missing_asset_id,replacement_asset_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)
        @server.tool(annotations=writes)
        def apply_approved_missing_media_relink_copy(project_id:ProjectId,missing_asset_id:ProjectId,replacement_asset_id:ProjectId,
                                                       expected_revision:Revision)->MissingRelinkCopy:
            """Replace one exactly approved missing video registration in a distinct private project."""
            try:return store.apply_approved_missing_media_relink_copy(project_id,missing_asset_id,replacement_asset_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_av_detach_preview or allow_av_detach_copy:
        from mcp_av_detach import AVDetachStore
        if not isinstance(store,AVDetachStore):raise TypeError('Explicit detach preview opt-in required')

        @server.tool(annotations=safety)
        def preview_av_detach(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                               window:AVDetachWindow,expected_revision:Revision)->AVDetachPreview:
            """Preview the exact native split of ordinary video audio to a new linked track."""
            try:return store.preview_av_detach(project_id,clip_id,track_id,window,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_av_detach_copy:
        from mcp_av_detach import ApprovedAVDetachStore
        if not isinstance(store,ApprovedAVDetachStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_av_detach_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                          window:AVDetachWindow,expected_revision:Revision)->AVDetachCopy:
            """Publish one exact split and linked audio clip only in a distinct private saved copy."""
            try:return store.apply_approved_av_detach_copy(project_id,clip_id,track_id,window,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_three_point_insert_preview or allow_three_point_insert_copy:
        from mcp_three_point_insert import ThreePointInsertStore
        if not isinstance(store,ThreePointInsertStore):raise TypeError('Explicit three-point preview opt-in required')

        @server.tool(annotations=safety)
        def preview_three_point_insert(project_id:ProjectId,track_id:ProjectId,source_slot:ShotSourceSlot,
                                        marks:ThreePointMarks,expected_revision:Revision)->ThreePointInsertPreview:
            """Solve exactly one missing mark and validate native boundary insertion."""
            try:return store.preview_three_point_insert(project_id,track_id,source_slot,marks,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_three_point_insert_copy:
        from mcp_three_point_insert import ApprovedThreePointInsertStore
        if not isinstance(store,ApprovedThreePointInsertStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_three_point_insert_copy(project_id:ProjectId,track_id:ProjectId,source_slot:ShotSourceSlot,
                                                    marks:ThreePointMarks,expected_revision:Revision)->ThreePointInsertCopy:
            """Publish one exactly approved three-point boundary insert to a distinct project."""
            try:return store.apply_approved_three_point_insert_copy(project_id,track_id,source_slot,marks,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_source_insert_preview or allow_source_insert_copy:
        from mcp_source_insert import SourceInsertStore
        if not isinstance(store,SourceInsertStore):raise TypeError('Explicit source insert preview opt-in required')

        @server.tool(annotations=safety)
        def preview_source_insert(project_id:ProjectId,track_id:ProjectId,destination_start_frame:Frame,
                                   shot:ShotInput,expected_revision:Revision)->SourceInsertPreview:
            """Preview exact native insertion of one registered video window at an existing boundary."""
            try:return store.preview_source_insert(project_id,track_id,destination_start_frame,shot,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_source_insert_copy:
        from mcp_source_insert import ApprovedSourceInsertStore
        if not isinstance(store,ApprovedSourceInsertStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_source_insert_copy(project_id:ProjectId,track_id:ProjectId,destination_start_frame:Frame,
                                               shot:ShotInput,expected_revision:Revision)->SourceInsertCopy:
            """Publish one exactly approved source insertion in a distinct private copy."""
            try:return store.apply_approved_source_insert_copy(project_id,track_id,destination_start_frame,shot,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_shot_preview or allow_shot_copy or allow_av_preview or allow_av_copy:
        from mcp_shot_assembly import ShotAssemblyStore
        if not isinstance(store,ShotAssemblyStore):raise TypeError('Explicit local shot opt-in required')

        @server.tool(annotations=safety)
        def list_shot_sources(project_id:ProjectId,expected_revision:Revision,limit:ShotCatalogLimit=16,
                              offset:ShotCatalogOffset=0)->ShotCatalog:
            """List saved silent same-rate eligible source slots without paths, asset IDs or source reads."""
            try:return store.list_shot_sources(project_id,expected_revision,limit,offset)
            except ReadFault as exc:raise ToolError(str(exc)) from None

        @server.tool(annotations=safety)
        def preview_shot_sequence(project_id:ProjectId,track_id:ProjectId,destination_start_frame:Frame,
                                  shots:ShotInputs,expected_revision:Revision)->ShotSequencePreview:
            """Plan an ordered run of fresh silent hard cuts in a free visual interval without writing."""
            try:return store.preview_shot_sequence(project_id,track_id,destination_start_frame,shots,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_shot_copy:
        from mcp_shot_assembly import ApprovedShotSequenceStore
        if not isinstance(store,ApprovedShotSequenceStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_shot_sequence_copy(project_id:ProjectId,track_id:ProjectId,destination_start_frame:Frame,
                                               shots:ShotInputs,expected_revision:Revision)->ShotSequenceCopy:
            """Create one new private project with the exact approved native hard-cut sequence."""
            try:return store.apply_approved_shot_sequence_copy(project_id,track_id,destination_start_frame,shots,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_trim_history_copy:
        from mcp_trim_history import ApprovedTrimHistoryStore
        if not isinstance(store,ApprovedTrimHistoryStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=safety)
        def preview_trim_history(before_project_id:ProjectId,after_project_id:ProjectId,clip_id:ProjectId,
                                 track_id:ProjectId,before_revision:Revision,after_revision:Revision,
                                 direction:Literal['undo','redo'])->TrimHistoryPreview:
            """Prove two saved snapshots differ only by one guarded ordinary trim; preview without writes."""
            try:return store.preview(before_project_id,after_project_id,clip_id,track_id,before_revision,after_revision,direction)
            except ReadFault as exc:raise ToolError(str(exc)) from None

        @server.tool(annotations=writes)
        def apply_approved_trim_history_copy(before_project_id:ProjectId,after_project_id:ProjectId,clip_id:ProjectId,
                                             track_id:ProjectId,before_revision:Revision,after_revision:Revision,
                                             direction:Literal['undo','redo'])->TrimHistoryCopy:
            """Undo or redo that exact saved trim into a fresh private project; never alter live history."""
            try:return store.apply(before_project_id,after_project_id,clip_id,track_id,before_revision,after_revision,direction)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_split_history_copy:
        from mcp_split_history import ApprovedSplitHistoryStore
        if not isinstance(store,ApprovedSplitHistoryStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=safety)
        def preview_split_history(before_project_id:ProjectId,after_project_id:ProjectId,clip_id:ProjectId,right_clip_id:ProjectId,
                                 track_id:ProjectId,split_frame:Frame,before_revision:Revision,after_revision:Revision,
                                 direction:Literal['undo','redo'])->SplitHistoryPreview:
            """Prove two saved snapshots differ only by one guarded ordinary split; preview without writes."""
            try:return store.preview(before_project_id,after_project_id,clip_id,right_clip_id,track_id,split_frame,before_revision,after_revision,direction)
            except ReadFault as exc:raise ToolError(str(exc)) from None

        @server.tool(annotations=writes)
        def apply_approved_split_history_copy(before_project_id:ProjectId,after_project_id:ProjectId,clip_id:ProjectId,right_clip_id:ProjectId,
                                             track_id:ProjectId,split_frame:Frame,before_revision:Revision,after_revision:Revision,
                                             direction:Literal['undo','redo'])->SplitHistoryCopy:
            """Undo or redo that exact saved split into a fresh private project; never alter live history."""
            try:return store.apply(before_project_id,after_project_id,clip_id,right_clip_id,track_id,split_frame,before_revision,after_revision,direction)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_split_tail_copy:
        from mcp_split_tail_plan import ApprovedSplitTailPlanStore
        if not isinstance(store, ApprovedSplitTailPlanStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=safety)
        def preview_split_tail_plan(project_id:ProjectId,clip_id:ProjectId,split_frame:Frame,
                                    end_frame_exclusive:Frame,expected_revision:Revision)->SplitTailPreview:
            """Validate the exact split and then shorten its new right segment; write nothing."""
            try:return store.preview(project_id,clip_id,split_frame,end_frame_exclusive,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

        @server.tool(annotations=writes)
        def apply_approved_split_tail_copy(project_id:ProjectId,clip_id:ProjectId,split_frame:Frame,
                                           end_frame_exclusive:Frame,expected_revision:Revision)->SplitTailCopy:
            """Publish both dependent edits together as a new private copy, or publish nothing."""
            try:return store.apply(project_id,clip_id,split_frame,end_frame_exclusive,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_mixed_transaction_preview or allow_mixed_transaction_copy:
        @server.tool(annotations=safety)
        def preview_mixed_transaction(project_id:ProjectId,plan:MixedEditPlan,
                                      expected_revision:Revision)->MixedTransactionPreview:
            """Preview one mix of independent cuts and transform/audio edits on the same saved revision."""
            try:return store.preview_mixed_transaction(project_id,plan,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_mixed_transaction_copy:
        from mcp_split_copy_store import ApprovedMixedTransactionStore
        if not isinstance(store,ApprovedMixedTransactionStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_mixed_transaction_copy(project_id:ProjectId,plan:MixedEditPlan,
                                                  expected_revision:Revision)->MixedTransactionCopy:
            """Apply the exact independent cut/property transaction to a new private copy or apply none."""
            try:return store.apply_approved_mixed_transaction_copy(project_id,plan,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_property_batch_preview or allow_property_batch_copy:
        @server.tool(annotations=safety)
        def preview_property_batch(project_id:ProjectId,edits:PropertySteps,
                                   expected_revision:Revision)->PropertyBatchPreview:
            """Validate ordinary transform/audio edits against one exact saved project without writing."""
            try:return store.preview_property_batch(project_id,edits,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_property_batch_copy:
        from mcp_split_copy_store import ApprovedPropertyBatchStore
        if not isinstance(store,ApprovedPropertyBatchStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_property_batch_copy(project_id:ProjectId,edits:PropertySteps,
                                               expected_revision:Revision)->PropertyBatchCopy:
            """Apply a reviewed disjoint transform/audio batch to a new private copy atomically."""
            try:return store.apply_approved_property_batch_copy(project_id,edits,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_reduce_batch_copy:
        from mcp_split_copy_store import ApprovedReduceBatchStore
        if not isinstance(store,ApprovedReduceBatchStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_reduce_batch_copy(project_id:ProjectId,edits:ReduceSteps,
                                             expected_revision:Revision)->ReduceBatchCopy:
            """Apply all reviewed independent trim/omission steps in one private new copy or apply none."""
            try:return store.apply_approved_reduce_batch_copy(project_id,edits,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_sdr_white_balance_preview or allow_sdr_white_balance_copy:
        from mcp_sdr_white_balance import preview_saved

        @server.tool(annotations=safety)
        def preview_sdr_white_balance(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                temperature:SdrWhiteBalanceValue,tint:SdrWhiteBalanceValue,expected_revision:Revision)->SdrWhiteBalancePreview:
            """Preview a relative temperature and tint pair for an existing enabled SDR grade."""
            try:return preview_saved(store,project_id,clip_id,track_id,temperature,tint,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_sdr_white_balance_copy:
        from mcp_sdr_white_balance import ApprovedSdrWhiteBalanceCopyStore
        if not isinstance(store,ApprovedSdrWhiteBalanceCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_sdr_white_balance_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                temperature:SdrWhiteBalanceValue,tint:SdrWhiteBalanceValue,expected_revision:Revision)->SdrWhiteBalanceCopy:
            """Set one exact approved relative SDR temperature/tint pair in a new private copy."""
            try:return store.apply(project_id,clip_id,track_id,temperature,tint,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_effect_order_preview or allow_effect_order_copy:
        from mcp_effect_order import preview_saved

        @server.tool(annotations=safety)
        def preview_effect_order(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                 operation:Literal['swap_adjacent_pair'],expected_revision:Revision)->EffectOrderPreview:
            """Preview a native adjacent swap of the only supported enabled sharpen/posterize pair; no media reads."""
            try:return preview_saved(store,project_id,clip_id,track_id,operation,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_effect_order_copy:
        from mcp_effect_order import ApprovedEffectOrderCopyStore
        if not isinstance(store,ApprovedEffectOrderCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_effect_order_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                             operation:Literal['swap_adjacent_pair'],expected_revision:Revision)->EffectOrderCopy:
            """Swap the exact operator-approved native effect pair in a private copy without changing parameters."""
            try:return store.apply(project_id,clip_id,track_id,operation,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_group_brightness_preview or allow_group_brightness_copy:
        from mcp_group_brightness import preview_saved

        @server.tool(annotations=safety)
        def preview_group_brightness(project_id:ProjectId,owner_track_id:ProjectId,first_target_id:ProjectId,
                                     second_target_id:ProjectId,brightness_percent:GroupBrightnessPercent,
                                     expected_revision:Revision)->GroupBrightnessPreview:
            """Check an exact saved two-track still group brightness setting without reading media."""
            try:return preview_saved(store,project_id,owner_track_id,first_target_id,second_target_id,
                                     brightness_percent,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_group_brightness_copy:
        from mcp_group_brightness import ApprovedGroupBrightnessCopyStore
        if not isinstance(store,ApprovedGroupBrightnessCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_group_brightness_copy(project_id:ProjectId,owner_track_id:ProjectId,first_target_id:ProjectId,
                                                 second_target_id:ProjectId,brightness_percent:GroupBrightnessPercent,
                                                 expected_revision:Revision)->GroupBrightnessCopy:
            """Change only the approved brightness value in a new private native project copy."""
            try:return store.apply(project_id,owner_track_id,first_target_id,second_target_id,
                                   brightness_percent,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_group_rgb_preview or allow_group_rgb_copy:
        from mcp_group_rgb import preview_saved

        @server.tool(annotations=safety)
        def preview_group_rgb(project_id:ProjectId,owner_track_id:ProjectId,first_target_id:ProjectId,
                                     second_target_id:ProjectId,red:GroupRgbValue,green:GroupRgbValue,blue:GroupRgbValue,
                                     expected_revision:Revision)->GroupRgbPreview:
            """Check an exact saved two-track still group RGB offsets without reading media."""
            try:return preview_saved(store,project_id,owner_track_id,first_target_id,second_target_id,
                                     red,green,blue,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_group_rgb_copy:
        from mcp_group_rgb import ApprovedGroupRgbCopyStore
        if not isinstance(store,ApprovedGroupRgbCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_group_rgb_copy(project_id:ProjectId,owner_track_id:ProjectId,first_target_id:ProjectId,
                                                 second_target_id:ProjectId,red:GroupRgbValue,green:GroupRgbValue,blue:GroupRgbValue,
                                                 expected_revision:Revision)->GroupRgbCopy:
            """Change only the approved RGB offsets in a new private native project copy."""
            try:return store.apply(project_id,owner_track_id,first_target_id,second_target_id,
                                   red,green,blue,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_rgb_curve_midpoint_preview or allow_rgb_curve_midpoint_copy:
        from mcp_rgb_curve_midpoint import preview_saved

        @server.tool(annotations=safety)
        def preview_rgb_curve_midpoint(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                       channel:CurveChannel,midpoint:CurveMidpoint,expected_revision:Revision)->RgbCurveMidpointPreview:
            """Preview an exact existing native SDR channel curve midpoint change without media reads."""
            try:return preview_saved(store,project_id,clip_id,track_id,channel,midpoint,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_rgb_curve_midpoint_copy:
        from mcp_rgb_curve_midpoint import ApprovedRgbCurveMidpointCopyStore
        if not isinstance(store,ApprovedRgbCurveMidpointCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_rgb_curve_midpoint_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                                  channel:CurveChannel,midpoint:CurveMidpoint,expected_revision:Revision)->RgbCurveMidpointCopy:
            """Set one exact approved native channel midpoint in a private new project, preserving other channels and wheels."""
            try:return store.apply(project_id,clip_id,track_id,channel,midpoint,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_sharpen_amount_preview or allow_sharpen_amount_copy:
        from mcp_sharpen_amount import preview_saved

        @server.tool(annotations=safety)
        def preview_sharpen_amount(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                 amount:SharpenAmountValue,expected_revision:Revision)->SharpenAmountPreview:
            """Preview the exact amount for one existing canonical native sharpen row."""
            try:return preview_saved(store,project_id,clip_id,track_id,amount,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_sharpen_amount_copy:
        from mcp_sharpen_amount import ApprovedSharpenAmountCopyStore
        if not isinstance(store,ApprovedSharpenAmountCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_sharpen_amount_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            amount:SharpenAmountValue,expected_revision:Revision)->SharpenAmountCopy:
            """Set one approved native sharpen amount in a new private project copy only."""
            try:return store.apply(project_id,clip_id,track_id,amount,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_lut_detach_preview or allow_lut_detach_copy:
        from mcp_lut_detach import preview_saved

        @server.tool(annotations=safety)
        def preview_lut_detach(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                 expected_lut_id:LutDetachId,expected_revision:Revision)->LutDetachPreview:
            """Preview detaching one existing native applied LUT reference."""
            try:return preview_saved(store,project_id,clip_id,track_id,expected_lut_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_lut_detach_copy:
        from mcp_lut_detach import ApprovedLutDetachCopyStore
        if not isinstance(store,ApprovedLutDetachCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_lut_detach_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            expected_lut_id:LutDetachId,expected_revision:Revision)->LutDetachCopy:
            """Detach one approved native applied LUT reference in a new private project copy only."""
            try:return store.apply(project_id,clip_id,track_id,expected_lut_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_posterize_levels_preview or allow_posterize_levels_copy:
        from mcp_posterize_levels import preview_saved

        @server.tool(annotations=safety)
        def preview_posterize_levels(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                 levels:PosterizeLevelsValue,expected_revision:Revision)->PosterizeLevelsPreview:
            """Preview the exact palette levels for one existing canonical native posterize row."""
            try:return preview_saved(store,project_id,clip_id,track_id,levels,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_posterize_levels_copy:
        from mcp_posterize_levels import ApprovedPosterizeLevelsCopyStore
        if not isinstance(store,ApprovedPosterizeLevelsCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_posterize_levels_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            levels:PosterizeLevelsValue,expected_revision:Revision)->PosterizeLevelsCopy:
            """Set one approved native posterize levels in a new private project copy only."""
            try:return store.apply(project_id,clip_id,track_id,levels,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_lens_amount_preview or allow_lens_amount_copy:
        from mcp_lens_amount import preview_saved

        @server.tool(annotations=safety)
        def preview_lens_amount(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                 amount:LensAmountValue,expected_revision:Revision)->LensAmountPreview:
            """Preview the exact amount for one existing canonical native lens warp row."""
            try:return preview_saved(store,project_id,clip_id,track_id,amount,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_lens_amount_copy:
        from mcp_lens_amount import ApprovedLensAmountCopyStore
        if not isinstance(store,ApprovedLensAmountCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_lens_amount_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            amount:LensAmountValue,expected_revision:Revision)->LensAmountCopy:
            """Set one approved native signed lens amount in a new private project copy only."""
            try:return store.apply(project_id,clip_id,track_id,amount,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_mask_feather_preview or allow_mask_feather_copy:
        from mcp_mask_feather import preview_saved

        @server.tool(annotations=safety)
        def preview_mask_feather(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                 feather_px:MaskFeatherValue,expected_revision:Revision)->MaskFeatherPreview:
            """Preview the exact feather pixels for one existing static rectangular still-image mask."""
            try:return preview_saved(store,project_id,clip_id,track_id,feather_px,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_mask_feather_copy:
        from mcp_mask_feather import ApprovedMaskFeatherCopyStore
        if not isinstance(store,ApprovedMaskFeatherCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_mask_feather_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            feather_px:MaskFeatherValue,expected_revision:Revision)->MaskFeatherCopy:
            """Set one approved rectangular-mask feather in a new private project copy only."""
            try:return store.apply(project_id,clip_id,track_id,feather_px,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_directional_blur_preview or allow_directional_blur_copy:
        from mcp_directional_blur import preview_saved

        @server.tool(annotations=safety)
        def preview_directional_blur(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                 angle:DirectionalBlurAngle,length:DirectionalBlurLength,expected_revision:Revision)->DirectionalBlurPreview:
            """Preview the exact angle and length for one existing native directional blur row."""
            try:return preview_saved(store,project_id,clip_id,track_id,angle,length,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_directional_blur_copy:
        from mcp_directional_blur import ApprovedDirectionalBlurCopyStore
        if not isinstance(store,ApprovedDirectionalBlurCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_directional_blur_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            angle:DirectionalBlurAngle,length:DirectionalBlurLength,expected_revision:Revision)->DirectionalBlurCopy:
            """Set one approved native directional blur angle/length pair in a new private project copy only."""
            try:return store.apply(project_id,clip_id,track_id,angle,length,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_static_grain_preview or allow_static_grain_copy:
        from mcp_static_grain import preview_saved

        @server.tool(annotations=safety)
        def preview_static_grain(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                 amount:StaticGrainAmount,seed:StaticGrainSeed,expected_revision:Revision)->StaticGrainPreview:
            """Preview the exact amount and seed for one existing native static grain row."""
            try:return preview_saved(store,project_id,clip_id,track_id,amount,seed,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_static_grain_copy:
        from mcp_static_grain import ApprovedStaticGrainCopyStore
        if not isinstance(store,ApprovedStaticGrainCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_static_grain_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            amount:StaticGrainAmount,seed:StaticGrainSeed,expected_revision:Revision)->StaticGrainCopy:
            """Set one approved native static grain amount/seed pair in a new private project copy only."""
            try:return store.apply(project_id,clip_id,track_id,amount,seed,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_gaussian_blur_preview or allow_gaussian_blur_copy:
        from mcp_gaussian_blur import preview_saved

        @server.tool(annotations=safety)
        def preview_gaussian_blur(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                 x:GaussianBlurSigma,y:GaussianBlurSigma,expected_revision:Revision)->GaussianBlurPreview:
            """Preview the exact horizontal and vertical sigma for one existing native Gaussian blur row."""
            try:return preview_saved(store,project_id,clip_id,track_id,x,y,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_gaussian_blur_copy:
        from mcp_gaussian_blur import ApprovedGaussianBlurCopyStore
        if not isinstance(store,ApprovedGaussianBlurCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_gaussian_blur_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            x:GaussianBlurSigma,y:GaussianBlurSigma,expected_revision:Revision)->GaussianBlurCopy:
            """Set one approved native Gaussian blur horizontal/vertical sigma pair in a new private project copy only."""
            try:return store.apply(project_id,clip_id,track_id,x,y,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_chroma_key_preview or allow_chroma_key_copy:
        from mcp_chroma_key import preview_saved

        @server.tool(annotations=safety)
        def preview_chroma_key(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                 key_color:ChromaKeyColor,tolerance:ChromaKeyTolerance,softness:ChromaKeyPercent,spill:ChromaKeyPercent,expected_revision:Revision)->ChromaKeyPreview:
            """Preview the exact settings for one existing native chroma key row."""
            try:return preview_saved(store,project_id,clip_id,track_id,key_color,tolerance,softness,spill,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_chroma_key_copy:
        from mcp_chroma_key import ApprovedChromaKeyCopyStore
        if not isinstance(store,ApprovedChromaKeyCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_chroma_key_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            key_color:ChromaKeyColor,tolerance:ChromaKeyTolerance,softness:ChromaKeyPercent,spill:ChromaKeyPercent,expected_revision:Revision)->ChromaKeyCopy:
            """Set one approved native chroma key setting in a new private project copy only."""
            try:return store.apply(project_id,clip_id,track_id,key_color,tolerance,softness,spill,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_mask_geometry_preview or allow_mask_geometry_copy:
        from mcp_mask_geometry import preview_saved

        @server.tool(annotations=safety)
        def preview_mask_geometry(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                 center_x:MaskGeometryCenter,center_y:MaskGeometryCenter,width:MaskGeometryExtent,height:MaskGeometryExtent,expected_revision:Revision)->MaskGeometryPreview:
            """Preview the exact settings for one existing native static compositing mask."""
            try:return preview_saved(store,project_id,clip_id,track_id,center_x,center_y,width,height,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_mask_geometry_copy:
        from mcp_mask_geometry import ApprovedMaskGeometryCopyStore
        if not isinstance(store,ApprovedMaskGeometryCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_mask_geometry_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            center_x:MaskGeometryCenter,center_y:MaskGeometryCenter,width:MaskGeometryExtent,height:MaskGeometryExtent,expected_revision:Revision)->MaskGeometryCopy:
            """Set one approved native static mask geometry in a new private project copy only."""
            try:return store.apply(project_id,clip_id,track_id,center_x,center_y,width,height,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_edge_crop_preview or allow_edge_crop_copy:
        from mcp_edge_crop import preview_saved

        @server.tool(annotations=safety)
        def preview_edge_crop(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                 left:EdgeCropValue,right:EdgeCropValue,top:EdgeCropValue,bottom:EdgeCropValue,expected_revision:Revision)->EdgeCropPreview:
            """Preview the exact settings for one existing native native clip crop."""
            try:return preview_saved(store,project_id,clip_id,track_id,left,right,top,bottom,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_edge_crop_copy:
        from mcp_edge_crop import ApprovedEdgeCropCopyStore
        if not isinstance(store,ApprovedEdgeCropCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_edge_crop_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            left:EdgeCropValue,right:EdgeCropValue,top:EdgeCropValue,bottom:EdgeCropValue,expected_revision:Revision)->EdgeCropCopy:
            """Set one approved native edge crop in a new private project copy only."""
            try:return store.apply(project_id,clip_id,track_id,left,right,top,bottom,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_privacy_mosaic_add_preview or allow_privacy_mosaic_add_copy:
        from mcp_privacy_mosaic_add import preview_saved

        @server.tool(annotations=safety)
        def preview_privacy_mosaic_add(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                 left:PrivacyMosaicOffset,top:PrivacyMosaicOffset,width:PrivacyMosaicExtent,height:PrivacyMosaicExtent,size:PrivacyMosaicSize,expected_revision:Revision)->PrivacyMosaicAddPreview:
            """Preview the exact settings for one existing native addition of one enabled native privacy mosaic."""
            try:return preview_saved(store,project_id,clip_id,track_id,left,top,width,height,size,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_privacy_mosaic_add_copy:
        from mcp_privacy_mosaic_add import ApprovedPrivacyMosaicAddCopyStore
        if not isinstance(store,ApprovedPrivacyMosaicAddCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_privacy_mosaic_add_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            left:PrivacyMosaicOffset,top:PrivacyMosaicOffset,width:PrivacyMosaicExtent,height:PrivacyMosaicExtent,size:PrivacyMosaicSize,expected_revision:Revision)->PrivacyMosaicAddCopy:
            """Set one approved native privacy mosaic addition in a new private project copy only."""
            try:return store.apply(project_id,clip_id,track_id,left,top,width,height,size,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_polygon_mask_add_preview or allow_polygon_mask_add_copy:
        from mcp_polygon_mask_add import preview_saved

        @server.tool(annotations=safety)
        def preview_polygon_mask_add(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                 points:PolygonMaskPoints,expected_revision:Revision)->PolygonMaskAddPreview:
            """Preview the exact settings for one existing native addition of one native static polygon mask."""
            try:return preview_saved(store,project_id,clip_id,track_id,points,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_polygon_mask_add_copy:
        from mcp_polygon_mask_add import ApprovedPolygonMaskAddCopyStore
        if not isinstance(store,ApprovedPolygonMaskAddCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_polygon_mask_add_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            points:PolygonMaskPoints,expected_revision:Revision)->PolygonMaskAddCopy:
            """Set one approved native static polygon mask addition in a new private project copy only."""
            try:return store.apply(project_id,clip_id,track_id,points,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_compound_mask_add_preview or allow_compound_mask_add_copy:
        from mcp_compound_mask_add import preview_saved

        @server.tool(annotations=safety)
        def preview_compound_mask_add(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                 paths:CompoundMaskPaths,expected_revision:Revision)->CompoundMaskAddPreview:
            """Preview exactly two native cubic contours intersected on an otherwise untouched still."""
            try:return preview_saved(store,project_id,clip_id,track_id,paths,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_compound_mask_add_copy:
        from mcp_compound_mask_add import ApprovedCompoundMaskAddCopyStore
        if not isinstance(store,ApprovedCompoundMaskAddCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_compound_mask_add_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            paths:CompoundMaskPaths,expected_revision:Revision)->CompoundMaskAddCopy:
            """Set one approved native compound Bézier intersection addition in a new private project copy only."""
            try:return store.apply(project_id,clip_id,track_id,paths,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_track_alpha_add_preview or allow_track_alpha_add_copy:
        from mcp_track_alpha_add import preview_saved

        @server.tool(annotations=safety)
        def preview_track_alpha_add(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                 matte_clip_id:ProjectId,matte_track_id:ProjectId,expected_revision:Revision)->TrackAlphaAddPreview:
            """Preview an alpha-only matte from a separately registered already muted PNG track."""
            try:return preview_saved(store,project_id,clip_id,track_id,matte_clip_id,matte_track_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_track_alpha_add_copy:
        from mcp_track_alpha_add import ApprovedTrackAlphaAddCopyStore
        if not isinstance(store,ApprovedTrackAlphaAddCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_track_alpha_add_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            matte_clip_id:ProjectId,matte_track_id:ProjectId,expected_revision:Revision)->TrackAlphaAddCopy:
            """Set one approved native track alpha matte addition in a new private project copy only."""
            try:return store.apply(project_id,clip_id,track_id,matte_clip_id,matte_track_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_scale_keys_preview or allow_scale_keys_copy:
        from mcp_scale_keys import preview_saved

        @server.tool(annotations=safety)
        def preview_scale_keys(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                 start_scale_percent:ScaleKeyPercent,end_scale_percent:ScaleKeyPercent,expected_revision:Revision)->ScaleKeysPreview:
            """Preview the exact settings for one existing native two exact linear native scale keys."""
            try:return preview_saved(store,project_id,clip_id,track_id,start_scale_percent,end_scale_percent,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_scale_keys_copy:
        from mcp_scale_keys import ApprovedScaleKeysCopyStore
        if not isinstance(store,ApprovedScaleKeysCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_scale_keys_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            start_scale_percent:ScaleKeyPercent,end_scale_percent:ScaleKeyPercent,expected_revision:Revision)->ScaleKeysCopy:
            """Set one approved native linear native scale key pair in a new private project copy only."""
            try:return store.apply(project_id,clip_id,track_id,start_scale_percent,end_scale_percent,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_native_stabilization:
        from mcp_native_stabilization import ApprovedNativeStabilizationStore
        if not isinstance(store,ApprovedNativeStabilizationStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_native_stabilization(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                                expected_revision:Revision,source_sha256:NativeStabilizationDigest)->NativeStabilizationCopy:
            """Analyze one approved short native source privately and save its stabilization in a new project."""
            try:return store.apply_approved_native_stabilization(project_id,clip_id,track_id,expected_revision,source_sha256)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_native_mask_track:
        from mcp_native_mask_track import ApprovedNativeMaskTrackStore
        if not isinstance(store,ApprovedNativeMaskTrackStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_native_mask_track(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                                expected_revision:Revision,source_sha256:NativeMaskTrackDigest)->NativeMaskTrackCopy:
            """Analyze one approved short native source privately and add a centered quarter-size translation rectangle in a new project."""
            try:return store.apply_approved_native_mask_track(project_id,clip_id,track_id,expected_revision,source_sha256)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_native_similarity_track:
        from mcp_native_similarity_track import ApprovedNativeSimilarityTrackStore
        if not isinstance(store,ApprovedNativeSimilarityTrackStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_native_similarity_track(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                                expected_revision:Revision,source_sha256:NativeMaskTrackDigest)->NativeSimilarityTrackCopy:
            """Analyze one approved short native source privately and add a rotation/scale rectangle (center 49%%/49%%, width 42%%, height 23%%) in a new project."""
            try:return store.apply_approved_native_similarity_track(project_id,clip_id,track_id,expected_revision,source_sha256)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_native_polygon_track:
        from mcp_native_polygon_track import ApprovedNativePolygonTrackStore
        if not isinstance(store,ApprovedNativePolygonTrackStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_native_polygon_track(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                                expected_revision:Revision,source_sha256:NativeMaskTrackDigest,points:PolygonMaskPoints)->NativePolygonTrackCopy:
            """Analyze one approved short native source privately and add the exact approved polygon translation mask in a new project."""
            try:return store.apply_approved_native_polygon_track(project_id,clip_id,track_id,expected_revision,source_sha256,points)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_silent_reverse_preview or allow_silent_reverse_copy:
        from mcp_silent_reverse import preview_saved

        @server.tool(annotations=safety)
        def preview_silent_reverse(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                 expected_revision:Revision)->SilentReversePreview:
            """Preview the exact settings for one existing native one exact native silent reverse."""
            try:return preview_saved(store,project_id,clip_id,track_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_silent_reverse_copy:
        from mcp_silent_reverse import ApprovedSilentReverseCopyStore
        if not isinstance(store,ApprovedSilentReverseCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_silent_reverse_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            expected_revision:Revision)->SilentReverseCopy:
            """Set one approved native silent video reverse in a new private project copy only."""
            try:return store.apply(project_id,clip_id,track_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_rotation_keys_preview or allow_rotation_keys_copy:
        from mcp_rotation_keys import preview_saved

        @server.tool(annotations=safety)
        def preview_rotation_keys(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                 start_rotation_degrees:RotationKeyDegrees,end_rotation_degrees:RotationKeyDegrees,expected_revision:Revision)->RotationKeysPreview:
            """Preview the exact settings for one existing native two exact linear native rotation keys."""
            try:return preview_saved(store,project_id,clip_id,track_id,start_rotation_degrees,end_rotation_degrees,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_rotation_keys_copy:
        from mcp_rotation_keys import ApprovedRotationKeysCopyStore
        if not isinstance(store,ApprovedRotationKeysCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_rotation_keys_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            start_rotation_degrees:RotationKeyDegrees,end_rotation_degrees:RotationKeyDegrees,expected_revision:Revision)->RotationKeysCopy:
            """Set one approved native linear native rotation key pair in a new private project copy only."""
            try:return store.apply(project_id,clip_id,track_id,start_rotation_degrees,end_rotation_degrees,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_position_bezier_preview or allow_position_bezier_copy:
        from mcp_position_bezier import preview_saved

        @server.tool(annotations=safety)
        def preview_position_bezier(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                 time1_percent:BezierHandlePercent,time2_percent:BezierHandlePercent,progress1_percent:BezierHandlePercent,progress2_percent:BezierHandlePercent,expected_revision:Revision)->PositionBezierPreview:
            """Preview the exact settings for one existing native an exact native position Bézier envelope."""
            try:return preview_saved(store,project_id,clip_id,track_id,time1_percent,time2_percent,progress1_percent,progress2_percent,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_position_bezier_copy:
        from mcp_position_bezier import ApprovedPositionBezierCopyStore
        if not isinstance(store,ApprovedPositionBezierCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_position_bezier_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            time1_percent:BezierHandlePercent,time2_percent:BezierHandlePercent,progress1_percent:BezierHandlePercent,progress2_percent:BezierHandlePercent,expected_revision:Revision)->PositionBezierCopy:
            """Set one approved native native position Bézier envelope in a new private project copy only."""
            try:return store.apply(project_id,clip_id,track_id,time1_percent,time2_percent,progress1_percent,progress2_percent,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_highlight_glow_preview or allow_highlight_glow_copy:
        from mcp_highlight_glow import preview_saved

        @server.tool(annotations=safety)
        def preview_highlight_glow(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                 glow_threshold:HighlightGlowThreshold,glow_radius:HighlightGlowRadius,glow_strength:HighlightGlowStrength,expected_revision:Revision)->HighlightGlowPreview:
            """Preview the exact settings for one existing native highlight glow row."""
            try:return preview_saved(store,project_id,clip_id,track_id,glow_threshold,glow_radius,glow_strength,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_highlight_glow_copy:
        from mcp_highlight_glow import ApprovedHighlightGlowCopyStore
        if not isinstance(store,ApprovedHighlightGlowCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_highlight_glow_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            glow_threshold:HighlightGlowThreshold,glow_radius:HighlightGlowRadius,glow_strength:HighlightGlowStrength,expected_revision:Revision)->HighlightGlowCopy:
            """Set one approved native highlight glow setting in a new private project copy only."""
            try:return store.apply(project_id,clip_id,track_id,glow_threshold,glow_radius,glow_strength,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_color_controls_preview or allow_color_controls_copy:
        from mcp_color_controls import preview_saved

        @server.tool(annotations=safety)
        def preview_color_controls(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                 contrast_percent:ColorContrastPercent,saturation_percent:ColorSaturationPercent,expected_revision:Revision)->ColorControlsPreview:
            """Preview an exact ordinary native clip contrast and saturation setting."""
            try:return preview_saved(store,project_id,clip_id,track_id,contrast_percent,saturation_percent,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_color_controls_copy:
        from mcp_color_controls import ApprovedColorControlsCopyStore
        if not isinstance(store,ApprovedColorControlsCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_color_controls_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            contrast_percent:ColorContrastPercent,saturation_percent:ColorSaturationPercent,expected_revision:Revision)->ColorControlsCopy:
            """Set one approved native clip contrast and saturation pair in a new private project copy only."""
            try:return store.apply(project_id,clip_id,track_id,contrast_percent,saturation_percent,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_sdr_exposure_preview or allow_sdr_exposure_copy:
        from mcp_sdr_exposure import preview_saved

        @server.tool(annotations=safety)
        def preview_sdr_exposure(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                 exposure_tenths:SdrExposureTenths,expected_revision:Revision)->SdrExposurePreview:
            """Preview an exact exposure for an existing enabled SDR grade, in tenths of an EV."""
            try:return preview_saved(store,project_id,clip_id,track_id,exposure_tenths,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_sdr_exposure_copy:
        from mcp_sdr_exposure import ApprovedSdrExposureCopyStore
        if not isinstance(store,ApprovedSdrExposureCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_sdr_exposure_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            exposure_tenths:SdrExposureTenths,expected_revision:Revision)->SdrExposureCopy:
            """Set one approved native SDR exposure value in a new private project copy only."""
            try:return store.apply(project_id,clip_id,track_id,exposure_tenths,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_title_alignment_preview or allow_title_alignment_copy:
        from mcp_title_alignment import preview_saved

        @server.tool(annotations=safety)
        def preview_title_alignment(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                    text_align:TitleAlignment,expected_revision:Revision)->TitleAlignmentPreview:
            """Preview exact saved left, center or right alignment without title content."""
            try:return preview_saved(store,project_id,clip_id,track_id,text_align,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_title_alignment_copy:
        from mcp_title_alignment import ApprovedTitleAlignmentCopyStore
        if not isinstance(store,ApprovedTitleAlignmentCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_title_alignment_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                    text_align:TitleAlignment,expected_revision:Revision)->TitleAlignmentCopy:
            """Set one reviewed alignment in a new native copy, without exposing or changing title text."""
            try:return store.apply(project_id,clip_id,track_id,text_align,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_srt_import_preview or allow_srt_import_copy:
        from mcp_srt_import import preview_saved

        @server.tool(annotations=safety)
        def preview_srt_import(project_id:ProjectId,scope:Literal['new_caption_track'],
                               srt_text:Annotated[str,Field(min_length=1,max_length=196608,strict=True)],
                               expected_revision:Revision)->SrtImportPreview:
            """Validate caller-supplied plain SRT for one new caption track, without returning cue text."""
            try:return preview_saved(store,project_id,scope,srt_text,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_srt_import_copy:
        from mcp_srt_import import ApprovedSrtImportCopyStore
        if not isinstance(store,ApprovedSrtImportCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_srt_import_copy(project_id:ProjectId,scope:Literal['new_caption_track'],
                                         srt_text:Annotated[str,Field(min_length=1,max_length=196608,strict=True)],
                                         expected_revision:Revision)->SrtImportCopy:
            """Append a track from one exact approved UTF-8 SRT digest only to a new private project."""
            try:return store.apply(project_id,scope,srt_text,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_kdenlive_stock_stack_copy:
        from mcp_kdenlive_stock_stack import ApprovedKdenliveStockStackStore
        if not isinstance(store,ApprovedKdenliveStockStackStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def preview_kdenlive_stock_stack(approval_id:NativeVisualPresetImportToken,project_id:ProjectId,
                                        clip_id:ProjectId,track_id:ProjectId,expected_revision:Revision)->KdenliveStockStackPreview:
            """Inspect one SHA-approved data-only stock XML stack for an exact plain saved still."""
            try:return store.preview(approval_id,project_id,clip_id,track_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_kdenlive_stock_stack_copy(approval_id:NativeVisualPresetImportToken,project_id:ProjectId,
                                                     clip_id:ProjectId,track_id:ProjectId,expected_revision:Revision)->KdenliveStockStackCopy:
            """Apply one approved stock H/RGB/V effect order as native metadata in a private project copy."""
            try:return store.apply(approval_id,project_id,clip_id,track_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_native_visual_preset_import_copy:
        from mcp_native_visual_preset_import import ApprovedVisualPresetImportStore
        if not isinstance(store,ApprovedVisualPresetImportStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def preview_native_visual_preset_import(approval_id:NativeVisualPresetImportToken,project_id:ProjectId,
                                                clip_id:ProjectId,track_id:ProjectId,
                                                expected_revision:Revision)->NativeVisualPresetImportPreview:
            """Check one exact staged native posterize preset and exact saved plain still. No project write."""
            try:return store.preview(approval_id,project_id,clip_id,track_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_native_visual_preset_import_copy(approval_id:NativeVisualPresetImportToken,project_id:ProjectId,
                                                           clip_id:ProjectId,track_id:ProjectId,
                                                           expected_revision:Revision)->NativeVisualPresetImportCopy:
            """Reapply an exact staged native posterize preset to a private new project from a plain still."""
            try:return store.apply(approval_id,project_id,clip_id,track_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_native_visual_preset_preview or allow_native_visual_preset:
        from mcp_native_visual_preset import preview_saved

        @server.tool(annotations=safety)
        def preview_native_visual_preset(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                         expected_revision:Revision,release:NativeVisualPresetRelease|None=None)->NativeVisualPresetPreview:
            """Check one supported existing native effect stack without returning settings, paths or media."""
            try:return preview_saved(store,project_id,clip_id,track_id,expected_revision,release)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_native_visual_preset:
        from mcp_native_visual_preset import ApprovedNativeVisualPresetStore
        if not isinstance(store,ApprovedNativeVisualPresetStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_native_visual_preset(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                                expected_revision:Revision,release:NativeVisualPresetRelease|None=None)->NativeVisualPresetReceipt:
            """Export one approved native data-only effect preset privately; return a receipt rather than JSON or paths."""
            try:return store.apply(project_id,clip_id,track_id,expected_revision,release)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_hidden_psd:
        from mcp_hidden_layer_psd import ApprovedHiddenLayerPsdStore
        if not isinstance(store,ApprovedHiddenLayerPsdStore):raise TypeError('Explicit hidden pixel export approval required')
        @server.tool(annotations=safety)
        def preview_approved_hidden_layer_psd(project_id:ProjectId,frame:StillPsdFrame,source_sha256:ThreePsdDigests,
                                              expected_revision:Revision)->HiddenPsdPreview:
            """Preview one explicitly approved three-image snapshot including one muted raster as an editable hidden layer. Hidden pixels will remain in the PSD; no PNG reads in preview."""
            try:return store.preview(project_id,frame,source_sha256,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)
        @server.tool(annotations=writes)
        def export_approved_hidden_layer_psd(project_id:ProjectId,frame:StillPsdFrame,source_sha256:ThreePsdDigests,
                                             expected_revision:Revision)->HiddenPsdReceipt:
            """Export one exact private PSD with two visible and one muted PNG layer. Warning: hidden pixels remain recoverable in this file; not redaction."""
            try:return store.apply(project_id,frame,source_sha256,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_three_psd:
        from mcp_three_layer_psd import ApprovedThreeLayerPsdStore
        if not isinstance(store,ApprovedThreeLayerPsdStore):raise TypeError('Explicit operator approval required')
        @server.tool(annotations=safety)
        def preview_approved_three_layer_psd(project_id:ProjectId,frame:StillPsdFrame,source_sha256:ThreePsdDigests,
                                             expected_revision:Revision)->ThreePsdPreview:
            """Preview exact approved three-image PSD metadata and count omitted muted tracks; no PNG reads."""
            try:return store.preview(project_id,frame,source_sha256,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)
        @server.tool(annotations=writes)
        def export_approved_three_layer_psd(project_id:ProjectId,frame:StillPsdFrame,source_sha256:ThreePsdDigests,
                                            expected_revision:Revision)->ThreePsdReceipt:
            """Export one exact native three-source binary-alpha PSD snapshot; muted layers omitted, private output only."""
            try:return store.apply(project_id,frame,source_sha256,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_still_psd_export_preview or allow_still_psd_export:
        from mcp_still_psd_export import preview_saved

        @server.tool(annotations=safety)
        def preview_still_psd_export(project_id:ProjectId,frame:StillPsdFrame,source_sha256:StillPsdDigests,
                                     expected_revision:Revision)->StillPsdExportPreview:
            """Check a bounded still frame's exact layered PSD eligibility without opening PNG files."""
            try:return preview_saved(store,project_id,frame,source_sha256,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_still_psd_export:
        from mcp_still_psd_export import ApprovedStillPsdExportStore
        if not isinstance(store,ApprovedStillPsdExportStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_still_psd_export(project_id:ProjectId,frame:StillPsdFrame,source_sha256:StillPsdDigests,
                                            expected_revision:Revision)->StillPsdExportReceipt:
            """Write one exact approved layered native still PSD to private local output."""
            try:return store.apply(project_id,frame,source_sha256,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_srt_export_preview or allow_srt_export:
        from mcp_srt_export import preview_saved

        @server.tool(annotations=safety)
        def preview_srt_export(project_id:ProjectId,scope:Literal['all_caption_tracks'],
                               expected_revision:Revision)->SrtExportPreview:
            """Count native SRT cues across every caption track, including muted or locked tracks; no cue text."""
            try:return preview_saved(store,project_id,scope,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_srt_export:
        from mcp_srt_export import ApprovedSrtExportStore
        if not isinstance(store,ApprovedSrtExportStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_srt_export(project_id:ProjectId,scope:Literal['all_caption_tracks'],
                                      expected_revision:Revision)->SrtExportReceipt:
            """Publish one exact approved native SRT privately with no cue text or output path in the response."""
            try:return store.apply(project_id,scope,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_caption_style_preview or allow_caption_style_copy:
        from mcp_caption_style import preview_saved

        @server.tool(annotations=safety)
        def preview_caption_style(project_id:ProjectId,track_id:ProjectId,
                                  style:CaptionTrackStyle,expected_revision:Revision)->CaptionStylePreview:
            """Preview all cues on one caption track adopting exactly six explicit style fields. No cue contents."""
            try:return preview_saved(store,project_id,track_id,style,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_caption_style_copy:
        from mcp_caption_style import ApprovedCaptionStyleCopyStore
        if not isinstance(store,ApprovedCaptionStyleCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_caption_style_copy(project_id:ProjectId,track_id:ProjectId,
                                       style:CaptionTrackStyle,expected_revision:Revision)->CaptionStyleCopy:
            """Apply exact approved caption styling to a new private copy, preserving cue text and timing."""
            try:return store.apply(project_id,track_id,style,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_title_motion_recipe_preview or allow_title_motion_recipe_copy:
        from mcp_title_motion_recipe import preview_saved

        @server.tool(annotations=safety)
        def preview_title_motion_recipe(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,recipe:TitleMotionRecipe,
                                        duration_frames:TitleMotionDuration,expected_revision:Revision)->TitleMotionRecipePreview:
            """Preview one existing native built-in title animation and frame duration change without showing the title."""
            try:return preview_saved(store,project_id,clip_id,track_id,recipe,duration_frames,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_title_motion_recipe_copy:
        from mcp_title_motion_recipe import ApprovedTitleMotionRecipeCopyStore
        if not isinstance(store,ApprovedTitleMotionRecipeCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_title_motion_recipe_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,recipe:TitleMotionRecipe,
                                                    duration_frames:TitleMotionDuration,expected_revision:Revision)->TitleMotionRecipeCopy:
            """Set one exact operator-approved built-in title recipe and duration in a private copy; keep title text."""
            try:return store.apply(project_id,clip_id,track_id,recipe,duration_frames,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_linked_raster_source_preview or allow_linked_raster_source_copy:
        from mcp_linked_raster_source import preview_saved

        @server.tool(annotations=safety)
        def preview_linked_raster_source(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                         target_asset_id:ProjectId,target_sha256:LinkedRasterDigest,
                                         expected_revision:Revision)->LinkedRasterSourcePreview:
            """Check exact linked raster source metadata without opening media or disclosing content."""
            try:return preview_saved(store,project_id,clip_id,track_id,target_asset_id,target_sha256,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_linked_raster_source_copy:
        from mcp_linked_raster_source import ApprovedLinkedRasterSourceCopyStore
        if not isinstance(store,ApprovedLinkedRasterSourceCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_linked_raster_source_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                                    target_asset_id:ProjectId,target_sha256:LinkedRasterDigest,
                                                    expected_revision:Revision)->LinkedRasterSourceCopy:
            """Change or restore one pinned, digest-approved compatible PNG in a new private project only."""
            try:return store.apply(project_id,clip_id,track_id,target_asset_id,target_sha256,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_vector_rectangle_bounds_preview or allow_vector_rectangle_bounds_copy:
        from mcp_vector_rectangle_bounds import preview_saved

        @server.tool(annotations=safety)
        def preview_vector_rectangle_bounds(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,bounds:VectorRectBounds,
                                            expected_revision:Revision)->VectorRectanglePreview:
            """Preview exact bounded pixel-aligned geometry of one native filled rectangle; no media reads."""
            try:return preview_saved(store,project_id,clip_id,track_id,bounds,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_vector_rectangle_bounds_copy:
        from mcp_vector_rectangle_bounds import ApprovedVectorRectangleBoundsCopyStore
        if not isinstance(store,ApprovedVectorRectangleBoundsCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_vector_rectangle_bounds_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                                       bounds:VectorRectBounds,expected_revision:Revision)->VectorRectangleCopy:
            """Update one exact native rectangle's vector bounds and generated raster only in a private copy."""
            try:return store.apply(project_id,clip_id,track_id,bounds,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_stamp_clone_preview or allow_stamp_clone_copy:
        from mcp_stamp_clone import preview_saved

        @server.tool(annotations=safety)
        def preview_stamp_clone(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                 source_x:StampCloneCoordinate,source_y:StampCloneCoordinate,target_x:StampCloneCoordinate,
                                 target_y:StampCloneCoordinate,radius:StampCloneRadius,source_sha256:LinkedRasterDigest,
                                 expected_revision:Revision)->StampClonePreview:
            """Check one clone geometry on a saved plain artwork clip; no image reads."""
            try:return preview_saved(store,project_id,clip_id,track_id,source_x,source_y,target_x,target_y,
                                     radius,source_sha256,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_stamp_clone_copy:
        from mcp_stamp_clone import ApprovedStampCloneCopyStore
        if not isinstance(store,ApprovedStampCloneCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_stamp_clone_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                             source_x:StampCloneCoordinate,source_y:StampCloneCoordinate,target_x:StampCloneCoordinate,
                                             target_y:StampCloneCoordinate,radius:StampCloneRadius,source_sha256:LinkedRasterDigest,
                                             expected_revision:Revision)->StampCloneCopy:
            """Add one approved native clone circle to a retouch layer on verified geometric artwork."""
            try:return store.apply(project_id,clip_id,track_id,source_x,source_y,target_x,target_y,radius,
                                   source_sha256,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_brush_dab_add_preview or allow_brush_dab_add_copy:
        from mcp_brush_dab_add import preview_saved

        @server.tool(annotations=safety)
        def preview_brush_dab_add(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,x:BrushDabCenter,
                                  y:BrushDabCenter,color_hex:BrushDabColor,diameter:Literal[48],
                                  source_sha256:LinkedRasterDigest,expected_revision:Revision)->BrushDabAddPreview:
            """Check an isolated 48 px native mouse dab on transparent artwork; no media reads."""
            try:return preview_saved(store,project_id,clip_id,track_id,x,y,color_hex,diameter,source_sha256,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_brush_dab_add_copy:
        from mcp_brush_dab_add import ApprovedBrushDabAddCopyStore
        if not isinstance(store,ApprovedBrushDabAddCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_brush_dab_add_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                              x:BrushDabCenter,y:BrushDabCenter,color_hex:BrushDabColor,diameter:Literal[48],
                                              source_sha256:LinkedRasterDigest,expected_revision:Revision)->BrushDabAddCopy:
            """Add exactly one approved isolated native dab in a private transparent artwork copy."""
            try:return store.apply(project_id,clip_id,track_id,x,y,color_hex,diameter,source_sha256,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_brush_dab_remove_preview or allow_brush_dab_remove_copy:
        from mcp_brush_dab_remove import preview_saved

        @server.tool(annotations=safety)
        def preview_brush_dab_remove(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,stroke_number:BrushDabNumber,
                                     source_sha256:LinkedRasterDigest,expected_revision:Revision)->BrushDabRemovePreview:
            """Check one isolated dab in native transparent brush artwork; no files read."""
            try:return preview_saved(store,project_id,clip_id,track_id,stroke_number,source_sha256,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_brush_dab_remove_copy:
        from mcp_brush_dab_remove import ApprovedBrushDabRemoveCopyStore
        if not isinstance(store,ApprovedBrushDabRemoveCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_brush_dab_remove_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                                 stroke_number:BrushDabNumber,source_sha256:LinkedRasterDigest,
                                                 expected_revision:Revision)->BrushDabRemoveCopy:
            """Remove exactly one approved isolated native artwork dab in a private project copy."""
            try:return store.apply(project_id,clip_id,track_id,stroke_number,source_sha256,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_region_rectangle_fill_preview or allow_region_rectangle_fill_copy:
        from mcp_region_rectangle_fill import preview_saved

        @server.tool(annotations=safety)
        def preview_region_rectangle_fill(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,bounds:VectorRectBounds,
                                          color_hex:SolidFillColorHex,source_sha256:LinkedRasterDigest,
                                          expected_revision:Revision)->RegionRectangleFillPreview:
            """Check a same-region-only native rectangle fill recolor from saved metadata; no media reads."""
            try:return preview_saved(store,project_id,clip_id,track_id,bounds,color_hex,source_sha256,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_region_rectangle_fill_copy:
        from mcp_region_rectangle_fill import ApprovedRegionRectangleFillCopyStore
        if not isinstance(store,ApprovedRegionRectangleFillCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_region_rectangle_fill_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                                     bounds:VectorRectBounds,color_hex:SolidFillColorHex,
                                                     source_sha256:LinkedRasterDigest,expected_revision:Revision)->RegionRectangleFillCopy:
            """Recolor one exact existing covered rectangle over the approved source in a new private copy."""
            try:return store.apply(project_id,clip_id,track_id,bounds,color_hex,source_sha256,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_solid_fill_color_preview or allow_solid_fill_color_copy:
        from mcp_solid_fill_color import preview_saved

        @server.tool(annotations=safety)
        def preview_solid_fill_color(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,color_hex:SolidFillColorHex,
                                     expected_revision:Revision)->SolidFillColorPreview:
            """Preview the color of a single opaque native solid fill at this saved revision without opening assets."""
            try:return preview_saved(store,project_id,clip_id,track_id,color_hex,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_solid_fill_color_copy:
        from mcp_solid_fill_color import ApprovedSolidFillColorCopyStore
        if not isinstance(store,ApprovedSolidFillColorCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_solid_fill_color_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,color_hex:SolidFillColorHex,
                                                expected_revision:Revision)->SolidFillColorCopy:
            """Publish one generated native solid fill in an approved private copy; do not change any original assets."""
            try:return store.apply(project_id,clip_id,track_id,color_hex,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_title_text_preview or allow_title_text_copy:
        from mcp_title_text import preview_saved

        @server.tool(annotations=safety)
        def preview_title_text(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                              replacement_text:ReplacementTitleText,expected_revision:Revision)->TitleTextPreview:
            """Preview eligibility for literal replacement of an ordinary title without revealing either text."""
            try:return preview_saved(store,project_id,clip_id,track_id,replacement_text,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_title_text_copy:
        from mcp_title_text import ApprovedTitleTextCopyStore
        if not isinstance(store,ApprovedTitleTextCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_title_text_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                         replacement_text:ReplacementTitleText,expected_revision:Revision)->TitleTextCopy:
            """Apply only the exact UTF-8 replacement approved by the operator's digest, to a private new copy."""
            try:return store.apply(project_id,clip_id,track_id,replacement_text,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_title_spacing_preview or allow_title_spacing_copy:
        from mcp_title_spacing import preview_saved

        @server.tool(annotations=safety)
        def preview_title_spacing(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                    line_spacing:TitleSpacing,expected_revision:Revision)->TitleSpacingPreview:
            """Preview exact saved line spacing in pixels without title content."""
            try:return preview_saved(store,project_id,clip_id,track_id,line_spacing,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_title_spacing_copy:
        from mcp_title_spacing import ApprovedTitleSpacingCopyStore
        if not isinstance(store,ApprovedTitleSpacingCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_title_spacing_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                    line_spacing:TitleSpacing,expected_revision:Revision)->TitleSpacingCopy:
            """Set one reviewed line spacing in a new native copy, without exposing or changing title text."""
            try:return store.apply(project_id,clip_id,track_id,line_spacing,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_image_outline_width_preview or allow_image_outline_width_copy:
        from mcp_image_outline_width import preview_saved

        @server.tool(annotations=safety)
        def preview_image_outline_width(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                    width_px:ImageOutlineWidth,expected_revision:Revision)->ImageOutlineWidthPreview:
            """Preview existing enabled still-image outline width; no asset reads."""
            try:return preview_saved(store,project_id,clip_id,track_id,width_px,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_image_outline_width_copy:
        from mcp_image_outline_width import ApprovedImageOutlineWidthCopyStore
        if not isinstance(store,ApprovedImageOutlineWidthCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_image_outline_width_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                    width_px:ImageOutlineWidth,expected_revision:Revision)->ImageOutlineWidthCopy:
            """Set one reviewed outline width in a private copy, without changing any asset."""
            try:return store.apply(project_id,clip_id,track_id,width_px,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_layer_blend_mode_preview or allow_layer_blend_mode_copy:
        from mcp_layer_blend_mode import preview_saved

        @server.tool(annotations=safety)
        def preview_layer_blend_mode(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                    blend_mode:LayerBlendMode,expected_revision:Revision)->LayerBlendModePreview:
            """Preview an ordinary still-image blend mode; no asset reads."""
            try:return preview_saved(store,project_id,clip_id,track_id,blend_mode,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_layer_blend_mode_copy:
        from mcp_layer_blend_mode import ApprovedLayerBlendModeCopyStore
        if not isinstance(store,ApprovedLayerBlendModeCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_layer_blend_mode_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                    blend_mode:LayerBlendMode,expected_revision:Revision)->LayerBlendModeCopy:
            """Set one reviewed blend mode in a private copy, without changing any asset."""
            try:return store.apply(project_id,clip_id,track_id,blend_mode,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_title_font_availability:
        from mcp_title_font_availability import ApprovedTitleFontAvailabilityStore
        if not isinstance(store,ApprovedTitleFontAvailabilityStore):raise TypeError('Explicit operator approval required')

        @server.tool(annotations=safety)
        def inspect_approved_title_font_availability(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                                     expected_revision:Revision)->TitleFontAvailability:
            """Report one exact saved title's native font availability without returning family names or title content."""
            try:return store.inspect(project_id,clip_id,track_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_title_font_preview or allow_title_font_copy:
        from mcp_title_font import preview_saved

        @server.tool(annotations=safety)
        def preview_title_font(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                    font_family:TitleFont,expected_revision:Revision)->TitleFontPreview:
            """Preview exact saved built-in system title font family without title content."""
            try:return preview_saved(store,project_id,clip_id,track_id,font_family,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_title_font_copy:
        from mcp_title_font import ApprovedTitleFontCopyStore
        if not isinstance(store,ApprovedTitleFontCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_title_font_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                    font_family:TitleFont,expected_revision:Revision)->TitleFontCopy:
            """Set one reviewed font family in a new native copy, without exposing or changing title text."""
            try:return store.apply(project_id,clip_id,track_id,font_family,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_title_color_preview or allow_title_color_copy:
        @server.tool(annotations=safety)
        def preview_title_color(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                               color_hex:TitleColorHex,expected_revision:Revision)->TitleColorPreview:
            """Preview a saved ordinary title's exact RGB color; no text or media reads in the response."""
            try:return store.preview_title_color(project_id,clip_id,track_id,color_hex,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_title_color_copy:
        from mcp_split_copy_store import ApprovedTitleColorCopyStore
        if not isinstance(store,ApprovedTitleColorCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_title_color_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                           color_hex:TitleColorHex,expected_revision:Revision)->TitleColorCopy:
            """Set one reviewed ordinary title color in a new native copy, without exposing or changing text."""
            try:return store.apply_approved_title_color_copy(project_id,clip_id,track_id,color_hex,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_audio_fades_preview or allow_audio_fades_copy:
        @server.tool(annotations=safety)
        def preview_audio_fades(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                fade_in_frames:FadeFrameCount,fade_out_frames:FadeFrameCount,
                                expected_revision:Revision)->AudioFadesPreview:
            """Preview an ordinary audio clip's exact fade pair in timeline frames; no audio reads."""
            try:return store.preview_audio_fades(project_id,clip_id,track_id,fade_in_frames,fade_out_frames,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_audio_fades_copy:
        from mcp_split_copy_store import ApprovedAudioFadesCopyStore
        if not isinstance(store,ApprovedAudioFadesCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_audio_fades_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            fade_in_frames:FadeFrameCount,fade_out_frames:FadeFrameCount,
                                            expected_revision:Revision)->AudioFadesCopy:
            """Apply both reviewed fade durations in a new native project; never touch media."""
            try:return store.apply_approved_audio_fades_copy(project_id,clip_id,track_id,fade_in_frames,fade_out_frames,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_video_fades_preview or allow_video_fades_copy:
        @server.tool(annotations=safety)
        def preview_video_fades(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                fade_in_frames:FadeFrameCount,fade_out_frames:FadeFrameCount,
                                expected_revision:Revision)->VideoFadesPreview:
            """Preview the exact timeline-frame fade pair on one plain video or image clip, without media reads."""
            try:return store.preview_video_fades(project_id,clip_id,track_id,fade_in_frames,fade_out_frames,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_video_fades_copy:
        from mcp_split_copy_store import ApprovedVideoFadesCopyStore
        if not isinstance(store,ApprovedVideoFadesCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_video_fades_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            fade_in_frames:FadeFrameCount,fade_out_frames:FadeFrameCount,
                                            expected_revision:Revision)->VideoFadesCopy:
            """Apply both reviewed fade durations in a new native project; never touch media."""
            try:return store.apply_approved_video_fades_copy(project_id,clip_id,track_id,fade_in_frames,fade_out_frames,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_dissolve_preview or allow_dissolve_copy:
        @server.tool(annotations=safety)
        def preview_dissolve(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                from_clip_id:ProjectId,duration_frames:DissolveFrameCount,
                                expected_revision:Revision)->DissolvePreview:
            """Preview a whole-frame opaque dissolve across two existing clips, without moving them."""
            try:return store.preview_dissolve(project_id,clip_id,track_id,from_clip_id,duration_frames,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_dissolve_copy:
        from mcp_split_copy_store import ApprovedDissolveCopyStore
        if not isinstance(store,ApprovedDissolveCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_dissolve_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            from_clip_id:ProjectId,duration_frames:DissolveFrameCount,
                                            expected_revision:Revision)->DissolveCopy:
            """Apply one approved opaque dissolve in a private copy; never move clips or change audio."""
            try:return store.apply_approved_dissolve_copy(project_id,clip_id,track_id,from_clip_id,duration_frames,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_wipe_preview or allow_wipe_copy:
        @server.tool(annotations=safety)
        def preview_wipe(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                from_clip_id:ProjectId,duration_frames:DissolveFrameCount,transition_kind:WipeKind,
                                expected_revision:Revision)->WipePreview:
            """Preview a directional whole-frame wipe across two existing clips, without moving them."""
            try:return store.preview_wipe(project_id,clip_id,track_id,from_clip_id,duration_frames,transition_kind,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_wipe_copy:
        from mcp_split_copy_store import ApprovedWipeCopyStore
        if not isinstance(store,ApprovedWipeCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_wipe_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            from_clip_id:ProjectId,duration_frames:DissolveFrameCount,transition_kind:WipeKind,
                                            expected_revision:Revision)->WipeCopy:
            """Apply one approved directional wipe in a private copy; never move clips or change audio."""
            try:return store.apply_approved_wipe_copy(project_id,clip_id,track_id,from_clip_id,duration_frames,transition_kind,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_spatial_transition_preview or allow_spatial_transition_copy:
        @server.tool(annotations=safety)
        def preview_spatial_transition(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                from_clip_id:ProjectId,duration_frames:DissolveFrameCount,transition_kind:SpatialTransitionKind,
                                expected_revision:Revision)->SpatialTransitionPreview:
            """Preview a whole-frame native push or slide across two existing clips, without moving them."""
            try:return store.preview_spatial_transition(project_id,clip_id,track_id,from_clip_id,duration_frames,transition_kind,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_spatial_transition_copy:
        from mcp_split_copy_store import ApprovedSpatialTransitionCopyStore
        if not isinstance(store,ApprovedSpatialTransitionCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_spatial_transition_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            from_clip_id:ProjectId,duration_frames:DissolveFrameCount,transition_kind:SpatialTransitionKind,
                                            expected_revision:Revision)->SpatialTransitionCopy:
            """Apply one approved push or slide in a private copy; never move clips or change audio."""
            try:return store.apply_approved_spatial_transition_copy(project_id,clip_id,track_id,from_clip_id,duration_frames,transition_kind,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_color_dip_preview or allow_color_dip_copy:
        @server.tool(annotations=safety)
        def preview_color_dip(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                from_clip_id:ProjectId,duration_frames:DissolveFrameCount,transition_kind:ColorDipKind,
                                expected_revision:Revision)->ColorDipPreview:
            """Preview a whole-frame native dip to black or white across two existing clips, without moving them."""
            try:return store.preview_color_dip(project_id,clip_id,track_id,from_clip_id,duration_frames,transition_kind,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_color_dip_copy:
        from mcp_split_copy_store import ApprovedColorDipCopyStore
        if not isinstance(store,ApprovedColorDipCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_color_dip_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            from_clip_id:ProjectId,duration_frames:DissolveFrameCount,transition_kind:ColorDipKind,
                                            expected_revision:Revision)->ColorDipCopy:
            """Apply one approved dip to black or white in a private copy; never move clips or change audio."""
            try:return store.apply_approved_color_dip_copy(project_id,clip_id,track_id,from_clip_id,duration_frames,transition_kind,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_motion_match_preview or allow_motion_match_copy:
        @server.tool(annotations=safety)
        def preview_motion_match(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                from_clip_id:ProjectId,duration_frames:MotionMatchFrames,dx_percent:MotionMatchPercent,dy_percent:MotionMatchPercent,
                                expected_revision:Revision)->MotionMatchPreview:
            """Preview a whole-frame native motion match across two existing clips, without moving them."""
            try:return store.preview_motion_match(project_id,clip_id,track_id,from_clip_id,duration_frames,dx_percent,dy_percent,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_motion_match_copy:
        from mcp_split_copy_store import ApprovedMotionMatchCopyStore
        if not isinstance(store,ApprovedMotionMatchCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_motion_match_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            from_clip_id:ProjectId,duration_frames:MotionMatchFrames,dx_percent:MotionMatchPercent,dy_percent:MotionMatchPercent,
                                            expected_revision:Revision)->MotionMatchCopy:
            """Apply one approved motion match in a private copy; never move clips or change audio."""
            try:return store.apply_approved_motion_match_copy(project_id,clip_id,track_id,from_clip_id,duration_frames,dx_percent,dy_percent,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_clip_position_preview or allow_clip_position_copy:
        @server.tool(annotations=safety)
        def preview_clip_position(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                  x_percent:PositionPercent,y_percent:PositionPercent,
                                  expected_revision:Revision)->ClipPositionPreview:
            """Preview a saved ordinary clip's exact X/Y frame-percent pair without processing pixels."""
            try:return store.preview_clip_position(project_id,clip_id,track_id,x_percent,y_percent,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_clip_position_copy:
        from mcp_split_copy_store import ApprovedClipPositionCopyStore
        if not isinstance(store,ApprovedClipPositionCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_clip_position_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                              x_percent:PositionPercent,y_percent:PositionPercent,
                                              expected_revision:Revision)->ClipPositionCopy:
            """Set both reviewed X/Y coordinates in a new native project only; never touch media."""
            try:return store.apply_approved_clip_position_copy(project_id,clip_id,track_id,x_percent,y_percent,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_position_keys_preview or allow_position_keys_copy:
        @server.tool(annotations=safety)
        def preview_position_keys(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                  start_x_percent:PositionPercent,start_y_percent:PositionPercent,
                                  end_x_percent:PositionPercent,end_y_percent:PositionPercent,
                                  expected_revision:Revision)->PositionKeysPreview:
            """Preview a saved ordinary clip's exact X/Y frame-percent pair without processing pixels."""
            try:return store.preview_position_keys(project_id,clip_id,track_id,start_x_percent,start_y_percent,end_x_percent,end_y_percent,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_position_keys_copy:
        from mcp_split_copy_store import ApprovedPositionKeysCopyStore
        if not isinstance(store,ApprovedPositionKeysCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_position_keys_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                              start_x_percent:PositionPercent,start_y_percent:PositionPercent,
                                  end_x_percent:PositionPercent,end_y_percent:PositionPercent,
                                              expected_revision:Revision)->PositionKeysCopy:
            """Set both reviewed X/Y coordinates in a new native project only; never touch media."""
            try:return store.apply_approved_position_keys_copy(project_id,clip_id,track_id,start_x_percent,start_y_percent,end_x_percent,end_y_percent,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_opacity_keys_preview or allow_opacity_keys_copy:
        @server.tool(annotations=safety)
        def preview_opacity_keys(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                  start_opacity_percent:PositionPercent,end_opacity_percent:PositionPercent,
                                  expected_revision:Revision)->OpacityKeysPreview:
            """Preview a saved ordinary clip's exact opacity frame-percent pair without processing pixels."""
            try:return store.preview_opacity_keys(project_id,clip_id,track_id,start_opacity_percent,end_opacity_percent,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_opacity_keys_copy:
        from mcp_split_copy_store import ApprovedOpacityKeysCopyStore
        if not isinstance(store,ApprovedOpacityKeysCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_opacity_keys_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                              start_opacity_percent:PositionPercent,end_opacity_percent:PositionPercent,
                                              expected_revision:Revision)->OpacityKeysCopy:
            """Set both reviewed opacity coordinates in a new native project only; never touch media."""
            try:return store.apply_approved_opacity_keys_copy(project_id,clip_id,track_id,start_opacity_percent,end_opacity_percent,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_brightness_keys_preview or allow_brightness_keys_copy:
        @server.tool(annotations=safety)
        def preview_brightness_keys(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                  start_brightness_percent:BrightnessPercent,end_brightness_percent:BrightnessPercent,
                                  expected_revision:Revision)->BrightnessKeysPreview:
            """Preview a saved ordinary clip's exact brightness endpoint percentages without processing pixels."""
            try:return store.preview_brightness_keys(project_id,clip_id,track_id,start_brightness_percent,end_brightness_percent,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_brightness_keys_copy:
        from mcp_split_copy_store import ApprovedBrightnessKeysCopyStore
        if not isinstance(store,ApprovedBrightnessKeysCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_brightness_keys_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                              start_brightness_percent:BrightnessPercent,end_brightness_percent:BrightnessPercent,
                                              expected_revision:Revision)->BrightnessKeysCopy:
            """Set both reviewed brightness keys in a new native project only; never touch media."""
            try:return store.apply_approved_brightness_keys_copy(project_id,clip_id,track_id,start_brightness_percent,end_brightness_percent,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_position_ease_preview or allow_position_ease_copy:
        @server.tool(annotations=safety)
        def preview_position_ease(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                  easing:PositionEaseMode,
                                  expected_revision:Revision)->PositionEasePreview:
            """Preview a saved ordinary clip's exact X/Y frame-percent pair without processing pixels."""
            try:return store.preview_position_ease(project_id,clip_id,track_id,easing,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_position_ease_copy:
        from mcp_split_copy_store import ApprovedPositionEaseCopyStore
        if not isinstance(store,ApprovedPositionEaseCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_position_ease_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                              easing:PositionEaseMode,
                                              expected_revision:Revision)->PositionEaseCopy:
            """Set both reviewed X/Y coordinates in a new native project only; never touch media."""
            try:return store.apply_approved_position_ease_copy(project_id,clip_id,track_id,easing,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_motion_split_preview or allow_motion_split_copy:
        @server.tool(annotations=safety)
        def preview_motion_split(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                  at_frame:Frame,
                                  expected_revision:Revision)->MotionSplitPreview:
            """Preview an exact interior-frame split of a plain two-linear-key still path."""
            try:return store.preview_motion_split(project_id,clip_id,track_id,at_frame,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_motion_split_copy:
        from mcp_split_copy_store import ApprovedMotionSplitCopyStore
        if not isinstance(store,ApprovedMotionSplitCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_motion_split_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                              at_frame:Frame,
                                              expected_revision:Revision)->MotionSplitCopy:
            """Split the exact approved still in a new private project; preserve the position path and source."""
            try:return store.apply_approved_motion_split_copy(project_id,clip_id,track_id,at_frame,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_clip_rotation_preview or allow_clip_rotation_copy:
        @server.tool(annotations=safety)
        def preview_clip_rotation(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                rotation_degrees:RotationDegrees,expected_revision:Revision)->ClipRotationPreview:
            """Preview one exact saved clip's stored rotation value without processing frames."""
            try:return store.preview_clip_rotation(project_id,clip_id,track_id,rotation_degrees,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_clip_rotation_copy:
        from mcp_split_copy_store import ApprovedClipRotationCopyStore
        if not isinstance(store,ApprovedClipRotationCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_clip_rotation_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                            rotation_degrees:RotationDegrees,expected_revision:Revision)->ClipRotationCopy:
            """Set one reviewed rotation value in a new native project only; never touch media."""
            try:return store.apply_approved_clip_rotation_copy(project_id,clip_id,track_id,rotation_degrees,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_track_rename_preview or allow_track_rename_copy:
        from mcp_track_rename import TrackRenameStore
        if not isinstance(store,TrackRenameStore):raise TypeError('Explicit track rename preview opt-in required')

        @server.tool(annotations=safety)
        def preview_track_rename(project_id:ProjectId,track_id:ProjectId,label:TrackRenameLabel,
                                 expected_revision:Revision)->TrackRenamePreview:
            """Validate an exact operator-supplied track label without disclosing labels."""
            try:return store.preview_track_rename(project_id,track_id,label,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_track_rename_copy:
        from mcp_track_rename import ApprovedTrackRenameStore
        if not isinstance(store,ApprovedTrackRenameStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_track_rename_copy(project_id:ProjectId,track_id:ProjectId,label:TrackRenameLabel,
                                             expected_revision:Revision)->TrackRenameCopy:
            """Save one exact operator-supplied label to an approved track in a new copy."""
            try:return store.apply_approved_track_rename_copy(project_id,track_id,label,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_track_lock_preview or allow_track_lock_copy:
        from mcp_track_lock import TrackLockStore
        if not isinstance(store,TrackLockStore):raise TypeError('Explicit track lock preview opt-in required')

        @server.tool(annotations=safety)
        def preview_track_lock(project_id:ProjectId,track_id:ProjectId,locked:ExactBoolean,
                               expected_revision:Revision)->TrackLockPreview:
            """Preview one native track editor lock state change in a saved project."""
            try:return store.preview_track_lock(project_id,track_id,locked,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_track_lock_copy:
        from mcp_track_lock import ApprovedTrackLockStore
        if not isinstance(store,ApprovedTrackLockStore):raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_track_lock_copy(project_id:ProjectId,track_id:ProjectId,locked:ExactBoolean,
                                           expected_revision:Revision)->TrackLockCopy:
            """Write one exact approved native lock value into a distinct private project."""
            try:return store.apply_approved_track_lock_copy(project_id,track_id,locked,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_track_mute_preview or allow_track_mute_copy:
        @server.tool(annotations=safety)
        def preview_track_mute(project_id:ProjectId,track_id:ProjectId,muted:ExactBoolean,
                               expected_revision:Revision)->TrackMutePreview:
            """Preview one exact saved track's mute/visibility boolean, not playback or meter state."""
            try:return store.preview_track_mute(project_id,track_id,muted,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_track_mute_copy:
        from mcp_split_copy_store import ApprovedTrackMuteCopyStore
        if not isinstance(store,ApprovedTrackMuteCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_track_mute_copy(project_id:ProjectId,track_id:ProjectId,muted:ExactBoolean,
                                           expected_revision:Revision)->TrackMuteCopy:
            """Set one reviewed mute boolean in a new native project only; never touch media."""
            try:return store.apply_approved_track_mute_copy(project_id,track_id,muted,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_track_gain_preview or allow_track_gain_copy:
        @server.tool(annotations=safety)
        def preview_track_gain(project_id:ProjectId,track_id:ProjectId,gain_tenths_db:GainTenthsDb,
                               expected_revision:Revision)->TrackGainPreview:
            """Preview a saved track's exact gain change in signed tenths of a decibel. No audio analysis."""
            try:return store.preview_track_gain(project_id,track_id,gain_tenths_db,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_track_gain_copy:
        from mcp_split_copy_store import ApprovedTrackGainCopyStore
        if not isinstance(store,ApprovedTrackGainCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_track_gain_copy(project_id:ProjectId,track_id:ProjectId,gain_tenths_db:GainTenthsDb,
                                           expected_revision:Revision)->TrackGainCopy:
            """Set one reviewed track gain in a new project copy, leaving audio and all original files untouched."""
            try:return store.apply_approved_track_gain_copy(project_id,track_id,gain_tenths_db,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_slide_preview or allow_slide_copy:
        @server.tool(annotations=safety)
        def preview_slide_clip(project_id:ProjectId,left_clip_id:ProjectId,center_clip_id:ProjectId,
                               right_clip_id:ProjectId,track_id:ProjectId,delta_frames:SignedFrame,
                               expected_revision:Revision)->SlidePreview:
            """Preview the selected middle clip sliding between exactly two adjacent clips."""
            try:return store.preview_slide_clip(project_id,left_clip_id,center_clip_id,right_clip_id,
                                                 track_id,delta_frames,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_slide_copy:
        from mcp_split_copy_store import ApprovedSlideCopyStore
        if not isinstance(store,ApprovedSlideCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_slide_copy(project_id:ProjectId,left_clip_id:ProjectId,center_clip_id:ProjectId,
                                       right_clip_id:ProjectId,track_id:ProjectId,delta_frames:SignedFrame,
                                       expected_revision:Revision)->SlideCopy:
            """Slide one exact ordered clip triple in a new native project copy only."""
            try:return store.apply_approved_slide_copy(project_id,left_clip_id,center_clip_id,right_clip_id,
                                                       track_id,delta_frames,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_roll_preview or allow_roll_copy:
        @server.tool(annotations=safety)
        def preview_roll_cut(project_id:ProjectId,left_clip_id:ProjectId,right_clip_id:ProjectId,
                             track_id:ProjectId,delta_frames:SignedFrame,expected_revision:Revision)->RollPreview:
            """Preview rolling the shared boundary between exactly two ordered adjacent A/V clips."""
            try:return store.preview_roll_cut(project_id,left_clip_id,right_clip_id,track_id,delta_frames,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_roll_copy:
        from mcp_split_copy_store import ApprovedRollCopyStore
        if not isinstance(store,ApprovedRollCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_roll_copy(project_id:ProjectId,left_clip_id:ProjectId,right_clip_id:ProjectId,
                                     track_id:ProjectId,delta_frames:SignedFrame,expected_revision:Revision)->RollCopy:
            """Roll one exact adjacent cut pair atomically in a new native project only."""
            try:return store.apply_approved_roll_copy(project_id,left_clip_id,right_clip_id,track_id,delta_frames,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_slip_preview or allow_slip_copy:
        @server.tool(annotations=safety)
        def preview_slip_clip(project_id:ProjectId,clip_id:ProjectId,
                              delta_frames:SignedFrame,
                              expected_revision:Revision)->SlipPreview:
            """Preview an ordinary A/V clip's signed source window shift, preserving timeline timing."""
            try:return store.preview_slip_clip(project_id,clip_id,delta_frames,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_slip_copy:
        from mcp_split_copy_store import ApprovedSlipCopyStore
        if not isinstance(store,ApprovedSlipCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_slip_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                     delta_frames:SignedFrame,
                                     expected_revision:Revision)->SlipCopy:
            """Shift one reviewed clip's source window in a new native project copy only."""
            try:return store.apply_approved_slip_copy(project_id,clip_id,track_id,delta_frames,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_marker_omit_preview or allow_marker_omit_copy:
        @server.tool(annotations=safety)
        def preview_marker_omission(project_id:ProjectId,marker_id:ProjectId,
                                    expected_revision:Revision)->MarkerOmissionPreview:
            """Identify one marker and its frame for possible omission in a new copy; no labels."""
            try:return store.preview_marker_omission(project_id,marker_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_marker_omit_copy:
        from mcp_split_copy_store import ApprovedMarkerOmitCopyStore
        if not isinstance(store,ApprovedMarkerOmitCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_marker_omit_copy(project_id:ProjectId,marker_id:ProjectId,frame:Frame,
                                            expected_revision:Revision)->MarkerOmitCopy:
            """Omit one exact approved marker in a new native copy. Never delete or overwrite a file."""
            try:return store.apply_approved_marker_omit_copy(project_id,marker_id,frame,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_marker_move_preview or allow_marker_move_copy:
        @server.tool(annotations=safety)
        def preview_marker_move(project_id:ProjectId,marker_id:ProjectId,target_frame:Frame,
                                expected_revision:Revision)->MarkerMovePreview:
            """Preview one existing marker's exact move without reading a label or changing a project."""
            try:return store.preview_marker_move(project_id,marker_id,target_frame,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_marker_move_copy:
        from mcp_split_copy_store import ApprovedMarkerMoveCopyStore
        if not isinstance(store,ApprovedMarkerMoveCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_marker_move_copy(project_id:ProjectId,marker_id:ProjectId,target_frame:Frame,
                                            expected_revision:Revision)->MarkerMoveCopy:
            """Move one exact existing marker in a new native copy, without changing its name."""
            try:return store.apply_approved_marker_move_copy(project_id,marker_id,target_frame,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_marker_preview or allow_marker_copy:
        @server.tool(annotations=safety)
        def preview_marker_placement(project_id:ProjectId,frame:Frame,marker_kind:Literal['plain'],
                                     expected_revision:Revision)->MarkerPlacementPreview:
            """Read the exact saved revision's capacity and allow one plain marker, without exposing text."""
            try:return store.preview_marker_placement(project_id,frame,marker_kind,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_marker_copy:
        from mcp_split_copy_store import ApprovedMarkerCopyStore
        if not isinstance(store,ApprovedMarkerCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_marker_copy(project_id:ProjectId,frame:Frame,marker_kind:Literal['plain'],
                                       expected_revision:Revision)->MarkerCopy:
            """Create one native copy with a fixed-name marker at the exact approved frame. Never overwrite."""
            try:return store.apply_approved_marker_copy(project_id,frame,marker_kind,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_multicam_fixed_audio:
        from mcp_multicam_fixed_audio import ApprovedMulticamFixedAudioStore
        if not isinstance(store,ApprovedMulticamFixedAudioStore):raise TypeError('Explicit operator opt-in required')

        @server.tool(annotations=safety)
        def get_approved_multicam_fixed_audio(project_id:ProjectId,group_id:ProjectId,audio_clip_id:ProjectId,
                                              expected_revision:Revision)->ApprovedMulticamFixedAudio:
            """Check one explicitly approved saved full-span native fixed audio route; no media is read."""
            try:return store.get_approved_multicam_fixed_audio(project_id,group_id,audio_clip_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_multicam_insert_preview or allow_multicam_insert_copy:
        from mcp_multicam_insert import ApprovedMulticamInsertStore, MulticamInsertPreviewStore
        if not isinstance(store,MulticamInsertPreviewStore):raise TypeError('Explicit opt-in required')

        @server.tool(annotations=safety)
        def preview_multicam_insert(project_id:ProjectId,track_id:ProjectId,plan:MulticamInsertPlan,
                                    expected_revision:Revision)->MulticamInsertPreview:
            """Preview two or three initial native multicam cuts at exact reviewed frame units, without media access."""
            try:return store.preview_multicam_insert(project_id,track_id,plan,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

        if allow_multicam_insert_copy:
            if not isinstance(store,ApprovedMulticamInsertStore):raise TypeError('Explicit operator approval required')
            writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

            @server.tool(annotations=writes)
            def apply_approved_multicam_insert_copy(project_id:ProjectId,track_id:ProjectId,plan:MulticamInsertPlan,
                                                    expected_revision:Revision)->MulticamInsertCopy:
                """Place one exact approved initial multicam switch list in a new private project only."""
                try:return store.apply_approved_multicam_insert_copy(project_id,track_id,plan,expected_revision)
                except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_multicam_angle_preview or allow_multicam_angle_copy:
        from mcp_multicam_angle_switch import ApprovedMulticamAngleStore, MulticamAnglePreviewStore
        if not isinstance(store,MulticamAnglePreviewStore):raise TypeError('Explicit opt-in required')

        @server.tool(annotations=safety)
        def preview_multicam_angle(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,angle:MulticamAngleIndex,
                                   expected_revision:Revision)->MulticamAnglePreview:
            """Preview exact saved multicam angle reselection and half-open source range; no media access."""
            try:return store.preview_multicam_angle(project_id,clip_id,track_id,angle,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

        if allow_multicam_angle_copy:
            if not isinstance(store,ApprovedMulticamAngleStore):raise TypeError('Explicit operator approval required')
            writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

            @server.tool(annotations=writes)
            def apply_approved_multicam_angle_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                                   angle:MulticamAngleIndex,expected_revision:Revision)->MulticamAngleCopy:
                """Switch one approved saved native multicam angle only in a new private project."""
                try:return store.apply_approved_multicam_angle_copy(project_id,clip_id,track_id,angle,expected_revision)
                except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_hdr_proof:
        from mcp_approved_hdr_proof import ApprovedNativeHdrProofStore
        if not isinstance(store,ApprovedNativeHdrProofStore):raise TypeError('Explicit operator opt-in required')

        @server.tool(annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=False,openWorldHint=False))
        def get_approved_native_hdr_proof(project_id:ProjectId,expected_revision:Revision)->ApprovedNativeHdrProof:
            """Attest one exact approved retained HDR10 original and its native Rec.709 editing copy without returning media."""
            try:return store.get_approved_native_hdr_proof(project_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_icc_proof:
        from mcp_approved_icc_proof import ApprovedIccProofStore
        if not isinstance(store,ApprovedIccProofStore):raise TypeError('Explicit operator opt-in required')

        @server.tool(annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=False,openWorldHint=False))
        def get_approved_still_icc_proof(project_id:ProjectId,expected_revision:Revision)->ApprovedIccProof:
            """Attest a native local sRGB still proof of one SHA-approved registered PNG, without returning media."""
            try:return store.get_approved_still_icc_proof(project_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_multicam_timecode:
        from mcp_multicam_timecode_sync import ApprovedMulticamTimecodeStore
        if not isinstance(store,ApprovedMulticamTimecodeStore):raise TypeError('Explicit operator opt-in required')

        @server.tool(annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=False,openWorldHint=False))
        def get_approved_multicam_timecode_sync(project_id:ProjectId,expected_revision:Revision)->ApprovedMulticamTimecodeSync:
            """Return native integer non-drop timecode alignment for an exact approved private MOV pair."""
            try:return store.get_approved_multicam_timecode_sync(project_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_multicam_audio_sync:
        from mcp_multicam_audio_sync import ApprovedMulticamAudioSyncStore
        if not isinstance(store,ApprovedMulticamAudioSyncStore):raise TypeError('Explicit operator opt-in required')

        @server.tool(annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=False,openWorldHint=False))
        def get_approved_multicam_audio_sync(project_id:ProjectId,expected_revision:Revision)->ApprovedMulticamAudioSync:
            """Return a native audio sync suggestion for the exact approved recording pair; no samples or paths."""
            try:return store.get_approved_multicam_audio_sync(project_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_multicam_alignment:
        from mcp_multicam_alignment import ApprovedMulticamAlignmentStore
        if not isinstance(store,ApprovedMulticamAlignmentStore):raise TypeError('Explicit operator opt-in required')

        @server.tool(annotations=safety)
        def get_approved_multicam_alignment(project_id:ProjectId,group_id:ProjectId,
                                             expected_revision:Revision)->ApprovedMulticamAlignment:
            """Read one approved saved multicam group's verified manual offset geometry, without opening media or editing."""
            try:return store.get_approved_multicam_alignment(project_id,group_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_rgb_parade:
        from mcp_approved_rgb_parade import ApprovedRgbParadeStore
        if not isinstance(store,ApprovedRgbParadeStore):raise TypeError('Explicit operator opt-in required')

        @server.tool(annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=False,openWorldHint=False))
        def get_approved_rgb_parade(project_id:ProjectId,timeline_frame:Frame,
                                   expected_revision:Revision)->ApprovedRgbParade:
            """Measure one approved native opaque 8-bit composite as aggregate RGB parade density, not raw RGB pixels."""
            try:return store.get_approved_rgb_parade(project_id,timeline_frame,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_luma_scope:
        from mcp_approved_luma_scope import ApprovedLumaScopeStore
        if not isinstance(store,ApprovedLumaScopeStore):raise TypeError('Explicit operator opt-in required')

        @server.tool(annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=False,openWorldHint=False))
        def get_approved_luma_waveform(project_id:ProjectId,timeline_frame:Frame,
                                      expected_revision:Revision)->ApprovedLumaWaveform:
            """Measure one approved opaque 8-bit composite with Rec.709 display luma density, not IRE or HDR."""
            try:return store.get_approved_luma_waveform(project_id,timeline_frame,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_histogram:
        from mcp_approved_histogram import ApprovedHistogramStore
        if not isinstance(store,ApprovedHistogramStore):raise TypeError('Explicit operator opt-in required')

        @server.tool(annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=False,openWorldHint=False))
        def get_approved_frame_histogram(project_id:ProjectId,timeline_frame:Frame,expected_revision:Revision)->ApprovedHistogram:
            """Measure a single approved native 8-bit opaque composite, returning RGB histogram counts only."""
            try:return store.get_approved_frame_histogram(project_id,timeline_frame,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_waveform:
        from mcp_approved_waveform import ApprovedWaveformStore
        if not isinstance(store,ApprovedWaveformStore):raise TypeError('Explicit operator opt-in required')

        @server.tool(annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=False,openWorldHint=False))
        def get_approved_clip_waveform(project_id:ProjectId,clip_id:ProjectId,start_frame:Frame,end_frame_exclusive:Frame,
                                       expected_revision:Revision)->ApprovedWaveform:
            """Read one approved native clip's bounded original PCM min/max envelope, not audio samples or mix meter."""
            try:return store.get_approved_clip_waveform(project_id,clip_id,start_frame,end_frame_exclusive,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_thumbnail:
        from mcp_approved_thumbnail import ApprovedThumbnailStore
        if not isinstance(store,ApprovedThumbnailStore):
            raise TypeError('Explicit operator opt-in required')

        @server.tool(annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=False,openWorldHint=False),
                     structured_output=False)
        def get_approved_source_thumbnail(project_id:ProjectId,track_id:ProjectId,timeline_frame:Frame,
                                          expected_revision:Revision)->list[TextContent|Image]:
            """Read one operator-approved synthetic source frame as a bounded PNG. No file, audio, project edit, or composite."""
            try: meta,png=store.approved_source_thumbnail(project_id,track_id,timeline_frame,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None
            return [TextContent(type='text',text=json.dumps(meta,separators=(',',':'))),Image(data=png,format='png')]

    if allow_analysis_window:
        from mcp_analysis_window import AnalysisWindowStore
        if not isinstance(store,AnalysisWindowStore):
            raise TypeError('Explicit local metadata opt-in required')

        @server.tool(annotations=safety)
        def inspect_saved_analysis_window(project_id:ProjectId,start_frame:Frame,end_frame_exclusive:Frame,
                                          expected_revision:Revision,limit:AnalysisLimit=16,
                                          offset:ClipOffset=0)->AnalysisWindow:
            """Inspect a bounded saved timeline window and redacted source shape, without loading media."""
            try:return store.inspect_saved_analysis_window(project_id,start_frame,end_frame_exclusive,expected_revision,limit,offset)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_frame_addresses:
        from mcp_frame_source_address import FrameSourceAddressStore
        if not isinstance(store,FrameSourceAddressStore):
            raise TypeError('Explicit operator opt-in required')

        @server.tool(annotations=safety)
        def get_frame_source_addresses(project_id:ProjectId,track_id:ProjectId,frames:FrameSamples,
                                       expected_revision:Revision)->FrameSourceAddress:
            """Read up to 16 metadata-only original-frame addresses on one saved visual track. No media is opened."""
            try:return store.get_frame_source_addresses(project_id,track_id,frames,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_source_status:
        from mcp_source_status import SourceStatusStore
        if not isinstance(store, SourceStatusStore):
            raise TypeError('Explicit operator opt-in required')

        @server.tool(annotations=safety)
        def get_timeline_source_status(project_id:ProjectId,expected_revision:Revision)->SourceStatus:
            """Count saved timeline original sources and media clips at an exact revision. Local metadata only, no media opens."""
            try:return store.get_timeline_source_status(project_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_copy_approval_preview:
        from mcp_split_copy_store import SplitCopyApprovalPreviewStore
        if not isinstance(store,SplitCopyApprovalPreviewStore):
            raise TypeError('Explicit split-copy approval preview opt-in required')

        @server.tool(annotations=safety)
        def preview_split_copy_approval(project_id:ProjectId,clip_id:ProjectId,at_frame:Frame,
                                        expected_revision:Revision)->SplitCopyApprovalPreview:
            """Validate whether an exact split can be proposed to an operator, without granting approval or writing."""
            try:return store.preview_split_copy_approval(project_id,clip_id,at_frame,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_split_copy:
        from mcp_split_copy_store import ApprovedSplitCopyStore
        if not isinstance(store, ApprovedSplitCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_split_copy(project_id:ProjectId,clip_id:ProjectId,at_frame:Frame,
                                      expected_revision:Revision)->SplitCopy:
            """Create one native copy of the exact split approved by the local operator at launch."""
            try:return store.apply_approved_split_copy(project_id,clip_id,at_frame,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_delete_copy:
        from mcp_split_copy_store import ApprovedDeleteCopyStore
        if not isinstance(store, ApprovedDeleteCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_delete_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                       expected_revision:Revision)->DeleteCopy:
            """Omit one exact approved clip in a new native project. Never delete any file or overwrite."""
            try:return store.apply_approved_delete_copy(project_id,clip_id,track_id,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_duplicate_copy:
        from mcp_split_copy_store import ApprovedDuplicateCopyStore
        if not isinstance(store, ApprovedDuplicateCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_duplicate_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                          target_start_frame:Frame,expected_revision:Revision)->DuplicateCopy:
            """Duplicate one reviewed same-track clip in a new native project. Never overwrite."""
            try:return store.apply_approved_duplicate_copy(project_id,clip_id,track_id,target_start_frame,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_move_copy:
        from mcp_split_copy_store import ApprovedMoveCopyStore
        if not isinstance(store, ApprovedMoveCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_move_copy(project_id:ProjectId,clip_id:ProjectId,track_id:ProjectId,
                                     target_start_frame:Frame,expected_revision:Revision)->MoveCopy:
            """Apply one exact same-track move in a new native project. Never overwrite."""
            try:return store.apply_approved_move_copy(project_id,clip_id,track_id,target_start_frame,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_trim_copy:
        from mcp_split_copy_store import ApprovedTrimCopyStore
        if not isinstance(store, ApprovedTrimCopyStore):
            raise TypeError('Explicit operator approval required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=writes)
        def apply_approved_trim_copy(project_id:ProjectId,clip_id:ProjectId,start_frame:Frame,
                                     end_frame_exclusive:Frame,expected_revision:Revision)->TrimCopy:
            """Create a new project with one locally approved shortening trim. Never overwrite."""
            try:return store.apply_approved_trim_copy(project_id,clip_id,start_frame,end_frame_exclusive,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_range_compatibility:
        from mcp_range_compatibility import RangeCompatibilityStore
        if not isinstance(store,RangeCompatibilityStore):
            raise TypeError('Explicit metadata-only compatibility opt-in required')

        @server.tool(annotations=safety)
        def inspect_range_export_compatibility(project_id:ProjectId,start_frame:Frame,end_frame_exclusive:Frame,
                                               expected_revision:Revision)->RangeCompatibility:
            """Compare range geometry with supported pure validators, without media checks or export."""
            try:return store.inspect_range_export_compatibility(project_id,start_frame,end_frame_exclusive,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_range_plan:
        from mcp_range_plan_store import RangePlanStore
        if not isinstance(store, RangePlanStore):
            raise TypeError('Explicit metadata inventory opt-in required')

        @server.tool(annotations=safety)
        def preview_range_render(project_id:ProjectId,start_frame:Frame,end_frame_exclusive:Frame,
                                 preset:RenderPreset,expected_revision:Revision)->RangePlan:
            """Read-only project range plan; no rendering, job, file output, or media decoding."""
            try:return store.preview_range_render(project_id,start_frame,end_frame_exclusive,preset,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_render_job:
        from mcp_approved_render import ApprovedRangeRenderJobStore
        if not isinstance(store,ApprovedRangeRenderJobStore):
            raise TypeError('Explicit local render job approval is required')
        writes=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)
        cancels=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=True,openWorldHint=False)

        @server.tool(annotations=writes)
        def start_approved_range_render_job(project_id:ProjectId,start_frame:Frame,end_frame_exclusive:Frame,
                                           preset:RenderJobPreset,expected_revision:Revision)->ApprovedRenderJob:
            """Start one exact approved short local 720p MP4/WAV, 1080p MP4, ProRes MOV or single PNG job; return immediately with an opaque job ID."""
            try:return store.start_approved_range_render_job(project_id,start_frame,end_frame_exclusive,preset,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

        @server.tool(annotations=safety)
        def get_approved_range_render_job(project_id:ProjectId,start_frame:Frame,end_frame_exclusive:Frame,
                                         preset:RenderJobPreset,expected_revision:Revision,job_id:RenderJobId)->ApprovedRenderJob:
            """Inspect this host's own redacted job phase, progress or final receipt, without file reads."""
            try:return store.get_approved_range_render_job(project_id,start_frame,end_frame_exclusive,preset,expected_revision,job_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

        @server.tool(annotations=cancels)
        def cancel_approved_range_render_job(project_id:ProjectId,start_frame:Frame,end_frame_exclusive:Frame,
                                            preset:RenderJobPreset,expected_revision:Revision,job_id:RenderJobId)->ApprovedRenderJob:
            """Cancel exactly this host's job before publication; never remove a published file."""
            try:return store.cancel_approved_range_render_job(project_id,start_frame,end_frame_exclusive,preset,expected_revision,job_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    if allow_render:
        from mcp_approved_render import ApprovedRangeRenderStore
        if not isinstance(store, ApprovedRangeRenderStore):
            raise TypeError('Explicit local render approval is required')
        render_hint=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)

        @server.tool(annotations=render_hint)
        def render_approved_range(project_id:ProjectId,start_frame:Frame,end_frame_exclusive:Frame,
                                  preset:Literal['mp4'],expected_revision:Revision)->ApprovedRenderOutput:
            """Render one exact operator-approved synthetic MP4 range into private local output."""
            try:return store.render_approved_range(project_id,start_frame,end_frame_exclusive,preset,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

        @server.tool(annotations=safety)
        def get_approved_range_render_status(project_id:ProjectId,start_frame:Frame,end_frame_exclusive:Frame,
                                             preset:Literal['mp4'],expected_revision:Revision)->ApprovedRenderStatus:
            """Read the exact synchronous approval state and in-memory publication receipt, not output files."""
            try:return store.get_approved_range_render_status(project_id,start_frame,end_frame_exclusive,preset,expected_revision)
            except ReadFault as exc:raise ToolError(str(exc)) from None

    return server

def _approved_edit_list(raw,step_type,error):
    if not raw.isascii() or len(raw)>2048:
        raise ReadFault(error)
    def no_duplicate_keys(pairs):
        obj=dict(pairs)
        if len(obj)!=len(pairs):raise ValueError('Duplicate key')
        return obj
    try:
        return TypeAdapter(step_type).validate_python(json.loads(raw,object_pairs_hook=no_duplicate_keys))
    except (ValueError,RecursionError):
        raise ReadFault(error) from None


def create_extent_plan_server(store):
    """Separate mode: deliberately do not register any ordinary project tools."""
    from mcp_mask_extent_plan import ApprovedExtentPlanStore
    if not isinstance(store,ApprovedExtentPlanStore):raise TypeError('Explicit operator approval required')
    server=ScopedToolServer('Cut Studio Protected Mask Extent Plan',
        instructions='Read exactly one approved private saved extent record. No ordinary projects, media, renders or writes.')
    safety=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False)
    @server.tool(annotations=safety)
    def inspect_approved_mask_extent_plan(approval_id: Annotated[str,Field(pattern=r'^[0-9a-f]{32}$',strict=True)])->ExtentPlanReceipt:
        """Read paired normalized independent geometry and timing only; no paths, identifiers, source binding proof or rendering."""
        try:return store.inspect(approval_id)
        except ReadFault as exc:raise ToolError(str(exc)) from None
    return server


def create_mlt_elementary_plan_server(store):
    from mcp_mlt_elementary_plan import ApprovedMltElementaryPlanStore
    if not isinstance(store,ApprovedMltElementaryPlanStore):raise TypeError('Explicit operator approval required')
    server=ScopedToolServer('Cut Studio Approved Elementary MLT Declaration',
        instructions='Exactly one operator-approved staged elementary MLT declaration summary, no ordinary project tools, source lookup or media verification.')

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False))
    def get_approved_mlt_elementary_plan(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')])->MltElementaryPlan:
        """Anonymous declared source capacities and aggregate timing only. No MLT execution, native project, media or paths."""
        try:return store.get_approved_mlt_elementary_plan(approval_id)
        except ReadFault as exc:raise ToolError(str(exc)) from None

    return server


def create_mlt_native_profile_plan_server(store):
    from mcp_mlt_native_profile_plan import ApprovedMltNativeProfilePlanStore
    if not isinstance(store,ApprovedMltNativeProfilePlanStore):raise TypeError('Explicit operator approval required')
    server=ScopedToolServer('Cut Studio Approved Native Profile MLT Declaration',
        instructions='Exactly one operator-approved staged elementary MLT v2 declaration summary, no ordinary project tools, source lookup or media verification.')

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False))
    def get_approved_mlt_native_profile_plan(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')])->MltNativeProfilePlan:
        """Anonymous declared native profile, aspect, capacities and aggregate frame timing only. No MLT execution, native project, media or paths."""
        try:return store.get_approved_mlt_native_profile_plan(approval_id)
        except ReadFault as exc:raise ToolError(str(exc)) from None

    return server


def create_frame_bin_readiness_server(store):
    from mcp_approved_frame_bin_readiness import ApprovedFrameBinReadinessStore,ReadinessFault
    if not isinstance(store,ApprovedFrameBinReadinessStore):raise TypeError('Explicit operator approval required')
    server=ScopedToolServer('Cut Studio Approved Frame Bin Graph Readiness',
        instructions='Read only the exact approved saved graph/frame; no registry, media, operation token, capture or writes.')
    @server.tool(annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False))
    def get_approved_frame_bin_readiness(project_id:ProjectId,timeline_frame:Frame,expected_revision:Revision)->ApprovedFrameBinReadiness:
        """Check only declared graph geometry. Native preview, source and capture remain unverified."""
        try:return store.get_approved_frame_bin_readiness(project_id,timeline_frame,expected_revision)
        except ReadinessFault as exc:raise ToolError(str(exc)) from None
    return server


def create_project_note_links_server(store):
    """Exclusive one-project note-anchor mode; no ordinary tools or note text."""
    from mcp_approved_project_note_links import ApprovedProjectNoteLinksStore
    if not isinstance(store,ApprovedProjectNoteLinksStore):raise TypeError('Explicit operator approval required')
    server=ScopedToolServer('Cut Studio Approved Project Note Anchors',
        instructions='Read only anonymous note-frame anchors in one operator-approved saved project and revision. No note text, IDs in output, ordinary project tools, paths, media, writes or seek.')
    @server.tool(annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False))
    def get_approved_project_note_links(project_id:ProjectId,expected_revision:Revision)->ApprovedProjectNoteLinks:
        """Anonymous saved note ordinals and sequence-frame positions only. No note labels, edit authorization or actual UI navigation."""
        try:return store.get_approved_project_note_links(project_id,expected_revision)
        except ReadFault as exc:raise ToolError(str(exc)) from None
    return server


def create_premiere_declared_plan_server(store):
    """Separate exact stage scope: no ordinary saved-project tools."""
    from mcp_approved_premiere_declared_plan import ApprovedPremiereDeclaredPlanStore
    if not isinstance(store,ApprovedPremiereDeclaredPlanStore):raise TypeError('Explicit operator approval required')
    server=ScopedToolServer('Cut Studio Approved Premiere Declared Clock Plan',
        instructions='Exactly one operator-approved staged declared-clock request. Anonymous ordinal frame arithmetic only; no ordinary projects, paths, source lookup, media, native import or writes.')

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False))
    def get_approved_premiere_declared_plan(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')])->ApprovedPremiereDeclaredPlan:
        """Return the same exact editor declared-clock plan; operator-declared source origins and capacities, no identity, media or host proof."""
        try:return store.get_approved_premiere_declared_plan(approval_id)
        except ReadFault as exc:raise ToolError(str(exc)) from None

    return server


def create_chunk_checkpoint_server(store):
    from mcp_approved_chunk_checkpoint import ApprovedChunkCheckpoint
    if not isinstance(store,ApprovedChunkCheckpoint):raise TypeError('Explicit operator approval required')
    server=ScopedToolServer('Cut Studio 720p Checkpoint Approval',
        instructions='Exactly one operator-approved saved checkpoint status or single step/finalize, never 4K, no automatic retry/download or ordinary tools.')
    if store.action=='status':
        @server.tool(annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False))
        def inspect_approved_chunk_checkpoint(approval_id: Annotated[str,Field(pattern=r'^[0-9a-f]{32}$',strict=True)])->ChunkCheckpointReceipt:
            """Verify the exact approved native 720p checkpoint state, no persistent writes or output bytes."""
            try:return store.execute(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None
    else:
        @server.tool(annotations=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False))
        def apply_approved_chunk_checkpoint_action(approval_id: Annotated[str,Field(pattern=r'^[0-9a-f]{32}$',strict=True)])->ChunkCheckpointReceipt:
            """Run the one preapproved step or finalize action on the exact native checkpoint, no output bytes or automatic continuation."""
            try:return store.execute(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None
    return server


def create_psd_bottom_first_pair_server(store):
    """Exclusive staged source mode. No ordinary project tools."""
    from mcp_approved_psd_bottom_first_pair import ApprovedPsdBottomFirstPairPreviewStore,ApprovedPsdBottomFirstPairExportStore
    if type(store) not in (ApprovedPsdBottomFirstPairPreviewStore,ApprovedPsdBottomFirstPairExportStore):raise TypeError('Explicit operator approval required')
    server=ScopedToolServer('Cut Studio Approved Bottom-first PSD Asset Pair',instructions='One exact operator-staged PNG pair. Preview returns aggregate metadata only; a separate export mode publishes one new private PSD with exact approval. No ordinary projects, live assets, arbitrary paths or source bytes.')
    if type(store) is ApprovedPsdBottomFirstPairPreviewStore:
        @server.tool(annotations=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False))
        def preview_approved_psd_bottom_first_pair(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')])->ApprovedPsdBottomFirstPairPreview:
            """Verify an exact private staged PNG pair and return redacted preview binding. No output or project mutation."""
            try:return store.preview(approval_id)
            except ReadFault as exc:raise ToolError(str(exc)) from None
    else:
        @server.tool(annotations=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False))
        def export_approved_psd_bottom_first_pair(approval_id:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{32}$')],confirmation_digest:Annotated[str,Field(strict=True,pattern=r'^[0-9a-f]{64}$')])->ApprovedPsdBottomFirstPairExport:
            """Publish one exact bottom-first PSD asset pair to owner-private output, no overwrite, project or registered asset changes."""
            try:return store.export(approval_id,confirmation_digest)
            except ReadFault as exc:raise ToolError(str(exc)) from None
    return server


def build_argument_parser():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root',required=True,help='Absolute, operator-selected Cut Studio data directory (not projects itself).')
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument('--approve-frame-bin-readiness',nargs=3,action='append',metavar=('PROJECT_ID','FRAME','REVISION'),
                       help='Read graph-only feasibility of one exact approved saved frame; no capture or media access.')
    modes.add_argument('--approve-project-note-links',nargs=2,action='append',metavar=('PROJECT_ID','REVISION'),
                       help='Read anonymous note-frame anchors of exactly one approved saved project and canonical revision; no text or writes.')
    modes.add_argument('--approve-aaf-offline-export',nargs=7,action='append',
                       metavar=('APPROVAL_ID','PROJECT_ID','REVISION','VIDEO_ID','VIDEO_SHA256','AUDIO_ID','AUDIO_SHA256'),
                       help='Approve one exact saved private short 25fps picture and PCM cut for locator-free AAF output.')
    modes.add_argument('--approve-aaf-offline-import',nargs=6,action='append',
                       metavar=('APPROVAL_ID','AAF_SHA256','VIDEO_ID','VIDEO_SHA256','AUDIO_ID','AUDIO_SHA256'),
                       help='Approve one exact tiny offline AAF and exact video/audio sources for private relink.')
    modes.add_argument('--approve-fcp7-relink-import',nargs=4,action='append',
                       metavar=('APPROVAL_ID','ASSET_ID','XML_SHA256','SOURCE_SHA256'),
                       help='Approve one exact staged canonical XML and registered MP4 for private new linked project import.')
    modes.add_argument('--approve-fcp7-title-gain',nargs=6,action='append',
                       metavar=('APPROVAL_ID','PROJECT_ID','ASSET_ID','REVISION','WAV_SHA256','FIXTURE_TITLE_SHA256'),
                       help='Approve only the built-in synthetic title and static gain of one saved project.')
    modes.add_argument('--approve-fcp7-relink-export',nargs=4,action='append',
                       metavar=('PROJECT_ID','ASSET_ID','REVISION','SOURCE_SHA256'),
                       help='Approve one private native XML with a placeholder source to relink manually.')
    modes.add_argument('--approve-native-output-preset',nargs=6,action='append',
                       metavar=('APPROVAL_ID','PROJECT_ID','ASSET_ID','REVISION','PRESET_SHA256','SOURCE_SHA256'),
                       help='Approve a tiny exact saved H.264 export with a private staged native v4 JSON.')
    modes.add_argument('--approve-proxy-selection',nargs=5,action='append',
                       metavar=('PROJECT_ID','ASSET_ID','REVISION','ORIGINAL_SHA256','PROXY_SHA256'),
                       help='Inspect exact private original/proxy choice from declared preference, no state change.')
    modes.add_argument('--approve-package-roundtrip-audit',nargs=4,action='append',
                       metavar=('STAGED_TOKEN','ARCHIVE_SHA256','ORIGINAL_SHA256','REOPENED_SHA256'),
                       help='Audit exact private native package manifest and two saved snapshots; no extraction.')
    modes.add_argument('--approve-proxy-original-render',nargs=7,action='append',
                       metavar=('PROJECT_ID','ASSET_ID','IN','OUT','REVISION','ORIGINAL_SHA256','PROXY_SHA256'),
                       help='Approve one exact short native original-only range while a pinned proxy exists.')
    modes.add_argument('--approve-png-sequence',nargs=3,action='append',
                       metavar=('APPROVAL_ID','FPS','SOURCE_SHA256_JSON'),
                       help='Register 2–4 explicitly approved private numbered opaque PNG frames.')
    modes.add_argument('--approve-vfr-frame-map',nargs=5,action='append',metavar=('PROJECT_ID','CLIP_ID','ASSET_ID','REVISION','SOURCE_SHA256'),
                       help='Read one exact approved tiny original VFR MP4 timing map; no decoding or render.')
    modes.add_argument('--approve-long-output-plan',nargs=5,action='append',
                       metavar=('PROJECT_ID','REVISION','FORMAT','SIZE','RATE'),help='Inspect one exact whole native program output profile; native means project size/rate. No render.')
    modes.add_argument('--approve-chunk-checkpoint-status',nargs=4,action='append',
                       metavar=('APPROVAL_ID','JOB_ID','BINDING','STATE_SHA256'),help='One exact approved 720p native checkpoint status only; exclusive local mode.')
    modes.add_argument('--approve-chunk-checkpoint-action',nargs=5,action='append',
                       metavar=('APPROVAL_ID','JOB_ID','BINDING','STATE_SHA256','ACTION'),help='One exact approved 720p native checkpoint step or finalize; no download or retry.')
    modes.add_argument('--approve-mask-extent-plan',nargs=4,action='append',
                       metavar=('APPROVAL_ID','PROJECT_ID','REVISION','RECORD_SHA256'),help='Inspect only one exact approved protected extent geometry record; excludes all ordinary project and media tools.')
    modes.add_argument('--approve-source-technical',nargs=3,action='append',
                       metavar=('PROJECT_ID','ASSET_ID','REVISION'),
                       help='Read only a locally approved registered source technical report.')
    modes.add_argument('--approve-speed-curve-map',nargs=4,action='append',
                       metavar=('PROJECT_ID','CLIP_ID','TRACK_ID','REVISION'),
                       help='Read only a locally approved saved native speed curve frame map.')
    modes.add_argument('--approve-brush-pressure',nargs=5,action='append',metavar=('PROJECT_ID','CLIP_ID','TRACK_ID','STROKE_NUMBER','REVISION'),help='Enable exact saved native built-in brush stroke geometry; no media reads.')
    modes.add_argument('--approve-bounded-cut-preflight',nargs=2,action='append',metavar=('PROJECT_ID','REVISION'),
                       help='Check exact saved native hard-cut structure only; no media reads or render.')
    modes.add_argument('--approve-4k-output-plan',nargs=2,action='append',metavar=('PROJECT_ID','REVISION'),help='Enable exact saved horizontal 4K MP4 output geometry planning only.')
    modes.add_argument('--approve-shuttle-plan',nargs=2,action='append',metavar=('PROJECT_ID','REVISION'),
                       help='Read only one approved saved timeline and explicit J/K/L clock projection.')
    modes.add_argument('--approve-mask-track-report',nargs=4,action='append',
                       metavar=('PROJECT_ID','CLIP_ID','TRACK_ID','REVISION'),
                       help='Read only a locally approved saved native rectangle track path and manual corrections.')
    modes.add_argument('--approve-snap-placement',nargs=4,action='append',
                       metavar=('PROJECT_ID','CLIP_ID','TRACK_ID','REVISION'),
                       help='Read only a locally approved saved native same-track move snap geometry.')
    modes.add_argument('--approve-proxy-batch',nargs=6,action='append',
                       metavar=('PROJECT_ID','REVISION','ASSET_A','SHA_A','ASSET_B','SHA_B'),
                       help='Approve one held two-source proxy batch with private exact digests.')
    modes.add_argument('--approve-short-proxy',nargs=4,action='append',
                       metavar=('PROJECT_ID','ASSET_ID','REVISION','SOURCE_SHA256'),
                       help='Generate one exact approved private 320x180 short proxy, no overwrite.')
    modes.add_argument('--approve-preview-recovery',nargs=4,action='append',
                       metavar=('PROJECT_ID','ASSET_ID','REVISION','SOURCE_SHA256'),
                       help='Restore one missing native short ProRes browser preview, no overwrite.')
    modes.add_argument('--approve-media-bin-assign-copy',nargs=4,action='append',
                       metavar=('PROJECT_ID','ASSET_ID','FOLDER_ID','REVISION'),
                       help='Move one exact saved asset to one existing folder in a private new project.')
    modes.add_argument('--approve-psd-bottom-first-preview',nargs=2,action='append',metavar=('STAGED_TOKEN','PAIR_SHA256'),help='Preview one exact owner-staged PNG pair, aggregate metadata and confirmation digest only.')
    modes.add_argument('--approve-psd-bottom-first-export',nargs=3,action='append',metavar=('STAGED_TOKEN','PAIR_SHA256','CONFIRMATION_DIGEST'),help='Separately approve one exact staged bottom-first PSD output, no overwrite or project mutation.')
    modes.add_argument('--approve-psd-visible-title-copy',nargs=2,action='append',
                       metavar=('APPROVAL_ID','PSD_SHA256'),
                       help='Approve exact staged synthetic visible PSD text as a private raster plus hidden native title copy; no typography parity.')
    modes.add_argument('--approve-psd-vector-rectangle',nargs=2,action='append',
                       metavar=('APPROVAL_ID','PSD_SHA256'),
                       help='Approve one exact staged safe PSD vector rectangle as a new private editable project; no concealed samples.')
    modes.add_argument('--approve-psd-pixel-layers',nargs=2,action='append',
                       metavar=('APPROVAL_ID','PSD_SHA256'),
                       help='Approve a tiny plain raw layered PSD as a new private editable native project.')
    modes.add_argument('--approve-psd16-source-layer',nargs=3,action='append',
                       metavar=('APPROVAL_ID','LAYER_INDEX','PSD_SHA256'),
                       help='Approve one original native PSD16 source layer for a private tagged PNG16.')
    modes.add_argument('--approve-psb-composite-import',nargs=2,action='append',
                       metavar=('APPROVAL_ID','PSB_SHA256'),
                       help='Approve one exact small raw or RLE opaque PSB v2 composite.')
    modes.add_argument('--approve-psd-composite-import',nargs=2,action='append',
                       metavar=('APPROVAL_ID','PSD_SHA256'),
                       help='Approve one exact staged bounded opaque RGB8 PSD composite conversion to registered PNG.')
    modes.add_argument('--approve-png-import',nargs=2,action='append',
                       metavar=('APPROVAL_ID','SOURCE_SHA256'),
                       help='Register one private operator-staged RGBA PNG whose exact SHA256 was approved.')
    modes.add_argument('--approve-migration-acceptance',nargs=4,action='append',metavar=('STAGED_TOKEN','CHECKLIST_SHA256','ORIGINAL_SHA256','REOPENED_SHA256'),
                       help='Compare exact staged native NDF EDL or silent same-rate FCPXML migration requirements and snapshots; no acceptance or host proof.')
    modes.add_argument('--approve-project-migration-summary',nargs=2,action='append',metavar=('STAGED_TOKEN','SOURCE_SHA256'),
                       help='Native migration summary for an exact private old title-only snapshot, no copy.')
    modes.add_argument('--approve-premiere-uxp-manifest',nargs=2,action='append',metavar=('STAGED_TOKEN','SOURCE_SHA256'),
                       help='Inspect one exact staged Premiere UXP v5 manifest subset; no archives, plugin code or permissions.')
    modes.add_argument('--approve-mlt-elementary-plan',nargs=2,action='append',metavar=('STAGED_TOKEN','SOURCE_SHA256'),
                       help='Exclusive exact owner-staged elementary MLT declared-clock summary, no source lookup, project tools or media probes.')
    modes.add_argument('--approve-mlt-native-profile-plan',nargs=2,action='append',metavar=('STAGED_TOKEN','SOURCE_SHA256'),
                       help='Exclusive exact owner-staged elementary MLT v2 native-size/rate declared-clock summary, no source lookup, project tools or media probes.')
    modes.add_argument('--approve-premiere-declared-plan',nargs=2,action='append',metavar=('STAGED_TOKEN','PLAN_REQUEST_SHA256'),
                       help='Exclusive exact owner-staged declared Premiere clock request, no source lookup, project tools, media or native import.')
    modes.add_argument('--approve-mogrt-declarations',nargs=2,action='append',metavar=('STAGED_TOKEN','SOURCE_SHA256'),
                       help='Inspect one exact staged tiny MOGRT definition; no AE project open or project write.')
    modes.add_argument('--approve-psd-structure',nargs=2,action='append',metavar=('STAGED_TOKEN','SOURCE_SHA256'),
                       help='Inspect one exact staged tiny RGB8 PSD structural markers without external links, pixel decode or project writes.')
    modes.add_argument('--approve-photoshop-uxp-manifest',nargs=2,action='append',metavar=('STAGED_TOKEN','SOURCE_SHA256'),
                       help='Inspect one exact staged Photoshop UXP v4/v5 manifest subset; no archives, plugin code or permissions.')
    modes.add_argument('--approve-visual-preset-batch',nargs=2,action='append',metavar=('STAGED_TOKEN','SOURCE_SHA256'),
                       help='Inspect one exact staged native visual preset check bundle with up to six passive entries.')
    modes.add_argument('--approve-fixed-vst3-extended-copy',nargs=5,action='append',
                       metavar=('ASSET_ID','WAV_SHA256','STEP_INDEX','PREVIOUS_ID_OR_DASH','PREVIOUS_WAV_SHA256_OR_DASH'),
                       help='One exact owner-approved extended stateless VST3 PCM16 copy, 1–192000 frames except 24000, retained private stages and cap; two dashes for initial copy.')
    modes.add_argument('--approve-fixed-vst3-parameter-copy',nargs=5,action='append',
                       metavar=('ASSET_ID','WAV_SHA256','STEP_INDEX','PREVIOUS_ID_OR_DASH','PREVIOUS_WAV_SHA256_OR_DASH'),
                       help='One exact owner-approved synthetic PCM16 asset and discrete step 0–3, selectable certified VST3 copy only; two dashes for initial copy.')
    modes.add_argument('--approve-fixed-vst3-copy',nargs=4,action='append',
                       metavar=('ASSET_ID','WAV_SHA256','PREVIOUS_ID_OR_DASH','PREVIOUS_WAV_SHA256_OR_DASH'),
                       help='One exact owner-approved synthetic PCM16 asset, fixed certified VST3 gain copy only; use two dashes for initial copy.')
    modes.add_argument('--approve-strict-frei0r-video-copy',nargs=6,action='append',
                       metavar=('PROJECT_ID','CLIP_ID','TRACK_ID','ASSET_ID','REVISION','SOURCE_SHA256'),
                       help='One approved short strict Seatbelt Invert0r native video copy only.')
    modes.add_argument('--enable-frei0r-video-capability',action='store_true',
                       help='Allow read-only preflight for the single pinned Frei0r video effect; no worker or media execution.')
    modes.add_argument('--approve-effect-package-policy',nargs=2,action='append',metavar=('STAGED_TOKEN','SOURCE_SHA256'),
                       help='Inspect one exact staged native effect recipe before installation; no execution or registry changes.')
    modes.add_argument('--approve-effect-package-manifest',nargs=2,action='append',metavar=('PACKAGE_ID','NATIVE_REVISION'),
                       help='Inspect one exact installed native declarative effect package without installing or running anything.')
    modes.add_argument('--approve-cube-diagnostics',nargs=2,action='append',metavar=('STAGED_TOKEN','SOURCE_SHA256'),
                       help='Inspect one exact staged normalized 3D LUT (up to 4^3 / 4 KiB) and a single RGB8 sample.')
    modes.add_argument('--approve-grd-preview',nargs=2,action='append',metavar=('STAGED_TOKEN','SOURCE_SHA256'),
                       help='Inspect exact staged simple linear two-endpoint RGB and alpha GRD (up to 4 KiB).')
    modes.add_argument('--approve-audio-plugin-selection',nargs=4,action='append',metavar=('STAGED_TOKEN','FORMAT','BUNDLE_BASENAME','INVENTORY_SHA256'),
                       help='Read one exact prior-pinned private staged AU/VST3 package; no installed scan or host execution.')
    modes.add_argument('--approve-offline-assembly-readiness',nargs=2,action='append',metavar=('STAGED_TOKEN','RECEIPT_SHA256'),
                       help='Read one exact private assembled package inventory and prior native static receipt; no execution.')
    modes.add_argument('--approve-offline-source-readiness',nargs=2,action='append',metavar=('STAGED_TOKEN','SOURCE_SHA256'),
                       help='Check one exact owner-staged current committed native v2 offline source ZIP; no install or execution.')
    modes.add_argument('--approve-premiere-native-timing',nargs=2,action='append',metavar=('STAGED_TOKEN','SOURCE_SHA256'),
                       help='Read exact private staged .prproj declared A/V timing with unresolved source references (no media or native import).')
    modes.add_argument('--approve-premiere-native-inventory',nargs=2,action='append',metavar=('STAGED_TOKEN','SOURCE_SHA256'),
                       help='Read redacted ordinary A/V membership counts in one exact private staged .prproj (no native import or media).')
    modes.add_argument('--approve-premiere-xml-comparison',nargs=2,action='append',metavar=('STAGED_TOKEN','PAIR_SHA256'),
                       help='Compare two strict picture-only FCP 7 XML metadata documents in one exact private JSON pair (no host/media access).')
    modes.add_argument('--approve-premiere-preset-diagnostic',nargs=2,action='append',metavar=('STAGED_TOKEN','SOURCE_SHA256'),
                       help='Inspect counts only from one exact private tiny .prfpset file.')
    modes.add_argument('--approve-premiere-preset-reference',nargs=2,action='append',metavar=('STAGED_TOKEN','PAIR_SHA256'),
                       help='Read aggregate recorded-field comparison from one exact private JSON pair of tiny presets; no values or effect application.')
    modes.add_argument('--approve-premiere-copy-capture',nargs=2,action='append',metavar=('STAGED_TOKEN','PAIR_SHA256'),
                       help='Compare exact fixed synthetic original/copy before-edit capture metadata only; no host identity or edit authorization.')
    modes.add_argument('--approve-atn-posterize',nargs=2,action='append',metavar=('STAGED_TOKEN','SOURCE_SHA256'),
                       help='Read only one exact private staged tiny native ATN posterize translation.')
    modes.add_argument('--approve-abr-layout',nargs=2,action='append',metavar=('STAGED_TOKEN','SOURCE_SHA256'),
                       help='Read only one exact private staged tiny native ABR geometric bitmap tip layout.')
    modes.add_argument('--approve-pat-layout',nargs=2,action='append',metavar=('STAGED_TOKEN','SOURCE_SHA256'),
                       help='Read only exact staged opaque raw RGB8 PAT (16 KiB / 64px tile) and native layout bounds.')
    modes.add_argument('--approve-ase-palette',nargs=2,action='append',metavar=('STAGED_TOKEN','SOURCE_SHA256'),
                       help='Read only exact staged ASE 1.0 normal RGB swatches (up to 16 colors / 4 KiB).')
    modes.add_argument('--approve-audio-import',nargs=2,action='append',
                       metavar=('APPROVAL_ID','SOURCE_SHA256'),
                       help='Register one private operator-staged 48 kHz PCM WAV whose exact SHA256 was approved.')
    modes.add_argument('--approve-video-import',nargs=2,action='append',
                       metavar=('APPROVAL_ID','SOURCE_SHA256'),
                       help='Register one private operator-staged MP4 whose exact SHA256 was approved.')
    modes.add_argument('--approve-offline-fcpxml-export',nargs=2,action='append',metavar=('PROJECT','REVISION'),
                       help='Approve one private offline timing-only FCPXML 1.14 from one exact saved revision.')
    modes.add_argument('--approve-edl-export',nargs=2,action='append',metavar=('PROJECT','REVISION'),
                       help='Approve one private redacted CMX3600 NDF hard-cut export at an exact saved revision.')
    modes.add_argument('--approve-project-package',nargs=4,action='append',
                       metavar=('PROJECT_ID','REVISION','ASSET_ID','SOURCE_SHA256'),
                       help='One exact saved project with one approved private registered MP4 original.')
    modes.add_argument('--approve-new-project',action='append',metavar='720p30',
                       help='Local operator approval for one private empty native 720p30 project (off by default).')
    modes.add_argument('--enable-track-solo-preview',action='store_true',
                       help='Enable read-only exact-revision mixer solo preview.')
    modes.add_argument('--approve-track-solo-copy',nargs=4,action='append',
                       metavar=('SOURCE_ID','TRACK_ID','TRUE_OR_FALSE','REVISION'),
                       help='Allow one exact mixer solo flag in a new project only.')
    modes.add_argument('--enable-clip-volume-preview',action='store_true',
                       help='Enable read-only exact-revision clip volume preview.')
    modes.add_argument('--approve-clip-volume-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','VOLUME_PERCENT','REVISION'),
                       help='Allow one exact clip volume value in a new project only.')
    modes.add_argument('--enable-clip-opacity-preview',action='store_true',
                       help='Enable read-only exact-revision clip opacity preview.')
    modes.add_argument('--approve-clip-opacity-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','OPACITY_PERCENT','REVISION'),
                       help='Allow one exact clip opacity value in a new project only.')
    modes.add_argument('--enable-clip-brightness-preview',action='store_true',
                       help='Enable read-only exact-revision clip brightness preview.')
    modes.add_argument('--approve-clip-brightness-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','SIGNED_BRIGHTNESS_PERCENT','REVISION'),
                       help='Allow one exact clip brightness value in a new project only.')
    modes.add_argument('--enable-clip-scale-preview',action='store_true',
                       help='Enable read-only exact-revision clip scale preview.')
    modes.add_argument('--approve-clip-scale-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','SCALE_PERCENT','REVISION'),
                       help='Allow one exact clip scale value in a new project only.')
    modes.add_argument('--enable-title-size-preview',action='store_true',
                       help='Enable read-only exact-revision ordinary title size preview, without text.')
    modes.add_argument('--approve-title-size-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','FONT_SIZE_PX','REVISION'),
                       help='Allow one exact title font size in a new project only.')
    modes.add_argument('--enable-sync-ripple-trim-preview',action='store_true',help='Preview one exact native shortening with already-enabled sync tracks.')
    modes.add_argument('--approve-sync-ripple-trim-copy',nargs=6,action='append',
                       metavar=('PROJECT','CLIP','TRACK','END_FRAME','SYNC_TRACK_IDS_JSON','REVISION'),
                       help='Approve one exact synchronized right-edge trim in a private copy.')
    modes.add_argument('--enable-ripple-trim-preview',action='store_true',help='Preview one exact single-track ripple shortening.')
    modes.add_argument('--approve-ripple-trim-copy',nargs=5,action='append',
                       metavar=('PROJECT','CLIP','TRACK','END_FRAME','REVISION'),help='Approve one exact single-track ripple shortening in a private copy.')
    modes.add_argument('--enable-ripple-delete-preview',action='store_true',help='Preview one exact same-track ripple deletion.')
    modes.add_argument('--approve-ripple-delete-copy',nargs=4,action='append',
                       metavar=('PROJECT','CLIP','TRACK','REVISION'),help='Approve one exact same-track ripple deletion in a private copy.')
    modes.add_argument('--enable-cross-track-move-preview',action='store_true',help='Preview exact cross-track clip placement.')
    modes.add_argument('--approve-cross-track-move-copy',nargs=6,action='append',
                       metavar=('PROJECT','CLIP','SOURCE_TRACK','TARGET_TRACK','FRAME','REVISION'),help='Approve one exact cross-track move into a private project copy.')
    modes.add_argument('--enable-track-order-preview',action='store_true',help='Preview one native same-kind empty-track swap.')
    modes.add_argument('--approve-track-order-copy',nargs=5,action='append',
                       metavar=('PROJECT','TRACK','NEIGHBOR','DIRECTION','REVISION'),help='Approve one exact empty-track swap into a separate private copy.')
    modes.add_argument('--enable-track-insert-preview',action='store_true',help='Preview one empty track insertion.')
    modes.add_argument('--approve-track-insert-copy',nargs=3,action='append',
                       metavar=('PROJECT','TYPE','REVISION'),help='Approve one exact empty track in a separate private project.')
    modes.add_argument('--enable-audio-crossfade-preview',action='store_true',
                       help='Preview one native crossfade on an existing saved audio overlap.')
    modes.add_argument('--approve-audio-crossfade-copy',nargs=7,action='append',
                       metavar=('SOURCE_ID','LEFT_CLIP_ID','RIGHT_CLIP_ID','TRACK_ID','OVERLAP_FRAMES','CURVE','REVISION'),
                       help='Apply one exact gain/power crossfade to a private new project.')
    modes.add_argument('--enable-clip-dialogue-cleanup-preview',action='store_true',
                       help='Preview exact saved clip de-esser/dehum without reading media.')
    modes.add_argument('--approve-clip-dialogue-cleanup-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','REVISION','SETTING_JSON'),
                       help='Allow one exact native clip de-esser/dehum in a private new project.')
    modes.add_argument('--enable-clip-noise-reduction-preview',action='store_true',
                       help='Preview exact saved clip noise reduction without reading media.')
    modes.add_argument('--approve-clip-noise-reduction-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','REVISION','SETTING_JSON'),
                       help='Allow one exact native clip low-level noise reduction in a private new project.')
    modes.add_argument('--enable-clip-limiter-preview',action='store_true',
                       help='Preview exact saved clip limiter without reading media.')
    modes.add_argument('--approve-clip-limiter-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','REVISION','SETTING_JSON'),
                       help='Allow one exact native 3-band clip limiter in a private new project.')
    modes.add_argument('--enable-clip-compressor-preview',action='store_true',
                       help='Preview exact saved clip compressor without reading media.')
    modes.add_argument('--approve-clip-compressor-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','REVISION','SETTING_JSON'),
                       help='Allow one exact native 3-band clip compressor in a private new project.')
    modes.add_argument('--enable-clip-audio-eq-preview',action='store_true',
                       help='Preview exact saved clip audio EQ without reading media.')
    modes.add_argument('--approve-clip-audio-eq-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','REVISION','SETTING_JSON'),
                       help='Allow one exact native 3-band clip audio EQ in a private new project.')
    modes.add_argument('--enable-video-clip-retime-preview',action='store_true',
                       help='Read exact ordinary video constant rate or silent freeze eligibility.')
    modes.add_argument('--approve-video-clip-retime-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','REVISION','SETTING_JSON'),
                       help='Allow an exact ordinary video constant rate or silent freeze in a new project only.')
    modes.add_argument('--enable-export-range-marks-preview',action='store_true',
                       help='Preview one exact saved project In/Out mark pair without rendering.')
    modes.add_argument('--approve-export-range-marks-copy',nargs=4,action='append',
                       metavar=('SOURCE_ID','IN_FRAME','OUT_EXCLUSIVE','REVISION'),
                       help='Allow one exact In/Out mark pair in a private new project only.')
    modes.add_argument('--enable-av-assembly-preview',action='store_true',
                       help='Preview one saved silent shot list and synchronized frame-aligned PCM placement.')
    modes.add_argument('--approve-av-assembly-copy',nargs=3,action='append',
                       metavar=('SOURCE_ID','REVISION','ASSEMBLY_JSON'),
                       help='Allow one exact aligned A/V assembly into a private new project.')
    modes.add_argument('--enable-pcm-placement-preview',action='store_true',
                       help='List saved PCM source slots and preview one exact free-track placement.')
    modes.add_argument('--approve-pcm-placement-copy',nargs=7,action='append',metavar=(
                       'SOURCE_ID','TRACK_ID','SOURCE_SLOT','IN_SAMPLE','OUT_SAMPLE','DEST_FRAME','REVISION'),
                       help='Allow one exact frame-aligned PCM placement in a private new project only.')
    modes.add_argument('--scope-native-fractional-clock',nargs=2,action='append',
                       metavar=('FRACTIONAL_PROJECT','SNAPSHOT_SHA256'),
                       help='Scope read-only native fractional clock to exact owner-private saved bytes.')
    modes.add_argument('--scope-native-nested-structure',nargs=2,action='append',
                       metavar=('NESTED_PROJECT','NATIVE_REVISION'),
                       help='Scope read-only native nested graph structure to one exact saved revision.')
    modes.add_argument('--approve-native-recovery-copy',nargs=4,action='append',
                       metavar=('PROJECT','SLOT','SAVED_REVISION','DRAFT_REVISION'),
                       help='Approve one exact owner-private native autosave restoration to a new copy.')
    modes.add_argument('--scope-apple-au-capability',nargs=3,action='append',metavar=('PROJECT','REVISION','EFFECT'),
                       help='Read one exact project and fixed Apple AU effect readiness; no worker execution.')
    modes.add_argument('--scope-portrait-output-plan',nargs=4,action='append',metavar=('PROJECT','REVISION','FORMAT','FPS'),
                       help='Read exact saved project whole-program portrait 4K 30/60 geometry and cadence plan only.')
    modes.add_argument('--scope-project-effect-review',nargs=2,action='append',
                       metavar=('PROJECT','REVISION'),help='Scope read-only native open-effect counts to one saved revision.')
    modes.add_argument('--approve-missing-media-relink-copy',nargs=4,action='append',
                       metavar=('PROJECT','MISSING_ASSET','REPLACEMENT_ASSET','REVISION'),
                       help='Approve one exact saved missing video relink; no media is opened.')
    modes.add_argument('--enable-av-detach-preview',action='store_true',help='Preview exact native audio split into a new linked track.')
    modes.add_argument('--approve-av-detach-copy',nargs=5,action='append',
                       metavar=('PROJECT','CLIP','TRACK','WINDOW_JSON','REVISION'),help='Approve one exact native audio split.')
    modes.add_argument('--enable-three-point-insert-preview',action='store_true',help='Preview a native three-point boundary insert.')
    modes.add_argument('--approve-three-point-insert-copy',nargs=5,action='append',
                       metavar=('PROJECT','TRACK','SLOT','MARKS_JSON','REVISION'),help='Approve one exact native three-point insert.')
    modes.add_argument('--enable-source-insert-preview',action='store_true',help='Preview native hard-cut boundary source insertion.')
    modes.add_argument('--approve-source-insert-copy',nargs=5,action='append',
                       metavar=('PROJECT','TRACK','FRAME','SHOT_JSON','REVISION'),help='Approve one native boundary insert in a private copy.')
    modes.add_argument('--enable-shot-sequence-preview',action='store_true',
                       help='Read saved silent source slots and preview an independent hard-cut assembly.')
    modes.add_argument('--approve-shot-sequence-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','TRACK_ID','DESTINATION_FRAME','REVISION','SHOTS_JSON'),
                       help='Allow one exact silent shot sequence in a new project only.')
    modes.add_argument('--approve-trim-history-copy',nargs=7,action='append',
                       metavar=('BEFORE_ID','AFTER_ID','CLIP_ID','TRACK_ID','BEFORE_REV','AFTER_REV','DIRECTION'),
                       help='Allow exact saved-pair ordinary trim undo or redo as one private new project only.')
    modes.add_argument('--approve-split-history-copy',nargs=9,action='append',
                       metavar=('BEFORE_ID','AFTER_ID','CLIP_ID','RIGHT_ID','TRACK_ID','FRAME','BEFORE_REV','AFTER_REV','DIRECTION'),
                       help='Allow exact saved-pair ordinary split undo or redo as one private new project only.')
    modes.add_argument('--approve-split-tail-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','SPLIT_FRAME','END_FRAME','REVISION'),
                       help='Allow an exact dependent split and shortened right segment in one new project.')
    modes.add_argument('--enable-mixed-transaction-preview',action='store_true',
                       help='Read-only preview of one bounded independent cuts plus property plan.')
    modes.add_argument('--approve-mixed-transaction-copy',nargs=3,action='append',
                       metavar=('SOURCE_ID','REVISION','PLAN_JSON'),
                       help='Allow one exact bounded cuts/properties transaction in a new project only.')
    modes.add_argument('--enable-property-batch-preview',action='store_true',
                       help='Preview up to eight independent native transform/audio field edits.')
    modes.add_argument('--approve-property-batch-copy',nargs=3,action='append',
                       metavar=('SOURCE_ID','REVISION','EDIT_LIST_JSON'),
                       help='Allow one exact native transform/audio batch in a new project only.')
    modes.add_argument('--approve-reduce-batch-copy',nargs=3,action='append',
                       metavar=('SOURCE_ID','REVISION','EDIT_LIST_JSON'),
                       help='Allow one exact ordered trim/omission batch in a new project only.')
    modes.add_argument('--enable-sdr-white-balance-preview',action='store_true',
                       help='Enable exact-revision relative SDR temperature and tint pair preview.')
    modes.add_argument('--approve-sdr-white-balance-copy',nargs=6,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','TEMPERATURE','TINT','REVISION'),
                       help='Allow one exact native SDR temperature/tint pair in a new project only.')
    modes.add_argument('--enable-effect-order-preview',action='store_true',
                       help='Preview the enabled native sharpen/posterize effect-pair swap at one saved revision.')
    modes.add_argument('--approve-effect-order-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','SWAP_ADJACENT_PAIR','REVISION'),
                       help='Approve one exact native sharpen/posterize swap in a private new project.')
    modes.add_argument('--enable-group-brightness-preview',action='store_true',
                       help='Preview one exact existing still-image group brightness adjustment.')
    modes.add_argument('--approve-group-brightness-copy',nargs=6,action='append',
                       metavar=('SOURCE_ID','OWNER_TRACK_ID','FIRST_TARGET_ID','SECOND_TARGET_ID','BRIGHTNESS_PERCENT','REVISION'),
                       help='Approve one brightness value on an existing two-track still group in a new private copy.')
    modes.add_argument('--enable-group-rgb-preview',action='store_true',
                       help='Preview one exact existing still-image group RGB adjustment.')
    modes.add_argument('--approve-group-rgb-copy',nargs=8,action='append',
                       metavar=('SOURCE_ID','OWNER_TRACK_ID','FIRST_TARGET_ID','SECOND_TARGET_ID','RED','GREEN','BLUE','REVISION'),
                       help='Approve three exact RGB offsets on an existing two-track still group in a new private copy.')
    modes.add_argument('--enable-rgb-curve-midpoint-preview',action='store_true',
                       help='Preview one existing native SDR red, green, or blue curve midpoint at the exact revision.')
    modes.add_argument('--approve-rgb-curve-midpoint-copy',nargs=6,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','CHANNEL','MIDPOINT','REVISION'),
                       help='Approve one exact native SDR curve midpoint (5–95%%) in a private new project.')
    modes.add_argument('--enable-sharpen-amount-preview',action='store_true',
                       help='Enable read-only exact-revision existing native sharpen amount preview.')
    modes.add_argument('--approve-sharpen-amount-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','AMOUNT','REVISION'),
                       help='Allow one exact 0–200 native sharpen amount in a new project only.')
    modes.add_argument('--enable-lut-detach-preview',action='store_true',
                       help='Enable read-only exact-revision existing native LUT detach preview.')
    modes.add_argument('--approve-lut-detach-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','EXPECTED_LUT_ID','REVISION'),
                       help='Allow one exact native LUT detach in a new project only.')
    modes.add_argument('--enable-posterize-levels-preview',action='store_true',
                       help='Enable read-only exact-revision existing native posterize levels preview.')
    modes.add_argument('--approve-posterize-levels-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','LEVELS','REVISION'),
                       help='Allow one exact 2–32 native posterize levels in a new project only.')
    modes.add_argument('--enable-lens-amount-preview',action='store_true',
                       help='Enable read-only exact-revision existing native signed lens amount preview.')
    modes.add_argument('--approve-lens-amount-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','AMOUNT','REVISION'),
                       help='Allow one exact −30…+30 native signed lens amount in a new project only.')
    modes.add_argument('--enable-mask-feather-preview',action='store_true',
                       help='Enable read-only exact-revision existing rectangular-mask feather preview.')
    modes.add_argument('--approve-mask-feather-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','FEATHER_PX','REVISION'),
                       help='Allow one exact 0–120 rectangular-mask feather in a new project only.')
    modes.add_argument('--enable-directional-blur-preview',action='store_true',
                       help='Enable read-only exact-revision existing native directional blur angle/length pair preview.')
    modes.add_argument('--approve-directional-blur-copy',nargs=6,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','ANGLE','LENGTH','REVISION'),
                       help='Allow one exact native directional blur angle/length pair in a new project only.')
    modes.add_argument('--enable-static-grain-preview',action='store_true',
                       help='Enable read-only exact-revision existing native static grain amount/seed pair preview.')
    modes.add_argument('--approve-static-grain-copy',nargs=6,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','GRAIN_AMOUNT','GRAIN_SEED','REVISION'),
                       help='Allow one exact native static grain amount/seed pair in a new project only.')
    modes.add_argument('--enable-gaussian-blur-preview',action='store_true',
                       help='Enable read-only exact-revision existing native Gaussian blur horizontal/vertical sigma pair preview.')
    modes.add_argument('--approve-gaussian-blur-copy',nargs=6,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','SIGMA_X','SIGMA_Y','REVISION'),
                       help='Allow one exact native Gaussian blur horizontal/vertical sigma pair in a new project only.')
    modes.add_argument('--enable-chroma-key-preview',action='store_true',
                       help='Enable read-only exact-revision existing native chroma key setting preview.')
    modes.add_argument('--approve-chroma-key-copy',nargs=8,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','KEY_COLOR','TOLERANCE','SOFTNESS','SPILL','REVISION'),
                       help='Allow one exact native chroma key setting in a new project only.')
    modes.add_argument('--enable-mask-geometry-preview',action='store_true',
                       help='Enable read-only exact-revision existing native static mask geometry preview.')
    modes.add_argument('--approve-mask-geometry-copy',nargs=8,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','CENTER_X','CENTER_Y','WIDTH','HEIGHT','REVISION'),
                       help='Allow one exact native static mask geometry in a new project only.')
    modes.add_argument('--enable-edge-crop-preview',action='store_true',
                       help='Enable read-only exact-revision existing native edge crop preview.')
    modes.add_argument('--approve-edge-crop-copy',nargs=8,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','LEFT','RIGHT','TOP','BOTTOM','REVISION'),
                       help='Allow one exact native edge crop in a new project only.')
    modes.add_argument('--enable-privacy-mosaic-add-preview',action='store_true',
                       help='Enable read-only exact-revision existing native privacy mosaic addition preview.')
    modes.add_argument('--approve-privacy-mosaic-add-copy',nargs=9,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','LEFT','TOP','WIDTH','HEIGHT','SIZE','REVISION'),
                       help='Allow one exact native privacy mosaic addition in a new project only.')
    modes.add_argument('--enable-polygon-mask-add-preview',action='store_true',
                       help='Enable read-only exact-revision existing native static polygon mask addition preview.')
    modes.add_argument('--approve-polygon-mask-add-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','POINTS_JSON','REVISION'),
                       help='Allow one exact native static polygon mask addition in a new project only.')
    modes.add_argument('--enable-compound-mask-add-preview',action='store_true',
                       help='Enable read-only exact-revision existing native compound Bézier intersection addition preview.')
    modes.add_argument('--approve-compound-mask-add-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','PATHS_JSON','REVISION'),
                       help='Allow one exact native compound Bézier intersection addition in a new project only.')
    modes.add_argument('--enable-track-alpha-add-preview',action='store_true',
                       help='Enable read-only exact-revision existing native track alpha matte addition preview.')
    modes.add_argument('--approve-track-alpha-add-copy',nargs=6,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','MATTE_CLIP_ID','MATTE_TRACK_ID','REVISION'),
                       help='Allow one exact native track alpha matte addition in a new project only.')
    modes.add_argument('--enable-scale-keys-preview',action='store_true',
                       help='Enable read-only exact-revision existing native linear native scale key pair preview.')
    modes.add_argument('--approve-scale-keys-copy',nargs=6,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','START_SCALE','END_SCALE','REVISION'),
                       help='Allow one exact native linear native scale key pair in a new project only.')
    modes.add_argument('--approve-native-stabilization',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','REVISION','SOURCE_SHA256'),
                       help='Analyze one exact approved short source and only save a stabilized private project copy.')
    modes.add_argument('--approve-native-mask-track',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','REVISION','SOURCE_SHA256'),
                       help='Analyze one exact approved short source and only save a new private project with a centered quarter-size translation rectangle.')
    modes.add_argument('--approve-native-similarity-track',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','REVISION','SOURCE_SHA256'),
                       help='Analyze one exact approved short source and only save a new private project with a rotation/scale rectangle (center 49%%/49%%, width 42%%, height 23%%).')
    modes.add_argument('--approve-native-polygon-track',nargs=6,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','REVISION','SOURCE_SHA256','POINTS_JSON'),
                       help='Analyze one exact approved short source and only save a new private project with the exact approved polygon translation mask.')
    modes.add_argument('--enable-silent-reverse-preview',action='store_true',
                       help='Enable read-only exact-revision existing native silent video reverse preview.')
    modes.add_argument('--approve-silent-reverse-copy',nargs=4,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','REVISION'),
                       help='Allow one exact native silent video reverse in a new project only.')
    modes.add_argument('--enable-rotation-keys-preview',action='store_true',
                       help='Enable read-only exact-revision existing native linear native rotation key pair preview.')
    modes.add_argument('--approve-rotation-keys-copy',nargs=6,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','START_DEGREES','END_DEGREES','REVISION'),
                       help='Allow one exact native linear native rotation key pair in a new project only.')
    modes.add_argument('--enable-position-bezier-preview',action='store_true',
                       help='Enable read-only exact-revision existing native native position Bézier envelope preview.')
    modes.add_argument('--approve-position-bezier-copy',nargs=8,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','TIME1','TIME2','PROGRESS1','PROGRESS2','REVISION'),
                       help='Allow one exact native native position Bézier envelope in a new project only.')
    modes.add_argument('--enable-highlight-glow-preview',action='store_true',
                       help='Enable read-only exact-revision existing native highlight glow setting preview.')
    modes.add_argument('--approve-highlight-glow-copy',nargs=7,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','THRESHOLD','RADIUS','STRENGTH','REVISION'),
                       help='Allow one exact native highlight glow setting in a new project only.')
    modes.add_argument('--enable-color-controls-preview',action='store_true',
                       help='Enable read-only exact-revision existing native clip contrast and saturation pair preview.')
    modes.add_argument('--approve-color-controls-copy',nargs=6,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','CONTRAST_PERCENT','SATURATION_PERCENT','REVISION'),
                       help='Allow one exact native clip contrast and saturation pair in a new project only.')
    modes.add_argument('--enable-sdr-exposure-preview',action='store_true',
                       help='Enable read-only exact-revision existing SDR grade exposure preview.')
    modes.add_argument('--approve-sdr-exposure-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','TENTHS_EV','REVISION'),
                       help='Allow one exact -30 to 30 tenths-EV change in a new project only.')
    modes.add_argument('--enable-title-alignment-preview',action='store_true',
                       help='Enable native title alignment preview for the exact revision, without title content.')
    modes.add_argument('--approve-title-alignment-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','ALIGNMENT','REVISION'),
                       help='Allow one exact left, center or right alignment in a new project only.')
    modes.add_argument('--enable-srt-import-preview',action='store_true',
                       help='Validate specific literal SRT and new caption track capacity at the exact saved revision.')
    modes.add_argument('--approve-srt-import-copy',nargs=4,action='append',
                       metavar=('SOURCE_ID','NEW_CAPTION_TRACK','SRT_SHA256','REVISION'),
                       help='Append one exact UTF-8 digest-approved SRT as a caption track only in a private new project.')
    modes.add_argument('--approve-kdenlive-stock-stack-copy',nargs=6,action='append',
                       metavar=('TOKEN','SOURCE_SHA256','PROJECT_ID','CLIP_ID','TRACK_ID','REVISION'),
                       help='Apply one exact data-only stock Kdenlive H/RGB/V stack to a plain still in a new private copy.')
    modes.add_argument('--approve-native-visual-preset-import-copy',nargs=6,action='append',
                       metavar=('STAGED_TOKEN','PRESET_SHA256','PROJECT_ID','CLIP_ID','TRACK_ID','REVISION'),
                       help='Apply one exact staged native data-only Posterize preset in a private plain still project copy.')
    modes.add_argument('--enable-native-visual-preset-preview',action='store_true',
                       help='Preview native data-only preset eligibility of one exact saved clip.')
    modes.add_argument('--approve-native-visual-preset-release',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','REVISION','RELEASE'),
                       help='Approve one native visual preset with an exact private release number.')
    modes.add_argument('--approve-native-visual-preset',nargs=4,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','REVISION'),
                       help='Approve one exact saved ordinary clip as a private native visual preset.')
    modes.add_argument('--enable-still-psd-export-preview',action='store_true',
                       help='Preview metadata eligibility for one bounded native layered still PSD.')
    modes.add_argument('--approve-hidden-layer-psd',nargs=4,action='append',metavar=('PROJECT_ID','FRAME','SOURCE_SHA256_JSON','REVISION'),help='Explicitly retain one muted raster layer in a private three-source PSD. Hidden pixels remain recoverable; not redaction.')
    modes.add_argument('--approve-three-layer-psd',nargs=4,action='append',metavar=('PROJECT_ID','FRAME','SOURCE_SHA256_JSON','REVISION'),help='Approve three registered PNG PSD snapshot with native opacity and muted omission.')
    modes.add_argument('--approve-still-psd-export',nargs=4,action='append',
                       metavar=('PROJECT_ID','FRAME','SOURCE_SHA256_JSON','REVISION'),
                       help='Approve one native layered still PSD to private local output.')
    modes.add_argument('--enable-srt-export-preview',action='store_true',
                       help='Count exportable cues on all caption tracks at the exact revision without disclosure.')
    modes.add_argument('--approve-srt-export',nargs=3,action='append',
                       metavar=('SOURCE_ID','ALL_CAPTION_TRACKS','REVISION'),
                       help='Allow one native SRT file for every caption track in a private local output root.')
    modes.add_argument('--enable-caption-style-preview',action='store_true',
                       help='Enable native caption track style preview for the exact revision, without cue text.')
    modes.add_argument('--approve-caption-style-copy',nargs=4,action='append',
                       metavar=('SOURCE_ID','TRACK_ID','REVISION','STYLE_JSON'),
                       help='Allow one exact six-field caption style in a new private project only.')
    modes.add_argument('--enable-title-motion-recipe-preview',action='store_true',
                       help='Preview one existing built-in title animation replacement and frame duration.')
    modes.add_argument('--approve-title-motion-recipe-copy',nargs=6,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','RECIPE','DURATION_FRAMES','REVISION'),
                       help='Approve one exact existing built-in title animation and frame duration in a new private project.')
    modes.add_argument('--enable-linked-raster-source-preview',action='store_true',
                       help='Preview exact linked raster replacement or restore metadata.')
    modes.add_argument('--approve-linked-raster-source-copy',nargs=6,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','PNG_ASSET_ID','PNG_SHA256','REVISION'),
                       help='Approve one exact registered compatible PNG as the linked current source in a private copy.')
    modes.add_argument('--enable-vector-rectangle-bounds-preview',action='store_true',
                       help='Preview a native filled rectangle move/resize at exact pixel-aligned bounds.')
    modes.add_argument('--approve-vector-rectangle-bounds-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','BOUNDS_JSON','REVISION'),
                       help='Approve exact native vector rectangle bounds in hundredths of a percent, private copy only.')
    modes.add_argument('--enable-stamp-clone-preview',action='store_true',
                       help='Preview geometry for one approved native geometric artwork clone stamp.')
    modes.add_argument('--approve-stamp-clone-copy',nargs=10,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','SOURCE_X','SOURCE_Y','TARGET_X','TARGET_Y','RADIUS','PNG_SHA256','REVISION'),
                       help='Approve one source/target/radius clone in a private new artwork project.')
    modes.add_argument('--enable-brush-dab-add-preview',action='store_true',
                       help='Preview eligibility for adding one isolated native brush dab.')
    modes.add_argument('--approve-brush-dab-add-copy',nargs=9,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','X_PX','Y_PX','COLOR_HEX','DIAMETER','PNG_SHA256','REVISION'),
                       help='Approve one isolated native brush dab in a private new copy.')
    modes.add_argument('--enable-brush-dab-remove-preview',action='store_true',
                       help='Preview eligibility for removing an isolated native brush dab.')
    modes.add_argument('--approve-brush-dab-remove-copy',nargs=6,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','STROKE_NUMBER','PNG_SHA256','REVISION'),
                       help='Approve one isolated native brush dab removal in a private new copy.')
    modes.add_argument('--enable-region-rectangle-fill-preview',action='store_true',
                       help='Preview recoloring an exact existing pixel-aligned rectangle with unchanged bounds.')
    modes.add_argument('--approve-region-rectangle-fill-copy',nargs=7,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','BOUNDS_JSON','COLOR_HEX','PNG_SHA256','REVISION'),
                       help='Approve one existing exact rectangle recolor in a private new project.')
    modes.add_argument('--enable-solid-fill-color-preview',action='store_true',
                       help='Preview an exact opaque native solid fill color change, without opening assets.')
    modes.add_argument('--approve-solid-fill-color-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','COLOR_HEX','REVISION'),
                       help='Allow one generated native solid fill color in a private new project and media store.')
    modes.add_argument('--enable-title-text-preview',action='store_true',
                       help='Preview exact revision native title text replacement eligibility without echoing content.')
    modes.add_argument('--approve-title-text-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','TEXT_SHA256','REVISION'),
                       help='Allow one literal replacement in a new private project, by the exact UTF-8 sha256: digest.')
    modes.add_argument('--enable-title-spacing-preview',action='store_true',
                       help='Enable native title line spacing preview for the exact revision, without title content.')
    modes.add_argument('--approve-title-spacing-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','SPACING_PX','REVISION'),
                       help='Allow one exact line spacing (integer 0–120 px) in a new project only.')
    modes.add_argument('--enable-image-outline-width-preview',action='store_true',
                       help='Enable native image outline width preview for the exact revision, without title content.')
    modes.add_argument('--approve-image-outline-width-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','WIDTH_PX','REVISION'),
                       help='Allow one exact outline width (integer 1–16 px) in a new project only.')
    modes.add_argument('--enable-layer-blend-mode-preview',action='store_true',
                       help='Enable native image layer blend mode preview for the exact revision, without opening assets.')
    modes.add_argument('--approve-layer-blend-mode-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','BLEND_MODE','REVISION'),
                       help='Allow one exact blend mode (normal, multiply, screen or overlay) in a new project only.')
    modes.add_argument('--enable-title-font-preview',action='store_true',
                       help='Enable native title font family preview for the exact revision, without title content.')
    modes.add_argument('--approve-title-font-availability',nargs=4,action='append',
                       metavar=('PROJECT_ID','CLIP_ID','TRACK_ID','REVISION'),
                       help='Inspect one exact title font dependency in the native catalog without importing fonts.')
    modes.add_argument('--approve-title-font-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','FONT_FAMILY','REVISION'),
                       help='Allow one exact font family in a new project only.')
    modes.add_argument('--enable-title-color-preview',action='store_true',
                       help='Enable read-only exact-revision ordinary title color preview, without text.')
    modes.add_argument('--approve-title-color-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','COLOR_HEX','REVISION'),
                       help='Allow one exact title color in a new project only.')
    modes.add_argument('--enable-audio-fades-preview',action='store_true',
                       help='Enable read-only exact-revision single-audio-clip fade preview.')
    modes.add_argument('--approve-audio-fades-copy',nargs=6,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','FADE_IN_FRAMES','FADE_OUT_FRAMES','REVISION'),
                       help='Allow one reviewed audio fade pair in a new project only.')
    modes.add_argument('--enable-video-fades-preview',action='store_true',
                       help='Enable read-only exact-revision single-picture-clip fade preview.')
    modes.add_argument('--approve-video-fades-copy',nargs=6,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','FADE_IN_FRAMES','FADE_OUT_FRAMES','REVISION'),
                       help='Allow one reviewed picture fade pair in a new project only.')
    modes.add_argument('--enable-dissolve-preview',action='store_true',
                       help='Enable read-only exact-revision ordinary cross-dissolve preview.')
    modes.add_argument('--approve-dissolve-copy',nargs=6,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','FROM_CLIP_ID','DURATION_FRAMES','REVISION'),
                       help='Allow one reviewed opaque cross-dissolve in a new project only.')
    modes.add_argument('--enable-wipe-preview',action='store_true',
                       help='Enable read-only exact-revision ordinary directional wipe preview.')
    modes.add_argument('--approve-wipe-copy',nargs=7,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','FROM_CLIP_ID','DURATION_FRAMES','WIPE_KIND','REVISION'),
                       help='Allow one reviewed opaque directional wipe in a new project only.')
    modes.add_argument('--enable-spatial-transition-preview',action='store_true',
                       help='Enable read-only exact-revision ordinary push or slide preview.')
    modes.add_argument('--approve-spatial-transition-copy',nargs=7,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','FROM_CLIP_ID','DURATION_FRAMES','SPATIAL_TRANSITION_KIND','REVISION'),
                       help='Allow one reviewed opaque push or slide in a new project only.')
    modes.add_argument('--enable-color-dip-preview',action='store_true',
                       help='Enable read-only exact-revision ordinary dip to black or white preview.')
    modes.add_argument('--approve-color-dip-copy',nargs=7,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','FROM_CLIP_ID','DURATION_FRAMES','COLOR_DIP_KIND','REVISION'),
                       help='Allow one reviewed opaque dip to black or white in a new project only.')
    modes.add_argument('--enable-motion-match-preview',action='store_true',
                       help='Enable read-only exact-revision ordinary motion match preview.')
    modes.add_argument('--approve-motion-match-copy',nargs=8,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','FROM_CLIP_ID','DURATION_FRAMES','DX_PERCENT','DY_PERCENT','REVISION'),
                       help='Allow one reviewed opaque motion match in a new project only.')
    modes.add_argument('--enable-clip-position-preview',action='store_true',
                       help='Enable read-only exact-revision paired clip position preview.')
    modes.add_argument('--approve-clip-position-copy',nargs=6,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','X_PERCENT','Y_PERCENT','REVISION'),
                       help='Allow one reviewed paired clip position in a new project only.')
    modes.add_argument('--enable-position-keys-preview',action='store_true',
                       help='Enable read-only exact-revision position endpoint key pair preview.')
    modes.add_argument('--approve-position-keys-copy',nargs=8,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','START_X_PERCENT','START_Y_PERCENT','END_X_PERCENT','END_Y_PERCENT','REVISION'),
                       help='Allow one reviewed position endpoint key pair in a new project only.')
    modes.add_argument('--enable-opacity-keys-preview',action='store_true',
                       help='Enable read-only exact-revision opacity endpoint key pair preview.')
    modes.add_argument('--approve-opacity-keys-copy',nargs=6,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','START_OPACITY_PERCENT','END_OPACITY_PERCENT','REVISION'),
                       help='Allow one reviewed opacity endpoint key pair in a new project only.')
    modes.add_argument('--enable-brightness-keys-preview',action='store_true',
                       help='Enable read-only exact-revision brightness endpoint key pair preview.')
    modes.add_argument('--approve-brightness-keys-copy',nargs=6,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','START_BRIGHTNESS_PERCENT','END_BRIGHTNESS_PERCENT','REVISION'),
                       help='Allow one reviewed brightness endpoint key pair in a new project only.')
    modes.add_argument('--enable-position-ease-preview',action='store_true',
                       help='Enable read-only exact-revision position easing mode preview.')
    modes.add_argument('--approve-position-ease-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','EASING','REVISION'),
                       help='Allow one reviewed position easing mode in a new project only.')
    modes.add_argument('--enable-motion-split-preview',action='store_true',
                       help='Enable read-only exact-revision animation split preview.')
    modes.add_argument('--approve-motion-split-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','AT_FRAME','REVISION'),
                       help='Allow one reviewed animation split in a new project only.')
    modes.add_argument('--enable-clip-rotation-preview',action='store_true',
                       help='Enable read-only exact-revision clip rotation preview.')
    modes.add_argument('--approve-clip-rotation-copy',nargs=5,action='append',
                       metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','SIGNED_ROTATION_DEGREES','REVISION'),
                       help='Allow one exact clip rotation value in a new project only.')
    modes.add_argument('--enable-track-rename-preview',action='store_true',help='Validate a native track label without echoing labels.')
    modes.add_argument('--approve-track-rename-copy',nargs=4,action='append',
                       metavar=('PROJECT','TRACK','REVISION','LABEL_JSON'),help='Approve one exact JSON string label in a private copy.')
    modes.add_argument('--enable-track-lock-preview',action='store_true',help='Preview a native track editor lock change.')
    modes.add_argument('--approve-track-lock-copy',nargs=4,action='append',
                       metavar=('PROJECT','TRACK','TRUE_OR_FALSE','REVISION'),help='Approve one native track lock change in a private copy.')
    modes.add_argument('--enable-track-mute-preview',action='store_true',
                       help='Enable read-only exact-revision track mute/visibility preview.')
    modes.add_argument('--approve-track-mute-copy',nargs=4,action='append',
                       metavar=('SOURCE_ID','TRACK_ID','TRUE_OR_FALSE','REVISION'),
                       help='Allow one exact track mute/visibility flag in a new project only.')
    modes.add_argument('--enable-track-gain-preview',action='store_true',
                       help='Enable read-only exact-revision mixer gain preview.')
    modes.add_argument('--approve-track-gain-copy',nargs=4,action='append',
                       metavar=('SOURCE_ID','TRACK_ID','SIGNED_GAIN_TENTHS_DB','REVISION'),
                       help='Allow setting one exact track mixer gain in a new project only.')
    modes.add_argument('--enable-slide-preview',action='store_true',
                       help='Enable read-only exact saved three-clip slide preview.')
    modes.add_argument('--approve-slide-copy',nargs=7,action='append',
                       metavar=('SOURCE_ID','LEFT_CLIP_ID','CENTER_CLIP_ID','RIGHT_CLIP_ID','TRACK_ID','SIGNED_DELTA','REVISION'),
                       help='Allow one reviewed adjacent three-clip slide in a new project.')
    modes.add_argument('--enable-roll-preview',action='store_true',
                        help='Enable read-only exact saved two-clip roll preview.')
    modes.add_argument('--approve-roll-copy',nargs=6,action='append',
                        metavar=('SOURCE_ID','LEFT_CLIP_ID','RIGHT_CLIP_ID','TRACK_ID','SIGNED_DELTA','REVISION'),
                        help='Allow one reviewed adjacent A/V cut roll in a new project.')
    modes.add_argument('--enable-slip-preview',action='store_true',
                        help='Enable read-only exact-revision single-clip source slip preview.')
    modes.add_argument('--approve-slip-copy',nargs=5,action='append',
                        metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','SIGNED_DELTA','REVISION'),
                        help='Allow one exact signed source window shift in a new project.')
    modes.add_argument('--enable-marker-omission-preview',action='store_true',
                       help='Enable read-only exact-revision marker omission preview.')
    modes.add_argument('--approve-marker-omit-copy',nargs=4,action='append',
                       metavar=('SOURCE_ID','MARKER_ID','FRAME','REVISION'),
                       help='Allow one existing marker to be omitted from a new project only.')
    modes.add_argument('--enable-marker-move-preview',action='store_true',
                       help='Enable read-only exact-revision existing marker move preview.')
    modes.add_argument('--approve-marker-move-copy',nargs=4,action='append',
                       metavar=('SOURCE_ID','MARKER_ID','TARGET_FRAME','REVISION'),
                       help='Allow one exact existing marker move in a new project only.')
    modes.add_argument('--enable-marker-placement-preview',action='store_true',
                       help='Enable read-only exact-revision plain marker placement preview.')
    modes.add_argument('--approve-marker-copy',nargs=4,action='append',
                       metavar=('SOURCE_ID','FRAME','MARKER_KIND','REVISION'),
                       help='Allow one exact plain marker in a new project only.')
    modes.add_argument('--enable-shortcut-route',action='store_true',help='Enable read-only default keyboard routing preview.')
    modes.add_argument('--enable-dirty-guard',action='store_true',help='Enable read-only unsaved-change event guard preview.')
    modes.add_argument('--enable-shortcut-profile',action='store_true',help='Enable native read-only shortcut search and explicit profile validation.')
    modes.add_argument('--enable-locale-catalog',action='store_true',help='Enable read-only native Korean/English locale metadata.')
    modes.add_argument('--enable-effect-browser',action='store_true',
                       help='Enable native read-only effect panel search using explicitly declared favorites.')
    modes.add_argument('--enable-workspace-topology',action='store_true',help='Inspect static native panel topology using declared geometry.')
    modes.add_argument('--enable-workspace-plan',action='store_true',help='Plan static workspace presets from declared geometry only.')
    modes.add_argument('--enable-workspace-resize',action='store_true',help='Enable read-only explicit native workspace preset resize projection.')
    modes.add_argument('--enable-command-catalog',action='store_true',
                       help='Enable read-only native static command and effect label search with declared context.')
    modes.add_argument('--enable-transition-catalog',action='store_true',
                       help='Enable the static read-only native transition catalog.')
    modes.add_argument('--enable-capability-report',action='store_true',
                       help='Enable a read-only inventory of implemented local MCP modes.')
    modes.add_argument('--approve-loudness-range-render-job',nargs=6,action='append',
                       metavar=('SOURCE_ID','IN','OUT','REVISION','TARGET_LUFS','MAX_DBTP'),
                       help='One exact short native normalized local MP4 job (up to 180 frames); use standard range job tools with preset mp4.')
    modes.add_argument('--approve-range-render-job',nargs=5,action='append',
                       metavar=('SOURCE_ID','IN','OUT','PRESET','REVISION'),
                       help='One exact local 720p MP4/WAV (up to 10 seconds), 1080p MP4 (1 second), ProRes 422 MOV (2 seconds), ProRes 4444 alpha MOV (1 second) or single PNG background job; job-scoped status and cancellation.')
    modes.add_argument('--approve-range-render',nargs=5,action='append',metavar=('SOURCE_ID','IN','OUT','PRESET','REVISION'),
                        help='Allow one exact short synthetic MP4 range in a private local fixture root.')
    modes.add_argument('--enable-split-copy-approval-preview',action='store_true',
                       help='Enable read-only private split-copy approval preparedness check.')
    modes.add_argument('--approve-multicam-fixed-audio',nargs=4,action='append',
                       metavar=('PROJECT_ID','GROUP_ID','AUDIO_CLIP_ID','REVISION'),
                       help='Inspect one exact saved native multicam fixed-audio topology without media or mutation.')
    modes.add_argument('--enable-multicam-insert-preview',action='store_true',
                       help='Preview one bounded native initial multicam switch list without media.')
    modes.add_argument('--approve-multicam-insert-copy',nargs=4,action='append',
                       metavar=('PROJECT_ID','TRACK_ID','PLAN_JSON','REVISION'),
                       help='Place one exact native initial multicam switch list in a new private project.')
    modes.add_argument('--enable-multicam-angle-preview',action='store_true',
                       help='Preview one exact saved native angle reselection without reading media.')
    modes.add_argument('--approve-multicam-angle-copy',nargs=5,action='append',
                       metavar=('PROJECT_ID','CLIP_ID','TRACK_ID','ANGLE','REVISION'),
                       help='Reselect one saved native cut angle only in a new private native project.')
    modes.add_argument('--approve-native-hdr-proof',nargs=5,action='append',
                       metavar=('PROJECT_ID','ASSET_ID','REVISION','HDR_SHA256','SDR_SHA256'),
                       help='Verify one exact retained HDR10 original and its short Rec.709 copy, report metadata only.')
    modes.add_argument('--approve-still-icc-proof',nargs=4,action='append',
                       metavar=('PROJECT_ID','ASSET_ID','REVISION','SOURCE_SHA256'),
                       help='Attest one native sRGB proof of an exact approved registered RGB8 PNG, without image output.')
    modes.add_argument('--approve-multicam-timecode-sync',nargs=6,action='append',
                       metavar=('PROJECT_ID','ASSET_A','SHA_A','ASSET_B','SHA_B','REVISION'),
                       help='Read non-drop native timecode alignment for an exact approved short registered MOV pair.')
    modes.add_argument('--approve-multicam-audio-sync',nargs=6,action='append',
                       metavar=('PROJECT_ID','ASSET_A','SHA_A','ASSET_B','SHA_B','REVISION'),
                       help='Read native timing from one exact approved pair of short registered recordings; no media content returned.')
    modes.add_argument('--approve-multicam-alignment',nargs=3,action='append',
                       metavar=('PROJECT_ID','GROUP_ID','REVISION'),
                       help='Read one approved saved native multicam group geometry without media or mutation.')
    modes.add_argument('--approve-frame-rgb-parade',nargs=5,action='append',
                       metavar=('PROJECT_ID','FRAME','ASSET_ID','REVISION','SOURCE_SHA256'),
                       help='Measure one approved short native opaque SDR composite, RGB parade densities only.')
    modes.add_argument('--approve-frame-luma-waveform',nargs=5,action='append',
                       metavar=('PROJECT_ID','FRAME','ASSET_ID','REVISION','SOURCE_SHA256'),
                       help='Measure one approved short opaque SDR frame with 64 display luma levels, no image output.')
    modes.add_argument('--approve-frame-histogram',nargs=5,action='append',
                       metavar=('PROJECT_ID','FRAME','ASSET_ID','REVISION','SOURCE_SHA256'),
                       help='Measure one approved short native opaque SDR composite, RGB histogram counts only.')
    modes.add_argument('--approve-clip-waveform',nargs=7,action='append',
                       metavar=('PROJECT_ID','CLIP_ID','ASSET_ID','IN','OUT','REVISION','SOURCE_SHA256'),
                       help='Read one native source waveform for a 1-second or shorter standalone clip at an exact saved revision.')
    modes.add_argument('--approve-source-thumbnail',nargs=7,action='append',
                       metavar=('PROJECT_ID','TRACK_ID','TIMELINE_FRAME','ASSET_ID','SOURCE_FRAME','REVISION','SOURCE_SHA256'),
                       help='One exact synthetic source thumbnail from a private local fixture root.')
    modes.add_argument('--enable-analysis-window',action='store_true',
                       help='Allow bounded saved timeline and source analysis metadata only; no media.')
    modes.add_argument('--enable-frame-addresses',action='store_true',help='Enable local metadata-only source-frame addresses.')
    modes.add_argument('--enable-source-status',action='store_true',help='Enable local original-source counts (read-only).')
    modes.add_argument('--enable-range-compatibility',action='store_true',help='Enable local metadata-only range format diagnostics.')
    modes.add_argument('--enable-range-plan',action='store_true',help='Enable metadata-only range plans (read-only).')
    modes.add_argument('--approve-delete-copy',nargs=4,action='append',
                        metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','REVISION'),
                        help='Allow one locally approved clip removal in a new project only.')
    modes.add_argument('--approve-duplicate-copy',nargs=5,action='append',
                        metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','TARGET_START','REVISION'),
                        help='Allow a single reviewed same-track duplication in a new project.')
    modes.add_argument('--approve-move-copy',nargs=5,action='append',
                        metavar=('SOURCE_ID','CLIP_ID','TRACK_ID','TARGET_START','REVISION'),
                        help='Allow one locally approved same-track move to a new project.')
    modes.add_argument('--approve-trim-copy',nargs=5,action='append',
                        metavar=('SOURCE_ID','CLIP_ID','START','END_EXCLUSIVE','REVISION'),
                        help='Allow one exact shortening trim to a new project in a private local store.')
    modes.add_argument('--approve-split-copy',nargs=4,action='append',
                        metavar=('SOURCE_ID','CLIP_ID','FRAME','REVISION'),
                        help='Local operator approval for exactly one saved-revision split copy (off by default).')
    return parser


def startup_mode_arguments():
    """Read actual static argparse option definitions only, never process argv."""
    result={}
    for action in build_argument_parser()._actions:
        for option in action.option_strings:
            if option.startswith(('--enable-','--approve-','--scope-')):
                if action.nargs==0:fields=[]
                elif isinstance(action.metavar,tuple) and len(action.metavar)==action.nargs:fields=list(action.metavar)
                elif action.nargs is None and isinstance(action.metavar,str):fields=[action.metavar]
                else:raise ValueError('STALE_FEATURE_ROUTING')
                result[option]=fields
    return result


def main():
    args=build_argument_parser().parse_args()
    logging.basicConfig(stream=sys.stderr,level=logging.WARNING,force=True)
    approvals=args.approve_split_copy
    if args.approve_frame_bin_readiness is not None:
        from mcp_approved_frame_bin_readiness import ApprovedFrameBinReadinessStore,ReadinessFault
        try:
            rows=args.approve_frame_bin_readiness
            if len(rows)!=1 or not re.fullmatch(r'0|[1-9][0-9]{0,3}',rows[0][1]):
                raise ReadinessFault('INVALID_FRAME_BIN_READINESS_APPROVAL')
            pid,frame,revision=rows[0]
            store=ApprovedFrameBinReadinessStore(args.data_root,(pid,int(frame),revision))
        except ReadinessFault as exc:
            print('Cut Studio MCP: '+str(exc),file=sys.stderr);return 2
        try:create_frame_bin_readiness_server(store).run(transport='stdio')
        finally:store.close()
        return 0
    if args.approve_project_note_links is not None:
        from mcp_approved_project_note_links import ApprovedProjectNoteLinksStore
        try:
            if len(args.approve_project_note_links)!=1:raise ReadFault('INVALID_PROJECT_NOTE_LINKS_APPROVAL')
            store=ApprovedProjectNoteLinksStore(args.data_root,tuple(args.approve_project_note_links[0]))
        except ReadFault as exc:
            print('Cut Studio MCP: '+str(exc),file=sys.stderr);return 2
        try:create_project_note_links_server(store).run(transport='stdio')
        finally:store.close()
        return 0
    if args.approve_psd_bottom_first_preview is not None or args.approve_psd_bottom_first_export is not None:
        from mcp_approved_psd_bottom_first_pair import ApprovedPsdBottomFirstPairPreviewStore,ApprovedPsdBottomFirstPairExportStore
        try:
            preview=args.approve_psd_bottom_first_preview is not None
            rows=args.approve_psd_bottom_first_preview if preview else args.approve_psd_bottom_first_export
            if len(rows)!=1:raise ReadFault('INVALID_PSD_BOTTOM_FIRST_PAIR_APPROVAL')
            store=(ApprovedPsdBottomFirstPairPreviewStore if preview else ApprovedPsdBottomFirstPairExportStore)(args.data_root,tuple(rows[0]))
        except ReadFault as exc:
            print('Cut Studio MCP: '+str(exc),file=sys.stderr);return 2
        try:create_psd_bottom_first_pair_server(store).run(transport='stdio')
        finally:store.close()
        return 0
    if args.approve_mlt_elementary_plan is not None:
        from mcp_mlt_elementary_plan import ApprovedMltElementaryPlanStore
        try:
            if len(args.approve_mlt_elementary_plan)!=1:raise ReadFault('INVALID_MLT_ELEMENTARY_PLAN_APPROVAL')
            store=ApprovedMltElementaryPlanStore(args.data_root,tuple(args.approve_mlt_elementary_plan[0]))
        except ReadFault as exc:
            print('Cut Studio MCP: '+str(exc),file=sys.stderr);return 2
        try:create_mlt_elementary_plan_server(store).run(transport='stdio')
        finally:store.close()
        return 0
    if args.approve_mlt_native_profile_plan is not None:
        from mcp_mlt_native_profile_plan import ApprovedMltNativeProfilePlanStore
        try:
            if len(args.approve_mlt_native_profile_plan)!=1:raise ReadFault('INVALID_MLT_NATIVE_PROFILE_PLAN_APPROVAL')
            store=ApprovedMltNativeProfilePlanStore(args.data_root,tuple(args.approve_mlt_native_profile_plan[0]))
        except ReadFault as exc:
            print('Cut Studio MCP: '+str(exc),file=sys.stderr);return 2
        try:create_mlt_native_profile_plan_server(store).run(transport='stdio')
        finally:store.close()
        return 0
    if args.approve_premiere_declared_plan is not None:
        from mcp_approved_premiere_declared_plan import ApprovedPremiereDeclaredPlanStore
        try:
            if len(args.approve_premiere_declared_plan)!=1:raise ReadFault('INVALID_PREMIERE_DECLARED_PLAN_APPROVAL')
            store=ApprovedPremiereDeclaredPlanStore(args.data_root,tuple(args.approve_premiere_declared_plan[0]))
        except ReadFault as exc:
            print('Cut Studio MCP: '+str(exc),file=sys.stderr);return 2
        try:create_premiere_declared_plan_server(store).run(transport='stdio')
        finally:store.close()
        return 0
    if args.approve_chunk_checkpoint_status is not None or args.approve_chunk_checkpoint_action is not None:
        from mcp_approved_chunk_checkpoint import ApprovedChunkCheckpoint
        try:
            rows=args.approve_chunk_checkpoint_status if args.approve_chunk_checkpoint_status is not None else args.approve_chunk_checkpoint_action
            if len(rows)!=1:raise ReadFault('INVALID_CHUNK_CHECKPOINT_APPROVAL')
            if args.approve_chunk_checkpoint_status is not None:approval=rows[0];action='status'
            else:
                approval=rows[0][:4];action=rows[0][4]
                if action not in ('step','finalize'):raise ReadFault('INVALID_CHUNK_CHECKPOINT_APPROVAL')
            store=ApprovedChunkCheckpoint(args.data_root,tuple(approval),action)
        except ReadFault as exc:
            print('Cut Studio MCP: '+str(exc),file=sys.stderr);return 2
        try:create_chunk_checkpoint_server(store).run(transport='stdio')
        finally:store.close()
        return 0
    if args.approve_mask_extent_plan is not None:
        from mcp_mask_extent_plan import ApprovedExtentPlanStore
        try:
            if len(args.approve_mask_extent_plan)!=1:raise ReadFault('INVALID_EXTENT_PLAN_APPROVAL')
            token,ident,revision,digest=args.approve_mask_extent_plan[0]
            if not revision.isascii() or not revision.isdecimal() or not 1<=len(revision)<=2 or revision[0]=='0':raise ReadFault('INVALID_EXTENT_PLAN_APPROVAL')
            store=ApprovedExtentPlanStore(args.data_root,(token,ident,int(revision),digest))
        except ReadFault as exc:
            print('Cut Studio MCP: '+str(exc),file=sys.stderr);return 2
        try:create_extent_plan_server(store).run(transport='stdio')
        finally:store.close()
        return 0
    try:
        if args.approve_aaf_offline_export is not None:
            from mcp_approved_aaf_export import ApprovedAafExportStore
            if len(args.approve_aaf_offline_export)!=1:raise ReadFault('INVALID_AAF_EXPORT_APPROVAL')
            store=ApprovedAafExportStore(args.data_root,tuple(args.approve_aaf_offline_export[0]))
        elif args.approve_aaf_offline_import is not None:
            from mcp_approved_aaf_import import ApprovedAafImportStore
            if len(args.approve_aaf_offline_import)!=1:raise ReadFault('INVALID_AAF_IMPORT_APPROVAL')
            store=ApprovedAafImportStore(args.data_root,tuple(args.approve_aaf_offline_import[0]))
        elif args.approve_fcp7_relink_import is not None:
            from mcp_approved_fcp7_import import ApprovedFcp7ImportStore
            if len(args.approve_fcp7_relink_import)!=1:raise ReadFault('INVALID_FCP7_IMPORT_APPROVAL')
            store=ApprovedFcp7ImportStore(args.data_root,tuple(args.approve_fcp7_relink_import[0]))
        elif args.approve_fcp7_title_gain is not None:
            from mcp_approved_fcp7_title_audio import ApprovedFcp7TitleAudioStore
            if len(args.approve_fcp7_title_gain)!=1:raise ReadFault('INVALID_FCP7_TITLE_GAIN_APPROVAL')
            store=ApprovedFcp7TitleAudioStore(args.data_root,tuple(args.approve_fcp7_title_gain[0]))
        elif args.approve_fcp7_relink_export is not None:
            from mcp_approved_fcp7 import ApprovedFcp7Store
            if len(args.approve_fcp7_relink_export)!=1:raise ReadFault('INVALID_FCP7_APPROVAL')
            store=ApprovedFcp7Store(args.data_root,tuple(args.approve_fcp7_relink_export[0]))
        elif args.approve_native_output_preset is not None:
            from mcp_approved_output_preset import ApprovedOutputPresetStore
            if len(args.approve_native_output_preset)!=1:raise ReadFault('INVALID_OUTPUT_PRESET_APPROVAL')
            store=ApprovedOutputPresetStore(args.data_root,tuple(args.approve_native_output_preset[0]))
        elif args.approve_proxy_selection is not None:
            from mcp_approved_proxy_selection import ApprovedProxySelectionStore
            if len(args.approve_proxy_selection)!=1:raise ReadFault('INVALID_PROXY_SELECTION_APPROVAL')
            store=ApprovedProxySelectionStore(args.data_root,tuple(args.approve_proxy_selection[0]))
        elif args.approve_package_roundtrip_audit is not None:
            from mcp_package_roundtrip_audit import ApprovedPackageRoundtripAuditStore
            if len(args.approve_package_roundtrip_audit)!=1:raise ReadFault('INVALID_PACKAGE_AUDIT_APPROVAL')
            store=ApprovedPackageRoundtripAuditStore(args.data_root,tuple(args.approve_package_roundtrip_audit[0]))
        elif args.approve_proxy_original_render is not None:
            from mcp_approved_proxy_original import ApprovedProxyOriginalStore
            if len(args.approve_proxy_original_render)!=1:
                raise ReadFault('INVALID_PROXY_ORIGINAL_APPROVAL')
            pid,aid,start,end,rev,original,proxy=args.approve_proxy_original_render[0]
            if any(not v.isascii() or not v.isdecimal() or len(v)>2 for v in (start,end)):
                raise ReadFault('INVALID_PROXY_ORIGINAL_APPROVAL')
            store=ApprovedProxyOriginalStore(args.data_root,(pid,aid,int(start),int(end),rev,original,proxy))
        elif args.approve_png_sequence is not None:
            from mcp_approved_png_sequence import ApprovedPngSequenceStore
            if len(args.approve_png_sequence)!=1:
                raise ReadFault('INVALID_PNG_SEQUENCE_APPROVAL')
            token,rate,raw=args.approve_png_sequence[0]
            if rate not in ('24','30') or len(raw)>320:
                raise ReadFault('INVALID_PNG_SEQUENCE_APPROVAL')
            try:hashes=json.loads(raw)
            except (ValueError,RecursionError):raise ReadFault('INVALID_PNG_SEQUENCE_APPROVAL') from None
            store=ApprovedPngSequenceStore(args.data_root,(token,int(rate),hashes))
        elif args.approve_vfr_frame_map is not None:
            from mcp_approved_vfr_frame_map import ApprovedVFRFrameMapStore
            if len(args.approve_vfr_frame_map)!=1:raise ReadFault('INVALID_VFR_FRAME_MAP_APPROVAL')
            store=ApprovedVFRFrameMapStore(args.data_root,tuple(args.approve_vfr_frame_map[0]))
        elif args.approve_long_output_plan is not None:
            from mcp_long_output_plan import ApprovedLongOutputPlanStore
            if len(args.approve_long_output_plan)!=1:raise ReadFault('INVALID_LONG_OUTPUT_APPROVAL')
            store=ApprovedLongOutputPlanStore(args.data_root,tuple(args.approve_long_output_plan[0]))
        elif args.approve_source_technical is not None:
            from mcp_source_technical import ApprovedSourceTechnicalStore
            if len(args.approve_source_technical)!=1:
                raise ReadFault('INVALID_SOURCE_TECHNICAL_APPROVAL')
            store=ApprovedSourceTechnicalStore(args.data_root,tuple(args.approve_source_technical[0]))
        elif args.approve_speed_curve_map is not None:
            from mcp_speed_curve_map import ApprovedSpeedCurveMapStore
            if len(args.approve_speed_curve_map)!=1:
                raise ReadFault('INVALID_SPEED_CURVE_MAP_APPROVAL')
            store=ApprovedSpeedCurveMapStore(args.data_root,tuple(args.approve_speed_curve_map[0]))
        elif args.approve_brush_pressure is not None:
            from mcp_brush_pressure import ApprovedBrushPressureStore
            if len(args.approve_brush_pressure)!=1:raise ReadFault('INVALID_BRUSH_PRESSURE_APPROVAL')
            store=ApprovedBrushPressureStore(args.data_root,tuple(args.approve_brush_pressure[0]))
        elif args.approve_bounded_cut_preflight is not None:
            from mcp_bounded_cut_preflight import ApprovedBoundedCutPreflightStore
            if len(args.approve_bounded_cut_preflight)!=1:raise ReadFault('INVALID_BOUNDED_CUT_APPROVAL')
            store=ApprovedBoundedCutPreflightStore(args.data_root,tuple(args.approve_bounded_cut_preflight[0]))
        elif args.approve_4k_output_plan is not None:
            from mcp_4k_output_plan import Approved4kOutputPlanStore
            if len(args.approve_4k_output_plan)!=1:raise ReadFault('INVALID_4K_PLAN_APPROVAL')
            store=Approved4kOutputPlanStore(args.data_root,tuple(args.approve_4k_output_plan[0]))
        elif args.approve_shuttle_plan is not None:
            from mcp_shuttle_plan import ApprovedShuttlePlanStore
            if len(args.approve_shuttle_plan)!=1:raise ReadFault('INVALID_SHUTTLE_PLAN_APPROVAL')
            store=ApprovedShuttlePlanStore(args.data_root,tuple(args.approve_shuttle_plan[0]))
        elif args.approve_mask_track_report is not None:
            from mcp_mask_track_report import ApprovedMaskTrackReportStore
            if len(args.approve_mask_track_report)!=1:
                raise ReadFault('INVALID_MASK_TRACK_REPORT_APPROVAL')
            store=ApprovedMaskTrackReportStore(args.data_root,tuple(args.approve_mask_track_report[0]))
        elif args.approve_snap_placement is not None:
            from mcp_snap_placement import ApprovedSnapPlacementStore
            if len(args.approve_snap_placement)!=1:
                raise ReadFault('INVALID_SNAP_PLACEMENT_APPROVAL')
            store=ApprovedSnapPlacementStore(args.data_root,tuple(args.approve_snap_placement[0]))
        elif args.approve_proxy_batch is not None:
            from mcp_approved_proxy_batch import ApprovedProxyBatchStore
            if len(args.approve_proxy_batch)!=1:raise ReadFault('INVALID_PROXY_BATCH_APPROVAL')
            store=ApprovedProxyBatchStore(args.data_root,tuple(args.approve_proxy_batch[0]))
        elif args.approve_short_proxy is not None:
            from mcp_approved_short_proxy import ApprovedShortProxyStore
            if len(args.approve_short_proxy)!=1:
                raise ReadFault('INVALID_SHORT_PROXY_APPROVAL')
            store=ApprovedShortProxyStore(args.data_root,tuple(args.approve_short_proxy[0]))
        elif args.approve_preview_recovery is not None:
            from mcp_approved_preview_recovery import ApprovedPreviewRecoveryStore
            if len(args.approve_preview_recovery)!=1:
                raise ReadFault('INVALID_PREVIEW_RECOVERY_APPROVAL')
            store=ApprovedPreviewRecoveryStore(args.data_root,tuple(args.approve_preview_recovery[0]))
        elif args.approve_media_bin_assign_copy is not None:
            from mcp_media_bin_assign import ApprovedMediaBinAssignStore
            if len(args.approve_media_bin_assign_copy)!=1:
                raise ReadFault('INVALID_MEDIA_BIN_ASSIGN_APPROVAL')
            store=ApprovedMediaBinAssignStore(args.data_root,tuple(args.approve_media_bin_assign_copy[0]))
        elif args.approve_psd_visible_title_copy is not None:
            from mcp_approved_psd_visible_title_copy import ApprovedPSDVisibleTitleCopyStore
            if len(args.approve_psd_visible_title_copy)!=1:raise ReadFault('INVALID_PSD_VISIBLE_TITLE_COPY_APPROVAL')
            store=ApprovedPSDVisibleTitleCopyStore(args.data_root,tuple(args.approve_psd_visible_title_copy[0]))
        elif args.approve_psd_vector_rectangle is not None:
            from mcp_approved_psd_vector_rectangle import ApprovedPSDVectorRectangleStore
            if len(args.approve_psd_vector_rectangle)!=1:raise ReadFault('INVALID_PSD_VECTOR_RECTANGLE_APPROVAL')
            store=ApprovedPSDVectorRectangleStore(args.data_root,tuple(args.approve_psd_vector_rectangle[0]))
        elif args.approve_psd_pixel_layers is not None:
            from mcp_approved_psd_raster_layers import ApprovedPsdRasterLayersStore
            if len(args.approve_psd_pixel_layers)!=1:raise ReadFault('INVALID_PSD_RASTER_LAYERS_APPROVAL')
            store=ApprovedPsdRasterLayersStore(args.data_root,tuple(args.approve_psd_pixel_layers[0]))
        elif args.approve_psd16_source_layer is not None:
            from mcp_approved_psd16_layer import ApprovedPsd16LayerStore
            if len(args.approve_psd16_source_layer)!=1:raise ReadFault('INVALID_PSD16_LAYER_APPROVAL')
            token,index,digest=args.approve_psd16_source_layer[0]
            if index not in ('0','1','2'):raise ReadFault('INVALID_PSD16_LAYER_APPROVAL')
            store=ApprovedPsd16LayerStore(args.data_root,(token,int(index),digest))
        elif args.approve_psb_composite_import is not None:
            from mcp_approved_psb_composite import ApprovedPsbCompositeStore
            if len(args.approve_psb_composite_import)!=1:raise ReadFault('INVALID_PSB_COMPOSITE_APPROVAL')
            store=ApprovedPsbCompositeStore(args.data_root,tuple(args.approve_psb_composite_import[0]))
        elif args.approve_psd_composite_import is not None:
            from mcp_approved_psd_composite import ApprovedPsdCompositeStore
            if len(args.approve_psd_composite_import)!=1:raise ReadFault('INVALID_PSD_COMPOSITE_APPROVAL')
            store=ApprovedPsdCompositeStore(args.data_root,tuple(args.approve_psd_composite_import[0]))
        elif args.approve_png_import is not None:
            from mcp_approved_png_import import ApprovedPngImportStore
            if len(args.approve_png_import)!=1:
                raise ReadFault('INVALID_PNG_IMPORT_APPROVAL')
            store=ApprovedPngImportStore(args.data_root,tuple(args.approve_png_import[0]))
        elif args.approve_migration_acceptance is not None:
            from mcp_migration_acceptance import ApprovedMigrationAcceptanceStore
            if len(args.approve_migration_acceptance)!=1:raise ReadFault('INVALID_MIGRATION_ACCEPTANCE_APPROVAL')
            store=ApprovedMigrationAcceptanceStore(args.data_root,tuple(args.approve_migration_acceptance[0]))
        elif args.approve_project_migration_summary is not None:
            from mcp_approved_project_migration import ApprovedProjectMigrationStore
            if len(args.approve_project_migration_summary)!=1:raise ReadFault('INVALID_PROJECT_MIGRATION_APPROVAL')
            store=ApprovedProjectMigrationStore(args.data_root,tuple(args.approve_project_migration_summary[0]))
        elif args.approve_fixed_vst3_extended_copy is not None:
            from mcp_fixed_vst3_extended_copy import ApprovedFixedVst3ExtendedCopyStore
            if len(args.approve_fixed_vst3_extended_copy)!=1:raise ReadFault('INVALID_FIXED_VST3_EXTENDED_APPROVAL')
            aid,digest,step,previous,prior_digest=args.approve_fixed_vst3_extended_copy[0]
            if step not in ('0','1','2','3'):raise ReadFault('INVALID_FIXED_VST3_EXTENDED_APPROVAL')
            store=ApprovedFixedVst3ExtendedCopyStore(args.data_root,(aid,digest,int(step),previous,prior_digest))
        elif args.approve_fixed_vst3_parameter_copy is not None:
            from mcp_fixed_vst3_parameter_copy import ApprovedFixedVst3ParameterCopyStore
            if len(args.approve_fixed_vst3_parameter_copy)!=1:raise ReadFault('INVALID_FIXED_VST3_PARAMETER_APPROVAL')
            aid,digest,step,previous,prior_digest=args.approve_fixed_vst3_parameter_copy[0]
            if step not in ('0','1','2','3'):raise ReadFault('INVALID_FIXED_VST3_PARAMETER_APPROVAL')
            store=ApprovedFixedVst3ParameterCopyStore(args.data_root,(aid,digest,int(step),previous,prior_digest))
        elif args.approve_fixed_vst3_copy is not None:
            from mcp_fixed_vst3_copy import ApprovedFixedVst3CopyStore
            if len(args.approve_fixed_vst3_copy)!=1:raise ReadFault('INVALID_FIXED_VST3_APPROVAL')
            store=ApprovedFixedVst3CopyStore(args.data_root,tuple(args.approve_fixed_vst3_copy[0]))
        elif args.approve_strict_frei0r_video_copy is not None:
            from mcp_approved_frei0r_video_copy import ApprovedFrei0rVideoCopyStore
            if len(args.approve_strict_frei0r_video_copy)!=1:raise ReadFault('INVALID_FREI0R_COPY_APPROVAL')
            store=ApprovedFrei0rVideoCopyStore(args.data_root,tuple(args.approve_strict_frei0r_video_copy[0]))
        elif args.approve_premiere_uxp_manifest is not None:
            from mcp_premiere_uxp_manifest import ApprovedPremiereUXPManifestStore
            if len(args.approve_premiere_uxp_manifest)!=1:raise ReadFault('INVALID_PREMIERE_UXP_MANIFEST_APPROVAL')
            store=ApprovedPremiereUXPManifestStore(args.data_root,tuple(args.approve_premiere_uxp_manifest[0]))
        elif args.approve_mogrt_declarations is not None:
            from mcp_mogrt_declarations import ApprovedMogrtDeclarationStore
            if len(args.approve_mogrt_declarations)!=1:raise ReadFault('INVALID_MOGRT_DECLARATIONS_APPROVAL')
            store=ApprovedMogrtDeclarationStore(args.data_root,tuple(args.approve_mogrt_declarations[0]))
        elif args.approve_psd_structure is not None:
            from mcp_psd_structure import ApprovedPsdStructureStore
            if len(args.approve_psd_structure)!=1:raise ReadFault('INVALID_PSD_STRUCTURE_APPROVAL')
            store=ApprovedPsdStructureStore(args.data_root,tuple(args.approve_psd_structure[0]))
        elif args.approve_photoshop_uxp_manifest is not None:
            from mcp_photoshop_uxp_manifest import ApprovedPhotoshopUXPManifestStore
            if len(args.approve_photoshop_uxp_manifest)!=1:raise ReadFault('INVALID_PHOTOSHOP_UXP_MANIFEST_APPROVAL')
            store=ApprovedPhotoshopUXPManifestStore(args.data_root,tuple(args.approve_photoshop_uxp_manifest[0]))
        elif args.approve_visual_preset_batch is not None:
            from mcp_visual_preset_batch import ApprovedVisualPresetBatchStore
            if len(args.approve_visual_preset_batch)!=1:raise ReadFault('INVALID_VISUAL_PRESET_BATCH_APPROVAL')
            store=ApprovedVisualPresetBatchStore(args.data_root,tuple(args.approve_visual_preset_batch[0]))
        elif args.approve_effect_package_policy is not None:
            from mcp_effect_package_policy import ApprovedEffectPackagePolicyStore
            if len(args.approve_effect_package_policy)!=1:raise ReadFault('INVALID_EFFECT_PACKAGE_POLICY_APPROVAL')
            store=ApprovedEffectPackagePolicyStore(args.data_root,tuple(args.approve_effect_package_policy[0]))
        elif args.approve_effect_package_manifest is not None:
            from mcp_effect_package_manifest import ApprovedEffectPackageManifestStore
            if len(args.approve_effect_package_manifest)!=1:raise ReadFault('INVALID_EFFECT_PACKAGE_SCOPE')
            store=ApprovedEffectPackageManifestStore(args.data_root,tuple(args.approve_effect_package_manifest[0]))
        elif args.approve_cube_diagnostics is not None:
            from mcp_cube_diagnostics import ApprovedCubeDiagnosticsStore
            if len(args.approve_cube_diagnostics)!=1:raise ReadFault('INVALID_CUBE_DIAGNOSTICS_APPROVAL')
            store=ApprovedCubeDiagnosticsStore(args.data_root,tuple(args.approve_cube_diagnostics[0]))
        elif args.approve_grd_preview is not None:
            from mcp_grd_preview import ApprovedGRDPreviewStore
            if len(args.approve_grd_preview)!=1:raise ReadFault('INVALID_GRD_PREVIEW_APPROVAL')
            store=ApprovedGRDPreviewStore(args.data_root,tuple(args.approve_grd_preview[0]))
        elif args.approve_audio_plugin_selection is not None:
            from mcp_approved_audio_plugin_selection import ApprovedAudioPluginSelectionStore
            if len(args.approve_audio_plugin_selection)!=1:raise ReadFault('INVALID_AUDIO_PLUGIN_SELECTION_APPROVAL')
            store=ApprovedAudioPluginSelectionStore(args.data_root,tuple(args.approve_audio_plugin_selection[0]))
        elif args.approve_offline_assembly_readiness is not None:
            from mcp_approved_offline_assembly import ApprovedOfflineAssemblyStore
            if len(args.approve_offline_assembly_readiness)!=1:raise ReadFault('INVALID_OFFLINE_ASSEMBLY_APPROVAL')
            store=ApprovedOfflineAssemblyStore(args.data_root,tuple(args.approve_offline_assembly_readiness[0]))
        elif args.approve_offline_source_readiness is not None:
            from mcp_approved_offline_source import ApprovedOfflineSourceStore
            if len(args.approve_offline_source_readiness)!=1:raise ReadFault('INVALID_OFFLINE_SOURCE_APPROVAL')
            store=ApprovedOfflineSourceStore(args.data_root,tuple(args.approve_offline_source_readiness[0]))
        elif args.approve_premiere_native_timing is not None:
            from mcp_approved_premiere_timing import ApprovedPremiereTimingStore
            if len(args.approve_premiere_native_timing)!=1:raise ReadFault('INVALID_PREMIERE_NATIVE_TIMING_APPROVAL')
            store=ApprovedPremiereTimingStore(args.data_root,tuple(args.approve_premiere_native_timing[0]))
        elif args.approve_premiere_native_inventory is not None:
            from mcp_approved_premiere_native import ApprovedPremiereNativeStore
            if len(args.approve_premiere_native_inventory)!=1:raise ReadFault('INVALID_PREMIERE_NATIVE_INVENTORY_APPROVAL')
            store=ApprovedPremiereNativeStore(args.data_root,tuple(args.approve_premiere_native_inventory[0]))
        elif args.approve_premiere_xml_comparison is not None:
            from mcp_approved_premiere_xml import ApprovedPremiereXmlStore
            if len(args.approve_premiere_xml_comparison)!=1:raise ReadFault('INVALID_PREMIERE_XML_COMPARISON_APPROVAL')
            store=ApprovedPremiereXmlStore(args.data_root,tuple(args.approve_premiere_xml_comparison[0]))
        elif args.approve_premiere_preset_diagnostic is not None:
            from mcp_approved_premiere_preset import ApprovedPremierePresetStore
            if len(args.approve_premiere_preset_diagnostic)!=1:raise ReadFault('INVALID_PREMIERE_PRESET_APPROVAL')
            store=ApprovedPremierePresetStore(args.data_root,tuple(args.approve_premiere_preset_diagnostic[0]))
        elif args.approve_premiere_preset_reference is not None:
            from mcp_approved_premiere_preset import ApprovedPremierePresetReferenceStore
            if len(args.approve_premiere_preset_reference)!=1:raise ReadFault('INVALID_PREMIERE_PRESET_REFERENCE_APPROVAL')
            store=ApprovedPremierePresetReferenceStore(args.data_root,tuple(args.approve_premiere_preset_reference[0]))
        elif args.approve_premiere_copy_capture is not None:
            from mcp_approved_premiere_copy_capture import ApprovedPremiereCopyCaptureStore
            if len(args.approve_premiere_copy_capture)!=1:raise ReadFault('INVALID_PREMIERE_COPY_CAPTURE_APPROVAL')
            store=ApprovedPremiereCopyCaptureStore(args.data_root,tuple(args.approve_premiere_copy_capture[0]))
        elif args.approve_atn_posterize is not None:
            from mcp_approved_atn_posterize import ApprovedATNPosterizeStore
            if len(args.approve_atn_posterize)!=1:raise ReadFault('INVALID_ATN_POSTERIZE_APPROVAL')
            store=ApprovedATNPosterizeStore(args.data_root,tuple(args.approve_atn_posterize[0]))
        elif args.approve_abr_layout is not None:
            from mcp_approved_abr_layout import ApprovedABRLayoutStore
            if len(args.approve_abr_layout)!=1:raise ReadFault('INVALID_ABR_LAYOUT_APPROVAL')
            store=ApprovedABRLayoutStore(args.data_root,tuple(args.approve_abr_layout[0]))
        elif args.approve_pat_layout is not None:
            from mcp_approved_pat_layout import ApprovedPATLayoutStore
            if len(args.approve_pat_layout)!=1:raise ReadFault('INVALID_PAT_LAYOUT_APPROVAL')
            store=ApprovedPATLayoutStore(args.data_root,tuple(args.approve_pat_layout[0]))
        elif args.approve_ase_palette is not None:
            from mcp_approved_ase_palette import ApprovedASEPaletteStore
            if len(args.approve_ase_palette)!=1:raise ReadFault('INVALID_ASE_PALETTE_APPROVAL')
            store=ApprovedASEPaletteStore(args.data_root,tuple(args.approve_ase_palette[0]))
        elif args.approve_audio_import is not None:
            from mcp_approved_audio_import import ApprovedAudioImportStore
            if len(args.approve_audio_import)!=1:
                raise ReadFault('INVALID_AUDIO_IMPORT_APPROVAL')
            store=ApprovedAudioImportStore(args.data_root,tuple(args.approve_audio_import[0]))
        elif args.approve_video_import is not None:
            from mcp_approved_video_import import ApprovedVideoImportStore
            if len(args.approve_video_import)!=1:
                raise ReadFault('INVALID_VIDEO_IMPORT_APPROVAL')
            store=ApprovedVideoImportStore(args.data_root,tuple(args.approve_video_import[0]))
        elif args.approve_offline_fcpxml_export is not None:
            from mcp_approved_fcpxml import ApprovedOfflineFCPXMLStore
            if len(args.approve_offline_fcpxml_export)!=1:raise ReadFault('INVALID_FCPXML_APPROVAL')
            store=ApprovedOfflineFCPXMLStore(args.data_root,tuple(args.approve_offline_fcpxml_export[0]))
        elif args.approve_edl_export is not None:
            from mcp_approved_edl import ApprovedEDLStore
            if len(args.approve_edl_export)!=1:raise ReadFault('INVALID_EDL_APPROVAL')
            store=ApprovedEDLStore(args.data_root,tuple(args.approve_edl_export[0]))
        elif args.approve_project_package is not None:
            from mcp_approved_package import ApprovedPackageStore
            if len(args.approve_project_package)!=1:
                raise ReadFault('INVALID_PACKAGE_APPROVAL')
            store=ApprovedPackageStore(args.data_root,tuple(args.approve_project_package[0]))
        elif args.approve_new_project is not None:
            from mcp_new_project import ApprovedNewProjectStore
            if len(args.approve_new_project) != 1:
                raise ReadFault('INVALID_NEW_PROJECT_APPROVAL')
            store=ApprovedNewProjectStore(args.data_root,args.approve_new_project[0])
        elif args.approve_loudness_range_render_job is not None:
            from loudness_export import PEAKS, TARGETS
            from mcp_approved_render import ApprovedLoudnessRenderJobStore
            if len(args.approve_loudness_range_render_job)!=1:
                raise ReadFault('INVALID_RENDER_APPROVAL')
            pid,start,end,revision,goal,peak=args.approve_loudness_range_render_job[0]
            if (any(not v.isascii() or not v.isdecimal() or len(v)>3 for v in (start,end))
                or goal not in tuple(map(str,TARGETS)) or peak not in tuple(map(str,PEAKS))):
                raise ReadFault('INVALID_RENDER_APPROVAL')
            store=ApprovedLoudnessRenderJobStore(args.data_root,(pid,int(start),int(end),'mp4',revision),int(goal),int(peak))
        elif args.approve_range_render is not None or args.approve_range_render_job is not None:
            from mcp_approved_render import ApprovedRangeRenderStore, ApprovedRangeRenderJobStore
            approvals_for_render=args.approve_range_render or args.approve_range_render_job
            if len(approvals_for_render)!=1:
                raise ReadFault('INVALID_RENDER_APPROVAL')
            project_id,start,end,preset,revision=approvals_for_render[0]
            if any(not v.isascii() or not v.isdecimal() or len(v)>3 for v in (start,end)):
                raise ReadFault('INVALID_RENDER_APPROVAL')
            render_store=ApprovedRangeRenderJobStore if args.approve_range_render_job is not None else ApprovedRangeRenderStore
            store=render_store(args.data_root,(project_id,int(start),int(end),preset,revision))
        elif args.enable_split_copy_approval_preview:
            from mcp_split_copy_store import SplitCopyApprovalPreviewStore
            store=SplitCopyApprovalPreviewStore(args.data_root)
        elif args.approve_multicam_fixed_audio is not None:
            from mcp_multicam_fixed_audio import ApprovedMulticamFixedAudioStore
            if len(args.approve_multicam_fixed_audio)!=1:raise ReadFault('INVALID_MULTICAM_FIXED_AUDIO_APPROVAL')
            store=ApprovedMulticamFixedAudioStore(args.data_root,tuple(args.approve_multicam_fixed_audio[0]))
        elif args.approve_multicam_insert_copy is not None:
            from mcp_multicam_insert import ApprovedMulticamInsertStore
            from mcp_read_store import _pairs, _unknown_constant
            if len(args.approve_multicam_insert_copy)!=1:
                raise ReadFault('INVALID_MULTICAM_INSERT_PLAN')
            pid,tid,raw,revision=args.approve_multicam_insert_copy[0]
            if len(raw)>2048:raise ReadFault('INVALID_MULTICAM_INSERT_PLAN')
            try:plan=json.loads(raw,object_pairs_hook=_pairs,parse_constant=_unknown_constant)
            except (ValueError,RecursionError):raise ReadFault('INVALID_MULTICAM_INSERT_PLAN') from None
            store=ApprovedMulticamInsertStore(args.data_root,(pid,tid,plan,revision))
        elif args.enable_multicam_insert_preview:
            from mcp_multicam_insert import MulticamInsertPreviewStore
            store=MulticamInsertPreviewStore(args.data_root)
        elif args.approve_multicam_angle_copy is not None:
            from mcp_multicam_angle_switch import ApprovedMulticamAngleStore
            if len(args.approve_multicam_angle_copy)!=1:
                raise ReadFault('INVALID_MULTICAM_ANGLE_REQUEST')
            pid,cid,tid,angle,revision=args.approve_multicam_angle_copy[0]
            if angle not in ('1','2','3','4'):
                raise ReadFault('INVALID_MULTICAM_ANGLE_REQUEST')
            store=ApprovedMulticamAngleStore(args.data_root,(pid,cid,tid,int(angle),revision))
        elif args.enable_multicam_angle_preview:
            from mcp_multicam_angle_switch import MulticamAnglePreviewStore
            store=MulticamAnglePreviewStore(args.data_root)
        elif args.approve_native_hdr_proof is not None:
            from mcp_approved_hdr_proof import ApprovedNativeHdrProofStore
            if len(args.approve_native_hdr_proof)!=1:
                raise ReadFault('INVALID_HDR_PROOF_APPROVAL')
            store=ApprovedNativeHdrProofStore(args.data_root,tuple(args.approve_native_hdr_proof[0]))
        elif args.approve_still_icc_proof is not None:
            from mcp_approved_icc_proof import ApprovedIccProofStore
            if len(args.approve_still_icc_proof)!=1:
                raise ReadFault('INVALID_ICC_PROOF_APPROVAL')
            store=ApprovedIccProofStore(args.data_root,tuple(args.approve_still_icc_proof[0]))
        elif args.approve_multicam_timecode_sync is not None:
            from mcp_multicam_timecode_sync import ApprovedMulticamTimecodeStore
            if len(args.approve_multicam_timecode_sync)!=1:
                raise ReadFault('INVALID_MULTICAM_TIMECODE_APPROVAL')
            store=ApprovedMulticamTimecodeStore(args.data_root,tuple(args.approve_multicam_timecode_sync[0]))
        elif args.approve_multicam_audio_sync is not None:
            from mcp_multicam_audio_sync import ApprovedMulticamAudioSyncStore
            if len(args.approve_multicam_audio_sync)!=1:
                raise ReadFault('INVALID_MULTICAM_AUDIO_SYNC_APPROVAL')
            store=ApprovedMulticamAudioSyncStore(args.data_root,tuple(args.approve_multicam_audio_sync[0]))
        elif args.approve_multicam_alignment is not None:
            from mcp_multicam_alignment import ApprovedMulticamAlignmentStore
            if len(args.approve_multicam_alignment)!=1:
                raise ReadFault('INVALID_MULTICAM_ALIGNMENT_APPROVAL')
            store=ApprovedMulticamAlignmentStore(args.data_root,tuple(args.approve_multicam_alignment[0]))
        elif args.approve_frame_rgb_parade is not None:
            from mcp_approved_rgb_parade import ApprovedRgbParadeStore
            if len(args.approve_frame_rgb_parade)!=1:
                raise ReadFault('INVALID_RGB_PARADE_APPROVAL')
            pid,frame,aid,revision,digest=args.approve_frame_rgb_parade[0]
            if not frame.isascii() or not frame.isdecimal() or len(frame)>2:
                raise ReadFault('INVALID_RGB_PARADE_APPROVAL')
            store=ApprovedRgbParadeStore(args.data_root,(pid,int(frame),aid,revision,digest))
        elif args.approve_frame_luma_waveform is not None:
            from mcp_approved_luma_scope import ApprovedLumaScopeStore
            if len(args.approve_frame_luma_waveform)!=1:
                raise ReadFault('INVALID_LUMA_SCOPE_APPROVAL')
            pid,frame,aid,revision,digest=args.approve_frame_luma_waveform[0]
            if not frame.isascii() or not frame.isdecimal() or len(frame)>2:
                raise ReadFault('INVALID_LUMA_SCOPE_APPROVAL')
            store=ApprovedLumaScopeStore(args.data_root,(pid,int(frame),aid,revision,digest))
        elif args.approve_frame_histogram is not None:
            from mcp_approved_histogram import ApprovedHistogramStore
            if len(args.approve_frame_histogram)!=1:
                raise ReadFault('INVALID_HISTOGRAM_APPROVAL')
            pid,frame,aid,revision,digest=args.approve_frame_histogram[0]
            if not frame.isascii() or not frame.isdecimal() or len(frame)>2:
                raise ReadFault('INVALID_HISTOGRAM_APPROVAL')
            store=ApprovedHistogramStore(args.data_root,(pid,int(frame),aid,revision,digest))
        elif args.approve_clip_waveform is not None:
            from mcp_approved_waveform import ApprovedWaveformStore
            if len(args.approve_clip_waveform)!=1:
                raise ReadFault('INVALID_WAVEFORM_APPROVAL')
            pid,cid,aid,start,end,revision,digest=args.approve_clip_waveform[0]
            if any(not v.isascii() or not v.isdecimal() or len(v)>7 for v in (start,end)):
                raise ReadFault('INVALID_WAVEFORM_APPROVAL')
            store=ApprovedWaveformStore(args.data_root,(pid,cid,aid,int(start),int(end),revision,digest))
        elif args.approve_source_thumbnail is not None:
            from mcp_approved_thumbnail import ApprovedThumbnailStore
            if len(args.approve_source_thumbnail)!=1:
                raise ReadFault('INVALID_THUMBNAIL_APPROVAL')
            project_id,track_id,frame,asset_id,source,revision,digest=args.approve_source_thumbnail[0]
            if any(not v.isascii() or not v.isdecimal() or len(v)>2 for v in (frame,source)):
                raise ReadFault('INVALID_THUMBNAIL_APPROVAL')
            store=ApprovedThumbnailStore(args.data_root,(project_id,track_id,int(frame),asset_id,int(source),revision,digest))
        elif args.enable_analysis_window:
            from mcp_analysis_window import AnalysisWindowStore
            store=AnalysisWindowStore(args.data_root)
        elif args.enable_frame_addresses:
            from mcp_frame_source_address import FrameSourceAddressStore
            store=FrameSourceAddressStore(args.data_root)
        elif args.enable_source_status:
            from mcp_source_status import SourceStatusStore
            store=SourceStatusStore(args.data_root)
        elif args.enable_range_compatibility:
            from mcp_range_compatibility import RangeCompatibilityStore
            store=RangeCompatibilityStore(args.data_root)
        elif args.enable_range_plan:
            from mcp_range_plan_store import RangePlanStore
            store=RangePlanStore(args.data_root)
        elif args.approve_track_solo_copy is not None:
            from mcp_split_copy_store import ApprovedTrackSoloCopyStore
            if len(args.approve_track_solo_copy)!=1:
                raise ReadFault('INVALID_TRACK_SOLO_COPY_APPROVAL')
            pid,tid,solo,rev=args.approve_track_solo_copy[0]
            if solo not in ('true','false'):
                raise ReadFault('INVALID_TRACK_SOLO_COPY_APPROVAL')
            store=ApprovedTrackSoloCopyStore(args.data_root,(pid,tid,solo=='true',rev))
        elif args.approve_clip_volume_copy is not None:
            from mcp_split_copy_store import ApprovedClipVolumeCopyStore
            if len(args.approve_clip_volume_copy)!=1:
                raise ReadFault('INVALID_CLIP_VOLUME_COPY_APPROVAL')
            pid,cid,tid,volume,rev=args.approve_clip_volume_copy[0]
            if not volume.isascii() or not volume.isdecimal() or len(volume)>3:
                raise ReadFault('INVALID_CLIP_VOLUME_COPY_APPROVAL')
            store=ApprovedClipVolumeCopyStore(args.data_root,(pid,cid,tid,int(volume),rev))
        elif args.approve_clip_opacity_copy is not None:
            from mcp_split_copy_store import ApprovedClipOpacityCopyStore
            if len(args.approve_clip_opacity_copy)!=1:
                raise ReadFault('INVALID_CLIP_OPACITY_COPY_APPROVAL')
            pid,cid,tid,opacity,rev=args.approve_clip_opacity_copy[0]
            if not opacity.isascii() or not opacity.isdecimal() or len(opacity)>3:
                raise ReadFault('INVALID_CLIP_OPACITY_COPY_APPROVAL')
            store=ApprovedClipOpacityCopyStore(args.data_root,(pid,cid,tid,int(opacity),rev))
        elif args.approve_clip_brightness_copy is not None:
            from mcp_split_copy_store import ApprovedClipBrightnessCopyStore
            if len(args.approve_clip_brightness_copy)!=1:
                raise ReadFault('INVALID_CLIP_BRIGHTNESS_COPY_APPROVAL')
            pid,cid,tid,brightness,rev=args.approve_clip_brightness_copy[0]
            digits=brightness[1:] if brightness.startswith(('-', '+')) else brightness
            if not digits.isascii() or not digits.isdecimal() or len(digits)>2:
                raise ReadFault('INVALID_CLIP_BRIGHTNESS_COPY_APPROVAL')
            store=ApprovedClipBrightnessCopyStore(args.data_root,(pid,cid,tid,int(brightness),rev))
        elif args.approve_clip_scale_copy is not None:
            from mcp_split_copy_store import ApprovedClipScaleCopyStore
            if len(args.approve_clip_scale_copy)!=1:
                raise ReadFault('INVALID_CLIP_SCALE_COPY_APPROVAL')
            pid,cid,tid,scale,rev=args.approve_clip_scale_copy[0]
            if not scale.isascii() or not scale.isdecimal() or len(scale)>3:
                raise ReadFault('INVALID_CLIP_SCALE_COPY_APPROVAL')
            store=ApprovedClipScaleCopyStore(args.data_root,(pid,cid,tid,int(scale),rev))
        elif args.approve_title_size_copy is not None:
            from mcp_split_copy_store import ApprovedTitleSizeCopyStore
            if len(args.approve_title_size_copy)!=1:
                raise ReadFault('INVALID_TITLE_SIZE_COPY_APPROVAL')
            pid,cid,tid,size,rev=args.approve_title_size_copy[0]
            if not size.isascii() or not size.isdecimal() or len(size)>3:
                raise ReadFault('INVALID_TITLE_SIZE_COPY_APPROVAL')
            store=ApprovedTitleSizeCopyStore(args.data_root,(pid,cid,tid,int(size),rev))
        elif args.enable_sync_ripple_trim_preview:
            from mcp_sync_ripple import SyncRippleTrimStore
            store=SyncRippleTrimStore(args.data_root)
        elif args.approve_sync_ripple_trim_copy is not None:
            from mcp_sync_ripple import ApprovedSyncRippleTrimStore
            if len(args.approve_sync_ripple_trim_copy)!=1:
                raise ReadFault('INVALID_SYNC_RIPPLE_APPROVAL')
            pid,cid,tid,frame,encoded,rev=args.approve_sync_ripple_trim_copy[0]
            if not frame.isascii() or not frame.isdecimal() or len(frame)>7:
                raise ReadFault('INVALID_SYNC_RIPPLE_APPROVAL')
            ids=_approved_edit_list(encoded,SyncRippleTrackIds,'INVALID_SYNC_RIPPLE_APPROVAL')
            store=ApprovedSyncRippleTrimStore(args.data_root,(pid,cid,tid,int(frame),ids,rev))
        elif args.enable_ripple_trim_preview:
            from mcp_ripple_trim import RippleTrimStore
            store=RippleTrimStore(args.data_root)
        elif args.approve_ripple_trim_copy is not None:
            from mcp_ripple_trim import ApprovedRippleTrimStore
            if len(args.approve_ripple_trim_copy)!=1:
                raise ReadFault('INVALID_RIPPLE_TRIM_APPROVAL')
            pid,cid,tid,frame,rev=args.approve_ripple_trim_copy[0]
            if not frame.isascii() or not frame.isdecimal() or len(frame)>7:
                raise ReadFault('INVALID_RIPPLE_TRIM_APPROVAL')
            store=ApprovedRippleTrimStore(args.data_root,(pid,cid,tid,int(frame),rev))
        elif args.enable_ripple_delete_preview:
            from mcp_ripple_delete import RippleDeleteStore
            store=RippleDeleteStore(args.data_root)
        elif args.approve_ripple_delete_copy is not None:
            from mcp_ripple_delete import ApprovedRippleDeleteStore
            if len(args.approve_ripple_delete_copy)!=1:
                raise ReadFault('INVALID_RIPPLE_DELETE_APPROVAL')
            store=ApprovedRippleDeleteStore(args.data_root,tuple(args.approve_ripple_delete_copy[0]))
        elif args.enable_cross_track_move_preview:
            from mcp_cross_track_move import CrossTrackMoveStore
            store=CrossTrackMoveStore(args.data_root)
        elif args.approve_cross_track_move_copy is not None:
            from mcp_cross_track_move import ApprovedCrossTrackMoveStore
            if len(args.approve_cross_track_move_copy)!=1:
                raise ReadFault('INVALID_CROSS_TRACK_APPROVAL')
            pid,cid,source,target,frame,rev=args.approve_cross_track_move_copy[0]
            if not frame.isascii() or not frame.isdecimal() or len(frame)>7:
                raise ReadFault('INVALID_CROSS_TRACK_APPROVAL')
            store=ApprovedCrossTrackMoveStore(args.data_root,(pid,cid,source,target,int(frame),rev))
        elif args.enable_track_order_preview:
            from mcp_track_order import TrackOrderStore
            store=TrackOrderStore(args.data_root)
        elif args.approve_track_order_copy is not None:
            from mcp_track_order import ApprovedTrackOrderStore
            if len(args.approve_track_order_copy)!=1:
                raise ReadFault('INVALID_TRACK_ORDER_APPROVAL')
            store=ApprovedTrackOrderStore(args.data_root,tuple(args.approve_track_order_copy[0]))
        elif args.enable_track_insert_preview:
            from mcp_track_insert import TrackInsertStore
            store=TrackInsertStore(args.data_root)
        elif args.approve_track_insert_copy is not None:
            from mcp_track_insert import ApprovedTrackInsertStore
            if len(args.approve_track_insert_copy)!=1:
                raise ReadFault('INVALID_TRACK_INSERT_APPROVAL')
            store=ApprovedTrackInsertStore(args.data_root,tuple(args.approve_track_insert_copy[0]))
        elif args.enable_audio_crossfade_preview:
            from mcp_audio_crossfade import AudioCrossfadeStore
            store=AudioCrossfadeStore(args.data_root)
        elif args.approve_audio_crossfade_copy is not None:
            from mcp_audio_crossfade import ApprovedAudioCrossfadeStore
            if len(args.approve_audio_crossfade_copy)!=1:
                raise ReadFault('INVALID_AUDIO_CROSSFADE_APPROVAL')
            pid,left,right,tid,overlap,curve,rev=args.approve_audio_crossfade_copy[0]
            if not overlap.isascii() or not overlap.isdecimal() or len(overlap)>4:
                raise ReadFault('INVALID_AUDIO_CROSSFADE_APPROVAL')
            store=ApprovedAudioCrossfadeStore(args.data_root,pid,left,right,tid,int(overlap),curve,rev)
        elif args.enable_clip_dialogue_cleanup_preview:
            from mcp_clip_dialogue_cleanup import ClipDialogueCleanupStore
            store=ClipDialogueCleanupStore(args.data_root)
        elif args.approve_clip_dialogue_cleanup_copy is not None:
            from mcp_clip_dialogue_cleanup import ApprovedClipDialogueCleanupStore
            if len(args.approve_clip_dialogue_cleanup_copy)!=1:
                raise ReadFault('INVALID_CLIP_DIALOGUE_CLEANUP_APPROVAL')
            pid,cid,tid,rev,raw=args.approve_clip_dialogue_cleanup_copy[0]
            setting=_approved_edit_list(raw,ClipDialogueCleanupSetting,'INVALID_CLIP_DIALOGUE_CLEANUP_APPROVAL')
            store=ApprovedClipDialogueCleanupStore(args.data_root,pid,cid,tid,setting,rev)
        elif args.enable_clip_noise_reduction_preview:
            from mcp_clip_noise_reduction import ClipNoiseReductionStore
            store=ClipNoiseReductionStore(args.data_root)
        elif args.approve_clip_noise_reduction_copy is not None:
            from mcp_clip_noise_reduction import ApprovedClipNoiseReductionStore
            if len(args.approve_clip_noise_reduction_copy)!=1:
                raise ReadFault('INVALID_CLIP_NOISE_REDUCTION_APPROVAL')
            pid,cid,tid,rev,raw=args.approve_clip_noise_reduction_copy[0]
            setting=_approved_edit_list(raw,ClipNoiseReductionSetting,'INVALID_CLIP_NOISE_REDUCTION_APPROVAL')
            store=ApprovedClipNoiseReductionStore(args.data_root,pid,cid,tid,setting,rev)
        elif args.enable_clip_limiter_preview:
            from mcp_clip_limiter import ClipLimiterStore
            store=ClipLimiterStore(args.data_root)
        elif args.approve_clip_limiter_copy is not None:
            from mcp_clip_limiter import ApprovedClipLimiterStore
            if len(args.approve_clip_limiter_copy)!=1:
                raise ReadFault('INVALID_CLIP_LIMITER_APPROVAL')
            pid,cid,tid,rev,raw=args.approve_clip_limiter_copy[0]
            setting=_approved_edit_list(raw,ClipLimiterSetting,'INVALID_CLIP_LIMITER_APPROVAL')
            store=ApprovedClipLimiterStore(args.data_root,pid,cid,tid,setting,rev)
        elif args.enable_clip_compressor_preview:
            from mcp_clip_compressor import ClipCompressorStore
            store=ClipCompressorStore(args.data_root)
        elif args.approve_clip_compressor_copy is not None:
            from mcp_clip_compressor import ApprovedClipCompressorStore
            if len(args.approve_clip_compressor_copy)!=1:
                raise ReadFault('INVALID_CLIP_COMPRESSOR_APPROVAL')
            pid,cid,tid,rev,raw=args.approve_clip_compressor_copy[0]
            setting=_approved_edit_list(raw,ClipCompressorSetting,'INVALID_CLIP_COMPRESSOR_APPROVAL')
            store=ApprovedClipCompressorStore(args.data_root,pid,cid,tid,setting,rev)
        elif args.enable_clip_audio_eq_preview:
            from mcp_clip_audio_eq import ClipAudioEqStore
            store=ClipAudioEqStore(args.data_root)
        elif args.approve_clip_audio_eq_copy is not None:
            from mcp_clip_audio_eq import ApprovedClipAudioEqStore
            if len(args.approve_clip_audio_eq_copy)!=1:
                raise ReadFault('INVALID_CLIP_AUDIO_EQ_APPROVAL')
            pid,cid,tid,rev,raw=args.approve_clip_audio_eq_copy[0]
            setting=_approved_edit_list(raw,ClipAudioEqSetting,'INVALID_CLIP_AUDIO_EQ_APPROVAL')
            store=ApprovedClipAudioEqStore(args.data_root,pid,cid,tid,setting,rev)
        elif args.enable_video_clip_retime_preview:
            from mcp_clip_retime import McpClipRetimeStore
            store=McpClipRetimeStore(args.data_root)
        elif args.approve_video_clip_retime_copy is not None:
            from mcp_clip_retime import ApprovedVideoClipRetimeStore
            if len(args.approve_video_clip_retime_copy)!=1:
                raise ReadFault('INVALID_CLIP_RETIME_APPROVAL')
            pid,cid,tid,rev,raw=args.approve_video_clip_retime_copy[0]
            setting=_approved_edit_list(raw,VideoRetimeSetting,'INVALID_CLIP_RETIME_APPROVAL')
            store=ApprovedVideoClipRetimeStore(args.data_root,pid,cid,tid,setting,rev)
        elif args.enable_export_range_marks_preview:
            from mcp_export_range_marks import ExportRangeMarksStore
            store=ExportRangeMarksStore(args.data_root)
        elif args.approve_export_range_marks_copy is not None:
            from mcp_export_range_marks import ApprovedExportRangeMarksStore
            if len(args.approve_export_range_marks_copy)!=1:
                raise ReadFault('INVALID_EXPORT_RANGE_MARKS_APPROVAL')
            pid,start,end,rev=args.approve_export_range_marks_copy[0]
            if any(not v.isascii() or not v.isdecimal() or len(v)>6 for v in (start,end)):
                raise ReadFault('INVALID_EXPORT_RANGE_MARKS_APPROVAL')
            store=ApprovedExportRangeMarksStore(args.data_root,(pid,int(start),int(end),rev))
        elif args.enable_av_assembly_preview:
            from mcp_av_assembly import AvAssemblyStore
            store=AvAssemblyStore(args.data_root)
        elif args.approve_av_assembly_copy is not None:
            from mcp_av_assembly import ApprovedAvAssemblyStore
            if len(args.approve_av_assembly_copy)!=1:
                raise ReadFault('INVALID_AV_ASSEMBLY_APPROVAL')
            pid,rev,raw=args.approve_av_assembly_copy[0]
            plan=_approved_edit_list(raw,AvAssemblyPlan,'INVALID_AV_ASSEMBLY_APPROVAL')
            store=ApprovedAvAssemblyStore(args.data_root,pid,plan,rev)
        elif args.enable_pcm_placement_preview:
            from mcp_pcm_placement import PcmPlacementStore
            store=PcmPlacementStore(args.data_root)
        elif args.approve_pcm_placement_copy is not None:
            from mcp_pcm_placement import ApprovedPcmPlacementStore
            if len(args.approve_pcm_placement_copy)!=1:
                raise ReadFault('INVALID_PCM_PLACEMENT_APPROVAL')
            pid,tid,slot,start,end,at,rev=args.approve_pcm_placement_copy[0]
            if any(not s.isascii() or not s.isdecimal() or len(s)>8 for s in (slot,start,end,at)):
                raise ReadFault('INVALID_PCM_PLACEMENT_APPROVAL')
            store=ApprovedPcmPlacementStore(args.data_root,pid,tid,int(slot),int(start),int(end),int(at),rev)
        elif args.scope_native_fractional_clock is not None:
            from mcp_fractional_clock import FractionalClockStore
            if len(args.scope_native_fractional_clock)!=1:
                raise ReadFault('INVALID_FRACTIONAL_CLOCK_SCOPE')
            store=FractionalClockStore(args.data_root,tuple(args.scope_native_fractional_clock[0]))
        elif args.scope_native_nested_structure is not None:
            from mcp_nested_structure import ProtectedNestedStructureStore
            if len(args.scope_native_nested_structure)!=1:
                raise ReadFault('INVALID_NESTED_STRUCTURE_SCOPE')
            store=ProtectedNestedStructureStore(args.data_root,tuple(args.scope_native_nested_structure[0]))
        elif args.approve_native_recovery_copy is not None:
            from mcp_native_recovery import ApprovedNativeRecoveryStore
            if len(args.approve_native_recovery_copy)!=1:
                raise ReadFault('INVALID_NATIVE_RECOVERY_APPROVAL')
            store=ApprovedNativeRecoveryStore(args.data_root,tuple(args.approve_native_recovery_copy[0]))
        elif args.scope_apple_au_capability is not None:
            from mcp_apple_au_capability import ApprovedAppleAUCapabilityStore
            if len(args.scope_apple_au_capability)!=1:raise ReadFault('INVALID_APPLE_AU_CAPABILITY_SCOPE')
            store=ApprovedAppleAUCapabilityStore(args.data_root,tuple(args.scope_apple_au_capability[0]))
        elif args.scope_portrait_output_plan is not None:
            from mcp_portrait_output_plan import ApprovedPortraitOutputPlanStore
            if len(args.scope_portrait_output_plan)!=1:raise ReadFault('INVALID_PORTRAIT_PROFILE_SCOPE')
            store=ApprovedPortraitOutputPlanStore(args.data_root,tuple(args.scope_portrait_output_plan[0]))
        elif args.scope_project_effect_review is not None:
            from mcp_project_effect_review import ProjectEffectReviewStore
            if len(args.scope_project_effect_review)!=1:
                raise ReadFault('INVALID_PROJECT_EFFECT_REVIEW_SCOPE')
            store=ProjectEffectReviewStore(args.data_root,tuple(args.scope_project_effect_review[0]))
        elif args.approve_missing_media_relink_copy is not None:
            from mcp_missing_relink import ApprovedMissingRelinkStore
            if len(args.approve_missing_media_relink_copy)!=1:
                raise ReadFault('INVALID_MISSING_RELINK_APPROVAL')
            store=ApprovedMissingRelinkStore(args.data_root,tuple(args.approve_missing_media_relink_copy[0]))
        elif args.enable_av_detach_preview:
            from mcp_av_detach import AVDetachStore
            store=AVDetachStore(args.data_root)
        elif args.approve_av_detach_copy is not None:
            from mcp_av_detach import ApprovedAVDetachStore
            if len(args.approve_av_detach_copy)!=1:
                raise ReadFault('INVALID_AV_DETACH_APPROVAL')
            pid,cid,tid,encoded,rev=args.approve_av_detach_copy[0]
            window=_approved_edit_list(encoded,AVDetachWindow,'INVALID_AV_DETACH_APPROVAL')
            store=ApprovedAVDetachStore(args.data_root,(pid,cid,tid,window,rev))
        elif args.enable_three_point_insert_preview:
            from mcp_three_point_insert import ThreePointInsertStore
            store=ThreePointInsertStore(args.data_root)
        elif args.approve_three_point_insert_copy is not None:
            from mcp_three_point_insert import ApprovedThreePointInsertStore
            if len(args.approve_three_point_insert_copy)!=1:
                raise ReadFault('INVALID_THREE_POINT_INSERT_APPROVAL')
            pid,tid,slot,encoded,rev=args.approve_three_point_insert_copy[0]
            if not slot.isascii() or not slot.isdecimal() or len(slot)>3:
                raise ReadFault('INVALID_THREE_POINT_INSERT_APPROVAL')
            marks=_approved_edit_list(encoded,ThreePointMarks,'INVALID_THREE_POINT_INSERT_APPROVAL')
            store=ApprovedThreePointInsertStore(args.data_root,(pid,tid,int(slot),marks,rev))
        elif args.enable_source_insert_preview:
            from mcp_source_insert import SourceInsertStore
            store=SourceInsertStore(args.data_root)
        elif args.approve_source_insert_copy is not None:
            from mcp_source_insert import ApprovedSourceInsertStore
            if len(args.approve_source_insert_copy)!=1:
                raise ReadFault('INVALID_SOURCE_INSERT_APPROVAL')
            pid,tid,frame,encoded,rev=args.approve_source_insert_copy[0]
            if not frame.isascii() or not frame.isdecimal() or len(frame)>7:
                raise ReadFault('INVALID_SOURCE_INSERT_APPROVAL')
            shot=_approved_edit_list(encoded,ShotInput,'INVALID_SOURCE_INSERT_APPROVAL')
            store=ApprovedSourceInsertStore(args.data_root,(pid,tid,int(frame),shot,rev))
        elif args.enable_shot_sequence_preview:
            from mcp_shot_assembly import ShotAssemblyStore
            store=ShotAssemblyStore(args.data_root)
        elif args.approve_shot_sequence_copy is not None:
            from mcp_shot_assembly import ApprovedShotSequenceStore
            if len(args.approve_shot_sequence_copy)!=1:
                raise ReadFault('INVALID_SHOT_SEQUENCE_APPROVAL')
            pid,tid,at,rev,raw=args.approve_shot_sequence_copy[0]
            if not at.isascii() or not at.isdecimal() or len(at)>6:
                raise ReadFault('INVALID_SHOT_SEQUENCE_APPROVAL')
            shots=_approved_edit_list(raw,ShotInputs,'INVALID_SHOT_SEQUENCE_APPROVAL')
            store=ApprovedShotSequenceStore(args.data_root,pid,tid,int(at),shots,rev)
        elif args.approve_trim_history_copy is not None:
            from mcp_trim_history import ApprovedTrimHistoryStore
            if len(args.approve_trim_history_copy)!=1:raise ReadFault('INVALID_TRIM_HISTORY_APPROVAL')
            store=ApprovedTrimHistoryStore(args.data_root,tuple(args.approve_trim_history_copy[0]))
        elif args.approve_split_history_copy is not None:
            from mcp_split_history import ApprovedSplitHistoryStore
            if len(args.approve_split_history_copy)!=1:raise ReadFault('INVALID_SPLIT_HISTORY_APPROVAL')
            before,after,clip,right,track,at,before_rev,after_rev,direction=args.approve_split_history_copy[0]
            if not at.isascii() or not at.isdecimal() or len(at)>6:raise ReadFault('INVALID_SPLIT_HISTORY_APPROVAL')
            store=ApprovedSplitHistoryStore(args.data_root,(before,after,clip,right,track,int(at),before_rev,after_rev,direction))
        elif args.approve_split_tail_copy is not None:
            from mcp_split_tail_plan import ApprovedSplitTailPlanStore
            if len(args.approve_split_tail_copy)!=1:
                raise ReadFault('INVALID_SPLIT_TAIL_APPROVAL')
            pid,cid,at,end,rev=args.approve_split_tail_copy[0]
            if any(not n.isascii() or not n.isdecimal() or len(n)>7 for n in (at,end)):
                raise ReadFault('INVALID_SPLIT_TAIL_APPROVAL')
            store=ApprovedSplitTailPlanStore(args.data_root,(pid,cid,int(at),int(end),rev))
        elif args.approve_mixed_transaction_copy is not None:
            from mcp_split_copy_store import ApprovedMixedTransactionStore
            if len(args.approve_mixed_transaction_copy)!=1:
                raise ReadFault('INVALID_MIXED_TRANSACTION_APPROVAL')
            pid,rev,raw=args.approve_mixed_transaction_copy[0]
            plan=_approved_edit_list(raw,MixedEditPlan,'INVALID_MIXED_TRANSACTION_APPROVAL')
            store=ApprovedMixedTransactionStore(args.data_root,pid,plan,rev)
        elif args.approve_property_batch_copy is not None:
            from mcp_split_copy_store import ApprovedPropertyBatchStore
            if len(args.approve_property_batch_copy)!=1:
                raise ReadFault('INVALID_PROPERTY_BATCH_COPY_APPROVAL')
            pid,rev,raw=args.approve_property_batch_copy[0]
            edits=_approved_edit_list(raw,PropertySteps,'INVALID_PROPERTY_BATCH_COPY_APPROVAL')
            store=ApprovedPropertyBatchStore(args.data_root,pid,edits,rev)
        elif args.approve_reduce_batch_copy is not None:
            from mcp_split_copy_store import ApprovedReduceBatchStore
            if len(args.approve_reduce_batch_copy)!=1:
                raise ReadFault('INVALID_REDUCE_BATCH_COPY_APPROVAL')
            pid,rev,raw=args.approve_reduce_batch_copy[0]
            edits=_approved_edit_list(raw,ReduceSteps,'INVALID_REDUCE_BATCH_COPY_APPROVAL')
            store=ApprovedReduceBatchStore(args.data_root,pid,edits,rev)
        elif args.approve_sdr_white_balance_copy is not None:
            from mcp_sdr_white_balance import ApprovedSdrWhiteBalanceCopyStore
            if len(args.approve_sdr_white_balance_copy)!=1:
                raise ReadFault('INVALID_SDR_WHITE_BALANCE_COPY_APPROVAL')
            pid,cid,tid,temp,tint,rev=args.approve_sdr_white_balance_copy[0]
            canonical={str(x) for x in range(-100,101)}
            if temp not in canonical or tint not in canonical:
                raise ReadFault('INVALID_SDR_WHITE_BALANCE_COPY_APPROVAL')
            store=ApprovedSdrWhiteBalanceCopyStore(args.data_root,(pid,cid,tid,int(temp),int(tint),rev))
        elif args.approve_effect_order_copy is not None:
            from mcp_effect_order import ApprovedEffectOrderCopyStore
            if len(args.approve_effect_order_copy)!=1:
                raise ReadFault('INVALID_EFFECT_ORDER_COPY_APPROVAL')
            store=ApprovedEffectOrderCopyStore(args.data_root,tuple(args.approve_effect_order_copy[0]))
        elif args.approve_group_brightness_copy is not None:
            from mcp_group_brightness import ApprovedGroupBrightnessCopyStore
            if len(args.approve_group_brightness_copy)!=1:
                raise ReadFault('INVALID_GROUP_BRIGHTNESS_COPY_APPROVAL')
            pid,owner,first,second,amount,rev=args.approve_group_brightness_copy[0]
            if amount not in {str(i) for i in range(-50,51)}:raise ReadFault('INVALID_GROUP_BRIGHTNESS_COPY_APPROVAL')
            store=ApprovedGroupBrightnessCopyStore(args.data_root,(pid,owner,first,second,int(amount),rev))
        elif args.approve_group_rgb_copy is not None:
            from mcp_group_rgb import ApprovedGroupRgbCopyStore
            if len(args.approve_group_rgb_copy)!=1:
                raise ReadFault('INVALID_GROUP_RGB_APPROVAL')
            pid,owner,first,second,red,green,blue,rev=args.approve_group_rgb_copy[0]
            if any(v not in {str(x) for x in range(-64,65)} for v in (red,green,blue)):
                raise ReadFault('INVALID_GROUP_RGB_APPROVAL')
            store=ApprovedGroupRgbCopyStore(args.data_root,(pid,owner,first,second,int(red),int(green),int(blue),rev))
        elif args.approve_rgb_curve_midpoint_copy is not None:
            from mcp_rgb_curve_midpoint import ApprovedRgbCurveMidpointCopyStore
            if len(args.approve_rgb_curve_midpoint_copy)!=1:
                raise ReadFault('INVALID_RGB_CURVE_MIDPOINT_COPY_APPROVAL')
            pid,cid,tid,channel,raw,rev=args.approve_rgb_curve_midpoint_copy[0]
            if raw not in {str(value) for value in range(5,96)}:
                raise ReadFault('INVALID_RGB_CURVE_MIDPOINT_COPY_APPROVAL')
            store=ApprovedRgbCurveMidpointCopyStore(args.data_root,(pid,cid,tid,channel,int(raw),rev))
        elif args.approve_sharpen_amount_copy is not None:
            from mcp_sharpen_amount import ApprovedSharpenAmountCopyStore
            if len(args.approve_sharpen_amount_copy)!=1:
                raise ReadFault('INVALID_SHARPEN_AMOUNT_COPY_APPROVAL')
            pid,cid,tid,target,rev=args.approve_sharpen_amount_copy[0]
            if target not in {str(x) for x in range(201)}:
                raise ReadFault('INVALID_SHARPEN_AMOUNT_COPY_APPROVAL')
            store=ApprovedSharpenAmountCopyStore(args.data_root,(pid,cid,tid,int(target),rev))
        elif args.approve_lut_detach_copy is not None:
            from mcp_lut_detach import ApprovedLutDetachCopyStore
            if len(args.approve_lut_detach_copy)!=1:
                raise ReadFault('INVALID_LUT_DETACH_COPY_APPROVAL')
            pid,cid,tid,target,rev=args.approve_lut_detach_copy[0]
            store=ApprovedLutDetachCopyStore(args.data_root,(pid,cid,tid,target,rev))
        elif args.approve_posterize_levels_copy is not None:
            from mcp_posterize_levels import ApprovedPosterizeLevelsCopyStore
            if len(args.approve_posterize_levels_copy)!=1:
                raise ReadFault('INVALID_POSTERIZE_LEVELS_COPY_APPROVAL')
            pid,cid,tid,target,rev=args.approve_posterize_levels_copy[0]
            if target not in {str(x) for x in range(2,33)}:
                raise ReadFault('INVALID_POSTERIZE_LEVELS_COPY_APPROVAL')
            store=ApprovedPosterizeLevelsCopyStore(args.data_root,(pid,cid,tid,int(target),rev))
        elif args.approve_lens_amount_copy is not None:
            from mcp_lens_amount import ApprovedLensAmountCopyStore
            if len(args.approve_lens_amount_copy)!=1:
                raise ReadFault('INVALID_LENS_AMOUNT_COPY_APPROVAL')
            pid,cid,tid,target,rev=args.approve_lens_amount_copy[0]
            if target not in {str(x) for x in range(-30,31)}:
                raise ReadFault('INVALID_LENS_AMOUNT_COPY_APPROVAL')
            store=ApprovedLensAmountCopyStore(args.data_root,(pid,cid,tid,int(target),rev))
        elif args.approve_mask_feather_copy is not None:
            from mcp_mask_feather import ApprovedMaskFeatherCopyStore
            if len(args.approve_mask_feather_copy)!=1:
                raise ReadFault('INVALID_MASK_FEATHER_COPY_APPROVAL')
            pid,cid,tid,target,rev=args.approve_mask_feather_copy[0]
            if target not in {str(x) for x in range(121)}:
                raise ReadFault('INVALID_MASK_FEATHER_COPY_APPROVAL')
            store=ApprovedMaskFeatherCopyStore(args.data_root,(pid,cid,tid,int(target),rev))
        elif args.approve_directional_blur_copy is not None:
            from mcp_directional_blur import ApprovedDirectionalBlurCopyStore
            if len(args.approve_directional_blur_copy)!=1:
                raise ReadFault('INVALID_DIRECTIONAL_BLUR_COPY_APPROVAL')
            pid,cid,tid,angle,length,rev=args.approve_directional_blur_copy[0]
            if angle not in {str(x) for x in range(180)} or length not in {str(x) for x in range(73)}:
                raise ReadFault('INVALID_DIRECTIONAL_BLUR_COPY_APPROVAL')
            store=ApprovedDirectionalBlurCopyStore(args.data_root,(pid,cid,tid,int(angle),int(length),rev))
        elif args.approve_static_grain_copy is not None:
            from mcp_static_grain import ApprovedStaticGrainCopyStore
            if len(args.approve_static_grain_copy)!=1:
                raise ReadFault('INVALID_STATIC_GRAIN_COPY_APPROVAL')
            pid,cid,tid,amount,seed,rev=args.approve_static_grain_copy[0]
            if amount not in {str(x) for x in range(101)} or seed not in {str(x) for x in range(256)}:
                raise ReadFault('INVALID_STATIC_GRAIN_COPY_APPROVAL')
            store=ApprovedStaticGrainCopyStore(args.data_root,(pid,cid,tid,int(amount),int(seed),rev))
        elif args.approve_gaussian_blur_copy is not None:
            from mcp_gaussian_blur import ApprovedGaussianBlurCopyStore
            if len(args.approve_gaussian_blur_copy)!=1:
                raise ReadFault('INVALID_GAUSSIAN_BLUR_COPY_APPROVAL')
            pid,cid,tid,x,y,rev=args.approve_gaussian_blur_copy[0]
            if x not in {str(x) for x in range(25)} or y not in {str(x) for x in range(25)}:
                raise ReadFault('INVALID_GAUSSIAN_BLUR_COPY_APPROVAL')
            store=ApprovedGaussianBlurCopyStore(args.data_root,(pid,cid,tid,int(x),int(y),rev))
        elif args.approve_chroma_key_copy is not None:
            from mcp_chroma_key import ApprovedChromaKeyCopyStore
            if len(args.approve_chroma_key_copy)!=1:
                raise ReadFault('INVALID_CHROMA_KEY_COPY_APPROVAL')
            pid,cid,tid,key_color,tolerance,softness,spill,rev=args.approve_chroma_key_copy[0]
            if tolerance not in {str(x) for x in range(1,101)} or any(v not in {str(x) for x in range(101)} for v in (softness,spill)):
                raise ReadFault('INVALID_CHROMA_KEY_COPY_APPROVAL')
            store=ApprovedChromaKeyCopyStore(args.data_root,(pid,cid,tid,key_color,int(tolerance),int(softness),int(spill),rev))
        elif args.approve_mask_geometry_copy is not None:
            from mcp_mask_geometry import ApprovedMaskGeometryCopyStore
            if len(args.approve_mask_geometry_copy)!=1:
                raise ReadFault('INVALID_MASK_GEOMETRY_COPY_APPROVAL')
            pid,cid,tid,center_x,center_y,width,height,rev=args.approve_mask_geometry_copy[0]
            if (any(v not in {str(x) for x in range(101)} for v in (center_x,center_y))
                or any(v not in {str(x) for x in range(5,101)} for v in (width,height))):
                raise ReadFault('INVALID_MASK_GEOMETRY_COPY_APPROVAL')
            store=ApprovedMaskGeometryCopyStore(args.data_root,(pid,cid,tid,int(center_x),int(center_y),int(width),int(height),rev))
        elif args.approve_edge_crop_copy is not None:
            from mcp_edge_crop import ApprovedEdgeCropCopyStore
            if len(args.approve_edge_crop_copy)!=1:
                raise ReadFault('INVALID_EDGE_CROP_COPY_APPROVAL')
            pid,cid,tid,left,right,top,bottom,rev=args.approve_edge_crop_copy[0]
            if any(v not in {str(x) for x in range(46)} for v in (left,right,top,bottom)):
                raise ReadFault('INVALID_EDGE_CROP_COPY_APPROVAL')
            store=ApprovedEdgeCropCopyStore(args.data_root,(pid,cid,tid,int(left),int(right),int(top),int(bottom),rev))
        elif args.approve_privacy_mosaic_add_copy is not None:
            from mcp_privacy_mosaic_add import ApprovedPrivacyMosaicAddCopyStore
            if len(args.approve_privacy_mosaic_add_copy)!=1:
                raise ReadFault('INVALID_PRIVACY_MOSAIC_ADD_COPY_APPROVAL')
            pid,cid,tid,left,top,width,height,size,rev=args.approve_privacy_mosaic_add_copy[0]
            if any(v not in {str(x) for x in range(101)} for v in (left,top,width,height,size)):
                raise ReadFault('INVALID_PRIVACY_MOSAIC_ADD_COPY_APPROVAL')
            store=ApprovedPrivacyMosaicAddCopyStore(args.data_root,(pid,cid,tid,int(left),int(top),int(width),int(height),int(size),rev))
        elif args.approve_polygon_mask_add_copy is not None:
            from mcp_polygon_mask_add import ApprovedPolygonMaskAddCopyStore
            if len(args.approve_polygon_mask_add_copy)!=1:
                raise ReadFault('INVALID_POLYGON_MASK_ADD_COPY_APPROVAL')
            pid,cid,tid,encoded,rev=args.approve_polygon_mask_add_copy[0]
            if len(encoded)>128:
                raise ReadFault('INVALID_POLYGON_MASK_ADD_COPY_APPROVAL')
            try: points=json.loads(encoded)
            except (ValueError,RecursionError):
                raise ReadFault('INVALID_POLYGON_MASK_ADD_COPY_APPROVAL') from None
            store=ApprovedPolygonMaskAddCopyStore(args.data_root,(pid,cid,tid,points,rev))
        elif args.approve_compound_mask_add_copy is not None:
            from mcp_compound_mask_add import ApprovedCompoundMaskAddCopyStore
            if len(args.approve_compound_mask_add_copy)!=1:
                raise ReadFault('INVALID_COMPOUND_MASK_ADD_COPY_APPROVAL')
            pid,cid,tid,encoded,rev=args.approve_compound_mask_add_copy[0]
            if len(encoded)>400:
                raise ReadFault('INVALID_COMPOUND_MASK_ADD_COPY_APPROVAL')
            try: paths=json.loads(encoded)
            except (ValueError,RecursionError):
                raise ReadFault('INVALID_COMPOUND_MASK_ADD_COPY_APPROVAL') from None
            store=ApprovedCompoundMaskAddCopyStore(args.data_root,(pid,cid,tid,paths,rev))
        elif args.approve_track_alpha_add_copy is not None:
            from mcp_track_alpha_add import ApprovedTrackAlphaAddCopyStore
            if len(args.approve_track_alpha_add_copy)!=1:
                raise ReadFault('INVALID_TRACK_ALPHA_ADD_COPY_APPROVAL')
            store=ApprovedTrackAlphaAddCopyStore(args.data_root,tuple(args.approve_track_alpha_add_copy[0]))
        elif args.approve_scale_keys_copy is not None:
            from mcp_scale_keys import ApprovedScaleKeysCopyStore
            if len(args.approve_scale_keys_copy)!=1:
                raise ReadFault('INVALID_SCALE_KEYS_COPY_APPROVAL')
            pid,cid,tid,first,last,rev=args.approve_scale_keys_copy[0]
            if first not in {str(x) for x in range(5,101)} or last not in {str(x) for x in range(5,101)}:
                raise ReadFault('INVALID_SCALE_KEYS_COPY_APPROVAL')
            store=ApprovedScaleKeysCopyStore(args.data_root,(pid,cid,tid,int(first),int(last),rev))
        elif args.approve_native_stabilization is not None:
            from mcp_native_stabilization import ApprovedNativeStabilizationStore
            if len(args.approve_native_stabilization)!=1:
                raise ReadFault('INVALID_NATIVE_STABILIZATION_APPROVAL')
            store=ApprovedNativeStabilizationStore(args.data_root,tuple(args.approve_native_stabilization[0]))
        elif args.approve_native_mask_track is not None:
            from mcp_native_mask_track import ApprovedNativeMaskTrackStore
            if len(args.approve_native_mask_track)!=1:
                raise ReadFault('INVALID_NATIVE_MASK_TRACK_APPROVAL')
            store=ApprovedNativeMaskTrackStore(args.data_root,tuple(args.approve_native_mask_track[0]))
        elif args.approve_native_similarity_track is not None:
            from mcp_native_similarity_track import ApprovedNativeSimilarityTrackStore
            if len(args.approve_native_similarity_track)!=1:
                raise ReadFault('INVALID_NATIVE_SIMILARITY_TRACK_APPROVAL')
            store=ApprovedNativeSimilarityTrackStore(args.data_root,tuple(args.approve_native_similarity_track[0]))
        elif args.approve_native_polygon_track is not None:
            from mcp_native_polygon_track import ApprovedNativePolygonTrackStore
            if len(args.approve_native_polygon_track)!=1:
                raise ReadFault('INVALID_NATIVE_POLYGON_TRACK_APPROVAL')
            pid,cid,tid,revision,digest,encoded=args.approve_native_polygon_track[0]
            if len(encoded)>128:
                raise ReadFault('INVALID_NATIVE_POLYGON_TRACK_APPROVAL')
            try:points=json.loads(encoded)
            except (ValueError,RecursionError):
                raise ReadFault('INVALID_NATIVE_POLYGON_TRACK_APPROVAL') from None
            store=ApprovedNativePolygonTrackStore(args.data_root,(pid,cid,tid,revision,digest),points)
        elif args.approve_silent_reverse_copy is not None:
            from mcp_silent_reverse import ApprovedSilentReverseCopyStore
            if len(args.approve_silent_reverse_copy)!=1:
                raise ReadFault('INVALID_SILENT_REVERSE_COPY_APPROVAL')
            store=ApprovedSilentReverseCopyStore(args.data_root,tuple(args.approve_silent_reverse_copy[0]))
        elif args.approve_rotation_keys_copy is not None:
            from mcp_rotation_keys import ApprovedRotationKeysCopyStore
            if len(args.approve_rotation_keys_copy)!=1:
                raise ReadFault('INVALID_ROTATION_KEYS_COPY_APPROVAL')
            pid,cid,tid,first,last,rev=args.approve_rotation_keys_copy[0]
            if first not in {str(x) for x in range(-90,91)} or last not in {str(x) for x in range(-90,91)}:
                raise ReadFault('INVALID_ROTATION_KEYS_COPY_APPROVAL')
            store=ApprovedRotationKeysCopyStore(args.data_root,(pid,cid,tid,int(first),int(last),rev))
        elif args.approve_position_bezier_copy is not None:
            from mcp_position_bezier import ApprovedPositionBezierCopyStore
            if len(args.approve_position_bezier_copy)!=1:
                raise ReadFault('INVALID_POSITION_BEZIER_COPY_APPROVAL')
            pid,cid,tid,*values,rev=args.approve_position_bezier_copy[0]
            if any(v not in {str(x) for x in range(101)} for v in values):
                raise ReadFault('INVALID_POSITION_BEZIER_COPY_APPROVAL')
            store=ApprovedPositionBezierCopyStore(args.data_root,(pid,cid,tid,*map(int,values),rev))
        elif args.approve_highlight_glow_copy is not None:
            from mcp_highlight_glow import ApprovedHighlightGlowCopyStore
            if len(args.approve_highlight_glow_copy)!=1:
                raise ReadFault('INVALID_HIGHLIGHT_GLOW_COPY_APPROVAL')
            pid,cid,tid,glow_threshold,glow_radius,glow_strength,rev=args.approve_highlight_glow_copy[0]
            if (glow_threshold not in {str(x) for x in range(101)} or glow_radius not in {str(x) for x in range(1,25)}
                or glow_strength not in {str(x) for x in range(201)}):
                raise ReadFault('INVALID_HIGHLIGHT_GLOW_COPY_APPROVAL')
            store=ApprovedHighlightGlowCopyStore(args.data_root,(pid,cid,tid,int(glow_threshold),int(glow_radius),int(glow_strength),rev))
        elif args.approve_color_controls_copy is not None:
            from mcp_color_controls import ApprovedColorControlsCopyStore
            if len(args.approve_color_controls_copy)!=1:
                raise ReadFault('INVALID_COLOR_CONTROLS_COPY_APPROVAL')
            pid,cid,tid,contrast_percent,saturation_percent,rev=args.approve_color_controls_copy[0]
            if contrast_percent not in {str(x) for x in range(50,151)} or saturation_percent not in {str(x) for x in range(201)}:
                raise ReadFault('INVALID_COLOR_CONTROLS_COPY_APPROVAL')
            store=ApprovedColorControlsCopyStore(args.data_root,(pid,cid,tid,int(contrast_percent),int(saturation_percent),rev))
        elif args.approve_sdr_exposure_copy is not None:
            from mcp_sdr_exposure import ApprovedSdrExposureCopyStore
            if len(args.approve_sdr_exposure_copy)!=1:
                raise ReadFault('INVALID_SDR_EXPOSURE_COPY_APPROVAL')
            pid,cid,tid,target,rev=args.approve_sdr_exposure_copy[0]
            if target not in {str(x) for x in range(-30,31)}:
                raise ReadFault('INVALID_SDR_EXPOSURE_COPY_APPROVAL')
            store=ApprovedSdrExposureCopyStore(args.data_root,(pid,cid,tid,int(target),rev))
        elif args.approve_title_alignment_copy is not None:
            from mcp_title_alignment import ApprovedTitleAlignmentCopyStore
            if len(args.approve_title_alignment_copy)!=1:
                raise ReadFault('INVALID_TITLE_ALIGNMENT_COPY_APPROVAL')
            store=ApprovedTitleAlignmentCopyStore(args.data_root,tuple(args.approve_title_alignment_copy[0]))
        elif args.approve_srt_import_copy is not None:
            from mcp_srt_import import ApprovedSrtImportCopyStore
            if len(args.approve_srt_import_copy)!=1:
                raise ReadFault('INVALID_SRT_IMPORT_APPROVAL')
            store=ApprovedSrtImportCopyStore(args.data_root,tuple(args.approve_srt_import_copy[0]))
        elif args.approve_kdenlive_stock_stack_copy is not None:
            from mcp_kdenlive_stock_stack import ApprovedKdenliveStockStackStore
            if len(args.approve_kdenlive_stock_stack_copy)!=1:raise ReadFault('INVALID_KDENLIVE_STACK_APPROVAL')
            store=ApprovedKdenliveStockStackStore(args.data_root,tuple(args.approve_kdenlive_stock_stack_copy[0]))
        elif args.approve_native_visual_preset_import_copy is not None:
            from mcp_native_visual_preset_import import ApprovedVisualPresetImportStore
            if len(args.approve_native_visual_preset_import_copy)!=1:raise ReadFault('INVALID_VISUAL_PRESET_IMPORT_APPROVAL')
            store=ApprovedVisualPresetImportStore(args.data_root,tuple(args.approve_native_visual_preset_import_copy[0]))
        elif args.approve_native_visual_preset_release is not None:
            from mcp_native_visual_preset import ApprovedNativeVisualPresetStore
            if len(args.approve_native_visual_preset_release)!=1:raise ReadFault('INVALID_VISUAL_PRESET_EXPORT_APPROVAL')
            pid,cid,tid,rev,release=args.approve_native_visual_preset_release[0]
            if not (1<=len(release)<=4 and release.isascii() and release.isdigit()):
                raise ReadFault('INVALID_VISUAL_PRESET_EXPORT_APPROVAL')
            store=ApprovedNativeVisualPresetStore(args.data_root,(pid,cid,tid,rev),int(release))
        elif args.approve_native_visual_preset is not None:
            from mcp_native_visual_preset import ApprovedNativeVisualPresetStore
            if len(args.approve_native_visual_preset)!=1:
                raise ReadFault('INVALID_VISUAL_PRESET_EXPORT_APPROVAL')
            store=ApprovedNativeVisualPresetStore(args.data_root,tuple(args.approve_native_visual_preset[0]))
        elif args.approve_hidden_layer_psd is not None:
            from mcp_hidden_layer_psd import ApprovedHiddenLayerPsdStore
            if len(args.approve_hidden_layer_psd)!=1:raise ReadFault('INVALID_HIDDEN_PSD_APPROVAL')
            pid,frame,raw,rev=args.approve_hidden_layer_psd[0]
            if not (1<=len(frame)<=4 and frame.isascii() and frame.isdigit()):raise ReadFault('INVALID_HIDDEN_PSD_APPROVAL')
            hashes=_approved_edit_list(raw,ThreePsdDigests,'INVALID_HIDDEN_PSD_APPROVAL')
            store=ApprovedHiddenLayerPsdStore(args.data_root,(pid,int(frame),hashes,rev))
        elif args.approve_three_layer_psd is not None:
            from mcp_three_layer_psd import ApprovedThreeLayerPsdStore
            if len(args.approve_three_layer_psd)!=1:raise ReadFault('INVALID_THREE_PSD_APPROVAL')
            pid,frame,raw,rev=args.approve_three_layer_psd[0]
            if not (1<=len(frame)<=4 and frame.isascii() and frame.isdigit()):raise ReadFault('INVALID_THREE_PSD_APPROVAL')
            hashes=_approved_edit_list(raw,ThreePsdDigests,'INVALID_THREE_PSD_APPROVAL')
            store=ApprovedThreeLayerPsdStore(args.data_root,(pid,int(frame),hashes,rev))
        elif args.approve_still_psd_export is not None:
            from mcp_still_psd_export import ApprovedStillPsdExportStore,MAX_FRAME as PSD_MAX_FRAME
            if len(args.approve_still_psd_export)!=1:
                raise ReadFault('INVALID_STILL_PSD_EXPORT_APPROVAL')
            pid,frame,raw,rev=args.approve_still_psd_export[0]
            if not (1<=len(frame)<=len(str(PSD_MAX_FRAME)) and frame.isascii() and frame.isdigit()):
                raise ReadFault('INVALID_STILL_PSD_EXPORT_APPROVAL')
            hashes=_approved_edit_list(raw,StillPsdDigests,'INVALID_STILL_PSD_EXPORT_APPROVAL')
            store=ApprovedStillPsdExportStore(args.data_root,(pid,int(frame),hashes,rev))
        elif args.approve_srt_export is not None:
            from mcp_srt_export import ApprovedSrtExportStore
            if len(args.approve_srt_export)!=1:
                raise ReadFault('INVALID_SRT_EXPORT_APPROVAL')
            store=ApprovedSrtExportStore(args.data_root,tuple(args.approve_srt_export[0]))
        elif args.approve_caption_style_copy is not None:
            from mcp_caption_style import ApprovedCaptionStyleCopyStore
            if len(args.approve_caption_style_copy)!=1:
                raise ReadFault('INVALID_CAPTION_STYLE_COPY_APPROVAL')
            pid,tid,rev,raw=args.approve_caption_style_copy[0]
            style=_approved_edit_list(raw,CaptionTrackStyle,'INVALID_CAPTION_STYLE_COPY_APPROVAL')
            store=ApprovedCaptionStyleCopyStore(args.data_root,(pid,tid,style,rev))
        elif args.approve_title_motion_recipe_copy is not None:
            from mcp_title_motion_recipe import ApprovedTitleMotionRecipeCopyStore
            if len(args.approve_title_motion_recipe_copy)!=1:
                raise ReadFault('INVALID_TITLE_MOTION_COPY_APPROVAL')
            pid,cid,tid,recipe,raw,rev=args.approve_title_motion_recipe_copy[0]
            if raw not in {str(value) for value in range(1,601)}:
                raise ReadFault('INVALID_TITLE_MOTION_COPY_APPROVAL')
            store=ApprovedTitleMotionRecipeCopyStore(args.data_root,(pid,cid,tid,recipe,int(raw),rev))
        elif args.approve_linked_raster_source_copy is not None:
            from mcp_linked_raster_source import ApprovedLinkedRasterSourceCopyStore
            if len(args.approve_linked_raster_source_copy)!=1:
                raise ReadFault('INVALID_LINKED_RASTER_COPY_APPROVAL')
            store=ApprovedLinkedRasterSourceCopyStore(args.data_root,tuple(args.approve_linked_raster_source_copy[0]))
        elif args.approve_vector_rectangle_bounds_copy is not None:
            from mcp_vector_rectangle_bounds import ApprovedVectorRectangleBoundsCopyStore
            if len(args.approve_vector_rectangle_bounds_copy)!=1:
                raise ReadFault('INVALID_VECTOR_RECT_COPY_APPROVAL')
            pid,cid,tid,raw,rev=args.approve_vector_rectangle_bounds_copy[0]
            bounds=_approved_edit_list(raw,VectorRectBounds,'INVALID_VECTOR_RECT_COPY_APPROVAL')
            store=ApprovedVectorRectangleBoundsCopyStore(args.data_root,(pid,cid,tid,bounds,rev))
        elif args.approve_stamp_clone_copy is not None:
            from mcp_stamp_clone import ApprovedStampCloneCopyStore
            if len(args.approve_stamp_clone_copy)!=1:
                raise ReadFault('INVALID_STAMP_CLONE_COPY_APPROVAL')
            pid,cid,tid,sx,sy,tx,ty,radius,digest,rev=args.approve_stamp_clone_copy[0]
            points=(sx,sy,tx,ty,radius)
            if any(not (1<=len(p)<=3 and p.isascii() and p.isdigit()) for p in points):
                raise ReadFault('INVALID_STAMP_CLONE_COPY_APPROVAL')
            store=ApprovedStampCloneCopyStore(args.data_root,(pid,cid,tid,*(int(p) for p in points),digest,rev))
        elif args.approve_brush_dab_add_copy is not None:
            from mcp_brush_dab_add import ApprovedBrushDabAddCopyStore
            if len(args.approve_brush_dab_add_copy)!=1:
                raise ReadFault('INVALID_BRUSH_DAB_ADD_COPY_APPROVAL')
            pid,cid,tid,x,y,color,diameter,digest,rev=args.approve_brush_dab_add_copy[0]
            if diameter!='48' or any(not (1<=len(p)<=4 and p.isascii() and p.isdigit()) for p in (x,y)):
                raise ReadFault('INVALID_BRUSH_DAB_ADD_COPY_APPROVAL')
            store=ApprovedBrushDabAddCopyStore(args.data_root,(pid,cid,tid,int(x),int(y),color,48,digest,rev))
        elif args.approve_brush_dab_remove_copy is not None:
            from mcp_brush_dab_remove import ApprovedBrushDabRemoveCopyStore
            if len(args.approve_brush_dab_remove_copy)!=1:
                raise ReadFault('INVALID_BRUSH_DAB_COPY_APPROVAL')
            pid,cid,tid,number,digest,rev=args.approve_brush_dab_remove_copy[0]
            if number not in '12345678' or len(number)!=1:raise ReadFault('INVALID_BRUSH_DAB_COPY_APPROVAL')
            store=ApprovedBrushDabRemoveCopyStore(args.data_root,(pid,cid,tid,int(number),digest,rev))
        elif args.approve_region_rectangle_fill_copy is not None:
            from mcp_region_rectangle_fill import ApprovedRegionRectangleFillCopyStore
            if len(args.approve_region_rectangle_fill_copy)!=1:
                raise ReadFault('INVALID_REGION_RECT_COPY_APPROVAL')
            pid,cid,tid,raw,color,digest,rev=args.approve_region_rectangle_fill_copy[0]
            bounds=_approved_edit_list(raw,VectorRectBounds,'INVALID_REGION_RECT_COPY_APPROVAL')
            store=ApprovedRegionRectangleFillCopyStore(args.data_root,(pid,cid,tid,bounds,color,digest,rev))
        elif args.approve_solid_fill_color_copy is not None:
            from mcp_solid_fill_color import ApprovedSolidFillColorCopyStore
            if len(args.approve_solid_fill_color_copy)!=1:
                raise ReadFault('INVALID_SOLID_FILL_COLOR_COPY_APPROVAL')
            store=ApprovedSolidFillColorCopyStore(args.data_root,tuple(args.approve_solid_fill_color_copy[0]))
        elif args.approve_title_text_copy is not None:
            from mcp_title_text import ApprovedTitleTextCopyStore
            if len(args.approve_title_text_copy)!=1:
                raise ReadFault('INVALID_TITLE_TEXT_COPY_APPROVAL')
            store=ApprovedTitleTextCopyStore(args.data_root,tuple(args.approve_title_text_copy[0]))
        elif args.approve_title_spacing_copy is not None:
            from mcp_title_spacing import ApprovedTitleSpacingCopyStore
            if len(args.approve_title_spacing_copy)!=1:
                raise ReadFault('INVALID_TITLE_SPACING_COPY_APPROVAL')
            pid,cid,tid,raw,rev=args.approve_title_spacing_copy[0]
            if raw not in {str(value) for value in range(121)}:
                raise ReadFault('INVALID_TITLE_SPACING_COPY_APPROVAL')
            store=ApprovedTitleSpacingCopyStore(args.data_root,(pid,cid,tid,int(raw),rev))
        elif args.approve_image_outline_width_copy is not None:
            from mcp_image_outline_width import ApprovedImageOutlineWidthCopyStore
            if len(args.approve_image_outline_width_copy)!=1:
                raise ReadFault('INVALID_IMAGE_OUTLINE_WIDTH_COPY_APPROVAL')
            pid,cid,tid,raw,rev=args.approve_image_outline_width_copy[0]
            if raw not in {str(value) for value in range(1,17)}:
                raise ReadFault('INVALID_IMAGE_OUTLINE_WIDTH_COPY_APPROVAL')
            store=ApprovedImageOutlineWidthCopyStore(args.data_root,(pid,cid,tid,int(raw),rev))
        elif args.approve_layer_blend_mode_copy is not None:
            from mcp_layer_blend_mode import ApprovedLayerBlendModeCopyStore
            if len(args.approve_layer_blend_mode_copy)!=1:
                raise ReadFault('INVALID_LAYER_BLEND_MODE_COPY_APPROVAL')
            store=ApprovedLayerBlendModeCopyStore(args.data_root,tuple(args.approve_layer_blend_mode_copy[0]))
        elif args.approve_title_font_availability is not None:
            from mcp_title_font_availability import ApprovedTitleFontAvailabilityStore
            if len(args.approve_title_font_availability)!=1:raise ReadFault('INVALID_TITLE_FONT_AVAILABILITY_APPROVAL')
            store=ApprovedTitleFontAvailabilityStore(args.data_root,tuple(args.approve_title_font_availability[0]))
        elif args.approve_title_font_copy is not None:
            from mcp_title_font import ApprovedTitleFontCopyStore
            if len(args.approve_title_font_copy)!=1:
                raise ReadFault('INVALID_TITLE_FONT_COPY_APPROVAL')
            store=ApprovedTitleFontCopyStore(args.data_root,tuple(args.approve_title_font_copy[0]))
        elif args.approve_title_color_copy is not None:
            from mcp_split_copy_store import ApprovedTitleColorCopyStore
            if len(args.approve_title_color_copy)!=1:
                raise ReadFault('INVALID_TITLE_COLOR_COPY_APPROVAL')
            store=ApprovedTitleColorCopyStore(args.data_root,tuple(args.approve_title_color_copy[0]))
        elif args.approve_audio_fades_copy is not None:
            from mcp_split_copy_store import ApprovedAudioFadesCopyStore
            if len(args.approve_audio_fades_copy)!=1:
                raise ReadFault('INVALID_AUDIO_FADES_COPY_APPROVAL')
            pid,cid,tid,fade_in,fade_out,rev=args.approve_audio_fades_copy[0]
            if any(not v.isascii() or not v.isdecimal() or len(v)>5 for v in (fade_in,fade_out)):
                raise ReadFault('INVALID_AUDIO_FADES_COPY_APPROVAL')
            store=ApprovedAudioFadesCopyStore(args.data_root,(pid,cid,tid,int(fade_in),int(fade_out),rev))
        elif args.approve_video_fades_copy is not None:
            from mcp_split_copy_store import ApprovedVideoFadesCopyStore
            if len(args.approve_video_fades_copy)!=1:
                raise ReadFault('INVALID_VIDEO_FADES_COPY_APPROVAL')
            pid,cid,tid,fade_in,fade_out,rev=args.approve_video_fades_copy[0]
            if any(not v.isascii() or not v.isdecimal() or len(v)>5 for v in (fade_in,fade_out)):
                raise ReadFault('INVALID_VIDEO_FADES_COPY_APPROVAL')
            store=ApprovedVideoFadesCopyStore(args.data_root,(pid,cid,tid,int(fade_in),int(fade_out),rev))
        elif args.approve_dissolve_copy is not None:
            from mcp_split_copy_store import ApprovedDissolveCopyStore
            if len(args.approve_dissolve_copy)!=1:
                raise ReadFault('INVALID_DISSOLVE_COPY_APPROVAL')
            pid,cid,tid,from_id,duration,rev=args.approve_dissolve_copy[0]
            if not duration.isascii() or not duration.isdecimal() or len(duration)>3:
                raise ReadFault('INVALID_DISSOLVE_COPY_APPROVAL')
            store=ApprovedDissolveCopyStore(args.data_root,(pid,cid,tid,from_id,int(duration),rev))
        elif args.approve_wipe_copy is not None:
            from mcp_split_copy_store import ApprovedWipeCopyStore
            if len(args.approve_wipe_copy)!=1:
                raise ReadFault('INVALID_WIPE_COPY_APPROVAL')
            pid,cid,tid,from_id,duration,kind,rev=args.approve_wipe_copy[0]
            if not duration.isascii() or not duration.isdecimal() or len(duration)>3:
                raise ReadFault('INVALID_WIPE_COPY_APPROVAL')
            store=ApprovedWipeCopyStore(args.data_root,(pid,cid,tid,from_id,int(duration),kind,rev))
        elif args.approve_spatial_transition_copy is not None:
            from mcp_split_copy_store import ApprovedSpatialTransitionCopyStore
            if len(args.approve_spatial_transition_copy)!=1:
                raise ReadFault('INVALID_SPATIAL_TRANSITION_COPY_APPROVAL')
            pid,cid,tid,from_id,duration,kind,rev=args.approve_spatial_transition_copy[0]
            if not duration.isascii() or not duration.isdecimal() or len(duration)>3:
                raise ReadFault('INVALID_SPATIAL_TRANSITION_COPY_APPROVAL')
            store=ApprovedSpatialTransitionCopyStore(args.data_root,(pid,cid,tid,from_id,int(duration),kind,rev))
        elif args.approve_color_dip_copy is not None:
            from mcp_split_copy_store import ApprovedColorDipCopyStore
            if len(args.approve_color_dip_copy)!=1:
                raise ReadFault('INVALID_COLOR_DIP_COPY_APPROVAL')
            pid,cid,tid,from_id,duration,kind,rev=args.approve_color_dip_copy[0]
            if not duration.isascii() or not duration.isdecimal() or len(duration)>3:
                raise ReadFault('INVALID_COLOR_DIP_COPY_APPROVAL')
            store=ApprovedColorDipCopyStore(args.data_root,(pid,cid,tid,from_id,int(duration),kind,rev))
        elif args.approve_motion_match_copy is not None:
            from mcp_split_copy_store import ApprovedMotionMatchCopyStore
            if len(args.approve_motion_match_copy)!=1:
                raise ReadFault('INVALID_MOTION_MATCH_COPY_APPROVAL')
            pid,cid,tid,from_id,duration,dx,dy,rev=args.approve_motion_match_copy[0]
            if not duration.isascii() or not duration.isdecimal() or len(duration)>3:
                raise ReadFault('INVALID_MOTION_MATCH_COPY_APPROVAL')
            if any(not n.isascii() or not n.removeprefix('-').isdecimal() or len(n)>3 for n in (dx,dy)):
                raise ReadFault('INVALID_MOTION_MATCH_COPY_APPROVAL')
            store=ApprovedMotionMatchCopyStore(args.data_root,(pid,cid,tid,from_id,int(duration),int(dx),int(dy),rev))
        elif args.approve_clip_position_copy is not None:
            from mcp_split_copy_store import ApprovedClipPositionCopyStore
            if len(args.approve_clip_position_copy)!=1:
                raise ReadFault('INVALID_CLIP_POSITION_COPY_APPROVAL')
            pid,cid,tid,x,y,rev=args.approve_clip_position_copy[0]
            if any(not value.isascii() or not value.isdecimal() or len(value)>3 for value in (x,y)):
                raise ReadFault('INVALID_CLIP_POSITION_COPY_APPROVAL')
            store=ApprovedClipPositionCopyStore(args.data_root,(pid,cid,tid,int(x),int(y),rev))
        elif args.approve_position_keys_copy is not None:
            from mcp_split_copy_store import ApprovedPositionKeysCopyStore
            if len(args.approve_position_keys_copy)!=1:
                raise ReadFault('INVALID_POSITION_KEYS_COPY_APPROVAL')
            pid,cid,tid,x,y,end_x,end_y,rev=args.approve_position_keys_copy[0]
            if any(not value.isascii() or not value.isdecimal() or len(value)>3 for value in (x,y,end_x,end_y)):
                raise ReadFault('INVALID_POSITION_KEYS_COPY_APPROVAL')
            store=ApprovedPositionKeysCopyStore(args.data_root,(pid,cid,tid,int(x),int(y),int(end_x),int(end_y),rev))
        elif args.approve_opacity_keys_copy is not None:
            from mcp_split_copy_store import ApprovedOpacityKeysCopyStore
            if len(args.approve_opacity_keys_copy)!=1:
                raise ReadFault('INVALID_OPACITY_KEYS_COPY_APPROVAL')
            pid,cid,tid,start,end,rev=args.approve_opacity_keys_copy[0]
            if any(not value.isascii() or not value.isdecimal() or len(value)>3 for value in (start,end)):
                raise ReadFault('INVALID_OPACITY_KEYS_COPY_APPROVAL')
            store=ApprovedOpacityKeysCopyStore(args.data_root,(pid,cid,tid,int(start),int(end),rev))
        elif args.approve_brightness_keys_copy is not None:
            from mcp_split_copy_store import ApprovedBrightnessKeysCopyStore
            if len(args.approve_brightness_keys_copy)!=1:
                raise ReadFault('INVALID_BRIGHTNESS_KEYS_COPY_APPROVAL')
            pid,cid,tid,start,end,rev=args.approve_brightness_keys_copy[0]
            if any(not value.isascii() or not value.removeprefix("-").isdecimal() or len(value)>3 for value in (start,end)):
                raise ReadFault('INVALID_BRIGHTNESS_KEYS_COPY_APPROVAL')
            store=ApprovedBrightnessKeysCopyStore(args.data_root,(pid,cid,tid,int(start),int(end),rev))
        elif args.approve_position_ease_copy is not None:
            from mcp_split_copy_store import ApprovedPositionEaseCopyStore
            if len(args.approve_position_ease_copy)!=1:
                raise ReadFault('INVALID_POSITION_EASE_COPY_APPROVAL')
            pid,cid,tid,easing,rev=args.approve_position_ease_copy[0]
            store=ApprovedPositionEaseCopyStore(args.data_root,(pid,cid,tid,easing,rev))
        elif args.approve_motion_split_copy is not None:
            from mcp_split_copy_store import ApprovedMotionSplitCopyStore
            if len(args.approve_motion_split_copy)!=1:
                raise ReadFault('INVALID_MOTION_SPLIT_COPY_APPROVAL')
            pid,cid,tid,frame,rev=args.approve_motion_split_copy[0]
            if not frame.isascii() or not frame.isdecimal() or len(frame)>6:
                raise ReadFault('INVALID_MOTION_SPLIT_COPY_APPROVAL')
            store=ApprovedMotionSplitCopyStore(args.data_root,(pid,cid,tid,int(frame),rev))
        elif args.approve_clip_rotation_copy is not None:
            from mcp_split_copy_store import ApprovedClipRotationCopyStore
            if len(args.approve_clip_rotation_copy)!=1:
                raise ReadFault('INVALID_CLIP_ROTATION_COPY_APPROVAL')
            pid,cid,tid,degrees,rev=args.approve_clip_rotation_copy[0]
            digits=degrees[1:] if degrees.startswith(('-', '+')) else degrees
            if not digits.isascii() or not digits.isdecimal() or len(digits)>3:
                raise ReadFault('INVALID_CLIP_ROTATION_COPY_APPROVAL')
            store=ApprovedClipRotationCopyStore(args.data_root,(pid,cid,tid,int(degrees),rev))
        elif args.enable_track_rename_preview:
            from mcp_track_rename import TrackRenameStore
            store=TrackRenameStore(args.data_root)
        elif args.approve_track_rename_copy is not None:
            from mcp_track_rename import ApprovedTrackRenameStore
            if len(args.approve_track_rename_copy)!=1:
                raise ReadFault('INVALID_TRACK_RENAME_APPROVAL')
            pid,tid,rev,encoded=args.approve_track_rename_copy[0]
            label=_approved_edit_list(encoded,TrackRenameLabel,'INVALID_TRACK_RENAME_APPROVAL')
            store=ApprovedTrackRenameStore(args.data_root,(pid,tid,label,rev))
        elif args.enable_track_lock_preview:
            from mcp_track_lock import TrackLockStore
            store=TrackLockStore(args.data_root)
        elif args.approve_track_lock_copy is not None:
            from mcp_track_lock import ApprovedTrackLockStore
            if len(args.approve_track_lock_copy)!=1:
                raise ReadFault('INVALID_TRACK_LOCK_APPROVAL')
            pid,tid,value,rev=args.approve_track_lock_copy[0]
            if value not in ('true','false'):raise ReadFault('INVALID_TRACK_LOCK_APPROVAL')
            store=ApprovedTrackLockStore(args.data_root,(pid,tid,value=='true',rev))
        elif args.approve_track_mute_copy is not None:
            from mcp_split_copy_store import ApprovedTrackMuteCopyStore
            if len(args.approve_track_mute_copy)!=1:
                raise ReadFault('INVALID_TRACK_MUTE_COPY_APPROVAL')
            pid,tid,muted,rev=args.approve_track_mute_copy[0]
            if muted not in ('true','false'):
                raise ReadFault('INVALID_TRACK_MUTE_COPY_APPROVAL')
            store=ApprovedTrackMuteCopyStore(args.data_root,(pid,tid,muted=='true',rev))
        elif args.approve_track_gain_copy is not None:
            from mcp_split_copy_store import ApprovedTrackGainCopyStore
            if len(args.approve_track_gain_copy)!=1:
                raise ReadFault('INVALID_TRACK_GAIN_COPY_APPROVAL')
            pid,tid,gain,rev=args.approve_track_gain_copy[0]
            digits=gain[1:] if gain.startswith(('-', '+')) else gain
            if not digits.isascii() or not digits.isdecimal() or len(digits)>3:
                raise ReadFault('INVALID_TRACK_GAIN_COPY_APPROVAL')
            store=ApprovedTrackGainCopyStore(args.data_root,(pid,tid,int(gain),rev))
        elif args.approve_slide_copy is not None:
            from mcp_split_copy_store import ApprovedSlideCopyStore
            if len(args.approve_slide_copy)!=1:
                raise ReadFault('INVALID_SLIDE_COPY_APPROVAL')
            pid,left,center,right,tid,delta,rev=args.approve_slide_copy[0]
            digits=delta[1:] if delta.startswith(('-', '+')) else delta
            if not digits.isascii() or not digits.isdecimal() or len(digits)>6:
                raise ReadFault('INVALID_SLIDE_COPY_APPROVAL')
            store=ApprovedSlideCopyStore(args.data_root,(pid,left,center,right,tid,int(delta),rev))
        elif args.approve_roll_copy is not None:
            from mcp_split_copy_store import ApprovedRollCopyStore
            if len(args.approve_roll_copy)!=1:
                raise ReadFault('INVALID_ROLL_COPY_APPROVAL')
            pid,left,right,tid,delta,rev=args.approve_roll_copy[0]
            digits=delta[1:] if delta.startswith(('-', '+')) else delta
            if not digits.isascii() or not digits.isdecimal() or len(digits)>6:
                raise ReadFault('INVALID_ROLL_COPY_APPROVAL')
            store=ApprovedRollCopyStore(args.data_root,(pid,left,right,tid,int(delta),rev))
        elif args.approve_slip_copy is not None:
            from mcp_split_copy_store import ApprovedSlipCopyStore
            if len(args.approve_slip_copy)!=1:
                raise ReadFault('INVALID_SLIP_COPY_APPROVAL')
            pid,cid,tid,delta,rev=args.approve_slip_copy[0]
            digits=delta[1:] if delta.startswith(('-', '+')) else delta
            if not digits.isascii() or not digits.isdecimal() or len(digits)>6:
                raise ReadFault('INVALID_SLIP_COPY_APPROVAL')
            store=ApprovedSlipCopyStore(args.data_root,(pid,cid,tid,int(delta),rev))
        elif args.approve_marker_omit_copy is not None:
            from mcp_split_copy_store import ApprovedMarkerOmitCopyStore
            if len(args.approve_marker_omit_copy)!=1:
                raise ReadFault('INVALID_MARKER_OMIT_COPY_APPROVAL')
            pid,mid,frame,rev=args.approve_marker_omit_copy[0]
            if not frame.isascii() or not frame.isdecimal() or len(frame)>6:
                raise ReadFault('INVALID_MARKER_OMIT_COPY_APPROVAL')
            store=ApprovedMarkerOmitCopyStore(args.data_root,(pid,mid,int(frame),rev))
        elif args.approve_marker_move_copy is not None:
            from mcp_split_copy_store import ApprovedMarkerMoveCopyStore
            if len(args.approve_marker_move_copy)!=1:
                raise ReadFault('INVALID_MARKER_MOVE_COPY_APPROVAL')
            pid,mid,frame,rev=args.approve_marker_move_copy[0]
            if not frame.isascii() or not frame.isdecimal() or len(frame)>6:
                raise ReadFault('INVALID_MARKER_MOVE_COPY_APPROVAL')
            store=ApprovedMarkerMoveCopyStore(args.data_root,(pid,mid,int(frame),rev))
        elif args.approve_marker_copy is not None:
            from mcp_split_copy_store import ApprovedMarkerCopyStore
            if len(args.approve_marker_copy)!=1:
                raise ReadFault('INVALID_MARKER_COPY_APPROVAL')
            pid,frame,kind,rev=args.approve_marker_copy[0]
            if not frame.isascii() or not frame.isdecimal() or len(frame)>6:
                raise ReadFault('INVALID_MARKER_COPY_APPROVAL')
            store=ApprovedMarkerCopyStore(args.data_root,(pid,int(frame),kind,rev))
        elif args.approve_delete_copy is not None:
            from mcp_split_copy_store import ApprovedDeleteCopyStore
            if len(args.approve_delete_copy)!=1:
                raise ReadFault('INVALID_DELETE_COPY_APPROVAL')
            store=ApprovedDeleteCopyStore(args.data_root,tuple(args.approve_delete_copy[0]))
        elif args.approve_duplicate_copy is not None:
            from mcp_split_copy_store import ApprovedDuplicateCopyStore
            if len(args.approve_duplicate_copy)!=1:
                raise ReadFault('INVALID_DUPLICATE_COPY_APPROVAL')
            pid,cid,tid,target,rev=args.approve_duplicate_copy[0]
            if not target.isascii() or not target.isdecimal() or len(target)>6:
                raise ReadFault('INVALID_DUPLICATE_COPY_APPROVAL')
            store=ApprovedDuplicateCopyStore(args.data_root,(pid,cid,tid,int(target),rev))
        elif args.approve_move_copy is not None:
            from mcp_split_copy_store import ApprovedMoveCopyStore
            if len(args.approve_move_copy)!=1:
                raise ReadFault('INVALID_MOVE_COPY_APPROVAL')
            pid,cid,tid,target,rev=args.approve_move_copy[0]
            if not target.isascii() or not target.isdecimal() or len(target)>6:
                raise ReadFault('INVALID_MOVE_COPY_APPROVAL')
            store=ApprovedMoveCopyStore(args.data_root,(pid,cid,tid,int(target),rev))
        elif args.approve_trim_copy is not None:
            from mcp_split_copy_store import ApprovedTrimCopyStore
            if len(args.approve_trim_copy)!=1:
                raise ReadFault('INVALID_TRIM_COPY_APPROVAL')
            pid,cid,start,end,rev=args.approve_trim_copy[0]
            if any(not v.isascii() or not v.isdecimal() or len(v)>6 for v in (start,end)):
                raise ReadFault('INVALID_TRIM_COPY_APPROVAL')
            store=ApprovedTrimCopyStore(args.data_root,(pid,cid,int(start),int(end),rev))
        elif approvals is None:
            store=ProjectStore(args.data_root)
        else:
            from mcp_split_copy_store import ApprovedSplitCopyStore
            if len(approvals)!=1:
                raise ReadFault('INVALID_APPROVAL')
            project_id,clip_id,frame,revision=approvals[0]
            if not frame.isascii() or not frame.isdecimal() or len(frame)>6:
                raise ReadFault('INVALID_APPROVAL')
            store=ApprovedSplitCopyStore(args.data_root,(project_id,clip_id,int(frame),revision))
    except ReadFault as exc:
        print('Cut Studio MCP: '+str(exc),file=sys.stderr)
        return 2
    try:create_server(store,allow_aaf_export=args.approve_aaf_offline_export is not None,
                      allow_aaf_import=args.approve_aaf_offline_import is not None,
                      allow_fcp7_import=args.approve_fcp7_relink_import is not None,
                      allow_fcp7_title_gain=args.approve_fcp7_title_gain is not None,
                      allow_fcp7=args.approve_fcp7_relink_export is not None,
                      allow_output_preset=args.approve_native_output_preset is not None,
                      allow_proxy_original=args.approve_proxy_original_render is not None,
                      allow_proxy_selection=args.approve_proxy_selection is not None,
                      allow_package_roundtrip_audit=args.approve_package_roundtrip_audit is not None,
                      allow_png_sequence=args.approve_png_sequence is not None,
                      allow_vfr_frame_map=args.approve_vfr_frame_map is not None,
                      allow_source_technical=args.approve_source_technical is not None,
                      allow_long_output_plan=args.approve_long_output_plan is not None,
                      allow_speed_curve_map=args.approve_speed_curve_map is not None,
                      allow_brush_pressure=args.approve_brush_pressure is not None,
                      allow_bounded_cut_preflight=args.approve_bounded_cut_preflight is not None,
                      allow_4k_plan=args.approve_4k_output_plan is not None,
                      allow_shuttle_plan=args.approve_shuttle_plan is not None,
                      allow_mask_track_report=args.approve_mask_track_report is not None,
                      allow_snap_placement=args.approve_snap_placement is not None,
                      allow_proxy_batch=args.approve_proxy_batch is not None,
                      allow_short_proxy=args.approve_short_proxy is not None,
                      allow_preview_recovery=args.approve_preview_recovery is not None,
                      allow_media_bin_assign=args.approve_media_bin_assign_copy is not None,
                      allow_psd_visible_title_copy=args.approve_psd_visible_title_copy is not None,
                      allow_psd_vector_rectangle=args.approve_psd_vector_rectangle is not None,
                      allow_psd_raster_layers=args.approve_psd_pixel_layers is not None,
                      allow_psd16_layer=args.approve_psd16_source_layer is not None,
                      allow_psb_composite=args.approve_psb_composite_import is not None,
                      allow_psd_composite=args.approve_psd_composite_import is not None,
                      allow_png_import=args.approve_png_import is not None,
                      allow_premiere_uxp_manifest=args.approve_premiere_uxp_manifest is not None,
                      allow_mogrt_declarations=args.approve_mogrt_declarations is not None,
                      allow_psd_structure=args.approve_psd_structure is not None,
                      allow_migration_acceptance=args.approve_migration_acceptance is not None,
                      allow_project_migration_summary=args.approve_project_migration_summary is not None,
                      allow_photoshop_uxp_manifest=args.approve_photoshop_uxp_manifest is not None,
                      allow_visual_preset_batch=args.approve_visual_preset_batch is not None,
                      allow_frei0r_video_capability=args.enable_frei0r_video_capability,
                      allow_fixed_vst3_extended_copy=args.approve_fixed_vst3_extended_copy is not None,
                      allow_fixed_vst3_parameter_copy=args.approve_fixed_vst3_parameter_copy is not None,
                      allow_fixed_vst3_copy=args.approve_fixed_vst3_copy is not None,
                      allow_strict_frei0r_video_copy=args.approve_strict_frei0r_video_copy is not None,
                      allow_effect_package_policy=args.approve_effect_package_policy is not None,
                      allow_effect_package_manifest=args.approve_effect_package_manifest is not None,
                      allow_cube_diagnostics=args.approve_cube_diagnostics is not None,
                      allow_grd_preview=args.approve_grd_preview is not None,
                      allow_audio_plugin_selection=args.approve_audio_plugin_selection is not None,
                      allow_offline_assembly_readiness=args.approve_offline_assembly_readiness is not None,
                      allow_offline_source_readiness=args.approve_offline_source_readiness is not None,
                      allow_atn_posterize=args.approve_atn_posterize is not None,
                      allow_premiere_native_timing=args.approve_premiere_native_timing is not None,
                      allow_premiere_native_inventory=args.approve_premiere_native_inventory is not None,
                      allow_premiere_xml_comparison=args.approve_premiere_xml_comparison is not None,
                      allow_premiere_preset_diagnostic=args.approve_premiere_preset_diagnostic is not None,
                      allow_premiere_preset_reference=args.approve_premiere_preset_reference is not None,
                      allow_premiere_copy_capture=args.approve_premiere_copy_capture is not None,
                      allow_abr_layout=args.approve_abr_layout is not None,
                      allow_pat_layout=args.approve_pat_layout is not None,
                      allow_ase_palette=args.approve_ase_palette is not None,
                      allow_audio_import=args.approve_audio_import is not None,
                      allow_video_import=args.approve_video_import is not None,
                      allow_offline_fcpxml=args.approve_offline_fcpxml_export is not None,
                      allow_edl=args.approve_edl_export is not None,
                      allow_package=args.approve_project_package is not None,
                      allow_new_project=args.approve_new_project is not None,
                      allow_split_copy=approvals is not None,allow_range_plan=args.enable_range_plan,
                      allow_render=args.approve_range_render is not None,
                      allow_render_job=(args.approve_range_render_job is not None or args.approve_loudness_range_render_job is not None),
                      allow_source_status=args.enable_source_status,
                      allow_copy_approval_preview=args.enable_split_copy_approval_preview,
                      allow_range_compatibility=args.enable_range_compatibility,
                      allow_frame_addresses=args.enable_frame_addresses,
                      allow_analysis_window=args.enable_analysis_window,
                      allow_multicam_fixed_audio=args.approve_multicam_fixed_audio is not None,
                      allow_multicam_insert_preview=args.enable_multicam_insert_preview,
                      allow_multicam_insert_copy=args.approve_multicam_insert_copy is not None,
                      allow_multicam_angle_preview=args.enable_multicam_angle_preview,
                      allow_multicam_angle_copy=args.approve_multicam_angle_copy is not None,
                      allow_hdr_proof=args.approve_native_hdr_proof is not None,
                      allow_icc_proof=args.approve_still_icc_proof is not None,
                      allow_multicam_timecode=args.approve_multicam_timecode_sync is not None,
                      allow_multicam_audio_sync=args.approve_multicam_audio_sync is not None,
                      allow_multicam_alignment=args.approve_multicam_alignment is not None,
                      allow_rgb_parade=args.approve_frame_rgb_parade is not None,
                      allow_luma_scope=args.approve_frame_luma_waveform is not None,
                      allow_histogram=args.approve_frame_histogram is not None,
                      allow_waveform=args.approve_clip_waveform is not None,
                      allow_thumbnail=args.approve_source_thumbnail is not None,
                      allow_trim_copy=args.approve_trim_copy is not None,
                      allow_move_copy=args.approve_move_copy is not None,
                      allow_delete_copy=args.approve_delete_copy is not None,
                      allow_duplicate_copy=args.approve_duplicate_copy is not None,
                      allow_capability_report=args.enable_capability_report,
                      allow_transition_catalog=args.enable_transition_catalog,
                      allow_shortcut_route=args.enable_shortcut_route,
                      allow_dirty_guard=args.enable_dirty_guard,
                      allow_shortcut_profile=args.enable_shortcut_profile,
                      allow_workspace_resize=args.enable_workspace_resize,
                      allow_command_catalog=args.enable_command_catalog,
                      allow_locale_catalog=args.enable_locale_catalog,
                      allow_effect_browser=args.enable_effect_browser,
                      allow_workspace_topology=args.enable_workspace_topology,
                      allow_workspace_plan=args.enable_workspace_plan,
                      allow_marker_preview=args.enable_marker_placement_preview,
                      allow_marker_copy=args.approve_marker_copy is not None,
                      allow_marker_move_preview=args.enable_marker_move_preview,
                      allow_marker_move_copy=args.approve_marker_move_copy is not None,
                      allow_marker_omit_preview=args.enable_marker_omission_preview,
                      allow_marker_omit_copy=args.approve_marker_omit_copy is not None,
                      allow_slip_preview=args.enable_slip_preview,
                      allow_slip_copy=args.approve_slip_copy is not None,
                      allow_roll_preview=args.enable_roll_preview,
                      allow_roll_copy=args.approve_roll_copy is not None,
                      allow_slide_preview=args.enable_slide_preview,
                      allow_slide_copy=args.approve_slide_copy is not None,
                      allow_track_gain_preview=args.enable_track_gain_preview,
                      allow_track_gain_copy=args.approve_track_gain_copy is not None,
                      allow_track_solo_preview=args.enable_track_solo_preview,
                      allow_track_solo_copy=args.approve_track_solo_copy is not None,
                      allow_track_rename_preview=args.enable_track_rename_preview,
                      allow_track_rename_copy=args.approve_track_rename_copy is not None,
                      allow_track_lock_preview=args.enable_track_lock_preview,
                      allow_track_lock_copy=args.approve_track_lock_copy is not None,
                      allow_track_mute_preview=args.enable_track_mute_preview,
                      allow_track_mute_copy=args.approve_track_mute_copy is not None,
                      allow_clip_volume_preview=args.enable_clip_volume_preview,
                      allow_clip_volume_copy=args.approve_clip_volume_copy is not None,
                      allow_clip_opacity_preview=args.enable_clip_opacity_preview,
                      allow_clip_opacity_copy=args.approve_clip_opacity_copy is not None,
                      allow_clip_brightness_preview=args.enable_clip_brightness_preview,
                      allow_clip_brightness_copy=args.approve_clip_brightness_copy is not None,
                      allow_clip_scale_preview=args.enable_clip_scale_preview,
                      allow_clip_scale_copy=args.approve_clip_scale_copy is not None,
                      allow_clip_rotation_preview=args.enable_clip_rotation_preview,
                      allow_clip_rotation_copy=args.approve_clip_rotation_copy is not None,
                      allow_clip_position_preview=args.enable_clip_position_preview,
                      allow_position_keys_preview=args.enable_position_keys_preview,
                      allow_opacity_keys_preview=args.enable_opacity_keys_preview,
                      allow_brightness_keys_preview=args.enable_brightness_keys_preview,
                      allow_position_ease_preview=args.enable_position_ease_preview,
                      allow_motion_split_preview=args.enable_motion_split_preview,
                      allow_clip_position_copy=args.approve_clip_position_copy is not None,
                      allow_position_keys_copy=args.approve_position_keys_copy is not None,
                      allow_opacity_keys_copy=args.approve_opacity_keys_copy is not None,
                      allow_brightness_keys_copy=args.approve_brightness_keys_copy is not None,
                      allow_position_ease_copy=args.approve_position_ease_copy is not None,
                      allow_motion_split_copy=args.approve_motion_split_copy is not None,
                      allow_audio_fades_preview=args.enable_audio_fades_preview,
                      allow_video_fades_preview=args.enable_video_fades_preview,
                      allow_dissolve_preview=args.enable_dissolve_preview,
                      allow_wipe_preview=args.enable_wipe_preview,
                      allow_spatial_transition_preview=args.enable_spatial_transition_preview,
                      allow_color_dip_preview=args.enable_color_dip_preview,
                      allow_motion_match_preview=args.enable_motion_match_preview,
                      allow_audio_fades_copy=args.approve_audio_fades_copy is not None,
                      allow_video_fades_copy=args.approve_video_fades_copy is not None,
                      allow_dissolve_copy=args.approve_dissolve_copy is not None,
                      allow_wipe_copy=args.approve_wipe_copy is not None,
                      allow_spatial_transition_copy=args.approve_spatial_transition_copy is not None,
                      allow_color_dip_copy=args.approve_color_dip_copy is not None,
                      allow_motion_match_copy=args.approve_motion_match_copy is not None,
                      allow_title_size_preview=args.enable_title_size_preview,
                      allow_title_size_copy=args.approve_title_size_copy is not None,
                      allow_sdr_white_balance_preview=args.enable_sdr_white_balance_preview,
                      allow_sdr_white_balance_copy=args.approve_sdr_white_balance_copy is not None,
                      allow_effect_order_preview=args.enable_effect_order_preview,
                      allow_effect_order_copy=args.approve_effect_order_copy is not None,
                      allow_group_brightness_preview=args.enable_group_brightness_preview,
                      allow_group_rgb_preview=args.enable_group_rgb_preview,
                      allow_group_brightness_copy=args.approve_group_brightness_copy is not None,
                      allow_group_rgb_copy=args.approve_group_rgb_copy is not None,
                      allow_rgb_curve_midpoint_preview=args.enable_rgb_curve_midpoint_preview,
                      allow_rgb_curve_midpoint_copy=args.approve_rgb_curve_midpoint_copy is not None,
                      allow_sharpen_amount_preview=args.enable_sharpen_amount_preview,
                      allow_sharpen_amount_copy=args.approve_sharpen_amount_copy is not None,
                      allow_lut_detach_preview=args.enable_lut_detach_preview,
                      allow_lut_detach_copy=args.approve_lut_detach_copy is not None,
                      allow_posterize_levels_preview=args.enable_posterize_levels_preview,
                      allow_posterize_levels_copy=args.approve_posterize_levels_copy is not None,
                      allow_lens_amount_preview=args.enable_lens_amount_preview,
                      allow_lens_amount_copy=args.approve_lens_amount_copy is not None,
                      allow_mask_feather_preview=args.enable_mask_feather_preview,
                      allow_mask_feather_copy=args.approve_mask_feather_copy is not None,
                      allow_directional_blur_preview=args.enable_directional_blur_preview,
                      allow_directional_blur_copy=args.approve_directional_blur_copy is not None,
                      allow_static_grain_preview=args.enable_static_grain_preview,
                      allow_static_grain_copy=args.approve_static_grain_copy is not None,
                      allow_gaussian_blur_preview=args.enable_gaussian_blur_preview,
                      allow_gaussian_blur_copy=args.approve_gaussian_blur_copy is not None,
                      allow_chroma_key_preview=args.enable_chroma_key_preview,
                      allow_chroma_key_copy=args.approve_chroma_key_copy is not None,
                      allow_mask_geometry_preview=args.enable_mask_geometry_preview,
                      allow_mask_geometry_copy=args.approve_mask_geometry_copy is not None,
                      allow_edge_crop_preview=args.enable_edge_crop_preview,
                      allow_edge_crop_copy=args.approve_edge_crop_copy is not None,
                      allow_privacy_mosaic_add_preview=args.enable_privacy_mosaic_add_preview,
                      allow_privacy_mosaic_add_copy=args.approve_privacy_mosaic_add_copy is not None,
                      allow_polygon_mask_add_preview=args.enable_polygon_mask_add_preview,
                      allow_compound_mask_add_preview=args.enable_compound_mask_add_preview,
                      allow_track_alpha_add_preview=args.enable_track_alpha_add_preview,
                      allow_polygon_mask_add_copy=args.approve_polygon_mask_add_copy is not None,
                      allow_compound_mask_add_copy=args.approve_compound_mask_add_copy is not None,
                      allow_track_alpha_add_copy=args.approve_track_alpha_add_copy is not None,
                      allow_scale_keys_preview=args.enable_scale_keys_preview,
                      allow_scale_keys_copy=args.approve_scale_keys_copy is not None,
                      allow_native_stabilization=args.approve_native_stabilization is not None,
                      allow_native_mask_track=args.approve_native_mask_track is not None,
                      allow_native_similarity_track=args.approve_native_similarity_track is not None,
                      allow_native_polygon_track=args.approve_native_polygon_track is not None,
                      allow_silent_reverse_preview=args.enable_silent_reverse_preview,
                      allow_silent_reverse_copy=args.approve_silent_reverse_copy is not None,
                      allow_rotation_keys_preview=args.enable_rotation_keys_preview,
                      allow_rotation_keys_copy=args.approve_rotation_keys_copy is not None,
                      allow_position_bezier_preview=args.enable_position_bezier_preview,
                      allow_position_bezier_copy=args.approve_position_bezier_copy is not None,
                      allow_highlight_glow_preview=args.enable_highlight_glow_preview,
                      allow_highlight_glow_copy=args.approve_highlight_glow_copy is not None,
                      allow_color_controls_preview=args.enable_color_controls_preview,
                      allow_color_controls_copy=args.approve_color_controls_copy is not None,
                      allow_sdr_exposure_preview=args.enable_sdr_exposure_preview,
                      allow_sdr_exposure_copy=args.approve_sdr_exposure_copy is not None,
                      allow_title_alignment_preview=args.enable_title_alignment_preview,
                      allow_title_alignment_copy=args.approve_title_alignment_copy is not None,
                      allow_srt_import_preview=args.enable_srt_import_preview,
                      allow_srt_import_copy=args.approve_srt_import_copy is not None,
                      allow_kdenlive_stock_stack_copy=args.approve_kdenlive_stock_stack_copy is not None,
                      allow_native_visual_preset_import_copy=args.approve_native_visual_preset_import_copy is not None,
                      allow_native_visual_preset_preview=args.enable_native_visual_preset_preview,
                      allow_native_visual_preset=(args.approve_native_visual_preset is not None or args.approve_native_visual_preset_release is not None),
                      allow_still_psd_export_preview=args.enable_still_psd_export_preview,
                      allow_hidden_psd=args.approve_hidden_layer_psd is not None,
                      allow_three_psd=args.approve_three_layer_psd is not None,
                      allow_still_psd_export=args.approve_still_psd_export is not None,
                      allow_srt_export_preview=args.enable_srt_export_preview,
                      allow_srt_export=args.approve_srt_export is not None,
                      allow_caption_style_preview=args.enable_caption_style_preview,
                      allow_caption_style_copy=args.approve_caption_style_copy is not None,
                      allow_title_motion_recipe_preview=args.enable_title_motion_recipe_preview,
                      allow_title_motion_recipe_copy=args.approve_title_motion_recipe_copy is not None,
                      allow_linked_raster_source_preview=args.enable_linked_raster_source_preview,
                      allow_linked_raster_source_copy=args.approve_linked_raster_source_copy is not None,
                      allow_vector_rectangle_bounds_preview=args.enable_vector_rectangle_bounds_preview,
                      allow_vector_rectangle_bounds_copy=args.approve_vector_rectangle_bounds_copy is not None,
                      allow_stamp_clone_preview=args.enable_stamp_clone_preview,
                      allow_stamp_clone_copy=args.approve_stamp_clone_copy is not None,
                      allow_brush_dab_add_preview=args.enable_brush_dab_add_preview,
                      allow_brush_dab_add_copy=args.approve_brush_dab_add_copy is not None,
                      allow_brush_dab_remove_preview=args.enable_brush_dab_remove_preview,
                      allow_brush_dab_remove_copy=args.approve_brush_dab_remove_copy is not None,
                      allow_region_rectangle_fill_preview=args.enable_region_rectangle_fill_preview,
                      allow_region_rectangle_fill_copy=args.approve_region_rectangle_fill_copy is not None,
                      allow_solid_fill_color_preview=args.enable_solid_fill_color_preview,
                      allow_solid_fill_color_copy=args.approve_solid_fill_color_copy is not None,
                      allow_title_text_preview=args.enable_title_text_preview,
                      allow_title_text_copy=args.approve_title_text_copy is not None,
                      allow_title_spacing_preview=args.enable_title_spacing_preview,
                      allow_title_spacing_copy=args.approve_title_spacing_copy is not None,
                      allow_image_outline_width_preview=args.enable_image_outline_width_preview,
                      allow_image_outline_width_copy=args.approve_image_outline_width_copy is not None,
                      allow_layer_blend_mode_preview=args.enable_layer_blend_mode_preview,
                      allow_layer_blend_mode_copy=args.approve_layer_blend_mode_copy is not None,
                      allow_title_font_availability=args.approve_title_font_availability is not None,
                      allow_title_font_preview=args.enable_title_font_preview,
                      allow_title_font_copy=args.approve_title_font_copy is not None,
                      allow_title_color_preview=args.enable_title_color_preview,
                      allow_title_color_copy=args.approve_title_color_copy is not None,
                      allow_reduce_batch_copy=args.approve_reduce_batch_copy is not None,
                      allow_property_batch_preview=args.enable_property_batch_preview,
                      allow_property_batch_copy=args.approve_property_batch_copy is not None,
                      allow_trim_history_copy=args.approve_trim_history_copy is not None,
                      allow_split_history_copy=args.approve_split_history_copy is not None,
                      allow_split_tail_copy=args.approve_split_tail_copy is not None,
                      allow_mixed_transaction_preview=args.enable_mixed_transaction_preview,
                      allow_mixed_transaction_copy=args.approve_mixed_transaction_copy is not None,
                      allow_fractional_clock=args.scope_native_fractional_clock is not None,
                      allow_nested_structure=args.scope_native_nested_structure is not None,
                      allow_native_recovery_copy=args.approve_native_recovery_copy is not None,
                      allow_apple_au_capability=args.scope_apple_au_capability is not None,
                      allow_portrait_output_plan=args.scope_portrait_output_plan is not None,
                      allow_project_effect_review=args.scope_project_effect_review is not None,
                      allow_missing_relink_copy=args.approve_missing_media_relink_copy is not None,
                      allow_av_detach_preview=args.enable_av_detach_preview,
                      allow_av_detach_copy=args.approve_av_detach_copy is not None,
                      allow_three_point_insert_preview=args.enable_three_point_insert_preview,
                      allow_three_point_insert_copy=args.approve_three_point_insert_copy is not None,
                      allow_source_insert_preview=args.enable_source_insert_preview,
                      allow_source_insert_copy=args.approve_source_insert_copy is not None,
                      allow_shot_preview=args.enable_shot_sequence_preview,
                      allow_shot_copy=args.approve_shot_sequence_copy is not None,
                      allow_pcm_preview=args.enable_pcm_placement_preview,
                      allow_pcm_copy=args.approve_pcm_placement_copy is not None,
                      allow_av_preview=args.enable_av_assembly_preview,
                      allow_av_copy=args.approve_av_assembly_copy is not None,
                      allow_export_marks_preview=args.enable_export_range_marks_preview,
                      allow_export_marks_copy=args.approve_export_range_marks_copy is not None,
                      allow_sync_ripple_preview=args.enable_sync_ripple_trim_preview,
                      allow_sync_ripple_copy=args.approve_sync_ripple_trim_copy is not None,
                      allow_ripple_trim_preview=args.enable_ripple_trim_preview,
                      allow_ripple_trim_copy=args.approve_ripple_trim_copy is not None,
                      allow_ripple_delete_preview=args.enable_ripple_delete_preview,
                      allow_ripple_delete_copy=args.approve_ripple_delete_copy is not None,
                      allow_cross_track_preview=args.enable_cross_track_move_preview,
                      allow_cross_track_copy=args.approve_cross_track_move_copy is not None,
                      allow_track_order_preview=args.enable_track_order_preview,
                      allow_track_order_copy=args.approve_track_order_copy is not None,
                      allow_track_insert_preview=args.enable_track_insert_preview,
                      allow_track_insert_copy=args.approve_track_insert_copy is not None,
                      allow_video_retime_preview=args.enable_video_clip_retime_preview,
                      allow_video_retime_copy=args.approve_video_clip_retime_copy is not None,
                      allow_audio_crossfade_preview=args.enable_audio_crossfade_preview,
                      allow_audio_crossfade_copy=args.approve_audio_crossfade_copy is not None,
                      allow_clip_limiter_preview=args.enable_clip_limiter_preview,
                      allow_clip_noise_reduction_preview=args.enable_clip_noise_reduction_preview,
                      allow_clip_dialogue_cleanup_preview=args.enable_clip_dialogue_cleanup_preview,
                      allow_clip_dialogue_cleanup_copy=args.approve_clip_dialogue_cleanup_copy is not None,
                      allow_clip_noise_reduction_copy=args.approve_clip_noise_reduction_copy is not None,
                      allow_clip_limiter_copy=args.approve_clip_limiter_copy is not None,
                      allow_clip_compressor_preview=args.enable_clip_compressor_preview,
                      allow_clip_compressor_copy=args.approve_clip_compressor_copy is not None,
                      allow_clip_audio_eq_preview=args.enable_clip_audio_eq_preview,
                      allow_clip_audio_eq_copy=args.approve_clip_audio_eq_copy is not None).run(transport='stdio')
    finally:store.close()
    return 0

if __name__=='__main__':
    raise SystemExit(main())
