# QA03 full 50-source persistent synthetic fixture and bounded window harness

**First actual source verified; full 50-source export remains incomplete.**
qa/persistent_long_full_fixture.py is a separate fixed owner-private QA
root, /private/tmp/cut-studio-qa-long-full-fixture-v1-<uid>, distinct from
the prior one-actual-source test and all user/application data. It requires
macOS and all three explicit QA flags (long checkpoint, loopback, full
fixture). It creates 50 actual 12-second 320×180 moving testsrc2/hue H.264
sources with a silent 48 kHz AAC clock, one at a time, using the fixed
toolchain and unchanged short guard. These are synthetic private
native-shaped registration files based on independently verified source
probe, not a claim of native UI import or the original non-silent
benchmark parity. There are no absent placeholders.

## Source phase

- Init binds exact harness recipe/code and guarded toolchain/implementation
  SHA, creates owner-private fixed media/registration and pin directories.
  The source manifest is canonical and starts with zero actual records.
- Create-one takes the exact externally observed/pinned current source
  manifest SHA and precisely the next index 0..49. Startup guard and
  toolchain check precede child work. A fixed pending folder contains only
  the current source. Actual guarded generation, complete CFR/AAC source
  probe and same source bytes before/after produce native-shaped metadata
  and an exact SHA-bound actual source record. Distinct synthetic source
  body hashes are required. No 50-source staging.
- The media file and metadata are exclusively written/fsynced into the
  private registration directory. A small immutable prior/next manifest
  pin is linked atomically, fsynced and read back; cleanup removes only
  exact owned bytes represented by the durable pin and registered pair.
  Full committed prefix reads verify exact byte sizes/hashes one source
  at a time, not whole-source-set in RAM. Unknown files, unsafe links,
  foreign/malformed pins, gaps/stale anchors and metadata/body tamper refuse.
- Explicit recovery uses the same current manifest SHA, pending index and
  already generated source; probe may be rerun, but generation never is.
  It completes exact-copy prefixes or an already-published pin/cleanup.
  If the generation was interrupted before a complete source exists, an
  explicit discard is limited to the owner-generated *unprepared* pending
  marker/file, only when no metadata, media publication or committed pin
  exists. Never deletes any committed registration. No automatic retry.
- Seal requires all 50 actual probes/registered body+metadata hash records,
  exact complete source manifest SHA, no pending sources, exact configuration
  and full source inventory verification. It writes a canonical saved
  project consisting of the real registered assets, one neutral contiguous
  50 × 12-second timeline, and an empty long checkpoint store with exact
  initial window ledger pin. Exact interrupted empty sealing can complete;
  never overwrites a changed project or reinitializes an existing store.

## Window phase

- Window-status reconstructs immutable outer per-window pins and checks the
  exact bound inner Store manifest/committed files. Every source metadata
  hash, identity, owner/private file size, and complete sealed project is
  checked; selected actual source body is independently rehashed and
  reprobed by the worker at preparation/commit. Other 49 source bodies are
  not all rehashed at every one-second window (full byte verification is
  performed by source-status/seal and required again for final assembly).
- Prepare-window requires exact next index and current externally retained
  window state SHA. The existing guarded worker processes just one actual
  source and one exact window. Save actual prepared part, canonical next
  ledger and prospective SHA under fixed owner-private pending directory;
  no inner checkpoint change. Caller independently retains the returned
  prospective SHA before commit.
- Commit-window requires the exact prior and prospective SHA, and prepared
  record/body. Worker verifies source/config and commits via private
  transactional store; fresh reopen checks exact inner bytes. Publish the
  separate outer immutable pin and clean only verified staging bytes. Crash
  after inner commit before outer pin is recovered with the same prepared
  data and pinned prospective digest, without a new render/commit. Known
  post-pin cleanup is also recoverable. An attempt interrupted before any
  prepared artifacts and with exact unchanged inner state can be explicitly
  discarded, never silently retried. Incomplete/unknown prepared artifacts
  are preserved/refused. No batch or automatic loop: one explicit source or
  one explicit window attempt at a time. The 600-part inner store's prefix
  rehash cost remains unbenchmarked.

## Explicit commands (first source verified)

Use the exact checkout containing this script. Confirm the Mac is genuinely
idle (at least 90s HID idle), no concurrent media/test jobs, do not bypass
the unchanged guard, and use separate explicit invocations. Prefix each
command with:

    CUT_STUDIO_QA_LONG_CHECKPOINT=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_QA_FULL_FIXTURE=1

Run using /opt/homebrew/bin/python3 -B qa/persistent_long_full_fixture.py and
the following arguments:

- --status (read-only hash/metadata check; not-created if absent)
- --init (once, guarded configuration pin; creates zero sources)
- --create-one 0 --expected-source-sha CURRENT_SHA
- --create-one 1 --expected-source-sha NEW_SHA (choose the next exact index
  individually, through index 49, using the last returned sourceStateSha256)
- --recover-source INDEX --expected-source-sha CURRENT_SHA (only explicit
  recovery of existing generated source/publication/cleanup, no generation)
- --discard-incomplete-source INDEX --expected-source-sha CURRENT_SHA
  (only if an unprepared generation attempt cannot complete)
- --seal --expected-source-sha FINAL_50_SOURCE_SHA
- --window-status (returns exact windowStateSha256 and counts)
- --prepare-window 0 --expected-window-sha CURRENT_WINDOW_SHA
- --commit-window 0 --expected-window-sha PRIOR_SHA --expected-next-sha PROSPECTIVE_SHA
  (repeat with the same saved prior/prospective only to recover an interrupted
  commit; next prepare uses newly returned state SHA)
- --discard-unprepared-window INDEX --expected-window-sha CURRENT_SHA
  (only a standalone unprepared marker and exact unchanged Store)

Exit 75 denotes resource deferral. Startup checks before creating attempt
marker allow a later distinct explicit quiet-time attempt. Later failures
preserve stage; inspect status and recover/discard according to exact scope.
No automatic retry, source replacement, guard threshold change or output
publication. Reopening a partial or changed root is refused rather than
reinitializing. Silent AAC clocks exercise timing only, not audible
mixing/limiter or non-silent native parity.

## Evidence and limitations

Six pure/mocked tiny-file tests passed (about 0.82s). They created all
50 distinct mock source registration/body pairs, chained exact pins, sealed
a full no-placeholder timeline, and prepared/committed two mock windows
with separately pinned state. Included stale index/state and incomplete
seal refusal, guarded refusal before generation marker, explicit discarded
unprepared attempt, partial media prefix recovery, interruption before and
after source pin publication, exact tiny-byte tamper rejection, and crash
after inner window commit before outer pin without rerender/recommit. All
source generation/probe/config/telemetry and media worker calls were mocked;
actual registration/body files were tiny test strings. No real FFmpeg,
ffprobe, media encode, actual quiet telemetry, live app or full-size staging
was performed.

Actual guarded generation/verification of all 50 complete source files,
actual sealed-plan window runs beyond the isolated one-window test, real
cross-window stream header parity, cumulative 600 windows within the
unchanged guard and 256MiB cap, full streaming final AAC/video assembly and
independent real native PCM and decoded frame observations remain to verify.
QA03 remains partial.


### Actual source preparation (2026-12-24)

The exact isolated harness completed guarded init with zero sources and, in a separate explicitly pinned command, created/probed and committed one actual 12-second synthetic registration (1/50). No seal, windows, render submission or final output.
