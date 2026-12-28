# MED11 AAC-LC extraction: bounded native witness

Status: PASS for a fixed synthetic MOV AAC-LC source in the isolated native
HTTP fixture, 2026-12-29 07:00 KST.
Product candidate b82622b30a1ae108d069aaea96e19b37b19df2d6.
Held candidate 90d13d5d3092639835eae8e7d62d182ece9bd75a.
Session 56709, chunk a231c4, EXIT 0, fixtureExit 0; all stages accepted.

Actual synthetic MOV AAC-LC packet clock: 95 packets, priming 1,024,
padded extent 96,256 and declared 96,000 samples/channel. Independent
actual decoded PCM reference (not the original pre-encoding signal).
Selection start 14,000; 22,000 samples/channel exact 48 kHz stereo WAV
and registry metadata, native upload and bin-only save/reopen.
Plan and recovery read-only; four invalid requests, changed metadata,
one-use replay, missing pair recovery and unapproved recovery refused.
Prior project and source unchanged, kernel loopback, owned server and
temporary cleanup verified.

This witness establishes the bounded AAC-LC case only. Actual browser/UI,
MCP, timeline rendering, host compatibility and full QA remain unverified.
No general AAC acceptance or full MED11 completion is claimed.
Development and canonical branches receive this receipt only; source
integration into the combined triple candidate requires separate fresh
native verification. Stable release and core/spec status unchanged.
