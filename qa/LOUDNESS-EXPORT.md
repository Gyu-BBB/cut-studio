# AUD-06: Export loudness normalization

Open **Export format → Export loudness normalization**. Choose −24, −23, −16 or −14 LUFS and a −1, −2 or −3 dBTP maximum true peak, then apply. Full and range video exports use the selected policy. The initial state is Off each app reload. Only the export is normalized; the project, source media, and authoring preview do not change. Image sequence exports contain no audio. Normalization is not part of saved format presets.

The finished mix is measured using EBU R128 integrated loudness and true peak, processed using measured two-pass FFmpeg loudnorm, and decoded/re-measured before publishing. The final output must be within 1 LU of the requested target and under the selected maximum peak. Silent/unmeasurable ranges or unverifiable targets fail without publishing a partial file. The video stream is copied; MP4 audio is re-encoded once during normalization, MOV uses PCM. Long renders may take longer.

Verification on Mac Chrome with `node qa/test_loudness_export_browser.cjs`: synthetic voice, −31.44→−16.03 LUFS with −16 target; synthetic music, −15.93→−23.01 LUFS with −23 target. Baseline on/committed vs cancelled settings, peak cap, unmodified project bytes, same decoded first frame, invalid target rejection and silent output refusal were confirmed. These are synthetic conditions, not perceptual post-production certification.

## Local MCP approval (short MP4 only)

`--approve-loudness-range-render-job SOURCE_ID IN OUT REVISION TARGET_LUFS MAX_DBTP`
starts a local stdio host with one revision- and frame-exact authorization. Use
the existing render-job start/status/cancel tools with `preset: "mp4"`. The
operator pins the policy at startup; clients cannot alter it. Responses state
both the pinned LUFS target and the maximum dBTP. The job accepts only
the existing tightly staged 720p30 H.264/AAC fixture envelope, with at most
180 output frames and eight seconds per source. It uses the native same
measurement, normalization, and final verification; no unnormalized fallback
is published. No audio-only WAV, MOV, HEVC, full-length editing, or remote
download is enabled by this mode.

QA: `CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_QA_PYTHON=... node qa/test_mcp_loudness_render_browser.cjs`.
The synthetic fixture tests actual manual Chrome and official stdio SDK render,
decoding both, an independent EBU R128 filter reading, unchanged source/project,
exact approval checks, and silent-range refusal.
