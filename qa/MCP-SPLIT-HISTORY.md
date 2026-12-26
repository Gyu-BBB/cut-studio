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
