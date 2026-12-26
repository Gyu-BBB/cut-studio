# KDL-CUT-01/02 — explicit multi-selection and atomic same-lane movement

The timeline toolbar now opens **Move multiple clips** (여러 클립 이동).
Select at least two distinct clips using checkboxes, enter a signed whole-frame
offset and review the before/after frame positions. A native reciprocal linked
video/audio peer is automatically included once and explicitly marked in the
preview. Apply performs all changes in one existing mutate()/undo transaction,
changing only each selected clip's start. Track identities, clip IDs, durations,
source windows, relative offsets and existing properties are unchanged. Other
clips remain untouched. Sequence markers and export range remain timeline-fixed.
No new native schema or file format is introduced.

A zero/invalid offset, locked track, inconsistent link, invalid frame geometry,
existing/target same-lane overlap, transition/crossfade dependency, or special
caption/PSD/multicam/matte track refuses the entire action. Cross-lane visual
overlap is allowed. Exact boundary touch is permitted. No selected clip's old
location is treated as a destination obstacle when all selected clips move.
A changed project/revision, cancel or mismatched preview does not apply.
The dialog is bilingual, uses native focus/checkbox/number/form controls, and
leaves ordinary single-clip drag, trim and existing AV attachment unchanged.

This is a bounded explicit selection-and-move slice, not general timeline
multi-select via modifier clicks/marquee or pointer group dragging, ripple
editing, persistent group/ungroup (KDL-CUT-03), mixed-track relocation,
multi-clip effects or MCP support. Source-only planner tests and mocked dialog
tests are not browser, native save/reopen, actual undo, render, Kdenlive host
or MCP validation. Those remain separate acceptance work; no feature completion
or release/version/status promotion is claimed.
