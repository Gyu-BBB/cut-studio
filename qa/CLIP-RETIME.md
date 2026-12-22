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

An exploratory 1× baseline at timeline frame 2 of a 30 fps edit exposed
a pre-existing missing first visible frame on the ordinary renderer;
at frame 3 the unretimed reference and complete decoded sequence passed.
This feature does not change the ordinary renderer or that boundary case.

### Fixed continuous speed curve (silent)

In Speed / Freeze Frame, choose **1.5× → 0.5× continuous speed curve
(silent)**. The instantaneous speed decreases linearly over the range,
while clip duration, timeline position, and source In/Out remain unchanged.
This is one native editable clip (restore **1×** or undo), not a hidden
series of constant-rate cuts. It uses existing source frames: the first
half can skip frames and the final half can repeat them. It does not
synthesize intervening frames or add an interactive curve editor.

For a clip with N timeline frames, cumulative source distance at local
frame j is S(j) = (3Nj − j²)/(2N). Both preview and export choose source
In + floor(S(j)). Since S(0) = 0 and S(N) = N, total source use is unchanged.
FFmpeg assigns source-frame timestamps using the inverse of the curve
after an integer-second input seek and exact decode-frame trim. This
after-decode sample/hold mapping is independent of the two preset rates.

The chosen clip is intentionally silent both in preview and export.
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

The raw FFmpeg filter test checks every source identity in 20 fixtures
covering 24/25/30/50/60 fps, short/odd spans, three-second cases and
source-frame offsets. The actual 30 fps Mac Chrome test checks baseline
normal playback, applying the curve, undo/redo, save/reopen, and actual
MP4. It compares all 61 decoded source identities and 11 browser preview
positions from source In 37 to Out 98 (exclusive), with unchanged timeline
start and duration. Sampled IDs were 37, 57, 74, 87, 97. A real AAC tone
peaked at 8,360 before retiming and decoded to exactly zero for the curved
clip, and original bytes remained unchanged. An invalid saved curve
identifier is rejected without changing the existing project.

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
