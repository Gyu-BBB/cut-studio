# KDL-MED-05 / MED-04 / CUT-01 source usage navigation

Independent source-only ordinary native timeline scope, exact base 8d76d9c.
Each shown bin asset now has a KR/EN usage count button, including zero use.
The modal lists all bounded ordinary clip references (native cap 180 clips / 500
assets / 16 tracks), sorted by exact timeline frame, track order, stable clip ID.
Shows track name/index, clip identity, timeline half-open interval and source
range in the **sequence frame clock** (not source decoder frame-rate claim).
Still images, constant speed, reverse, frozen frame, and declared speed-curve
range are identified; detached video audio is another actual clip reference.
No titles counted as asset references. Invalid/duplicate/over-cap graph fails
closed instead of displaying a partial count.

Click/keyboard activation resolves the exact row against the latest project
and frame geometry before using existing stop/select/setTime functions; focus
the target clip and scroll into view. Does not mutate clips, media, history,
filesystem, or save state. Rebuild on ordinary renderAssets after edit, undo,
redo, reopen, and bin filter; close on project change or missing asset. Text
rendered via textContent; no URL or source bytes access by new module. Native
sourceFrames helper reused. Future MCP may reuse pure build/resolve under
explicit project scope; no tool added and no private note/media disclosure.

Pure deterministic test source includes 3 usages / 2 tracks, remove/restore/
reopen, stale row, retime/freeze/reverse/still/audio and invalid references;
actual pure process suite held, not executed here. Syntax/source checks only.

Separate accepted guarded actual UI evidence needed: fixed synthetic source
metadata and ordinary project 3 uses across 2 tracks, each row count/ranges and
exact click/keyboard navigation including equal-start ties, UI selection and
scroll, remove and undo/redo and reopen preserving native source bytes and
project content apart from authorized edits. Check KR/EN and empty/invalid/stale
states. No browser, real media, native output, host, SDK or accessibility audit
claim. No all-Kdenlive parity or feature completion from this source-only slice.
