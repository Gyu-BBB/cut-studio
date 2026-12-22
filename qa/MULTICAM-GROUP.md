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

## Local MCP angle reselection

`--enable-multicam-angle-preview` exposes `preview_multicam_angle` for
one exact saved native cut's candidate source range. The operator can opt
into both preview and one private publication using
`--approve-multicam-angle-copy PROJECT CLIP TRACK ANGLE REVISION`.
`apply_approved_multicam_angle_copy` replaces only the selected cut's
current asset reference and source In, at the native saved offset. Timeline
start/duration, group, recipient tracks, volume and fixed recorder routing
are untouched. The model cannot change the one approved tuple or overwrite
existing projects. No original media is opened by these MCP tools.

This is MC-06 existing-cut reselection. It does not insert a new group or
assemble a switch list (MC-02), refit offsets (MC-01), or change fixed audio
routes (MC-05). Linked/detached, retimed, source-tracked, locked, or
out-of-range selections are refused.

Mac QA: `CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_MCP_QA_PYTHON=... node qa/test_mcp_multicam_angle_browser.cjs`.
The official SDK receives a project-only data directory. Compare actual
native inspector output to reopened MCP output after switching angle 2→1
on the second cut: same saved clip/track state, 24 exact decoded pictures
and identical PCM, continued 810 Hz recorder audio with muted camera
signals. The original project and media bytes remain unchanged.
