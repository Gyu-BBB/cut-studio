# CUT-16 · Clip speed and freeze frame

Select a time-based clip on the timeline and use **속도 · 정지 프레임** / **Speed · Freeze Frame**. The tool keeps the timeline In and duration fixed. Play rate maps sequence time t to source In + t × rate. The source window shown is half-open and must fit in the available asset. Video/audio rates are 0.5, 0.75, 1, 1.25, 1.5 and 2×; audio uses browser pitch-preserving playback and FFmpeg atempo on export. Choose 1× to remove the setting.

To freeze a video clip, put the playhead inside that clip before opening the tool, then select **Freeze frame at playhead (silent)**. This holds one source frame for the whole clip and does not ripple the timeline. For a different frame, first restore 1×. Use Undo to restore the previous setting. A freeze makes only that clip silent. Effects/transforms remain in timeline time and can still animate over the held source.

Locked tracks and linked/detached/extracted audio are rejected. First remove existing tracked masks (ordinary masks are fine). Trim, split, boundary slicing and Roll/Slip/Slide require returning to 1×; whole-clip moves remain supported. Retimed waveforms are hidden rather than showing an incorrect unscaled envelope. FCPXML/XML/EDL export rejects retimed timelines rather than silently losing these settings. No ramp, reverse, interpolation/optical flow, audio stretch on freeze, or ripple mode. Fractional timestamps, variable-rate and source/sequence mixed-rate preview frame selection are not verified to be bit/frame identical across browser/decoder implementations.

Run on Mac:
- `python3 qa/test_clip_retime.py`: bounded schema / source checks, exact decoded same-rate CFR frame identities for five non-default speeds at 24/25/30/50/60 fps;
- `node qa/test_clip_retime_browser.cjs`: isolated real Chrome, 30 fps synthetic source, Korean + English dialog, nonzero source In and timeline start, locked/out-of-source refusals, project save/reopen, preview pixel checks, output MP4 decoded boundary pixels for 0.5× / 2× and freeze; decoded source tone frequency at 2× and silence for held video; single undo.

## Reverse subset (CUT-21)

The speed dialog offers **1× Reverse (silent)** for an unlinked local video. The selected source span is played and rendered from its last frame through its first frame; timeline start, length, and the in point stay fixed. Reverse is always silent for this clip (other timeline tracks remain audible). It uses paused frame-indexed original-video seeks in preview, not negative browser playback rate or a proxy. Existing project operations requiring a forward timing model stay blocked until normal speed is restored.

Supported inputs are newly imported browser-compatible H.264 MP4/M4V (supported AAC if audio is present), with declared matching integer sequence/source FPS and consistent duration, zero video start, and frame-count metadata. Existing media without the timing metadata must be imported again. Video is capped at three seconds, 90 million decoded source pixel-frames per clip and 180 million per render. Matching metadata guards declared cadence; VFR or mixed-rate accuracy is not guaranteed. Ramps, optical flow, reverse audio, MCP approved export, and linked/tracked editing are not implemented by this subset.

```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_reverse_video_browser.cjs
python3 -m unittest qa.test_clip_retime
```

Actual isolated Mac Chrome test: select on a trimmed CFR 30fps H.264/AAC asset, scrub frames 7 down through 2 with a nonzero timeline start, save and reopen, decode all six emitted clip frames in reverse order, verify zero audio samples in its export while the source has a tone, preserve source bytes, and restore normal playback using the speed dialog.

## Source- and duration-locked two-step speed (MOT-09 subset)

Choose **2× → 0.5× Two-step speed** in the speed dialog. This is an abrupt speed change, not a smooth time-remapping curve. It replaces one ordinary visual clip with two adjacent constant-speed clips. For an original span of (N) frames, the first consumes (2N/3) source frames in (N/3) timeline frames; the second consumes the remaining (N/3) source frames in (2N/3) timeline frames. Both the original trim range and total timeline duration remain unchanged. The operation is a single undo step. The two clips can subsequently be handled as ordinary constant-speed clips.

The feature accepts a matching declared integer-rate native MP4/M4V source, clips of at least 18 frames with length divisible by 3, and no linking, tracked masks, stabilization, effect/position keyframes, fades, existing retime, or nearby same-track overlaps/transitions/crossfades. Unsupported projects are unchanged. The existing audio tempo path preserves pitch on each segment independently. Smooth ramps, holds inside this preset, variable-rate interoperability, tracking sync, and sample-accurate seamless realtime audio across speed boundaries are not claimed. Preview verification uses frame scrubbing, not a realtime throughput benchmark.

```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_two_step_speed_browser.cjs
```

On the Mac, one original CFR 30fps H.264/AAC fixture starts two frames into the timeline. Original source range [6,66) is unchanged; 20 timeline frames at 2× are followed by 40 at 0.5×. The app rejects fractional-split and overlapping cases; actual browser tests check options, undo/redo, persistence, source-byte preservation, seven exact scrub frames, all 60 decoded video frame identities, and separate 431 Hz / 719 Hz components around the speed boundary with pitch maintained.

### Exact midpoint two-step alternative

Choose **1.5× → 0.5× Two-step speed (midpoint)** in Speed / Freeze Frame.
Unlike the previous 2× → 0.5× preset, the transition happens halfway
through the timeline clip, at three-quarters of the original source
span. Total timeline duration, source In/Out, and neighbouring edits
are unchanged. There is no silent frame clamping or partial-frame pivot.
The command is one undo step and persists as two ordinary retimed clips;
it makes a hard speed change, not a continuous ramp or a live keyframe lane.

Only a plain video with compatible MP4/M4V integer-rate metadata matching
the timeline is accepted. The range must have at least 18 frames and be
divisible by four (minimum eligible range: 20 frames). Linked audio/video,
multicam, overlapping clips on the same track, effects, keys, fades,
tracking, and transitions stay outside this workflow. Its source eligibility
metadata is a conservative profile check, not proof about all VFR inputs.

    PATH=/opt/homebrew/bin:/usr/bin:/bin node qa/test_two_step_plan.cjs
    PATH=/opt/homebrew/bin:/usr/bin:/bin CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_midpoint_two_step_browser.cjs
    PATH=/opt/homebrew/bin:/usr/bin:/bin CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_two_step_speed_browser.cjs

Mac Chrome, 30 fps H.264/AAC: imported source IDs 6–65 (source cut
boundary 66), placed at timeline frame 3. Original 1× export decoded all
60 consecutive source IDs. After applying the alternative, undo/redo, save,
and reopen, all 60 output IDs matched the independently calculated time
map. The output had two thirty-frame parts starting on timeline frames
3 and 33, using source In frames 6 and 51. Nine timeline preview samples
matched. In 20.8 ms mono PCM windows, the 431 Hz tone dominates before
the pivot at 1.100 s and 719 Hz dominates afterwards, with the exchange
visible around the intended boundary. Both frequencies and audible audio
near the end were verified; this is not a phase/continuous-alignment or
gapless real-time playback claim. Original file bytes were unchanged.
The existing 2× → 0.5× browser regression still passes.

An earlier exploratory 1× baseline at timeline frame 2 of a 30 fps edit
exposed a missing first visible frame. The current ordinary plain-cut
path already passes that isolated fixture, but adding the built-in fixed
grayscale effect reproduced the drop at frame 2 (source In 0 or 6). At
timeline frame 1 with grayscale and source In 6, the renderer additionally
shifted the picture one frame early relative to the selected source,
producing the next source frame first and a black frame at the end.

The narrow fix applies the existing exact CFR tick trim and visibility
gate to an ordinary supported same-rate video with only fixed grayscale
filters. At source In zero the timestamp is also assigned directly in
project ticks. Actual Chrome export is checked by
`CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_cut_frame2_boundary_browser.cjs`:
the plain control, four grayscale start/source combinations, all 40 source
frame IDs and preceding black frames pass. This does not resolve unknown
timing for other filter/transition stacks or native fractional projects.

### Fixed continuous speed curve (silent)

In Speed / Freeze Frame, choose **1.5× → 0.5×** or **0.5× → 1.5×**
continuous speed curve. Speed decreases or increases linearly,
while clip duration, timeline position, and source In/Out remain unchanged.
This is one native editable clip (restore **1×** or undo), not a hidden
series of constant-rate cuts. It uses existing source frames: faster portions
can skip frames and slower portions can repeat them. It does not
synthesize intervening frames or add an interactive curve editor.

For a clip with N timeline frames, cumulative source distance at local
frame j is S(j) = (3Nj − j²)/(2N) for deceleration or (Nj + j²)/(2N)
for acceleration. Both preview and export choose source
In + floor(S(j)). Since S(0) = 0 and S(N) = N, total source use is unchanged.
FFmpeg assigns source-frame timestamps using the inverse of the curve
after an integer-second input seek and exact decode-frame trim. This
after-decode sample/hold mapping is independent of the two preset rates.

By default, the chosen clip is silent both in preview and export. A separate
opt-in for speed-following audio and manual preview is documented below.
The existing fixed-rate audio tempo filter cannot implement a continuous
time curve with verified pitch/sync, and browser preview seeks individual
frames instead of playing natively at a changing rate; continuous
real-time playback smoothness is not certified. Other tracks keep their
audio. No linked media, transitions, complex masks or timed effects with
this curve. Existing hard rectangle/ellipse position tracks are supported
as described below. Native project reopening preserves it; unsupported external
edit interchange and MCP rendering reject it, rather than quietly rendering
1×. Source must match the timeline’s integer FPS per the conservative
H.264 MP4/M4V source metadata check, 8 frames to 3 seconds, with the bounded
decoded pixel budget; the flag does not prove all camera footage is CFR.

    PATH=/opt/homebrew/bin:/usr/bin:/bin python3 -B -m unittest qa.test_linear_speed_curve qa.test_clip_retime
    PATH=/opt/homebrew/bin:/usr/bin:/bin CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_linear_speed_curve_browser.cjs

The raw FFmpeg filter test checks every source identity in 40 fixtures
covering 24/25/30/50/60 fps, short/odd spans, three-second cases and
source-frame offsets. The actual 30 fps Mac Chrome test checks baseline
normal playback, applying the curve, undo/redo, save/reopen, and actual
MP4. It compares all 61 decoded source identities and 11 browser preview
positions from source In 37 to Out 98 (exclusive), with unchanged timeline
start and duration. Sampled IDs were 37, 57, 74, 87, 97 when slowing, and
37, 46, 59, 76, 96 when accelerating. A real AAC tone
peaked at 8,360 before retiming and decoded to exactly zero for the curved
clip, and original bytes remained unchanged. An invalid saved curve
identifier is rejected without changing the existing project. Pass `linear-50-150` to the browser
check to verify acceleration. A held section keeps the currently selected
curve direction when the extra hold is applied.

### Custom continuous speed curve (silent)

Choose **Custom continuous speed curve** and enter an integer starting
speed of **25–175%**, except 100%. For example, 137% eases down linearly
to 63%; 67% increases to 133%. The end is always 200% minus the start.
This maintains the selected source extent, timeline start and clip length
without invisible content or empty frames. Choose 1× for no speed change.
By default the clip stays silent in preview and export. No pitch-preserving audio,
unrestricted control points or optical flow is implied.

For start percent A and N timeline frames the source index is
`In + floor((A*N*j + (100-A)*j*j) / (100*N))`. The endpoint
S(N)=N is exact, but source frames can repeat or skip within the range.
The existing hold retains the chosen direction and speed; its plateau
compresses the remaining curve and still reaches the same exclusive Out.
The existing eligible tracked masks follow that exact source clock.

`CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_linear_speed_curve_browser.cjs linear-custom-137`
tests invalid UI values, reopen with the exact setting, pixel-coded preview
and exported frames, and exact PCM silence. Unit renders cover extremes,
near-flat curves, both slopes and held custom sections.

### Opt-in speed-following source audio (output only)

Use **Include speed-following source audio when exporting** on an
ordinary/custom continuous curve to output audio that changes pitch with
playback speed. The default remains silence. Held sections remain silent. Track gain/master handling and frame/sample timing apply
as usual; this is pitch following, **not** pitch preservation.

The renderer decodes the registered zero-start **48 kHz stereo AAC**
from time zero (avoiding a guessed AAC seek), selects integer source
samples for the range, and samples the same integrated speed curve as
the picture on the 48 kHz output clock. It uses a bounded windowed-sinc
filter with a conservative cutoff for the highest speed in the curve.
This deliberately reduces high frequencies; codec and filter output is
not represented as sample-identical source audio. Each curve is at most
three seconds and each render at most twelve audible curve seconds. The
same strict verified-CFR/48 kHz stereo source proof as reverse audio
is required (at most 30 seconds); unsupported media or media options
are rejected. You may reimport a verified source if it predates the
source proof. The original is not written.

Mac Chrome QA: `node qa/test_curve_audio_browser.cjs` creates an isolated
synthetic source. It checks decoded video identities and WAV sample counts;
at three points, independent stereo tone frequencies in both WAV and AAC
match the expected speed-induced pitch within 5 Hz. It also checks full
and range WAV/stems clocks, output mute on disabling, and no original change.

### Prepare curve audio preview

For a clip with speed-following audio enabled, select **Prepare curve
audio preview** in Properties. This runs the same decoder/resampler as
export once, only on request. The stereo buffer remains in browser
memory (one clip, at most three seconds), not in the project, exports or
a reusable cache. Reopening the project clears it; changing its source
range or curve makes an older buffer invalid. Playback/loading without
preparation does not launch any audio worker.

Normal forward playback places the prewarped buffer at the clip's timeline
position. Seeking starts at the corresponding in-clip offset. Pausing,
reverse and fast shuttle stop the audition; track gain/solo/mute and clip
volume apply. Since retimed preview picture still uses decoded-frame seeks,
this is not a claim of smooth playback or calibrated display/audio latency
under load.

The isolated Chrome regression compares the exact octet response and
the Web Audio buffer with the corresponding decoded Float32 stem,
separately samples a nonzero real analyser signal, and verifies two
different timeline seek offsets, pause, manual-only requests and no
additional export file.

### Existing mask tracking under the continuous curve

First run ordinary **position mask tracking at 1×** (or open a project
with the existing keys), then select the silent continuous curve. A hard
rectangle or ellipse mask with 2–16 ordered linear position keys keeps its
original source-relative anchors. The compositor evaluates the mask at the
exact selected source frame, including at held/repeated source frames.
Restoring 1× uses the same untouched keys at their original times. To
change tracking or mask geometry, return to 1× first.

Polygon/feather/invert, source crop, nonlinear mask interpolation,
similarity/scale/rotation tracking and individual mask frame corrections
are deliberately excluded. A 90-million working-mask pixel-frame budget
limits the tracked layer (and the renderer's total tracked-mask work).
The underlying retime speed, silent audio and source restrictions stay
unchanged; this does not claim uninterrupted real-time playback.

    PATH=/opt/homebrew/bin:/usr/bin:/bin node qa/test_curve_mask_sync_browser.cjs

In Mac Chrome, known source-relative keys followed a generated moving
marker through separate rectangle and ellipse projects. For each shape,
all 49 frames in each baseline and retimed 30 fps H.264 export matched
the original frame identities, and mask centers aligned to the visible
markers within 3 px. Ten preview positions per shape matched after
save/reopen, with all original position keys preserved. At output frame
24 the decoded source marker is frame 39; the ROI mask center was 181 px
instead of the 157.5 px expected if it had incorrectly followed timeline
time. This verifies application of known keys, not tracker accuracy on
real footage.

### Optional 0.5× motion interpolation (H.264 and ProRes 422 full and In/Out exports)

Choose **0.5× Motion interpolation (export only)** in Speed / Freeze Frame.
It preserves ordinary 0.5× clip and source ranges and uses the exact same
pitch-preserving audio path. The browser preview still repeats source frames;
the scene-aware optical interpolation is in full or In/Out H.264 MP4 or
ProRes 422 MOV output at the sequence frame rate. HEVC, alpha MOV, other formats and changing output FPS remain
unsupported, as does MCP approved rendering; the named option never silently falls back to
nearest in an unsupported video export. A host without FFmpeg minterpolate
cannot apply the option. Switch back to ordinary 0.5× or, where source length
allows, 1× before using a conflicting retime. Ordinary still previews are not
optically interpolated.

The clip must use compatible H.264 MP4/M4V meeting the importer's conservative
integer-rate check and matching project FPS. Source resolution is bounded to
720p equivalent (both orientations), dimensions must be even, and the requested
output must contain an even number of frames, at least eight frames and at most
two seconds. Source decode pixel budget, clean visual clips and no linked/multicam
media, tracking, masks, effects or transitions. This gate does not prove all
real camera footage is CFR. It is an opt-in motion estimate, not a promise of
perfect optical flow in occlusions, complex scenes or all hard cuts.

The MPEG input for the audio chain is unchanged. An independent video input
seeks to a whole second and trims the exact selected source frames before
FFmpeg motion-compensated interpolation with frame-difference scene detection.
Only in-range endpoint clones are used for interpolation context; exact output
PTS trimming drops the padding and retains the selected first/final signatures. In/Out trims the
composited project video at frame indices and audio at 48 kHz sample indices
after interpolation and mixing, not at the interpolator input. This preserves
context outside the In/Out span within the original chosen clip and lets a
range begin at an intermediate (generated) frame or have an odd frame count.
No generated frame is represented as an alternate original.

    PATH=/opt/homebrew/bin:/usr/bin:/bin python3 -B -m unittest qa.test_motion_interpolation qa.test_clip_retime qa.test_render_preflight
    PATH=/opt/homebrew/bin:/usr/bin:/bin node qa/test_motion_interpolation_browser.cjs

On Mac Chrome in the generated 160×90/30 fps source fixture: exact 40-frame
H.264 clip, start/source/duration persisted through undo/redo and reopen. The
decoded x center was 25.5 px on the first anchor, 28.5 px at its generated
midpoint, 31.5 px on the next anchor. Ten tested moving midpoints matched the
3 px advance; ordinary preview still held the prior anchor. The hard-cut test
held the dark left scene at the midpoint ([23,23,23]) and jumped to green on the
right anchor ([17,129,47]); no intermediate mixture in that fixture. The final
two frames matched the last selected source's color, not adjacent media. AAC
decoded to exactly the same 139,264 PCM bytes as the ordinary 0.5× reference.
Actual browser check was 30 fps; 15 raw FFmpeg timing/anchor cases separately
passed at 24/25/30/50/60 fps. This does not certify browser preview parity or
whole-editor optical flow.
The same Mac fixture also exported two actual In/Out selections from the app,
8 and 17 frames long. Both begin on generated midpoints; the second starts
immediately before a hard cut and ends with the last source anchor hold.
Decoded first/interior/last signatures match the full interpolated export
within H.264 tolerance (exact frame counts). The first range's opening motion
marker was 46.5 px, versus the held 43.5 px in the ordinary range; the second
has no blue/magenta adjacent-source bleed. Both range outputs' decoded AAC PCM
exactly matched the corresponding ordinary 0.5× range. Alpha MOV, HEVC and a changed FPS
are rejected before queueing.

The same actual browser fixture also passes with ProRes 422 (Standard profile,
10-bit 4:2:2 delivery, stereo 48 kHz PCM). All 40 motion frames, the three
timeline lead-in frames, generated start midpoints and hard scene cut were
verified after decoding. Full decoded PCM (412,800 bytes) is byte-identical
to the ordinary 0.5× ProRes output; both eight- and 17-frame range PCM
buffers exactly match the corresponding full-export crop and equivalent
ordinary 0.5× range. Preview remains non-interpolated, and 10-bit MOV
delivery does not recover bit depth lost in the input or editing pipeline.

    PATH=/opt/homebrew/bin:/usr/bin:/bin nice -n 12 node qa/test_motion_interpolation_browser.cjs --prores

### Optional 0.75× motion interpolation

Choose **0.75× Motion interpolation (export only)** on a supported clip
at normal or ordinary 0.75× speed. As in the 0.5× mode, timeline duration
and source In are fixed. The clip consumes exactly three source frames
per four output frames and uses the same pitch-preserving audio as
ordinary 0.75×. At local output frame j, the interpolator samples source
In + 3j/4. The FFmpeg chain reconstructs a 4× source-phase clock, keeps
every third tick, then reindexes directly on the project clock. The
clip can hold its final selected source frame but cannot sample the
following source frame or mix unrelated scenes when scene detection
flags a cut. Native H.264/ProRes 422 export supports full and In/Out;
preview always uses ordinary 0.75× without generated frames.

Inherited matching-rate/format/resolution/clip restrictions apply. Each
eligible clip is at least 8 frames, at most two seconds and a multiple
of four frames. The same bounded pixel-frame budget charges 2× for this
denser profile; unsupported or more expensive clips require ordinary
speed sampling. As with 0.5×, import metadata is not universal proof of
CFR, and this method does not guarantee correct flow for complex motion
or every cut. Changing export FPS, alpha/HEVC and isolated MCP remain
unsupported. Undo/redo, save/reopen and ordinary-speed reset remain
native edits rather than replacing the clip with a baked file.

Mac Chrome 30 fps: full H.264 and ProRes decoded all 40 interpolated
clip frames and three black lead-in frames; H.264 marker positions
25.5, 30.5, 34.5, 39 and 43.5 px followed the five expected source phases.
An eight-frame range began on a generated frame; a 25-frame range began
only one frame before the known cut without mixing the two scenes.
PCM matched ordinary 0.75× by format (including the range PCM crop
of the ProRes full output). Separate FFmpeg fixture tests validate
count/start/end and ordinary-source anchors at 24/25/30/50/60 fps.

    PATH=/opt/homebrew/bin:/usr/bin:/bin nice -n 12 node qa/test_motion_interpolation_browser.cjs --three-quarter
    PATH=/opt/homebrew/bin:/usr/bin:/bin nice -n 12 node qa/test_motion_interpolation_browser.cjs --three-quarter --prores

### One genuine held section inside the silent continuous curve

Choose **Continuous speed curve + held section (silent)** in Speed /
Freeze Frame. The current playhead seeds the clip-relative position (the
first frame is 0); the position and extra held frames can be entered.
On an existing hold, the saved values are restored when opening the
dialog. Choose **Continuous speed curve** to remove just the hold, or
**1× Normal playback** to remove the curve. Undo/redo is a single edit.

The native clip keeps its source In/Out and its placement and length.
The original curve runs unchanged through hold start P. For H additional
frames, the source frame sampled at P is held. The virtual clock then
covers the remaining original curve in the shortened tail:
u(j)=j through P, u(j)=P through P+H, and
u(j)=P+(j-P-H)(N-P)/(N-P-H) afterwards. Browser preview samples the
rational expression exactly and the video renderer inverts the same
clock on source timestamps. A source frame may also repeat naturally
from the underlying speed curve; the specified length is **extra**.
The 2–12-frame hold requires P≥1 and at least 3H timeline frames
remaining at P, limiting catch-up so the final sampled source remains
the original last frame.

Same bounded, silent, matching integer-rate H.264 pipeline and source
limits as the continuous curve. One hold only; no tracked masks,
interpolation, custom easing editor, variable-rate audio or newly
guaranteed uninterrupted playback. Plain continuous speed and its
separate existing mask support are unchanged.

    PATH=/opt/homebrew/bin:/usr/bin:/bin python3 -B -m unittest qa.test_speed_curve_hold qa.test_linear_speed_curve qa.test_clip_retime
    PATH=/opt/homebrew/bin:/usr/bin:/bin CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_speed_curve_hold_browser.cjs

Mac Chrome 30 fps: an edited 61-frame clip at timeline frame 3 still
uses source In 37 / Out 98 exclusive; decoded first and last IDs are
37 and 97. Editing a hold at local frame 19 with 5 additional frames
produced the decoded sequence 61, 62, 62, 62, 62, 62, 62, 63, 65 around
the plateau. Every output ID matched the independent rational reference,
15 preview positions matched, and the curved clip's decoded AAC PCM stayed
silent. Save/reopen, undo/redo and returning to the original curve were
checked. Raw FFmpeg tests also check exact endpoint IDs and frame counts
at 24/25/30/50/60 fps for different short hold and clip lengths.

### Existing position tracking across the original 2× → 0.5× split

Before applying **2× → 0.5× two-step speed**, track a hard rectangle or
ellipse mask at 1×, or reopen a project containing that track. Both
created parts retain the original 2–16 ordered linear position keys
and the original source span, asset and FPS as an anchor. Their mask
centers are evaluated at the decoded source frame corresponding to
each local output frame. The fast part skips source frames; the slow
part holds and repeats both the video and its mask position. Audio
still uses the existing pitch-preserving two-step tempo filter.

This narrower tracked variant requires a compatible matching integer-rate
video asset, 18 or more frames divisible by three, at most three seconds,
and the bounded working-mask pixel-frame budget. It does not add a new
tracker, polygon/inverted/feathered or nonlinear tracks, crop with
tracking, frame corrections, transform keys, alternate tracking speed
presets, optical interpolation, linked audio or multicam. Clear tracking
on an affected part or undo the split before changing its speed or
geometry. Native package round trip remaps the anchor to the copied
media ID and preserves the original keys and frame span.

    PATH=/opt/homebrew/bin:/usr/bin:/bin python3 -B -m unittest qa.test_two_step_tracked_mask qa.test_speed_curve_hold qa.test_linear_speed_curve qa.test_clip_retime qa.test_render_preflight
    PATH=/opt/homebrew/bin:/usr/bin:/bin node qa/test_two_step_tracked_mask_browser.cjs

Mac Chrome synthetic marker check: both rectangle and ellipse preserved
source In 6 / Out 66 and all 60 expected H.264 frames (20 at 2×, 40 at
0.5×) after undo/redo and native save/reopen. The sequence across the
pivot was 42, 44, 46, 46, 47. At the first slow frame the mask center
was 191.5 px in the 320px measured ROI, while stale timeline-time tracking
would place it at 127.5 px. Every decoded marker and mask center agreed
within 3 px; 13 preview scrub positions per shape matched. Decoded
audio tones of 431/719 Hz dominated their intended sides of the split,
including windows close to the pivot. Both masks produced identical
decoded PCM. This verifies source-time tracking and output pitch on
known footage, not live browser playback drops or tracker accuracy in
uncontrolled footage.

### Optional source audio on a verified short reverse (CUT-21)

In the speed dialog choose **1× Reverse + source audio (export only)**.
The original silent reverse remains available. Preview is still silent
for either reverse setting, as the browser monitor uses paused, individual
frame seeks. The clip label and dialog explicitly distinguish audio export.

Import a native H.264 MP4/M4V up to 30 seconds with one integer-rate video
stream matching the sequence and one zero-start stereo AAC-LC 48 kHz audio
stream. The local importer verifies the complete video presentation packet
clock and audio packet/sample clock, including AAC priming when present.
The selection must fit both source streams and the existing ≤3s reverse
and decoded pixel limits; sequence FPS must divide 48,000. Assets without this
proof must be reimported first. Linked/detached media, multicam, audio
effects/crossfades/fades, non-CFR and discontinuous or unsupported AAC
clocks stay unavailable. This is not reverse pitch synthesis or backwards
real-time audio.

Video export in this mode decodes from an integer-second seek and selects
the source frames before reversing them. The audio decoder starts at stream
zero instead of seeking over AAC priming/overlap. It trims source samples,
reverses their order while preserving channel identity, and places them
at an exact sample position in the normal program mix. Ordinary track
volume, mute/solo and program limiting still apply. In/Out output crops the
already timed and mixed program. AAC output remains lossy; the sample
oracle below uses ProRes 422 MOV’s PCM, not AAC round-trip equivalence.

Tests on Mac with Homebrew FFmpeg and Chrome:

    CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_reverse_audio_browser.cjs
    python3 -B -m unittest qa.test_reverse_audio qa.test_clip_retime

In the 30fps fixture with source In 37 and timeline start frame 2, all 18
decoded frame identifiers ran 54 to 37. All 28,800 stereo time samples
matched the independently decoded source in reverse order within one
signed 24-bit quantization unit after the unchanged program limiter gain.
The 3,200 preceding time samples were zero; eight-frame range PCM matched
the full MOV crop byte for byte. Silent reverse on that fixture had the
same video with silent PCM, and the separate legacy H.264/AAC silent
reverse browser check also passed. No editor-wide audio or Adobe parity
is claimed.
