# KDL-PRJ-04 — project-local notes (source implementation)

Source feature on exact spec225 integration base 8d76d9c. Existing ordinary
plain markers and timecode remain independent. Ordinary native project v1
supports optional projectNotes rows (id/frame/text, stable project integer
CFR); absent/empty remains absent in normalized legacy projects. Notes are
plain printable text, LF allowed, maximum 50 rows × 500 Unicode characters,
frames bounded by native 30-minute model; payload max 128 KiB and duplicate
JSON keys fail. Invalid note data is never silently truncated/dropped.
Notes are not rendered or exported as subtitles. No arbitrary URL, external
file/path/tool, script, source media, SDK or host access. Note IDs are local
to this list; marker IDs use the native existing distinct-marker namespace.

Bilingual toolbar dialog: create/edit/delete notes, explicit save, project
time links, jump to saved frame even after a timeline shortened (within
ordinary cap), create plain timeline marker using one selected saved phrase
(or first line), reject incompatible marker label rather than silently
alter it; existing marker bounds/label policy reused. Changes use existing
undo, dirty/revision/recovery, save/reopen mechanisms. While the note dialog
is open, uncommitted note draft or pending edit triggers the existing browser
close/reload warning (boolean only; draft is not persisted or disclosed). Read-only
/api/project-notes/plan receives only bounded explicit notes/marker IDs/fps/edit,
takes no path or project ID, never writes storage. Web commits use the same
pure project_notes.plan and reject stale project/revision. Future MCP must
reuse this plan with an explicitly approved project snapshot and note scope;
no new MCP server, route or read capability and no unapproved note disclosure.

Pure Python model and static entry-point attachment tests, and pure JS
format/extent/selection helpers only. Not yet actual browser or native
HTTP/persistence validation. Next guarded actual proof (fresh disposable
workspace, no user projects or media) should create three notes linked to
75/149/250 frames at 25 fps, jump and check timeline timecode, edit one note,
select and convert a saved phrase to an exact native marker, undo/redo,
switch locale, save/reopen and recovery, compare project JSON notes, marker,
tracks/assets/clips unchanged, and reject malformed/oversize/stale/duplicate
requests. Markers may outlive removed notes by design. Other exchange formats,
nested editor, actual host, MCP integration, and broader KUX-49 marker
category/search/source-marker requirements are not claimed. No version/status
promotion from source-only work.
