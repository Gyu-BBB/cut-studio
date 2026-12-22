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
