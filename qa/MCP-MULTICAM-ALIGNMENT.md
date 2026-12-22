# MC-01: inspect one saved native multicam alignment through local MCP

An operator launches a local stdio mode with
`--approve-multicam-alignment PROJECT GROUP REVISION`, then calls
`get_approved_multicam_alignment` with those exact values. It reads the saved
native group, reuses the native group validator, and checks that adjacent
cuts on one track have consistent source starts and enough remaining frames
on every angle. The response reports numbered angle offsets/source limits,
half-open timeline/source frame intervals, and available combined duration.
It returns no asset/clip IDs, names, paths, embedded files or audio/video data.

The bounded subset is 2–4 registered video angles and up to 12 contiguous,
normal-speed cuts on one visible video track, at their original saved shared
start, with the default follow-angle audio configuration. Fixed-audio,
retimed, divergent, gapped or edited offsets that no longer align are not
certified. The result reports persisted offsets, not how they were produced
or whether the source content matches. This is a read-only inspection, not
angle switching, group creation, or automatic offset detection.

QA on Mac:
`CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_QA_PYTHON=... node qa/test_mcp_multicam_alignment_browser.cjs`.
Actual manual Chrome source offsets and scrub positions are verified, then
the official SDK opens a project-only copy with no media directory and
checks the saved geometry or rejects inconsistency. The native project is
reopened and output file colors verify exact source-offset-sensitive cut
timing. The original saved project is byte-identical before and after.
