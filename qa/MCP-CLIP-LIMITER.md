# Local MCP native hard sample-peak clip limiter

`--enable-clip-limiter-preview` exposes the read-only tool
`preview_clip_limiter`. The explicit one-use private write mode
`--approve-clip-limiter-copy SOURCE_ID CLIP_ID TRACK_ID REVISION SETTING_JSON`
also exposes `apply_approved_clip_limiter_copy`. No mode is added to
ordinary startup, and neither operation opens media files, overwrites the
saved source project or modifies other effects. For example:

    {"enabled":true,"ceiling":-12}

The exact object contains only a Boolean `enabled` and a finite numeric
`ceiling` (−18 through 0 dBFS, at most five native decimal places).
Out-of-range values, coercion, unknown keys and silent rounding are refused.
The same persisted native limiter block and output graph used by the
inspector are reused; only that block changes in the saved copy. Existing
EQ, compressor and other settings are preserved. Requests are constrained
to a saved ordinary standalone audio clip on an unlocked track against
exact project revision, with linked, retimed/reversed and crossfade-related
cases refused.

This is a **clip pre-master hard sample peak ceiling**, not transparent
lookahead limiting, a true-peak guarantee, a bound after clip/track gain,
or a guarantee for a sum of multiple sources. Native hard clipping can
distort. Existing program export performs a separate post-mix limiter
with output auto-level (`alimiter=limit=.97`, about +0.265 dB where the
fixture's master limiter is not actively attenuating). That native master
behavior is deliberately unchanged.

Actual Mac Chrome and official MCP SDK: the approved copy and manual
inspector set path gave byte-identical decoded 61,440 stereo frames in
PCM24 master and in separate Float32 pre-master track exports. Both
pre-master channels reached −12 dBFS within two PCM24 quantization units
and saturated repeatedly at that threshold. A separately decoded
bypassed reference exceeds the threshold and a quiet region differed by less than 1e-8 full scale
(Float32-scale roundoff from normalization/denormalization, not audible clipping). The post-master output independently matched the existing
separate auto-level gain.

    PYTHONPATH=.:qa /path/to/pinned-sdk/python -B -m unittest \
       qa.test_mcp_clip_limiter qa.test_mcp_capability_report
    CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_QA_PYTHON=/path/to/pinned-sdk/python \
       nice -n 18 node qa/test_mcp_clip_limiter_browser.cjs
