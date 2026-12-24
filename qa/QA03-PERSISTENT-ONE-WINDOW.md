# QA03 persistent one-window worker harness

**One actual window verified; no long final export claim.** This
opt-in Mac QA harness uses the new long checkpoint worker to test one exact
range with a genuine 12-second 320×180 motion source and a silent AAC sample
clock. It creates **one** private native-shaped fixture registration based on
the guarded source probe, not a native UI import or user file. The other 49
project rows have explicitly named absent planning IDs, sentinel digests of
"ABSENT" labels, and no source bytes or registrations. Their absence is
checked. They satisfy only the proposed topology for the existing one-window
worker and must never be counted as verified sources. No 600-second result
or full 50-source native export is claimed.

The harness is deliberately independent of native UI, MCP, the frozen short
experiment and existing user's data. It uses only a fixed owner-private
`/private/tmp/cut-studio-qa-long-one-window-v1-<uid>` root and fixed toolchain
paths, no path/job argument, all tool children via the unchanged short 4K
resource guard. A private directory lease protects each explicit action.
Source generation uses synthetic testsrc2 and silent AAC, H.264 ultrafast,
one thread, 12 seconds, source-size cap. Probe verifies actual input clock
and derives actual fixture metadata before registration, then exact code/
tool version configuration, project bytes, registration/media hashes,
initial manifest SHA and harness fingerprint bind the fixture.

## Explicit execution (one limited fixture verified)

Use the checkout containing **this exact script and worker code**. Before
each command, ensure the owner is not actively using the Mac (at least 90
seconds HID idle), no concurrent media/test jobs, and allow the unchanged
guard to decide resource eligibility. Do not weaken limits, run steps
concurrently, chain retries, or continue on deferral. Run each command
separately, inspect JSON/exit and use a later genuine quiet window for the
next operation if needed:

```sh
CUT_STUDIO_QA_LONG_CHECKPOINT=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1 \
  /opt/homebrew/bin/python3 -B qa/persistent_long_one_window.py --status
CUT_STUDIO_QA_LONG_CHECKPOINT=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1 \
  /opt/homebrew/bin/python3 -B qa/persistent_long_one_window.py --create
CUT_STUDIO_QA_LONG_CHECKPOINT=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1 \
  /opt/homebrew/bin/python3 -B qa/persistent_long_one_window.py --prepare
CUT_STUDIO_QA_LONG_CHECKPOINT=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1 \
  /opt/homebrew/bin/python3 -B qa/persistent_long_one_window.py --commit
CUT_STUDIO_QA_LONG_CHECKPOINT=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1 \
  /opt/homebrew/bin/python3 -B qa/persistent_long_one_window.py --status
```

Expected distinct action outcomes:

- `--status` of no fixture: `not-created`, no media child.
- `--create` once: guarded source generation and source probe, native-shaped
  private registration/project fixture and pinned empty manifest. State
  `source-ready`, actualSourceCount=1, absentPlanningCount=49,
  committedSegments=0. Startup refusal before root creation is exit 75 and
  creates nothing; a later explicit different quiet window may try it.
  Interrupted initialization preserves its existing marker/root; no recreate.
- `--prepare` once: independently re-probe source; verify exact selected
  first 30-frame range, actual one-second 4K HEVC encode and decoded
  certificate under worker guards; no durable ledger advance. Before any
  commit, write the actual prepared bytes and canonical prospective ledger
  with owner-private exclusive fsynced writes, then separate prior/next
  digest pin and recorded source identity outside the inner store. State
  `prepared-pinned`, workerCertificateFrames=30, committedSegments=0.
  Startup denial before the attempt marker is exit 75 with no attempt;
  later deferral/interruption preserves the attempt marker, never re-encodes.
  Status reports incomplete attempt; stop and inspect before any new solution.
- `--commit` separately: read exact stored preparation and prospective pin;
  verify actual source/project/config through worker and resource protection;
  commit one certified part under the existing store lease; separately
  reopen the exact next pinned state and verify downloaded/retained artifact
  bytes before storing an outer receipt. State `committed-reopened`,
  committedSegments=1, finalOutputVerified=false. A known interrupted
  transaction can be explicitly recovered with the **same** persisted
  preparation; if manifest replace already occurred, reopen with exact
  prospective pin and verify without new encoding. Do not run `--prepare`
  again. The pin is an independent harness file outside the checkpoint
  manifest, not a signed external authorization.
- Final `--status` verifies fixture inventory, immutable pin and exact
  manifest/artifact hashes, with freshDecodeClaimed=false. No media child or
  new encode. No output is published and no user's data changed.

No cleanup action is provided. Unknown, partial or inconsistent fixture
contents are preserved/refused, not overwritten. Exit 75 means resource
deferral; no scheduled retry or guard bypass. Never reuse another source
store or fake placeholder as a real source.

## Current evidence

`PYTHONPATH=.:qa /opt/homebrew/bin/python3 -B -m unittest qa.test_persistent_long_one_window`
passed five pure/mocked tiny-file tests: explicit actual-source fixture/
sentinel topology and missing-file inventory, preparation pin vs separate
commit, no repeated prepare, tamper and unexpected-placeholder refusal,
startup guard deferral before attempt, later attempt marker preservation,
interruption after manifest commit but before receipt, and idempotent exact
reopen without new encoding. The mocks used tiny plain byte strings and fake
source metadata; no actual FFmpeg/ffprobe/media/guard sample was executed.
The real fixed tool syntax, 12-second probe/framemd5, first hardware output
and resource behavior remain for the explicit actual quiet-window test.


### Actual limited validation (2026-12-24)

The exact isolated harness completed all separate actions in quiet windows: create one actual 12-second synthetic source (49 absent planning IDs); prepare-pin 30 certified 4K HEVC frames, 521,419 bytes; separate commit and independent status reopened the same part SHA with one committed segment. No final output or 600-second claim. The integrated worker/harness/plan/store and original guard files were byte-identical to the validated isolated implementations.
