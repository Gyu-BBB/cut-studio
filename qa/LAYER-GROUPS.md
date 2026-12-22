# GFX-11 — Visual layer groups

Open **Layer list** from the timeline toolbar. Each non-caption visual track is one layer group; its child clips are listed by time. The uppermost group is drawn in front. Edit group names, select multiple groups, duplicate them in place, lock or unlock them, or hide or show their output. Group changes use the existing project track fields and timeline/export rules. Hide is the existing track mute policy, so attached audio is muted too; locking a track does not hide it. Batch changes are a single undo entry.

This is one-level **visual track → clip** grouping, not nested PSD groups. Clip names come from their source or title; the operations are at group level. Audio and caption tracks remain managed in the existing controls. Groups with linked/detached audio are rejected rather than partially duplicated. Duplication respects app track/clip limits.

`node qa/test_layer_groups_browser.cjs` verifies distinct red/blue image groups in two layers, name and child hierarchy, multi-selection duplication/lock, locked re-duplication rejection, hide/show persistence, save/reopen, and decoded MP4 pixels.
