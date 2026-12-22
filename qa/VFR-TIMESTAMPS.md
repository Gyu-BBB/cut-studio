# MED-10 — Five-minute VFR source/preview/export audit

Run `node qa/test_vfr_timestamps_browser.cjs` on Mac Chrome for a diagnostic report. Set `REQUIRE_MED10=1` to make any one-frame acceptance miss fail the command. This is a known incomplete feature; the strict command is expected to fail on 0.29.0.

The test generates a five-minute H.264/AAC fixture with alternating 33/83 ms source frame intervals, a magenta lead-in near the end, and cyan and 800 Hz audio appearing at exactly 299.500 s. It uploads using the editor, generates an actual proxy, samples original and proxy with Chrome at three timestamps, edits two adjacent 30 fps cuts using the app, saves and reopens the project, and decodes the actual 30-frame output. The second cut starts at timeline frame 15 with source In at 299.266667 s (between two source frames); the color/tone event should land at timeline frame 22.

Mac mini output (0.29.0, one synthetic asset):
- Original/proxy each contained 6,300 video frames; every displayed packet timestamp in the checked frame sequence matched without measurable difference. The audio cue in both decoded streams started at 299.49975 s.
- Chrome decoded matching red/magenta/cyan previews at 0.2667 s, 299.35 s and 299.56 s.
- The actual cut starts on frame 15, but the magenta-to-cyan edge was frame 20 (expected 22). Audio onset was 0.733 s (expected 0.733333 s), about 1.99 frames away from the video edge. **MED-10 still does not pass the one-frame limit.**
- A likely source is independent post-seek rebasing of the first decoded video/audio PTS in the export chains. The first surviving video frame may be later than Source In; collapsing its offset can make later image events early relative to audio. This change adds evidence only and does not alter edit or render timing.

This does not cover a camera-original sample, HEVC, fractional timeline rates, transitions, or retimed speed. A later fix should preserve timestamps relative to requested source In, determine a frame-hold policy at an in-between VFR cut boundary, and pass the strict check plus ordinary CFR and ranged export regressions.
