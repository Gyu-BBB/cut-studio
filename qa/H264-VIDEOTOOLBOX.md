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
