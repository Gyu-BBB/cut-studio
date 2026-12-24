# Explicit ordinary SDR H.264 hardware path (candidate)

The new encoder policy identifier is `h264Hardware`, distinct from existing
`auto`, `preferHardware`, and `off`. In particular, configurations previously
saved as HEVC "Prefer hardware" must still use software H.264 when selecting
MP4. The new option is an intentional choice; the old default is unchanged.
The native endpoint rejects a supplied hardware policy on any nonordinary
MP4 format rather than silently using the previous encoder. The ordinary
render and range paths verify the project scope again before encoding.

Initial scope: standard native 1280×720 or 1920×1080 at 30fps, ordinary
SDR image/video/audio project, whole or selected range. An explicitly
identical output size/FPS is accepted because it requires no resampling.
Different cadence/raster, 4K/portrait, special HDR/native exchange modes,
HDR-converted assets, non-8-bit-marked video, special still color mode,
title clips, external Frei0r and advanced retime/reverse/interpolation
are refused by this first scope, including if a special clip is muted.
Loudness normalization is also excluded from this candidate. Other
standard rendering checks and resource bounds are unchanged.

FFmpeg build listing must explicitly include `h264_videotoolbox`. The
selected output remains H.264/AAC MP4 in 8-bit yuv420p. The encoder uses
`-allow_sw 0`, explicit high profile, avc1 tag, nominal 8000-kbit/s
target video bitrate and existing AAC 192-kbit/s by default. Optional
validated MP4 bitrate settings replace the hardware target bitrate,
never translate x264 CRF/preset or promise an exact bitrate. The
ordinary renderer error path still publishes no output or automatic
fallback. Proxy generation, browser-compatible preview conversion,
MCP isolated software presets, source-preserving paths, and the existing
startup software x264 preflight are deliberately unchanged.

The UI exposes the distinct H.264 hardware-only selection, build status,
English/Korean scope note and separate runtime diagnostics row. Presets
can preserve the explicit hardware choice but cannot express incompatible
output format, cadence, dimensions or loudness target. The API remains
the authoritative project-scope check. Presence in FFmpeg's build listing
does not prove that VideoToolbox works.

Pure policy/scope/bitrate/diagnostic tests and JavaScript syntax checks
have passed. **Actual hardware output is not yet verified on this candidate.**
Opt-in Mac acceptance after current work finishes, when the machine is idle:

```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_h264_videotoolbox_browser.cjs
```

This creates synthetic still-picture projects only in temporary isolated
stores, exercises actual browser selection and native whole/range output,
checks H.264/AAC/frames/cadence/colors against default software, checks
hardware target bitrate path and unsupported requests, and uses a separate
intentional failing-encoder fixture to verify no software retry. The
script has been syntax-checked but not executed here. Do not release a
hardware-success claim until that test actually passes. The separate
portable LGPL runtime and clean-host workflow remain unverified.

## Separate bounded video, audio mix and original-with-proxy acceptance

The first PNG-only proof remains separate. The next explicit Mac QA script
`qa/test_h264_videotoolbox_av_range_browser.cjs` tests a 720p 30fps
one-second synthetic red/blue H.264/AAC source, an independent 48 kHz
stereo PCM16 diagnostic tone, and a deliberately different green proxy.
It first confirms the actual browser source monitor changes from the
original to the proxy while the proxy switch is on. It then requests a
short H.264 VideoToolbox export through the ordinary browser range
workflow (explicit same 720p raster/30fps, target bitrates), and a
matched software H.264 range for comparison.

Both final outputs are exactly 18 frames each, if the test passes; the
expected source frames are 6 red and 12 blue. The test compares all four
center RGB pixels per decoded frame (direct crop, no scaling), packet presentation time, declared 28,800
stereo audio sample-frame extent, decoded PCM equality, both diagnostic
tone presences, and absence of the proxy tone. It also checks the
registered source/proxy and saved project hashes. The total media export
length of these two outputs is 1.2 seconds; it does not exercise long,
4K, 60fps, or arbitrary-source workloads.

Actual request refusals include title (even on a muted track), explicit
retime, a small independently registered BT.2020 SDR metadata source
despite fabricated caller metadata, still color mode, output conversion,
and special audio/source-preserving format overrides. All must fail
before job acceptance and publish no file. The candidate intentionally
does not exercise a real HDR input, actual external effect runtime, or
claim that the source is verified beyond this narrow SDR fixture.

Only the script syntax has been checked at preparation time. Run once
in a genuinely idle Mac QA window **after** other regression/media work
has finished:

```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_QA_H264_AV_ACCEPT=1 node qa/test_h264_videotoolbox_av_range_browser.cjs
```

This uses disposable local QA stores only, never actual projects or
media. No automatic retry, fallback, or broad hardware compatibility
claim follows from this test.


A guarded standalone fixture preflight after the first attempt reproduced
the measurement issue: reducing 1280×720 directly to 2×2 with FFmpeg scale
produced [0,13,174] and [1,1,226] in the two rows of otherwise uniform blue.
Center-cropping 2×2 without scaling returned [249,0,0] on all four pixels
for the first 12 frames and [0,0,250] for all four pixels on the final 18;
direct center YUV was [62,102,238] and [31,239,117] respectively. The color
thresholds, expected boundaries, audio checks, and hardware/software RGB
tolerance remain unchanged. This fixture-only probe did not exercise
editor export. The modified browser acceptance still needs a real run.

The fixture pins x264 VUI in addition to FFmpeg container color flags. A
scoped actual 720p probe showed that container flags alone left the H.264
primaries/transfer unspecified (both absent in ffprobe and app registration),
whereas explicit BT.709 x264 VUI produced all five expected tags in both.
The negative fixture pins BT.2020 primaries/matrix similarly; both fixtures
assert all five real registered tags before export. No product metadata is
fabricated, and no rejection criteria or RGB thresholds changed.


### Integrated actual Mac acceptance (2026-12-24)

Both isolated browser tests passed. Native photo full 18/range 9/1080p 18 frames, unchanged software default and no fallback. Native 720p AV range: 18 frames for hardware and software, declared 28,800 audio sample frames and exact decoded stereo PCM, original transition 6/12 frames, original source and mixed fixture tones present, proxy tone absent, maximum center RGB delta 1, eight unsupported requests refused before enqueue, source and saved project unchanged. No 4K/HDR/complex/general runtime claim.
