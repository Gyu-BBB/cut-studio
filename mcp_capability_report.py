"""Static, non-authorizing inventory of Cut Studio's local MCP surface."""
from typing import Literal
from typing_extensions import TypedDict

TOOL='get_local_mcp_capabilities'
FLAG='--enable-capability-report'

DEFAULT_TOOLS=(
    'list_projects','get_timeline','get_timeline_guides','get_track_states','get_track_gaps',
    'get_caption_export_diagnostics','get_clip_details','preview_split','preview_split_batch',
    'preview_trim','preview_trim_batch','preview_reduce_edit_batch','preview_delete_clip',
    'preview_move_clip','preview_duplicate_clip','preview_duplicate_clip_batch',
)


class CapabilityMode(TypedDict):
    startupFlag: str
    additionalTools: list[str]
    access: Literal['read_only','approved_copy_only','approved_new_project_only','approved_render_proof','approved_thumbnail_proof','approved_srt_output_only','approved_package_only']
    requiresExactOperatorApproval: bool
    opensMedia: bool
    scope: str


class CoreCoverage(TypedDict):
    area: str
    coverage: Literal['bounded','proof_only','unavailable']
    scope: str


class CapabilityReport(TypedDict):
    kind: Literal['local_mcp_capabilities']
    schemaVersion: Literal[1]
    transport: Literal['local_stdio']
    catalogOnly: Literal[True]
    grantsApproval: Literal[False]
    currentMode: Literal['capability_report']
    defaultReadOnly: Literal[True]
    modesAreExclusive: Literal[True]
    defaultTools: list[str]
    availableModes: list[CapabilityMode]
    coreCoverage: list[CoreCoverage]


MODES=(
    (FLAG,(TOOL,),'read_only',False,False,'This inventory only. It grants no other tools or permissions.'),
    ('--approve-video-import',('apply_approved_video_import',),'approved_video_import_only',True,True,'One operator-staged 16 MiB H.264 MP4 with exact approved SHA256, no caller path, media bytes or preview URL in reply.'),
    ('--approve-project-package',('apply_approved_project_package',),'approved_package_only',True,True,'One exact saved revision and SHA256-approved registered MP4 in an owner-private native v1 archive; no output data or path returned.'),
    ('--approve-new-project',('apply_approved_new_project',),'approved_new_project_only',True,False,'One fixed 720p30 empty native project per explicit local startup in a private store; no overwrite or media use.'),
    ('--enable-mixed-transaction-preview',('preview_mixed_transaction',),'read_only',False,False,'Independent cuts and ordinary transform/audio/title alignment and color steps on one revision, up to eight total.'),
    ('--approve-mixed-transaction-copy',('preview_mixed_transaction','apply_approved_mixed_transaction_copy'),'approved_copy_only',True,False,'One exact independent cut/property transaction into one immutable-source private copy.'),
    ('--enable-property-batch-preview',('preview_property_batch',),'read_only',False,False,'Preview up to eight disjoint ordinary transform/audio/title alignment and color changes against one saved revision.'),
    ('--approve-property-batch-copy',('preview_property_batch','apply_approved_property_batch_copy'),'approved_copy_only',True,False,'One exact ordered native transform/audio/title alignment and color batch in a new project copy only.'),
    ('--approve-reduce-batch-copy',('apply_approved_reduce_batch_copy',),'approved_copy_only',True,False,'One exact 1–8 step independent trim/omission batch in a new immutable-source project copy.'),
    ('--enable-title-size-preview',('preview_title_size',),'read_only',False,False,'Exact 16–240 px font size preview for an ordinary title without label disclosure.'),
    ('--approve-title-size-copy',('preview_title_size','apply_approved_title_size_copy'),'approved_copy_only',True,False,'One exact font size in a new project; no title text acceptance or disclosure.'),
    ('--enable-effect-order-preview',('preview_effect_order',),'read_only',False,False,'Preview a native adjacent swap of one canonical enabled sharpen/posterize pair without opening media.'),
    ('--approve-effect-order-copy',('preview_effect_order','apply_approved_effect_order_copy'),'approved_copy_only',True,False,'Swap one exact supported native effect pair in a new private project, preserving parameters and originals.'),
    ('--enable-rgb-curve-midpoint-preview',('preview_rgb_curve_midpoint',),'read_only',False,False,'Preview one exact existing native SDR RGB curve channel midpoint without opening media.'),
    ('--approve-rgb-curve-midpoint-copy',('preview_rgb_curve_midpoint','apply_approved_rgb_curve_midpoint_copy'),'approved_copy_only',True,False,'Change one approved native RGB curve midpoint in a new private project, preserving the other channels and wheels.'),
    ('--enable-sharpen-amount-preview',('preview_sharpen_amount',),'read_only',False,False,'Exact existing native sharpen amount 0–200; no file reads.'),
    ('--enable-lens-amount-preview',('preview_lens_amount',),'read_only',False,False,'Exact existing native signed lens amount −30…+30; no file reads.'),
    ('--enable-mask-feather-preview',('preview_mask_feather',),'read_only',False,False,'Exact existing static rectangular image mask feather 0–120 px; no file reads.'),
    ('--enable-directional-blur-preview',('preview_directional_blur',),'read_only',False,False,'Exact existing native directional blur angle 0–179° and length 0–72 px; no file reads.'),
    ('--enable-static-grain-preview',('preview_static_grain',),'read_only',False,False,'Exact existing native static grain amount 0–100% and seed 0–255; no file reads.'),
    ('--enable-gaussian-blur-preview',('preview_gaussian_blur',),'read_only',False,False,'Exact existing native Gaussian blur horizontal and vertical sigma 0–24 px; no file reads.'),
    ('--enable-chroma-key-preview',('preview_chroma_key',),'read_only',False,False,'Exact existing native chroma key RGB, tolerance, softness and spill; no file reads.'),
    ('--enable-highlight-glow-preview',('preview_highlight_glow',),'read_only',False,False,'Exact existing native highlight glow threshold 0–100%, radius 1–24 px, and strength 0–200%; no file reads.'),
    ('--enable-color-controls-preview',('preview_color_controls',),'read_only',False,False,'Exact native contrast 50–150% and saturation 0–200%; no file reads.'),
    ('--approve-sharpen-amount-copy',('preview_sharpen_amount','apply_approved_sharpen_amount_copy'),'approved_copy_only',True,False,'One existing native sharpen amount in a private copy without changing radius, threshold, companion order or original files.'),
    ('--approve-lens-amount-copy',('preview_lens_amount','apply_approved_lens_amount_copy'),'approved_copy_only',True,False,'One existing native signed lens amount in a private copy without changing companion order or original files.'),
    ('--approve-mask-feather-copy',('preview_mask_feather','apply_approved_mask_feather_copy'),'approved_copy_only',True,False,'One existing rectangular image mask feather in a private copy without changing geometry or original files.'),
    ('--approve-directional-blur-copy',('preview_directional_blur','apply_approved_directional_blur_copy'),'approved_copy_only',True,False,'One existing native directional blur pair in a private copy without changing companion order or original files.'),
    ('--approve-static-grain-copy',('preview_static_grain','apply_approved_static_grain_copy'),'approved_copy_only',True,False,'One existing native static grain pair in a private copy without changing denoise, companion order or original files.'),
    ('--approve-gaussian-blur-copy',('preview_gaussian_blur','apply_approved_gaussian_blur_copy'),'approved_copy_only',True,False,'One existing native Gaussian blur pair in a private copy without changing companion order or original files.'),
    ('--approve-chroma-key-copy',('preview_chroma_key','apply_approved_chroma_key_copy'),'approved_copy_only',True,False,'One existing native chroma key setting in a private copy without changing companion order or original files.'),
    ('--approve-highlight-glow-copy',('preview_highlight_glow','apply_approved_highlight_glow_copy'),'approved_copy_only',True,False,'One existing native highlight glow setting in a private copy without changing companion order or original files.'),
    ('--approve-color-controls-copy',('preview_color_controls','apply_approved_color_controls_copy'),'approved_copy_only',True,False,'One native contrast and saturation pair in a private copy without changing companion order or original files.'),
    ('--enable-sdr-white-balance-preview',('preview_sdr_white_balance',),'read_only',False,False,'Exact existing SDR grade relative temperature and tint pair, each -100 to 100, without media reads.'),
    ('--approve-sdr-white-balance-copy',('preview_sdr_white_balance','apply_approved_sdr_white_balance_copy'),'approved_copy_only',True,False,'One exact SDR temperature/tint pair changed in a private new project copy; exposure and other settings preserved.'),
    ('--enable-sdr-exposure-preview',('preview_sdr_exposure',),'read_only',False,False,'Exact existing enabled SDR grade exposure, -30 to 30 tenths of an EV; no media verification.'),
    ('--approve-sdr-exposure-copy',('preview_sdr_exposure','apply_approved_sdr_exposure_copy'),'approved_copy_only',True,False,'One existing SDR grade exposure changed in a new private project; native brightness and other grade values preserved.'),
    ('--enable-title-alignment-preview',('preview_title_alignment',),'read_only',False,False,'Exact native title alignment preview (left, center or right), without disclosing text.'),
    ('--approve-title-alignment-copy',('preview_title_alignment','apply_approved_title_alignment_copy'),'approved_copy_only',True,False,'One exact title alignment in a new private copy; no text input or exposure.'),
    ('--enable-srt-import-preview',('preview_srt_import',),'read_only',False,False,'Validate caller-supplied literal UTF-8 SRT for one new caption track; no file input or returned cue text.'),
    ('--approve-srt-import-copy',('preview_srt_import','apply_approved_srt_import_copy'),'approved_copy_only',True,False,'Append one caption track in a private copy from the exact approved literal UTF-8 SRT digest.'),
    ('--enable-srt-export-preview',('preview_srt_export',),'read_only',False,False,'Count cues across all caption tracks without revealing text or paths.'),
    ('--approve-srt-export',('preview_srt_export','apply_approved_srt_export'),'approved_srt_output_only',True,False,'Write one native SRT for every caption track, including muted or locked tracks, in private local output; no returned text or paths.'),
    ('--enable-caption-style-preview',('preview_caption_style',),'read_only',False,False,'Preview native caption track styling and cue counts without revealing the cue text.'),
    ('--approve-caption-style-copy',('preview_caption_style','apply_approved_caption_style_copy'),'approved_copy_only',True,False,'Apply one exact native caption style command in a private copy without changing cue text or timing.'),
    ('--enable-title-text-preview',('preview_title_text',),'read_only',False,False,'Preview literal title replacement eligibility and proposed length, without exposing title text.'),
    ('--approve-title-text-copy',('preview_title_text','apply_approved_title_text_copy'),'approved_copy_only',True,False,'Set one exact digest-approved literal title replacement in a private copy, without echoing text.'),
    ('--enable-title-spacing-preview',('preview_title_spacing',),'read_only',False,False,'Exact native title line spacing preview (integer 0–120 px), without disclosing text.'),
    ('--approve-title-spacing-copy',('preview_title_spacing','apply_approved_title_spacing_copy'),'approved_copy_only',True,False,'One exact title line spacing in a new private copy; no text input or exposure.'),
    ('--enable-image-outline-width-preview',('preview_image_outline_width',),'read_only',False,False,'Exact native image outline width preview (integer 1–16 px), without opening assets.'),
    ('--approve-image-outline-width-copy',('preview_image_outline_width','apply_approved_image_outline_width_copy'),'approved_copy_only',True,False,'One exact image outline width in a new private copy; no asset input or exposure.'),
    ('--enable-layer-blend-mode-preview',('preview_layer_blend_mode',),'read_only',False,False,'Exact native image layer blend mode preview (normal, multiply, screen or overlay), without opening assets.'),
    ('--approve-layer-blend-mode-copy',('preview_layer_blend_mode','apply_approved_layer_blend_mode_copy'),'approved_copy_only',True,False,'One exact image layer blend mode in a new private copy; no asset input or exposure.'),
    ('--enable-title-font-preview',('preview_title_font',),'read_only',False,False,'Exact native title font family preview (built-in system fonts only), without disclosing text.'),
    ('--approve-title-font-copy',('preview_title_font','apply_approved_title_font_copy'),'approved_copy_only',True,False,'One exact title font family in a new private copy; no text input or exposure.'),
    ('--enable-title-color-preview',('preview_title_color',),'read_only',False,False,'Exact opaque six-digit RGB preview for an ordinary title without label disclosure.'),
    ('--approve-title-color-copy',('preview_title_color','apply_approved_title_color_copy'),'approved_copy_only',True,False,'One exact title RGB color in a new project; no title text acceptance or disclosure.'),
    ('--enable-video-fades-preview',('preview_video_fades',),'read_only',False,False,'Exact whole-frame ordinary picture fade-in/out pair, capped at half a clip.'),
    ('--enable-dissolve-preview',('preview_dissolve',),'read_only',False,False,'One exact whole-frame opaque dissolve across an ordinary saved overlap.'),
    ('--enable-wipe-preview',('preview_wipe',),'read_only',False,False,'One exact directional wipe across an ordinary saved overlap.'),
    ('--enable-spatial-transition-preview',('preview_spatial_transition',),'read_only',False,False,'One exact directional push or slide across an ordinary saved overlap.'),
    ('--enable-color-dip-preview',('preview_color_dip',),'read_only',False,False,'One exact dip to black or white across an ordinary saved overlap.'),
    ('--approve-video-fades-copy',('preview_video_fades','apply_approved_video_fades_copy'),'approved_copy_only',True,False,'One exact picture fade pair in a new native project; audio and originals stay unchanged.'),
    ('--approve-dissolve-copy',('preview_dissolve','apply_approved_dissolve_copy'),'approved_copy_only',True,False,'One exact native dissolve in a private copy; no clip movement or audio edits.'),
    ('--approve-wipe-copy',('preview_wipe','apply_approved_wipe_copy'),'approved_copy_only',True,False,'One exact directional native wipe in a private copy; no clip movement or audio edits.'),
    ('--approve-spatial-transition-copy',('preview_spatial_transition','apply_approved_spatial_transition_copy'),'approved_copy_only',True,False,'One exact native push or slide in a private copy; no clip movement or audio edits.'),
    ('--approve-color-dip-copy',('preview_color_dip','apply_approved_color_dip_copy'),'approved_copy_only',True,False,'One exact native color dip in a private copy; no clip movement or audio edits.'),
    ('--enable-audio-fades-preview',('preview_audio_fades',),'read_only',False,False,'Exact whole-frame fade-in/out pair, individually limited to half of an ordinary audio clip.'),
    ('--approve-audio-fades-copy',('preview_audio_fades','apply_approved_audio_fades_copy'),'approved_copy_only',True,False,'One exact audio fade pair in a new native project; no crossfade, playback or export.'),
    ('--enable-clip-position-preview',('preview_clip_position',),'read_only',False,False,'Exact paired 0–100% X/Y native position preview on an ordinary image/video clip.'),
    ('--approve-clip-position-copy',('preview_clip_position','apply_approved_clip_position_copy'),'approved_copy_only',True,False,'One approved paired X/Y position in a new native project.'),
    ('--enable-clip-rotation-preview',('preview_clip_rotation',),'read_only',False,False,'Exact signed −180..180-degree ordinary image/video rotation preview.'),
    ('--approve-clip-rotation-copy',('preview_clip_rotation','apply_approved_clip_rotation_copy'),'approved_copy_only',True,False,'One approved rotation value in a new native project.'),
    ('--enable-clip-scale-preview',('preview_clip_scale',),'read_only',False,False,'Exact 5–400% uniform scale preview for one ordinary image or video clip.'),
    ('--approve-clip-scale-copy',('preview_clip_scale','apply_approved_clip_scale_copy'),'approved_copy_only',True,False,'One approved uniform scale value in a new native project.'),
    ('--enable-clip-brightness-preview',('preview_clip_brightness',),'read_only',False,False,'Exact signed −50..50% brightness scalar preview for one ordinary visual clip.'),
    ('--approve-clip-brightness-copy',('preview_clip_brightness','apply_approved_clip_brightness_copy'),'approved_copy_only',True,False,'One approved clip brightness scalar changed in a new project, not an exposure or grading operation.'),
    ('--enable-clip-opacity-preview',('preview_clip_opacity',),'read_only',False,False,'Exact 0–100% stored clip opacity preview for one ordinary image or video clip.'),
    ('--approve-clip-opacity-copy',('preview_clip_opacity','apply_approved_clip_opacity_copy'),'approved_copy_only',True,False,'One approved opacity scalar change in a new native project, no compositing.'),
    ('--enable-clip-volume-preview',('preview_clip_volume',),'read_only',False,False,'Exact 0–200% stored clip volume preview for one eligible audio-bearing clip.'),
    ('--approve-clip-volume-copy',('preview_clip_volume','apply_approved_clip_volume_copy'),'approved_copy_only',True,False,'One approved volume scalar change in a new native project.'),
    ('--enable-track-rename-preview',('preview_track_rename',),'read_only',False,False,'Validate an operator-provided native track label without echoing either label.'),
    ('--approve-track-rename-copy',('preview_track_rename','apply_approved_track_rename_copy'),'approved_copy_only',True,False,'Set one exact operator-provided native track label in a private copy.'),
    ('--enable-track-lock-preview',('preview_track_lock',),'read_only',False,False,'Preview an exact native track lock/unlock state change without opening media.'),
    ('--approve-track-lock-copy',('preview_track_lock','apply_approved_track_lock_copy'),'approved_copy_only',True,False,'Set one exact native track edit lock in a private copy, independent of audio mute/render.'),
    ('--enable-track-mute-preview',('preview_track_mute',),'read_only',False,False,'Exact saved Boolean track mute/visibility preview for audio, visual or caption track.'),
    ('--approve-track-mute-copy',('preview_track_mute','apply_approved_track_mute_copy'),'approved_copy_only',True,False,'One approved native track mute/visibility flag in a new project only.'),
    ('--enable-track-solo-preview',('preview_track_solo',),'read_only',False,False,'Exact saved boolean solo preview for one unlocked non-caption track.'),
    ('--approve-track-solo-copy',('preview_track_solo','apply_approved_track_solo_copy'),'approved_copy_only',True,False,'One approved mixer solo flag in a new native project only.'),
    ('--enable-track-gain-preview',('preview_track_gain',),'read_only',False,False,'Exact saved mixer gain preview on one unlocked non-caption track; no audio analysis.'),
    ('--approve-track-gain-copy',('preview_track_gain','apply_approved_track_gain_copy'),'approved_copy_only',True,False,'One approved exact mixer gain value in a new native project only.'),
    ('--enable-slide-preview',('preview_slide_clip',),'read_only',False,False,'Exact saved-revision three-clip slide preflight on one ordered adjacent track.'),
    ('--approve-slide-copy',('preview_slide_clip','apply_approved_slide_copy'),'approved_copy_only',True,False,'One approved atomic adjacent three-clip slide in a new project.'),
    ('--enable-roll-preview',('preview_roll_cut',),'read_only',False,False,'Exact saved-revision shared cut between two ordered adjacent plain A/V clips.'),
    ('--approve-roll-copy',('preview_roll_cut','apply_approved_roll_copy'),'approved_copy_only',True,False,'One exact atomic adjacent two-clip roll in a new project.'),
    ('--enable-slip-preview',('preview_slip_clip',),'read_only',False,False,'Exact-revision signed source-only slip preflight for one eligible A/V clip.'),
    ('--approve-slip-copy',('preview_slip_clip','apply_approved_slip_copy'),'approved_copy_only',True,False,'One exact signed source-only slip in a new native project.'),
    ('--enable-marker-omission-preview',('preview_marker_omission',),'read_only',False,False,'Exact saved marker identity/frame and peer count; no labels.'),
    ('--approve-marker-omit-copy',('preview_marker_omission','apply_approved_marker_omit_copy'),'approved_copy_only',True,False,'One exact existing marker omitted in a new native project only.'),
    ('--enable-marker-move-preview',('preview_marker_move',),'read_only',False,False,'Exact-revision movement of one existing marker; no labels.'),
    ('--approve-marker-move-copy',('preview_marker_move','apply_approved_marker_move_copy'),'approved_copy_only',True,False,'One approved existing marker moved in a new native project, no name change.'),
    ('--enable-marker-placement-preview',('preview_marker_placement',),'read_only',False,False,'Exact-revision plain marker placement limits and counts, without labels.'),
    ('--approve-marker-copy',('preview_marker_placement','apply_approved_marker_copy'),'approved_copy_only',True,False,'One approved fixed-label plain marker in a new native project.'),
    ('--enable-sync-ripple-trim-preview',('preview_sync_ripple_trim',),'read_only',False,False,'Preview one native end trim with exact already-enabled sync peer tracks.'),
    ('--approve-sync-ripple-trim-copy',('preview_sync_ripple_trim','apply_approved_sync_ripple_trim_copy'),'approved_copy_only',True,False,'One exact synchronized right-edge trim in a private copy only.'),
    ('--enable-ripple-trim-preview',('preview_ripple_trim',),'read_only',False,False,'Validate one ordinary same-track nonempty end shortening and up to eight downstream shifts.'),
    ('--approve-ripple-trim-copy',('preview_ripple_trim','apply_approved_ripple_trim_copy'),'approved_copy_only',True,False,'One exact single-track right-edge ripple trim in a private copy, non-mutating source.'),
    ('--enable-ripple-delete-preview',('preview_ripple_delete',),'read_only',False,False,'Preview one plain same-track ripple deletion shifting at most eight later clips.'),
    ('--approve-ripple-delete-copy',('preview_ripple_delete','apply_approved_ripple_delete_copy'),'approved_copy_only',True,False,'One exact native same-track ripple delete in a private copy, no source media or original removed.'),
    ('--enable-cross-track-move-preview',('preview_cross_track_move',),'read_only',False,False,'Validate an exact non-ripple plain A/V placement in the same project on a compatible destination track.'),
    ('--approve-cross-track-move-copy',('preview_cross_track_move','apply_approved_cross_track_move_copy'),'approved_copy_only',True,False,'Move one approved plain A/V clip between tracks in a private copy only.'),
    ('--enable-track-order-preview',('preview_track_order',),'read_only',False,False,'Preview one empty-track native up/down swap with an exact same-kind neighbor.'),
    ('--approve-track-order-copy',('preview_track_order','apply_approved_track_order_copy'),'approved_copy_only',True,False,'Reorder one empty track in a private copy; no occupied source, lock, special role or matte dependency.'),
    ('--enable-track-insert-preview',('preview_track_insert',),'read_only',False,False,'Preview one empty audio or visual track at its native insertion index.'),
    ('--approve-track-insert-copy',('preview_track_insert','apply_approved_track_insert_copy'),'approved_copy_only',True,False,'Add one exact empty audio or visual track in a private copy; no reorder, deletion, renaming or import.'),
    ('--enable-audio-crossfade-preview',('preview_audio_crossfade',),'read_only',False,False,'Exact same-track native audio overlap and sample boundaries, equal gain or equal power.'),
    ('--approve-audio-crossfade-copy',('preview_audio_crossfade','apply_approved_audio_crossfade_copy'),'approved_copy_only',True,False,'One exact existing audio-pair crossfade in a private new project without moving clips.'),
    ('--enable-clip-dialogue-cleanup-preview',('preview_clip_dialogue_cleanup',),'read_only',False,False,'Exact native de-esser and 50/60 Hz dehum settings on saved standalone audio; metadata only.'),
    ('--approve-clip-dialogue-cleanup-copy',('preview_clip_dialogue_cleanup','apply_approved_clip_dialogue_cleanup_copy'),'approved_copy_only',True,False,'One approved de-esser and dehum pair in a private project copy; preserve all other effects.'),
    ('--enable-clip-noise-reduction-preview',('preview_clip_noise_reduction',),'read_only',False,False,'Exact existing clip low-level noise reduction threshold and depth; metadata only.'),
    ('--approve-clip-noise-reduction-copy',('preview_clip_noise_reduction','apply_approved_clip_noise_reduction_copy'),'approved_copy_only',True,False,'One exact native clip low-level noise reduction block in a new private project. Other effects unchanged.'),
    ('--enable-clip-limiter-preview',('preview_clip_limiter',),'read_only',False,False,'Exact native hard sample-peak ceiling preview in dBFS; not true-peak limiting.'),
    ('--approve-clip-limiter-copy',('preview_clip_limiter','apply_approved_clip_limiter_copy'),'approved_copy_only',True,False,'One exact native clip limiter block in a new private project. Other effects stay unchanged.'),
    ('--enable-clip-compressor-preview',('preview_clip_compressor',),'read_only',False,False,'Exact native clip compressor preview: threshold dBFS, ratio, attack and release milliseconds.'),
    ('--approve-clip-compressor-copy',('preview_clip_compressor','apply_approved_clip_compressor_copy'),'approved_copy_only',True,False,'One exact native compressor block in a new private project. Other effects stay unchanged.'),
    ('--enable-clip-audio-eq-preview',('preview_clip_audio_eq',),'read_only',False,False,'Exact native three-band EQ preview on one ordinary saved audio clip; no source reads.'),
    ('--approve-clip-audio-eq-copy',('preview_clip_audio_eq','apply_approved_clip_audio_eq_copy'),'approved_copy_only',True,False,'Apply one exact approved native clip EQ block to a private new project; preserve other effects.'),
    ('--enable-video-clip-retime-preview',('preview_video_clip_retime',),'read_only',False,False,'Native same-clock ordinary video fixed speed (50/75/125/150/200%) or silent single-frame freeze, with original timeline bounds.'),
    ('--approve-video-clip-retime-copy',('preview_video_clip_retime','apply_approved_video_clip_retime_copy'),'approved_copy_only',True,False,'One exact native ordinary video speed or silent freeze in a private project copy.'),
    ('--enable-export-range-marks-preview',('preview_export_range_marks',),'read_only',False,False,'Exact new export In/Out marks bounded by the native renderable program.'),
    ('--approve-export-range-marks-copy',('preview_export_range_marks','apply_approved_export_range_marks_copy'),'approved_copy_only',True,False,'One approved half-open export In/Out mark pair in a new project only; does not render.'),
    ('--enable-av-assembly-preview',('list_shot_sources','preview_shot_sequence','list_pcm_placement_sources','preview_pcm_placement','preview_av_assembly'),'read_only',False,False,'One saved synchronized shot plus PCM span with exact free-track and frame/sample preflight.'),
    ('--approve-av-assembly-copy',('list_shot_sources','preview_shot_sequence','list_pcm_placement_sources','preview_pcm_placement','preview_av_assembly','apply_approved_av_assembly_copy'),'approved_copy_only',True,False,'One exact synchronized silent-shot/PCM sequence in one new private project copy.'),
    ('--enable-pcm-placement-preview',('list_pcm_placement_sources','preview_pcm_placement'),'read_only',False,False,'Saved 48 kHz PCM WAV source slots and one frame-aligned interval on an eligible audio track.'),
    ('--approve-pcm-placement-copy',('list_pcm_placement_sources','preview_pcm_placement','apply_approved_pcm_placement_copy'),'approved_copy_only',True,False,'One exact PCM audio placement in a new native project copy only.'),
    ('--enable-three-point-insert-preview',('preview_three_point_insert',),'read_only',False,False,'Solve exactly one missing native mark and validate a hard-cut boundary source insert.'),
    ('--approve-three-point-insert-copy',('preview_three_point_insert','apply_approved_three_point_insert_copy'),'approved_copy_only',True,False,'One exact three-point hard-cut source insert in a private copy.'),
    ('--enable-source-insert-preview',('preview_source_insert',),'read_only',False,False,'Validate one silent video source placement at a native boundary and up to eight downstream shifts.'),
    ('--approve-source-insert-copy',('preview_source_insert','apply_approved_source_insert_copy'),'approved_copy_only',True,False,'One exact native hard-cut insertion and same-track shifts in a private copy.'),
    ('--enable-shot-sequence-preview',('list_shot_sources','preview_shot_sequence'),'read_only',False,False,'Saved exact-revision silent source slots and up to six hard cuts in a free program interval.'),
    ('--approve-shot-sequence-copy',('list_shot_sources','preview_shot_sequence','apply_approved_shot_sequence_copy'),'approved_copy_only',True,False,'One exact silent hard-cut assembly in a new native project copy; no source files opened.'),
    ('--enable-analysis-window',('inspect_saved_analysis_window',),'read_only',False,False,'Bounded exact-revision saved clip/source facts, redacted source slots and layout checks without media access.'),
    ('--enable-frame-addresses',('get_frame_source_addresses',),'read_only',False,False,'Exact-revision bounded source-frame addresses only; no frame pixels.'),
    ('--enable-source-status',('get_timeline_source_status',),'read_only',False,False,'Source availability counts only.'),
    ('--enable-range-compatibility',('inspect_range_export_compatibility',),'read_only',False,False,'Saved-range structural diagnostics, not media inspection or rendering.'),
    ('--enable-range-plan',('preview_range_render',),'read_only',False,False,'Local saved metadata and bounded inventory checks; no media decoding.'),
    ('--enable-split-copy-approval-preview',('preview_split_copy_approval',),'read_only',False,False,'Split-copy eligibility, no approval or publication.'),
    ('--approve-split-copy',('apply_approved_split_copy',),'approved_copy_only',True,False,'One exact single split can publish a new native project.'),
    ('--approve-trim-copy',('apply_approved_trim_copy',),'approved_copy_only',True,False,'One exact single shortening trim can publish a new native project.'),
    ('--approve-move-copy',('apply_approved_move_copy',),'approved_copy_only',True,False,'One exact same-track move to a free interval can publish a new native project.'),
    ('--approve-duplicate-copy',('apply_approved_duplicate_copy',),'approved_copy_only',True,False,'One exact same-track duplicate to a free interval can publish a new native project.'),
    ('--approve-delete-copy',('apply_approved_delete_copy',),'approved_copy_only',True,False,'Omit one exact clip in a new native project; does not delete any original.'),
    ('--approve-loudness-range-render-job',('start_approved_range_render_job','get_approved_range_render_job','cancel_approved_range_render_job'),'approved_render_proof',True,True,'AUD-06: exact local H.264/AAC MP4 job up to 180 frames with operator-pinned native EBU R128 target and true-peak ceiling; native verification before private publication. No WAV normalization.'),
    ('--approve-range-render-job',('start_approved_range_render_job','get_approved_range_render_job','cancel_approved_range_render_job'),'approved_render_proof',True,True,'One exact 720p30 SDR H.264 MP4 or 48 kHz stereo PCM24 WAV job up to 300 frames, standard ProRes 422 MOV up to 60 frames, alpha ProRes 4444 MOV up to 30 frames, or one RGBA timeline PNG; native progress and cancellation before verified private publication.'),
    ('--approve-range-render',('render_approved_range','get_approved_range_render_status'),'approved_render_proof',True,True,'One short synthetic SDR H.264 MP4 range and in-process publication receipt; no live job progress or cancellation.'),
    ('--approve-source-thumbnail',('get_approved_source_thumbnail',),'approved_thumbnail_proof',True,True,'One exact approved synthetic source frame decoded as small PNG; no composed timeline image.'),
)

COVERAGE=(
    ('native_video_import','bounded','One approved browser-native SDR H.264 MP4, no path discovery, remote download, or general format import.'),
    ('portable_project_export','bounded','Private native v1 ZIP export of one approved MP4 saved project; no MCP import, optional sidecars, LUT, or media disclosure.'),
    ('native_project_creation','bounded','One explicitly approved fixed 720p30 empty native project, with host-generated identity and default tracks; no arbitrary profiles, names, media or save-in-place.'),
    ('saved_timeline_metadata','bounded','Paged saved project/timeline/clip metadata, guides, track state and gaps; not full editor state.'),
    ('nonmutating_edit_plans','bounded','Frame-accurate eligible single-clip previews, two-clip roll, three-clip slide and limited independent batches; not arbitrary edits.'),
    ('approved_edit_application','bounded','Exact standalone split, shortening trim, same-track move, duplicate, source-only slip, clip omission or one adjacent two-clip roll or three-clip slide in a new native copy only.'),
    ('native_track_rename','bounded','Exact operator-supplied label in a saved private copy only; no old or new label in tool results.'),
    ('native_track_lock','bounded','Exact native saved per-track lock or unlock in a private copy; never bypasses edit checks or changes rendering.'),
    ('native_three_point_insert','bounded','Any one missing source/sequence mark solved exactly for one registered same-rate silent video boundary insertion; no overwrite.'),
    ('native_source_insert','bounded','One same-rate silent-video source slot at a saved hard-cut boundary only, not slicing or overwrite.'),
    ('native_sync_ripple_trim','bounded','One exact right trim, one to three already-enabled peer tracks, at most eight plain shifted clips; no toggles or linked edits.'),
    ('single_track_ripple_trim','bounded','End-only ordinary A/V shortening plus at most eight same-track shifts, no cross-track sync, linked clips or transitions.'),
    ('single_track_ripple_delete','bounded','One ordinary audio or video clip and up to eight plain downstream same-track clips; no linked or sync-ripple tracks.'),
    ('cross_track_clip_move','bounded','One exact plain A/V cross-track placement preview and approved private copy; no linked, transition, matte, collision or mixer mismatch.'),
    ('empty_track_reorder','bounded','Exact one-step same-kind UI reorder of an empty track in a private copy.'),
    ('empty_track_insertion','bounded','Exact saved-revision insertion of one empty audio or visual track; no modification of existing tracks.'),
    ('ordinary_audio_crossfade','bounded','FX-20 equal gain/power for one exact overlapping standalone audio pair; no placement or renderer invoked.'),
    ('ordinary_clip_dialogue_cleanup','bounded','AUD-09 exact native 50/60 Hz hum and sibilance controls for eligible saved standalone clips. No generic denoise or render.'),
    ('ordinary_clip_noise_reduction','bounded','AUD-05 low-level noise gate with threshold and depth for eligible saved standalone audio. No overlapping-speech noise removal claim.'),
    ('ordinary_clip_limiter','bounded','Exact native hard sample-peak limiting for eligible saved standalone audio clips; no lookahead, true-peak or master ceiling claim.'),
    ('ordinary_clip_compressor','bounded','Exact native compressor settings for eligible saved standalone audio clips, not generic effect hosting or rendering.'),
    ('ordinary_sharpen_amount','bounded','One existing enabled native sharpen effect amount on an ordinary visual clip; exact approved copies only.'),
    ('ordinary_lens_amount','bounded','One existing enabled native lens warp effect amount on an ordinary visual clip; exact approved copies only.'),
    ('ordinary_mask_feather','bounded','One existing static non-inverted rectangular mask feather on an ordinary still-image clip; exact approved copies only.'),
    ('ordinary_directional_blur','bounded','One existing enabled native directional blur angle/length pair on an ordinary visual clip; exact approved copies only.'),
    ('ordinary_static_grain','bounded','One existing enabled native static grain amount/seed pair on an ordinary visual clip; exact approved copies only.'),
    ('ordinary_gaussian_blur','bounded','One existing enabled native Gaussian blur horizontal/vertical sigma pair on an ordinary visual clip; exact approved copies only.'),
    ('ordinary_chroma_key','bounded','One existing enabled native chroma key setting on an ordinary visual clip; exact approved copies only.'),
    ('ordinary_highlight_glow','bounded','One existing enabled native highlight glow setting on an ordinary visual clip; exact approved copies only.'),
    ('ordinary_color_controls','bounded','One native contrast and saturation pair on an ordinary visual clip; exact approved copies only.'),
    ('ordinary_sdr_white_balance','bounded','Existing single enabled SDR grade on an ordinary visual clip; exact relative temperature/tint pairs on private copies only.'),
    ('ordinary_sdr_grade_exposure','bounded','Existing single enabled SDR grade on an ordinary visual clip; exact 0.1 EV approved copies only.'),
    ('ordinary_clip_audio_eq','bounded','Exact native three-band EQ for eligible saved standalone audio clips; no generic audio effect API or render.'),
    ('ordinary_video_retime','bounded','Exact constant-speed or silent freeze preview/approval for plain saved same-clock video, with no source reads or retime curves.'),
    ('source_frame_pixels','proof_only','One explicitly approved pinned synthetic source frame; no composite, proxy browse or arbitrary source access.'),
    ('range_render_and_receipt','proof_only','One approved short synthetic MP4 range, synchronous; receipt is not verification of current file contents.'),
    ('marker_edit','bounded','Plain marker placement, move and omission preview with exact approved new-copy application; no arbitrary text, rename, or in-place edits.'),
    ('live_edit_and_history','unavailable','No apply-in-place, undo/redo, general atomic edit transaction or live save-state access.'),
    ('render_loudness_normalization','bounded','Native AUD-06 two-pass normalization for an exact approved private short 720p30 MP4 range; no arbitrary format, target or peak changes.'),
    ('render_job_control','bounded','One exact local 720p30 MP4 or PCM24 WAV job up to 10 seconds, ProRes 422 MOV up to 2 seconds, ProRes 4444 alpha MOV up to 1 second, or one private composite PNG, in-process polling and cancellation before publication; no queue/restart recovery or download.'),
    ('full_editor_feature_parity','unavailable','No general effects, UI automation, project interchange or complete app command surface.'),
    ('remote_agent_and_provider_integration','unavailable','No remote transport, OpenAI/Claude/VLM integration, chatbot or media upload.'),
)


def capability_report()->CapabilityReport:
    return {'kind':'local_mcp_capabilities','schemaVersion':1,'transport':'local_stdio',
            'catalogOnly':True,'grantsApproval':False,'currentMode':'capability_report',
            'defaultReadOnly':True,'modesAreExclusive':True,'defaultTools':list(DEFAULT_TOOLS),
            'availableModes':[{'startupFlag':flag,'additionalTools':list(tools),'access':access,
                               'requiresExactOperatorApproval':approval,'opensMedia':media,'scope':scope}
                              for flag,tools,access,approval,media,scope in MODES],
            'coreCoverage':[{'area':area,'coverage':coverage,'scope':scope}
                            for area,coverage,scope in COVERAGE]}
