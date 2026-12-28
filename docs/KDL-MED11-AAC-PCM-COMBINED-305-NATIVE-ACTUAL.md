# MED11 AAC-LC and PCM extraction: bounded combined native witness

Status: PASS for two separately guarded synthetic native HTTP fixtures
on the same combined source candidate, 2026-12-29 08:00–08:30 KST.
Combined source d859641faa675964e40716d43190ac592b8ff8d6,
two-commit delta from 88333320185cd4577b7b617d464bc4879caff206
via 52b1bf60237f904638c9b6f7b7dfe6364eaed23b.
Full-index binary diff SHA-256
4b09bd8fb74486ac360d46268fc5697a49edec6f6546efa4368bd8e26513d07e.

AAC-LC witness: held 0bc4223f, session 16827, chunk 82760f, PASS.
Fixed synthetic MOV AAC-LC, 95 packets, 1,024 priming samples,
96,256 padded and 96,000 declared samples/channel. Independent actual
decoded AAC PCM oracle, not the authored pre-encoding signal;
selection start 14,000, count 22,000 samples/channel exact.

PCM witness: held e51a46de, session 96473, chunk f3a427, EXIT 0,
fixtureExit 0, stage accepted. Synthetic MOV PCM16 48 kHz stereo,
96,000 samples/channel independently exact; selection start 14,000,
count 22,000 samples/channel exact WAV and registry metadata.
Native save/reopen, read-only recovery, four invalid requests and
changed metadata/replay/missing/unapproved recovery refused,
prior/source unchanged, kernel loopback and owned cleanup verified.

These are separate native tests of a common source, not simultaneous
workflow execution. Development cherry-picks 1054262fef80328163f67e494e83f50fc8978e47
and d8de990c4c87eae4047c410c2fcee25e1492a06c preserve all four exact
changed postimages and the aggregate delta hash above. Canonical branch
receives the evidence only, not runtime source.

Retained MON06 and MED07 code paths were not changed by this AAC delta;
no new run or acceptance claim for them in this witness. No actual browser/UI,
MCP, external host, timeline rendering, general AAC coverage, full regression,
stable release, full Kdenlive acceptance or core/spec status promotion.
