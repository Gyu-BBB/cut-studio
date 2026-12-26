# Held MCP saved split-pair undo/redo copy (CUT-09 partial)

This opt-in mode is distinct from the saved ordinary trim history path.
The operator starts a local stdio server with exactly one approval:

`--approve-split-history-copy BEFORE_ID AFTER_ID CLIP_ID RIGHT_ID TRACK_ID FRAME BEFORE_REV AFTER_REV DIRECTION`

Only one ordinary neutral single-video-track/clip/asset before snapshot,
one exact shared native split into the explicitly approved right clip
identity and after project ID, and one direction are permitted. Both
revisions and exact entire canonical after snapshot must match the shared
split planner. Preview returns only technical spans and stable IDs; no
project bytes, media, paths, browser history or arbitrary edits.
Apply publishes one UUID project copy (undo = before, redo = after).
The same private pinned publisher rereads both witness revisions before
exclusive publication; no source file is changed. Approval is one-shot.
The existing default catalog and mutually exclusive startup options remain
separate. Source-only fixture tests exercise synthetic saved files and
strict refusal paths; actual SDK and native UI/render comparison still
needed. No generic history stack or full CUT-09/MCP coverage claim.

## Held CI proof on exact feature branch

The previously successful fresh macOS ARM64 MCP SDK proof (run 51903330049,
commit d68a1d4) supplied the unchanged 28-wheel hash lock, checkout action,
cached CPython 3.13.17 interpreter selection and separate online wheel
provisioning/offline network-denied installation and test phases. The CI
gate is this feature branch only with no credentials persistence, artifact
publication, native app or user project access. The four original actual
protocol methods are included unchanged as regression, plus
`test_mcp_split_history_sdk.SplitHistoryProtocol.test_real_sdk_split_history_pair`.
The harness requires exactly these five named tests, all passing and zero
skips, with network denial verified. No render, live history, or full
MCP coverage claim. This new CI run is not executed at source preparation.

## Observed actual official SDK run (2026-12-26)

[GitHub Actions run 51906872786](https://github.com/Gyu-BBB/cut-studio/actions/runs/51906872786),
job 160482868424, exact commit `71e9d5b8b5fd77e5eba35b68cd509810c304a9c0`
succeeded. Offline 28-wheel install and pip check passed. The five named
SDK 2.4.0 tests ran in 14.173 seconds, zero skipped: previous four actual
stdio methods plus the new split-history pair test. Default MCP mode
does not expose the new tools; exact opt-in validates read-only preview,
wrong approvals/arguments, both directions into separate immutable-source
UUID copies and one-shot approval, with unchanged original pair bytes.
No rendered media, live UI/undo stack, all-feature coverage or user
project test. Exact CI workflow remains on its dedicated feature branch;
this integration preserves the tested product code and held test source.

CUT-09 workbook evidence adds this scoped split-pair result alongside the
earlier saved trim proof and retains partial MCP status. The baseline
Library200 evidence for PRJ-01/CUT-05/CUT-12/CUT-14/QA-04 is retained.
Core 173/188 and MCP 186 partial/2 unlinked remain unchanged.
