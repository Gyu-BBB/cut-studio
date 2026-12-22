# Local MCP: add an isolated native brush dab (GFX-04)

This optional local mode acts on a saved project containing **only** one transparent native brush artwork layer and its registered PNG. It adds one 48 px round, hard smooth, full-pressure mouse dab (linear curve, 15% spacing) at an integer center. For exact sRGB/Canvas8 behavior it accepts pure red, green or blue only. The canvas is bounded to a 1280 px edge and 921,600 pixels; the source can have 1–7 non-overlapping built-in single-point dabs, and the new dab's conservative bounds must not overlap any of them or leave the canvas.

- `--enable-brush-dab-add-preview`: check the proposed scope at the saved revision without opening images.
- `--approve-brush-dab-add-copy SOURCE_ID CLIP_ID TRACK_ID X_PX Y_PX COLOR_HEX DIAMETER PNG_SHA256 REVISION`: enable that exact approved one-use write. The required args are `project_id`, `clip_id`, `track_id`, `x`, `y`, `color_hex`, `diameter`, `source_sha256`, and `expected_revision`.
- The write verifies registered image identity and source confinement to existing editable dab boxes. It leaves all prior decoded pixels and editable stroke records unchanged, appends the new stroke, and publishes a UUID PNG/sidecar and then a private project copy. No existing file is changed. The result doesn't return images, file paths, coordinates, source digest, private names, or prior content.
- Handled publication failures roll back generated media. A hard interruption can leave unreferenced UUID files, not an incomplete visible project. No automatic deletion.
- This does not operate on a background/photo/underlying media, modify redactions, add eraser or bitmap strokes, replay general pressure curves, or implement all native brush features.

The local official SDK test exercises approval, preview, overlap and scope failures; Mac Chrome manual dab, saved/reopened editable metadata, independently decoded RGBA asset and whole exported PNG match the approved MCP copy.
