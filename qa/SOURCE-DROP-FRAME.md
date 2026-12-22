# CUT-22: verified source-monitor timecode

Open a video in **Source Monitor** and choose **원본 타임코드 확인 / Verify
source timecode**. The monitor shows the embedded clock, its verified rate and
display mode, and the zero-based native frame index of the frame Chrome
actually presented. DF skips clock _labels_, not video frames. NDF counts
24 labels per nominal timecode second for 24000/1001; that clock is not elapsed
wall time. The label never changes the project rate or edit. Source In and Out
continue to use the project’s integer frame grid.

Supported direct source playback uses H.264 MP4/M4V at exact 24000/1001 with
a colon-label NDF clock, or at 30000/1001 or 60000/1001 with a semicolon-label
DF clock. Native H.264 `avc1` MOV supports all three clocks with limited
browser-compatible video/audio (silent or one mono/stereo AAC-LC track) in the
source monitor; its normal editing compatibility derivative is retained.
The monitor falls back to that derivative if native decoding fails and does
not carry native labels over. Proxy/compatibility viewing does not show that
native MOV clock. Earlier MOV imports without the candidate metadata can be
reimported. At import, stream shape only identifies an original MOV candidate;
the clock assertion is never made from that heuristic alone.

After verification, **이전 원본 프레임 / Previous source frame** and
**다음 원본 프레임 / Next source frame** pause the monitor and step one native
sample. A step is only acknowledged once Chrome actually presents its rational
source timestamp; seek timeout is reported rather than inventing a label.
First/last sample boundaries disable further stepping. This is source inspection,
not native fractional timeline placement; setup, trim, In/Out, edit, project
playhead, render cadence and media bytes remain unchanged. Labels never transfer
to browser proxy assets, and normal playback remains separate from paused
single-frame steps.


A single, matching `tmcd` data track, valid embedded start label and exact
zero-based PTS origin are required. There is no guessed clock, no decimal-rate
rounding, and no header-only claim of CFR. On explicit user action (not on
import or each seek), a bounded FFprobe packet scan confirms each rational
PTS and duration (one concurrent scan, 12-second timeout per process,
220,000 video frames and 1,000,000 demux packets). The browser must report an
actual presented-frame timestamp on that lattice, with 2µs tolerance for
timestamp quantization. VFR, integer 24fps, missing clocks, and unsupported
clock/rate combinations are refused; the independent calculator retains its
existing NDF/DF formats. Fractional project timing, source VFR clocks,
general 29.97/59.94 NDF monitoring and exchange/export timing are not
implemented here.

```sh
PATH=/opt/homebrew/bin:/usr/bin:/bin CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_source_df_browser.cjs
node qa/test_timecode_calculator.cjs
```

Mac Chrome verification uses tiny independent synthetic H.264 MOV/MP4 with
real `tmcd` tracks and B-frame order. It checks 29.97 DF 00:01 and 00:10,
59.94 DF 00:01 and 01:00, 23.976 NDF 00:01, 01:00 and midnight wrap, visual
red-to-green frame identity on the boundary, negative controls, and a real
save of project frames 4→9 on a still-integer 30 fps project. The NDF fixture's
hour label is independently counted at 86,400 nominal labels with no skipped
numbers; the 01:00 boundary is an embedded clock offset over a short video,
not a one-hour-long camera/capture validation.

Additional Mac Chrome checks walk frames 0→3→0 through 23.976/29.97/59.94 labels,
including the independently decoded red→green boundary, without touching In/Out.
The 29.97 and 59.94 MOV sources with AAC use original URLs, retain identical
managed bytes and decoded PCM, and actually decode nonzero audio in Chromium
when played (Web Audio analyser; test output muted downstream). The final
native frame disables Next.
