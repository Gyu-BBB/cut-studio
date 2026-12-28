# MON06 frame capture + MED11 PCM extraction: bounded native integration witness

Status: PASS for two fixed synthetic native HTTP fixtures on the same
combined source candidate, 2026-12-29 04:30–05:00 KST.
Combined source 9b292942dc55775d06a66e8a03045f44d74554ee;
source-only delta from 2072e8c4fd8e5c07dfc7bd3ccdb1455e468148a7,
full-index binary diff SHA-256 1f3131e34fc0f94763bb20610c21caae6c5c44e73fbdb164e576802e5dbde9ef.

MON06 held C459cf639c814f27d3d236cdec62a60f1f3f9f31 (hex case immaterial).
Session 7850, chunk cacb73, EXIT 0, fixtureExit 0, no HTTP mismatch,
all stages accepted. Independent RGBA exactly 3,686,400 bytes
(921,600 pixels), exact PNG profile/chunks; actual capture, read-only
preview/recovery, native save/reopen, exact media GET and registry,
10 refusals, original and sources unchanged. Synthetic stills only.
Kernel loopback, owned server and owned temporary cleanup verified.

MED11 held 9255919f69ec89b95ab0aa8fb4c0e0dd35291a25.
Session 7675, chunk ca0260, EXIT 0, fixtureExit 0, no HTTP mismatch,
all stages accepted. Synthetic MOV PCM16 source 48 kHz stereo,
96,000 samples/channel independently exact; selected start 14,000,
22,000 samples/channel exact native WAV and registry metadata.
Native upload and bin-only save/reopen, read-only plan/recovery;
4 invalid requests, changed metadata, one-use replay, unapproved and
missing pair recovery refused. Prior/original unchanged, kernel loopback,
owned server and owned temporary cleanup verified.

Both tests independently exercised the same source candidate in separate
guarded, isolated slots; no simultaneous workflow tested. Development
cherry-pick 4502d06dda4f51021a19196cd69dfc215a9ed830 preserves all five
exact changed postimages and the exact source-only delta hash above.
Canonical branch receives this evidence only, not runtime code.

Actual browser/UI controls or attachment, arbitrary video-frame capture,
AAC extraction, timeline render, MCP, host and full QA remain unverified.
No stable release, full Kdenlive acceptance or core/spec status promotion.
