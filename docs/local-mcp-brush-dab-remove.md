# Local MCP: remove an isolated native brush dab (GFX-05)

This mode is for a saved project containing only one transparent native brush artwork layer and its PNG. It does not accept a photo, background, underlying clip, eraser, imported bitmap tip, or overlapping strokes. It handles 2–8 separate single-point built-in dabs up to a 1280 px edge and 921,600 canvas pixels. The 1-based stroke number is the native brush dialog's stored order.

- `--enable-brush-dab-remove-preview` checks a saved revision/clip/track/dab number; it reads no media.
- `--approve-brush-dab-remove-copy SOURCE_ID CLIP_ID TRACK_ID STROKE_NUMBER PNG_SHA256 REVISION`
  enables that exact approved call once. It verifies registered metadata and the approved source file, demands zero RGBA outside the conservative disjoint dab boxes, and clears only the selected isolated box. Other bytes in the decoded pixels remain unchanged. It doesn't load other media, expose coordinates, source digests, shapes, private names, paths or image bytes, and does not reveal underlying content.
- Both use exact args `project_id`, `clip_id`, `track_id`, `stroke_number`, `source_sha256`, and `expected_revision`.
- The successful write creates a new UUID project/PNG/sidecar; the original brush document and both original files remain untouched. The private project is published last; handled failures roll back generated media, while a hard interruption may leave unreferenced UUID files. No automatic deletion.
- Does not implement arbitrary brush replay, overlapping dab subtraction, bitmap brushes, inpainting, or privacy-redaction removal. Native UI covers wider brush edits; this is only MCP partial coverage.
