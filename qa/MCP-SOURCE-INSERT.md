### CUT-18: exact native hard-cut boundary insertion

`--enable-source-insert-preview` exposes `preview_source_insert`.
`--approve-source-insert-copy PROJECT TRACK FRAME SHOT_JSON REVISION`
permits one matching `apply_approved_source_insert_copy` into a distinct
private project. The closed JSON object specifies the opaque registered
`source_slot`, `source_in_frame`, and `source_out_frame_exclusive`.
The source must be an existing locally registered silent video with an
exact saved same-rate frame-count hint. The tool cannot read media bytes.

The destination must be a free boundary already present in an ordinary
unlocked/unmuted visual track, with at least one later clip; cutting inside
a clip, overwrite, tail-only append and linked/dynamic/faded/transition
dependent clips are outside this subset. At most eight downstream ordinary
clips shift by the inserted duration (up to 300 frames). Their source
windows, other tracks and media registrations remain unchanged. No paths,
live writes, upload, or remote service calls. Exact source revision and
one-use whole request approval apply.

Official MCP SDK exercises source-slot/range validation, boundary/overlap,
scope/staleness, linked failure without partial write, and redaction.
Isolated Mac Chrome independently runs the actual Source Monitor Insert,
saves/reopens both projects and compares decoded H.264 frames and AAC PCM.
