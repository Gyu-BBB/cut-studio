### CUT-06: exact selected-track ripple deletion

`--enable-ripple-delete-preview` exposes `preview_ripple_delete`.
`--approve-ripple-delete-copy PROJECT CLIP TRACK REVISION` allows one exact
`apply_approved_ripple_delete_copy` in a new private project. The chosen
ordinary video or audio clip is omitted only from that copy. At most eight
ordinary downstream clips on the same track move back by exactly its frame
duration, matching the native Inspector command. Other fields, tracks,
markers, media assets and source windows are preserved.

Originally overlapping cuts, locked/special tracks, linked clips, active
dynamic effects, explicit transitions and track matte dependencies are
outside this subset. Projects with another sync-ripple track are refused,
not silently treated as single-track. There is no write to the source project,
opening media through MCP, arbitrary paths, media deletion, or remote access.

Official MCP SDK verifies preview geometry and privacy, exact scope and
stale/reused denial, rejection of a linked downstream edit without partial
publication, locks, incompatible dependencies, and bounds. The isolated
Mac Chrome check runs the native Inspector control on a distinct reference
project and compares actual saved clips, decoded frames and PCM.
