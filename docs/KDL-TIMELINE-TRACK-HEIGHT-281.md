# KDL-CUT-11 / KUX-13 — individual timeline track view heights (source only)

A track-header native select chooses Small/Normal/Large (S/M/L visible in English, full accessible option labels and title; Korean labels too).
Normal keeps existing 52px and small desktop 39px responsive heights; Small
34px, Large 92px (76px constrained desktop), unchanged timeline x-scale.
The compact select leaves the existing name and mute controls present, with
track name ellipsis as needed. Native focus/arrow navigation is retained;
the select stops pointer/click/keydown bubbling without preventing native
default. Changing height updates only the corresponding row's data attribute;
no renderTimeline invocation, playback seek, editing, source or render action.

The preference is in the current page editing session, keyed by exact project
ID and stable track ID, bounded eight projects (LRU), at most sixteen track IDs
each. Deleted tracks are pruned when a project is rebound; reordering retains
height. Default removes the entry; reloading resets all. Invalid IDs, duplicate
IDs, unknown modes and stale bindings refuse. During clip drag or ruler
scrubbing, an existing highlighted asset drop target, disconnection or project
switch, change cannot update the preference. There is no global HTML5 drag
state in the existing editor; outside the highlighted drop target, native
browser drag input suppression is not independently verified.
No local/session storage, project schema, history, MCP, IPC, network, asset or
format differences. The feature is view-only even on locked tracks.

Prepared source tests: `node qa/test_timeline_track_height_pure.cjs`
(state/cap/eviction, invalid data, mocked native element, stale/active guard,
bilingual text, registration and default CSS boundaries). Not executed here.
Actual browser verification remains required: 8 and 16 tracks, mixed
A/V/locked/muted, all sizes at normal/small viewport, header width and focus;
keyboard/pointer/IME event routing, edit/trim/drag cross-track to tall/small
targets, ruler seeks/marker height and vertical scroll, no changes to exact
project snapshot or export result, reordered/deleted tracks, project switch,
reset on reload, default layout and waveform visibility. No actual browser,
render, Kdenlive host or MCP acceptance claimed. Group/global height, collapse,
thumbnail/waveform toggles and disk-persisted layout remain separate gaps.
No core score promotion.
