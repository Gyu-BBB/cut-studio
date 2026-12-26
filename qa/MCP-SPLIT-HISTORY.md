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
