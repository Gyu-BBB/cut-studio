# QA03 long final streaming assembly candidate (2026-12-24)

**Preparation only, not a verified final file.** New independent QA modules
qa/long_final_assembly.py and qa/long_final_guard.py implement a fixed
complete-ledger final candidate, not a general app export. The worker's
macOS/loopback/long-checkpoint opt-ins and a separate
CUT_STUDIO_QA_LONG_FINAL=1 opt-in are required; there is no UI, MCP or CLI
dispatch, retry, scheduling or user data access. Only a complete 600-part
ledger under its private store lease and an independently pinned exact
manifest SHA are admitted. The final implementation and its gate fingerprints
are bound separately, without changing the short checkpoint implementation/
configuration or the already certified one-window workbench.

## Exact guarded flow

1. create_stage: a fixed owner-private sibling directory
   qa03-long-final-v1, exclusive creation only, complete exact manifest
   prerequisite, actual committed part hash/inventory recheck. The 600-entry
   concat manifest contains **only** fixed relative
   ../qa03-long-checkpoint-v1/partNNN.mp4 names, exact 1-second durations,
   nested MOV data/absolute reference options disabled. The manifest is
   67,821 bytes, pinned to the ordered ledger; FFmpeg concat requires
   safe=0 solely for the generated parent-relative path and the input
   protocol allowlist is file only. The stage contains no copied, hardlinked
   or symlinked video parts and no arbitrary input path.
2. build_continuous_pcm: one source per guarded read/probe/decode,
   actual saved-project/registration/media hashes/range/clock rechecked
   with the existing short worker and unchanged short child gate. Only the
   current bounded source is staged in a separate temporary directory. A
   12-second source yields exactly 576,000 stereo 48 kHz samples,
   4,608,000 packed little-endian float32 bytes. Per-source trim/remix/pad
   follows the neutral bounded native graph, no per-source AAC. Each
   independent source sample span, source hashes and PCM digest are recorded
   and appended to a single continuous 230,400,000-byte stream (28,800,000
   declared samples). No 50-source staging; one bounded source PCM buffer
   at a time. Whole byte hash and ordered span hashes are bound to the
   complete ledger/implementation in a receipt. A failure leaves the
   incomplete fixed stage, not an accepted audio receipt; audio prefix
   persistence/resume is not implemented. The caller pins the returned
   separate audio receipt SHA before mux.
3. mux_candidate: recheck exact receipt and each bounded PCM span plus
   entire byte hash, all bound source registrations/body hashes (one at a
   time, no staging), complete part inventory and configuration. Encode
   a single continuous AAC using the native continuous silent-base mix
   and limiter (amix/alimiter) contract and 192 kbps AAC; **not** hundreds
   of AAC segments, which would introduce priming. Stream-copy the existing
   video parts via generated concat manifest with that single AAC input.
   -c copy, no video encode or scale. Check bounded candidate file,
   expected HEVC signature/declared frame count, AAC declared sample clock,
   and independently decode both own continuous AAC and muxed audio to
   a bounded incremental s16le digest/count. They must match exactly.
   Recheck audio, output, manifest, source/config and checkpoint artifacts.
   Candidate explicitly has nativeContinuousParityVerified=false,
   allVideoWindowsVerified=false and finalAccepted=false.
4. validate_final_candidate is a data-contract checker over **independently
   supplied** final file hash/size, all 600 global decoded/packet observation
   windows (actual complete 18,000 video frames/packets) and explicitly typed
   independent **native continuous output** PCM reference observation tied to
   the plan. The candidate's own AAC digest is not that independent
   reference. A future trusted verifier must actually gather these
   observations; the function cannot attest provenance and never asserts
   independent media verification performed.

## Explicit long scratch contract

The separate final gate uses the existing short CPU (startup185/active200),
free memory65/45, RSS3072MiB, nice15/min12, 2GiB free disk and outside-media-
worker requirements without altering the old short implementation; full QA
idle90s startup/15s active adds protection. Fixed stage path caps:
128KiB concat manifest, exact 230,400,000-byte float stream, 32MiB continuous
AAC, existing QA03 256MiB final output, 128KiB receipt. Aggregate is the sum
of those exact maxima. Temporary stdout is separately bounded (16MiB
metadata or at most (28,800,000+1024)*4 decoded stereo s16le bytes, read
into an incremental digest not whole RAM), stderr1MiB. The stage inventory
is checked independently on each resource poll; adjacent active writer size
samples may differ but both remain bounded. Startup scans must agree.
No old short 16MiB-file/96MiB-stage threshold is widened. The one-source
decode uses the unchanged short gate and a separate small stage; long idle
checks surround each bounded source action. No existing user project or app
is changed. No automatic abort cleanup/retry or published file. Repeated
bounded prefix hashing/continuous raw scratch cost have not been benchmarked.

## Current evidence and remaining work

PYTHONPATH=.:qa python3 -B -m unittest qa.test_long_final_assembly -v passed
nine pure/mocked tests: exact 600 generated names/manifest and fixed copy
flags, short protected limits and separate file caps/idle/live writer
behavior, complete state rejection, exact audio span offsets, mocked one
source PCM bytes, no spawn on gate denial/unknown files, mocked continuous
AAC/mux PCM match/mismatch with no final acceptance, and all 600 supplied
window/reference checks including missing window and wrong reference refusal.
Mocked bytes stayed in memory and tiny temporary fixtures; no real FFmpeg,
ffprobe, resource sample, AAC/video output, full scratch allocation or actual
50-source project was executed.

Actual concat options/headers and 600-part compressed packet continuity;
FFmpeg float pack/remix and continuous limiter parity against an independent
native continuous reference; actual guarded long audio and video complete
output; streamed independent final metadata/framehash observation extraction
and real full-window verification all remain to test or implement. The
completed short native proof and actual isolated one-window prepare are not
evidence for this final route. QA03 remains partial.
