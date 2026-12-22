# FX-20: local MCP native audio crossfade

`--enable-audio-crossfade-preview` explicitly exposes read-only
`preview_audio_crossfade`. The private one-use write mode is:

    --approve-audio-crossfade-copy SOURCE_ID LEFT_CLIP_ID RIGHT_CLIP_ID TRACK_ID OVERLAP_FRAMES CURVE REVISION

With that launch approval, `apply_approved_audio_crossfade_copy` accepts
the exact same IDs, existing overlap frame count, `gain` (equal gain) or
`power` (equal power), and saved revision once. Default MCP startup exposes
neither operation. The operation does not create an overlap or move clips.
It writes one new native private project with only the incoming clip's
existing inspector-format `audioCrossfade` changed. The original saved
project, media files, per-clip FX and track controls are unchanged. A
valid existing fade on the same pair can switch curves; overlaps cannot
be resized by this operation.

Only one independent already overlapping pair of registered standalone
audio clips on the same unlocked audio track is supported. The incoming
clip starts inside and ends after the outgoing one. The exact geometry
of the saved pair determines the whole-frame overlap, projected losslessly
onto the integer 48 kHz sample clock. A third clip intersecting either
member, another fade involving either member, linked or retimed media
and unsaved, inexact or stale data refuse instead of guessing. Editing a
muted track does not bypass its normal mixer gating. Neither MCP preview nor
apply checks/discloses source files or renders output.

Actual Mac Chrome chose each curve via the regular inspector and then
rendered the manual and SDK-approved project copies. Both curves were
byte-identical in decoded PCM24 program output and Float32 pre-master
stems. Separate stereo synthetic channel signals independently verified
all 42,240 sample frames and exact overlap [17,280, 26,880), including both
edges, against the analytic linear or quarter-sine envelopes; maximum
sample residual was below 7.5e-9 full scale. The acceptance run also
preserves the outgoing clip's native limiter and the source media bytes.

    PYTHONPATH=.:qa /path/to/pinned-sdk/python -B -m unittest \
      qa.test_mcp_audio_crossfade qa.test_mcp_capability_report
    CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_QA_PYTHON=/path/to/pinned-sdk/python \
      nice -n 18 node qa/test_mcp_audio_crossfade_browser.cjs
