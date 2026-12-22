# Local MCP: scoped still group brightness (GFX-07)

This changes one native adjustment value, using the same saved version-2 group recipe as the editor. It requires exactly two existing selected lower still-image tracks (at most one ordinary still clip on each), a known enabled owner track, and at most one other unselected ordinary still. It preserves the RGB math, adjustment rectangle, target membership/order, all clips, and source files. The approved value is a whole percent from -50 to +50, stored as the native scalar adjustment. Zero bypasses the effect through the same native renderer. It does not add or reroute adjustments, process video, load paths, manage Adobe layers, or edit masks, inversion, RGB recipes, or complex stacks.

- `--enable-group-brightness-preview` checks the requested scope without opening media.
- `--approve-group-brightness-copy SOURCE_ID OWNER_TRACK_ID FIRST_TARGET_ID SECOND_TARGET_ID BRIGHTNESS_PERCENT REVISION` authorizes an exact one-time edit of the saved revision. The operator must submit the same target IDs in the same argument order they approved. The saved recipe keeps its own native order.
- Tool fields: `project_id`, `owner_track_id`, `first_target_id`, `second_target_id`, `brightness_percent`, `expected_revision`.
- Only a new UUID project is written in the private store; its registered still source references remain unchanged. No file/path/asset or track-label data is returned, original project/media are untouched, and MCP never opens image files.
- QA compares manual editor vs approved SDK edit with independent pixel checks for both adjusted targets, exterior and unrelated peer after save/reopen and whole-frame PNG download.
