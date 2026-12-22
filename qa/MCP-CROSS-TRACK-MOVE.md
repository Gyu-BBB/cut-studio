### CUT-03: saved native cross-track A/V move

`--enable-cross-track-move-preview` exposes `preview_cross_track_move`. One
operator approval `--approve-cross-track-move-copy PROJECT CLIP SOURCE_TRACK
TARGET_TRACK FRAME REVISION` permits exactly one matching
`apply_approved_cross_track_move_copy` in a new private project. The snapshot
is not altered in place. The move changes only the clip's native track and
start time; its source interval, duration and other fields are preserved.

This non-ripple subset requires ordinary audio/video, an exact saved revision,
distinct same-kind unlocked non-special tracks with matching mixer state, and
a free destination on the half-open frame grid. Paired A/V, retime, keyed
effects, fades, enabled audio processing, transitions and track matte
dependencies are outside the bounded subset. The destination may retain the
same start frame if tracks differ. No source media, path, or external access.
The result reports only saved project/clip/track identities and integer geometry.

Official MCP SDK tests cover exact scope and immutability, both A/V kinds,
revision changes, reuse, and refused cases. Isolated Mac Chrome reopens and
resaves the actual MCP copy, then checks decoded H.264/AAC at the relocated
track's exact video frame boundaries and compares silence and tone windows.
