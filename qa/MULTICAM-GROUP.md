# MC-06 · Reselect angles without moving cuts

Cuts inserted by **Multicam** now retain a group identifier and the original
2–4 registered video angles and offsets in project frames. After reopening
a native project, select a video cut and use **Reselect multicam angle**.
The cut keeps its timeline position, length, and properties; source in is
mapped from its current group-relative position to the new angle. Only an
angle covering the entire segment is enabled. A later normal trim keeps
its own start and length while switching camera. Existing flattened old
projects without original group metadata are not reconstructed.

If camera audio follows the selected angle, it switches with the picture.
A separately inserted fixed audio track is untouched. Angle switching is
disabled on retimed, frozen, detached/linked audio or tracked-mask cuts.
Other timeline rendering and media codecs are unchanged. Native project
and portable package preserve the editable metadata. Existing interchange
cannot express the group, so it rejects these grouped cuts rather than
silently dropping the alternative angles.

Mac Chrome: `node qa/test_multicam_group_browser.cjs` tests a two-angle
sequence made via the normal UI, different offsets, save/reopen, swaps
without timeline changes, a one-second MP4 with measured audio frequencies
and decoded colors, and a media-inclusive package round trip.
