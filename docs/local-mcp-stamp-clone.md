# Local MCP: clone a circle on geometric artwork (GFX-08)

The operator can copy one circle from the solid accent rectangle of an owned synthetic artwork into its flat background, without changing the original project or raster. The operation creates a standard visible native retouch child with the exact recipe, reuses immutable registered source pixels, and can be toggled off in the editor.

Scope: the only source/clip in the project is an ordinary opaque RGB8/RGBA8 PNG, at most 512 pixels per edge. The decoded raster must contain exactly a single inset solid rectangle in one color and otherwise be entirely a single background color. The complete sampled square must fit inside the rectangle; the target square must be physically separate on flat background; radius 2–32 px. No photos, faces, text, redactions, protected underlying content, stacked effects, healing, masks, or retouch-stack edits.

- `--enable-stamp-clone-preview`: check the exact coordinates against metadata only. It opens no images and doesn't attest to the color/shape restrictions.
- `--approve-stamp-clone-copy SOURCE_ID CLIP_ID TRACK_ID SOURCE_X SOURCE_Y TARGET_X TARGET_Y RADIUS PNG_SHA256 REVISION`: exact one-use write permission. Source and target are integer coordinates in the original image (not project coordinates).
- Tool fields: `project_id`, `clip_id`, `track_id`, `source_x`, `source_y`, `target_x`, `target_y`, `radius`, `source_sha256`, `expected_revision`.
- Validates registered source identity and complete raster, stages the newly generated PNG and sidecar and publishes a private UUID project last. Original hashes, metadata, and project are unchanged. Handled failures roll back; hard interruption can leave unreferenced UUID media, never a visible incomplete project. No automatic cleanup or raw media/path/digest returned.
- Actual Mac Chrome native clone and promote-to-retouch-layer flow is checked against the official SDK private copy (saved/reopened native recipe, decoded RGBA asset, full frame PNG and reversible layer).
