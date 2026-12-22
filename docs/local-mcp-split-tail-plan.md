# Local MCP: dependent split and shorten

`--approve-split-tail-copy SOURCE_ID CLIP_ID SPLIT_FRAME END_FRAME REVISION` exposes
`preview_split_tail_plan` and `apply_approved_split_tail_copy`. Each accepts exactly
`project_id`, `clip_id`, `split_frame`, `end_frame_exclusive`, and
`expected_revision`. All values must match the operator's startup approval.
Only this exact ordered plan is supported:

1. Split the named plain media clip at an interior sequence frame.
2. Shorten the newly created **right** segment's end (exclusive), keeping its
   start and source offset. This is a non-ripple trim.

Preview reports the ordered source and sequence frame spans without publishing.
Apply checks the same persisted revision and validates both steps with Cut
Studio's existing split/trim rules before publishing one new private project.
There is no on-disk intermediate project. A failed second step or failed
publication leaves the original unchanged. A successful approval is single-use
for the local MCP session. The original project/media are neither modified nor
opened as part of the plan; only its project JSON is read. The copy still
references the original registered media.

This is not an arbitrary workflow executor, live editor undo stack, or
third-party model integration. Existing native limits on plain media edits
(e.g. noncanonical time values, transitions and linked/locked clips) still apply.
