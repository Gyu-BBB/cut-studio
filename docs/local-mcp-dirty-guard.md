# PRJ-02 native unsaved-change guard preview

Start with `--enable-dirty-guard`, then call `preview_native_dirty_guard` with
a list of 1–32 fixed events. Starts clean; edits, applied undo/redo and newly
created projects latch dirty. Current successful save and completed project open
reset the latch. Failed or stale saves do not clear it. A cancelled change keeps
dirty and rejects navigation; confirmed change permits navigation but does not
clear the latch until replacement completes. A reload request from dirty reports
a warning with an unknown future decision; a clean reload needs no warning.

Events describe **already successful** edits/open/save or hypothetical explicit
outcomes, not a requested operation. In particular undo-to-baseline still latches
dirty, even if project content equals the saved snapshot. This is a synthetic
state projection from the shared native guard, never live browser state, project
comparison, save, navigation, confirmation, edit, or filesystem access.
