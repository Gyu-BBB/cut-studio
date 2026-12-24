# QA03 long checkpoint: private durable artifact store (2026-12-24)

This implements storage, not a 600-second exporter. `qa/long_chunk_store.py`
uses the exact neutral 50-source/600-window plan and immutable certificate
ledger from `qa/long_chunk_plan.py`. No render submission, encoder/decoder,
source files, external software, resource telemetry, live app or third-party
media is involved in this change. The 4K resource policy and short experimental
exporter are unchanged.

The future guarded executor supplies independently verified source/range and
output observations, actual bounded chunk bytes, the exact Plan, and a
private parent. The store uses only the fixed `qa03-long-checkpoint-v1` child.
Owner-private directories and owner-private single-link regular files
are checked using directory descriptors and no-follow opens. A nonblocking
exclusive flock covers the full store lifetime. Inventory must exactly
match committed files, plus only the known prospective transaction objects.
All committed chunk byte counts and SHA-256 digests are checked at reopen
and before/after an append, one bounded part at a time.

**Caller pins:** independently retain the exact approved current canonical
state SHA and the next canonical SHA computed via `prospective(record,body)`
before an append. A self-consistent but externally unpinned state is not
trusted by `Store`. Manifest and output digests attest the associated supplied
bytes, not media observation provenance or correctness by themselves.

**One transaction:** validate exact next certificate/bytes and next SHA;
write a private exclusive pending part and fsync; no-overwrite link to the
fixed part name; remove only the checked pending name; fsync file and
directory before preparing manifest. Write and fsync the prospective
manifest, verify current ledger/prefix and next artifact, atomically replace
the manifest, fsync the directory, then exact readback and report new SHA.
If a process stops before manifest replace, only the prior approved state
is committed. Opening old state may report the known pending objects but
does not automatically advance or clean them.

Explicit recovery with the same externally pinned prospective digest and
certified bytes handles three cases: a pending partial file whose bytes are
an exact prefix of the intended body, the exact hard-link pair left between
link and unlink, or a complete uncommitted part with an exact prospective
manifest prefix. Validate *all* pending objects before mutation; wrong
prefix, changed orphan, unexpected names, unsafe alias, or changed prior SHA
refuse. If replace occurred before the abrupt stop, the old SHA refuses;
reopen only with the precomputed next SHA, which completes the directory
sync barrier. Failed initial creation is preserved/refused rather than
unconditionally reinitialized.

**Verified:** `PYTHONPATH=.:qa python3 -B -m unittest qa.test_long_chunk_store qa.test_long_chunk_plan -v`
passed 17 tests: ten new actual tiny temporary file tests plus the seven
existing pure planner tests. New tests include exclusive creation, serial
append/reopen, separate interpreter lock collision and release, exact old/new
anchor requirement, interruption after link and before/after manifest
replace (injected OSError), partial-prefix recovery, tamper rejection, unsafe
mode/symlink/hard-link/unexpected inventory, changed root identity, wrong
certificate/body and ordered artifact read. All synthetic part bytes are
plain tiny test strings, not real video. No measured 600-second export or
physical power-loss/crash durability test, no guarantee against a malicious
owner deliberately racing independent filesystem operations.

The actual long executor still needs resource-guarded one-range source
verification/encoding, independent decoded observations, external current/
prospective digest pinning, and separately guarded continuous audio plus
streaming final mux/verification. Committed cumulative chunk output remains
bounded by the existing 256 MiB QA03 cap, and each artifact by 16 MiB; no
relaxation of the short route's staging or final file limits. Rehashing
the full committed prefix on each operation is bounded, but its actual
wall time/disk cost has not been benchmarked. QA03 remains partial.

## Actual sealed 50-source fixture (0.162.0)

All 50 independently generated 12-second 320x180 synthetic silent-AAC
source registrations were pinned and the 600-second 3840x2160/30 project
sealed. One guard-deferred unprepared file was later verified and
recovered without regeneration. The first seven one-second 4K windows were
prepared and committed against exact prior/prospective ledger
digests, including the actual bounded three-window batch. Full 600-window output, final video and continuous audio
verification remain incomplete; no ordinary product claim.
