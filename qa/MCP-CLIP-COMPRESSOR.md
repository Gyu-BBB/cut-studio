# Local MCP native clip compressor

`--enable-clip-compressor-preview` exposes `preview_clip_compressor` as a
read-only saved-snapshot operation. Explicit operator launch with
`--approve-clip-compressor-copy SOURCE_ID CLIP_ID TRACK_ID REVISION SETTING_JSON`
also exposes one `apply_approved_clip_compressor_copy` call. Ordinary MCP
startup exposes neither tool. No original or existing saved project is
modified. No source file is opened and no media is published; the operation
writes an exclusive new private native project using the normal publisher.

The entire settings object is required: Boolean `enabled`, and finite
JSON numbers `threshold` (−48–0 dBFS), `ratio` (1–20), `attack`
(1–100 ms), `release` (20–1,000 ms). The values must already be exactly
representable at five native decimal places; extra keys, coercion and
silently rounded values fail. Settings use the same native compressor
block and normalization as the inspector. Other effects, clip source/
timeline coordinates, volume, original project and source bytes remain
unchanged.

This limited tool accepts an unlocked ordinary registered standalone
audio clip on the exact saved revision. Linked, retimed, reverse and
crossfade-associated clips and noncanonical existing effects are rejected.
This is not a generic audio plugin host and does not promise browser
preview DSP and export DSP are the same algorithm.

Actual Mac Chrome test: a separately saved manual inspector edit and
the SDK-created MCP copy emitted identical decoded 61,440 stereo PCM24
frames. On the same synthetic fixture against the bypassed compressor,
the loud span's independently measured peak/RMS changed by −12.586 /
−12.582 dB; the quiet span remained unchanged. Existing EQ and limiter
settings and the original project/media stayed unchanged. Official stdio
checks also cover unchanged revision, changed approval tuple,
non-numeric fields, excess precision, unsupported clip state and reuse.

    PYTHONPATH=.:qa /path/to/pinned-sdk/python -B -m unittest \
        qa.test_mcp_clip_compressor qa.test_mcp_clip_audio_eq qa.test_mcp_capability_report
    CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_QA_PYTHON=/path/to/pinned-sdk/python \
        nice -n 18 node qa/test_mcp_clip_compressor_browser.cjs
