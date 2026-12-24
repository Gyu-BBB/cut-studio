# QA03 one-window guarded worker (2026-12-24)

**Scope:** the next executor building block, not a verified 4K render. It is a
QA-only module, with no CLI, ordinary route, UI, MCP exposure or automatic
retry. macOS and both explicit `CUT_STUDIO_QA_LONG_CHECKPOINT=1` and
`CUT_STUDIO_QA_LOOPBACK_ONLY=1` are required. The caller must provide the
pre-bound exact 50-source neutral benchmark Plan and private Store from the
previous stages, not a user media project, and retain the private lease.

A separate explicit `configuration(parent)` binds the fixed installed
Homebrew FFmpeg/ffprobe version output, macOS version and worker/guard/plan/
store/source-clock implementation fingerprints into the approved plan.
This is not a full dynamic-library attestation or distribution permission.

`prepare_one(store,index,current_sha)` first gates resource availability,
checks the externally pinned current state and next exact index, and refuses
an uncommitted/pending transaction. It reads the exact saved project under the
private parent, reconstructs its plan from the pinned chronological source
records, and independently reads **only one** registered source file/metadata
by bound ID, no symlink, path alternatives or proxy. It verifies their
registered technical properties, byte count and SHA-256, and stages only that
small source. All media subprocesses and version probes use the unchanged
short experimental 4K guard with bounded scratch, output size, nice, outside
CPU/memory/workers, wall time, stdout and stderr limits. No 50-source staging
or automatic retry.

The guarded source probe inspects the complete 12-second, 320×180 H.264
source: 360 contiguous video packets/decoded frames, strict neutral untagged
color/aspect, AAC 48k sample-zero clock and declared 576,000 samples. An
independent full source raw YUV framemd5 observation and a separate exact
30-frame trimmed observation must agree on the selected range. The encode
command uses that same source trim, normalizes local PTS, scales with the
same bicubic/opaque pipeline as the earlier short experiment, and selects
the fixed hardware HEVC profile. Output remains size-bounded and independent
probe + raw decoded framemd5 observations must meet the plan's exact 30-frame
local certificate, including headers/packet clock/color and output bytes.
The source, saved project and configuration are rechecked. Actual source
observations are not inferred from output or filenames.

Preparation changes no durable checkpoint. It returns an immutable
`Prepared` containing bounded part bytes, certificate, approved prior SHA and
prospective SHA. The caller must independently pin that exact next SHA **before**
the separate `commit_prepared(store,prepared,next_sha)` call, which rechecks
current/prospective state, source/project/config and the same resource gate,
then invokes the durable store transaction. On a crash, the same retained
prepared bytes/certificate and pinned prospective digest may be explicitly
recovered; do not re-encode an uncommitted segment. The worker does not provide
the external pin persistence mechanism. Independent source/final observations
must still be gathered by a trusted executor; these internal data structures
are not signed receipts and are not a trust boundary against malicious callers.

**Evidence:** `PYTHONPATH=.:qa python3 -B -m unittest qa.test_long_chunk_worker qa.test_long_chunk_store qa.test_long_chunk_plan` passed 27 tests, ten new mocked-child/tiny-private-file tests plus 17 prior store/plan tests.
The new tests show positive prepare/commit (state unchanged until explicit pin),
non-zero-source-frame trim, only selected source file present, exact command
scope and one encode attempt, guard deferral before/mid-work, malformed source
and output clocks/hashes, proxy/stale project/config/source refusal, precommit
mutation, default disabled, wrong index and exact crash recovery without any
new encoding. **No actual FFmpeg/ffprobe invocation, resource sample or media
was used in these new tests.** Mocked commands wrote tiny plain strings in
isolated temporary directories. The true installed-tool CLI syntax, source
12-second FFprobe/framemd5 observations, hardware HEVC bitstream/header
compatibility, selected-window decode and output quality, run time/resource
behavior, and repeatability across real windows still need separately gated
validation. The 600-window final streaming video mux + continuous AAC
reference and independent complete final proof remain outstanding, as does
the actual 10-minute QA03 acceptance. The previous completed short
experimental proof is unchanged and is not evidence for this new worker.
