# MED-10 — Five-minute VFR source/preview/export audit

Run `node qa/test_vfr_timestamps_browser.cjs` on Mac Chrome for a diagnostic report. Set `REQUIRE_MED10=1` to make any one-frame acceptance miss fail the command. Run it again with `MED10_ALTERNATE=1 REQUIRE_MED10=1` for an independently timed second fixture. The strict command failed on 0.29.0 prior to the source offset correction.

The test generates a five-minute H.264/AAC fixture with alternating 33/83 ms source frame intervals, a magenta lead-in near the end, and cyan and 800 Hz audio appearing at exactly 299.500 s. It uploads using the editor, generates an actual proxy, samples original and proxy with Chrome at three timestamps, edits two adjacent 30 fps cuts using the app, saves and reopens the project, and decodes the actual 30-frame output. The second cut starts at timeline frame 15 with source In at 299.266667 s (between two source frames); the color/tone event should land at timeline frame 22.

Mac mini output (0.29.0, one synthetic asset):
- Original/proxy each contained 6,300 video frames; every displayed packet timestamp in the checked frame sequence matched without measurable difference. The audio cue in both decoded streams started at 299.49975 s.
- Chrome decoded matching red/magenta/cyan previews at 0.2667 s, 299.35 s and 299.56 s.
- The actual cut starts on frame 15, but the magenta-to-cyan edge was frame 20 (expected 22). Audio onset was 0.733 s (expected 0.733333 s), about 1.99 frames away from the video edge. **The 0.29.0 baseline does not pass the one-frame limit.**
- Independent post-seek rebasing causes the first surviving video frame (potentially later than Source In) to move to the cut start; later video events then move ahead relative to audio.

Correction: normal-speed video exports with nonzero Source In read up to 250 ms of preceding media and keep timestamps relative to the requested source point before sampling at the project rate. Audio from that input is trimmed by the matching amount. Retimed/frozen video and isolated MCP rendering retain their existing processing paths.

- First fixture after correction: visual cue at frame 22; audio at 0.733 s, for 0.010 frame of A/V difference.
- Independent fixture: source/proxy 5,787 frames with 17–133 ms source cadence and exact matching PTS. Previous magenta is correctly held at the in-between cut, followed by lime and cyan. The cyan cue appears at frame 21 as expected; audio at 0.69975 s gives approximately 0.008 frame of A/V difference.
- Existing CFR proxy-original full/range export, MOV/MXF multicam, and clip retime/freeze browser regressions pass.

These are synthetic H.264/AAC video and ordinary 30 fps MP4 cuts, not actual phone-native files, HEVC, fractional rates, intentional stream offsets, or gaps longer than the available preroll. Geometry and A/V beyond this tested scope are not guaranteed.

## Five-minute variable-duration source with a 700 ms late hold

    PATH=/opt/homebrew/bin:/usr/bin:/bin CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_vfr_long_hold_browser.cjs

Set REQUIRE_MED10_LONG_HOLD=1 to make the one-frame acceptance checks fail
the command. The ordinary command remains a diagnostic until this case
is fixed. It uses no user or external media and commits no fixture binary.

A separate neutral synthetic input has 3,926 displayed H.264 frames
(two B-frames enabled) and AAC at 44.1 kHz. Decoded PTS spacings vary from
8 ms to 700 ms. Two short cuts from this five-minute source are placed
adjacently in a 30 fps project through the actual Mac Chrome UI, then saved,
reopened and exported to H.264. The second source In is 299.333333 s.
The reference comes from independently pairing decoded source RGB with
its per-frame PTS, not from assuming average FPS or trusting a browser
seek. A last magenta frame at 298.900 s is still the correct image at
Source In; lime begins at 299.600 s. An independent cyan/800 Hz cue at
299.800 s checks late A/V alignment. Browser original and proxy are
also sampled against the same source decode.

Mac M1 Chrome baseline 0.62.0:

- Original and generated proxy match all 3,926 displayed PTS exactly.
  Chrome displays magenta at Source In on both; decoded source/proxy
  audio onset both measure 299.79975 s.
- The exported clip switches to the second cut at the correct timeline
  frame 15, but begins with lime instead of the held magenta. All eight
  required magenta frames (15–22) are missing; lime appears 8 frames
  ahead of its expected frame 23. This is localized export-frame
  selection failure, not a change in the cut position or a proxy glitch.
- Cyan appears at expected frame 29 and audio onset is 0.966375 s.
  Their alignment error is only 0.00875 frames. A single end-of-source
  audio check would therefore miss the eight bad visual frames.
- The source predecessor is 433.3 ms older than Source In, outside the
  renderer's current 250 ms read window; the ordinary route is consistent
  with seeking past that frame. No renderer is altered by this probe.

This deliberately difficult fixture is not the output of a native phone
or screen recorder. Research found an FFmpeg [iOS simulator reproduction
without a qualifying source file](https://trac.ffmpeg.org/ticket/10529)
and a [Chrome screen capture repro](https://github.com/trms/mediabunny-screen-capture)
that reports long source gaps, but neither supplied a provenance-verified
five-minute phone file and an independent A/V reference used here.
Phone-native acceptance remains open.
