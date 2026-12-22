### CUT-19: exact approved three-point source insertion

`--enable-three-point-insert-preview` exposes `preview_three_point_insert`.
`--approve-three-point-insert-copy PROJECT TRACK SLOT MARKS_JSON REVISION`
permits one matching `apply_approved_three_point_insert_copy` in a separate
private project. The closed JSON object must contain three integer marks and
exactly one null, using `source_in_frame`, `source_out_frame_exclusive`,
`sequence_in_frame`, and `sequence_out_frame_exclusive`. The missing mark
is solved to keep source and timeline window lengths equal, based on the
native Source Monitor behavior. Approving the same geometry with a
different omitted mark requires a different exact approval.

The boundary edit reuses CUT-18 validation and output: only an already
registered silent same-rate source at an ordinary visual-track hard-cut
boundary with at most eight later ordinary clips, no cutting inside a clip,
overwrite, linked or retimed edits, transitions, mattes or cross-track moves.
The source snapshot stays byte-identical. No filesystem paths, source reads,
or live writes are offered by MCP.

The focused official SDK tests cover all four omitted-mark choices,
four/two marks, negative solved bounds, unchanged geometry under alternate
unapproved marks, and fail-closed lane guards. Real Mac Chrome verifies the
native computed source In and matches save/reopen, decoded H.264 frames
and PCM against the approved MCP copy. The all-mode inventory fixture is
updated for the integrated release suite.
