# CUT-22: Source Monitor, original drop-frame labels

Open an original video in **Source Monitor** and use **원본 DF 타임코드 확인 /
Verify source DF timecode**. The monitor shows the embedded DF clock and zero-based
native frame index for the frame Chrome actually presented. Skipped _labels_ are
not skipped samples. The small label does not change clip or project settings.
Source In and Out still use the project's integer timeline grid.

This is deliberately limited to browser-playable original H.264 MP4/M4V with
a single matching semicolon-label `tmcd` data track at 30000/1001 or
60000/1001, beginning at source time zero. No conversion, guessed origin,
start-time-only extrapolation for unknown footage, or proxy/preview relabeling.
The verification runs at the user's request, not during import, and once per
source dialog session. A bounded FFprobe packet scan (one concurrent scan,
12-second time limit, 220,000 video frames and 1,000,000 demux packets) confirms
every expected exact rational PTS from zero and each packet duration.
Chrome can display a label only for an actual presented-frame timestamp matching
that lattice (within 2 microseconds for browser timestamp quantization). A
browser without the video-frame callback, or an asset being viewed through a
derivative, does not show the control. VFR/ambiguous or missing clocks are refused;
opening or playing footage is unaffected. Fractional project timing, VFR
timecode, native NDF monitor labels, and exchange/export timing are not implemented
here. The separate timelabel calculator still handles its existing NDF and DF modes.

```sh
PATH=/opt/homebrew/bin:/usr/bin:/bin CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_source_df_browser.cjs
node qa/test_timecode_calculator.cjs
```

The ephemeral browser test uses synthetic H.264 movies with real embedded
`tmcd` tracks and B-frame packet order. Checks include 29.97 00:01 and 00:10,
59.94 00:01 and 01:00, visual frame identity on either side of the skipped
clock labels, VFR/NDF/untagged refusal, and the unchanged 30 fps project In/Out
round trip. The one-hour case is an embedded clock offset on a short file, not
a claim that a one-hour real camera source was scanned.
