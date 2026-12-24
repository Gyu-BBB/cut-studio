# QA03: optional bounded conditional window batch (source only)

This is a separate driver for the unchanged single-window CLI in the **exact**
frozen checkout `/private/tmp/cut-long-full-fixture-156` at commit
`7a230dab388052d621e0f6d26056c102dede29d6`. It does not edit that checkout,
its configuration, plan, guard, ledger format, rendering code, source data,
or ordinary app. No general command/path argument is accepted. It is **not**
a scheduler, auto-retry, recovery tool, finalizer, or production 4K claim.

The earlier independent operator approval of an exact prospective hash is
not silently inherited. The driver introduces a **new bounded conditional
approval**: an operator explicitly approves at most three consecutive
successfully checked windows from an exact sealed source snapshot and
starting count/hash. Each prospective digest is derived by the fixed
prepare CLI, independently re-read via its read-only status verifier, and
provided verbatim to a *separate* commit CLI. The operator is authorizing
that condition, not pre-certifying unknown future digests. If policy or a
person requires individually approved prospective digests, **do not use
this driver**; retain the manual prepare / review / exact commit workflow.

## Explicit quiet-window opt in (not executed during source review)

First use the frozen read-only source and window status commands, verify
there is no pending/cleanup/inner-pending state, and obtain the exact sealed
source SHA, committed window count and current externally pinned ledger SHA
from those results. Choose a count of 1–3 that does not extend past 600.
Require explicit operator agreement to this conditional approval, a quiet
Mac, and no other worker/test/fixture activity; the driver is not a method
for bypassing an earlier guard denial or approval restriction.

From an isolated checkout containing this driver:

```sh
CUT_STUDIO_QA_LONG_CHECKPOINT=1 CUT_STUDIO_QA_LOOPBACK_ONLY=1 \
CUT_STUDIO_QA_FULL_FIXTURE=1 CUT_STUDIO_QA_FULL_WINDOW_BATCH=1 \
nice -n 15 /opt/homebrew/bin/python3 -B qa/long_fixture_success_batch.py \
  --expected-source-sha <exact-sealed-source-sha> \
  --start-window <exact-committed-count> \
  --expected-window-sha <exact-current-ledger-sha> \
  --limit 3 --approve-conditional-next-commits
```

Replace the placeholders with actual fresh verified values, do not pass the
old recorded SHA or derive it from an unverified candidate. Every mutation
has a separate HID idle (at least 90 seconds) and unchanged short-4K
resource preflight; the frozen renderer still enforces all original
per-tool guards and time limits. Each subprocess runs synchronously in the
fixed checkout with a minimal environment and no inherited Python or git
configuration. The driver rechecks exact Git HEAD and clean status including
ignored/untracked files at each CLI operation; this is not a filesystem
sandbox or adversarial local-process attestation.

For each window, require exact sealed source status, matching starting state,
strict complete prepared-state response (no inner pending or cleanup), exact
prospective SHA as validated by a separate read-only CLI status output,
a fresh precommit guard, and exact clean checkpoint/outer-chain status after
commit. Count a window only when both post-commit source and ledger status
have been independently reopened. Reject duplicates/unknown fields, invalid
types, wrong counts, stale hashes or any unexpected pending state.

After any denial, unexpected result or interruption, stop immediately and
report only bounded fixed codes and last independently verified historical
state, with **no further CLI calls**, no cleanup, no restart and no retry.
A precommit denial intentionally leaves a prepared window untouched; a
post-commit refusal may leave a committed-but-unverified window. Reopen
the frozen harness status manually for diagnosis/recovery; do not use the
historical report as a current ledger pin. Use the existing manual recovery
workflow and a separately quiet, explicitly authorized new operation if
appropriate. An interrupted or externally killed process has no guarantee
that later cleanup finished. The driver has no additional aggregate timeout
that would kill a running harness over its guarded media child; it relies
on the frozen worker's original bounded tool operations. No background
process is scheduled.

Pure scripted tests only (no frozen harness/process/media invocation):

```sh
PYTHONPATH=.:qa /opt/homebrew/bin/python3 -B -m unittest qa.test_long_fixture_success_batch
```

Real aggregate acceptance is **not** verified by those tests. Remain QA03
partial until all 600 windows, final assembly, independently verified video
and audio/reference, and delivery have passed their separate actual checks.

Actual private Mac proof (0.162.0): an explicitly bounded three-window
request from four already committed windows completed all three; seven
windows are durably pinned, no retries were scheduled, final output remains
unverified. The fixed frozen harness was unchanged.
