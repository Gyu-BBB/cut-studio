# KDL-MED-01 project-local colored multi-tags

Source-only ordinary project scope: strict optional assetTags object (32 tags,
40 printable NFC codepoint name, six colors, 500 assets, 8 tags per asset).
No asset registry mutation. Bounded read-only native edit planner validates
snapshot and explicit action; KR/EN tag dialog supports create, update,
delete (confirmed), apply/remove one tag to multiple selected media. All
changes use existing mutate history and revision check; tags displayed on
asset cards. AND/OR filtering composes with existing bin folder/name filter;
clear filter, filter state session-only, project changes reset. Selected tag and
editable name/color reconcile atomically after delete/fallback/create, changes
and reopened project identity; unrelated filter redraw preserves in-progress
fields and restores checkbox focus where practical. Native save/
reopen retains validated metadata; absent or empty remains legacy absent.
Package import and native source relink remap tag assignments, rejecting
collisions. Existing derived image replacements carry tags with the
replacement in their edit. Main project exchange and specialty opacity
exchange refuse unsupported tag metadata; strict-key specialized formats
remain unsupported. Native rendered media is not a project metadata export.
Existing MCP raw-project snapshot/edit path fails closed on tagged projects
until explicitly modeled; ordinary typed summary/timeline paths unchanged,
no new MCP tool or tag text exposure.

Prepared deterministic tests for 3 tags/6 assets, add/remove/delete,
AND/OR, bounds, invalid/duplicate and remapping; held pure process not run.
Syntax/source checks only. Native/host/browser/package roundtrip and
actual undo/redo/filter/keyboard/locale remain unverified; separate guarded
acceptance needed with exact 6 synthetic asset metadata and no actual user
files. No KDL-MED-02 rating, description/date/type sort or full Kdenlive
parity claim; rating omitted to keep this slice bounded.
