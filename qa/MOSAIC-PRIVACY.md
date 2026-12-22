# FX-12 · Mosaic (privacy)

Select an image or video, then choose **효과 스택 → 모자이크 (프라이버시)** / **Effect stack → Mosaic (privacy)**. Set the region's left/top and width/height in source percentages; the rectangle is clipped at the source edges. Block size is a percentage of the source's short side (3–50%); larger values retain less detail. To cover the whole clip, set left/top to 0 and width/height to 100. The effect is reorderable, can be bypassed, and is saved in the native project. It does not alter source files. Transform, crop, and layer mask continue to act on the result.

It replaces every pixel in each block with a sampled RGBA value. In particular the unreplaced image is not composited behind translucent blocks. The designated area follows clip transforms, not objects within the clip. It is not a guarantee of anonymization: content outside the rectangle and parts of a moving subject can remain visible. For highly sensitive content, use an opaque cover and review the complete flattened export before sharing. Do not share the native project or raw source as a redacted result. Interchange cannot retain the effect and is rejected while it is enabled. If WebGL is unavailable or this preview stack fails, the program monitor hides the entire affected clip and browser still export refuses rather than using the raw source. FFmpeg export is independent of browser acceleration and rejects over-budget work instead of silently bypassing the effect. Exact colors at resampling and codec boundaries can differ between browser and encoder.

- `python3 qa/test_mosaic_effect.py`: actual FFmpeg RGBA, whole extent/ROI/edge clamp, exact exterior bytes and distinct replacement blocks.
- `node qa/test_mosaic_effect_browser.cjs`: Mac Chrome actual controls, preview, bypass, Korean/English, save/reopen; decoded PNG sequence with partial transparency and original exterior pixels, decoded MP4 and bypass comparison, and forced no-WebGL fallback without displaying the source. This fixture checks stable interior patches, not bit-identical general output.

## Local MCP: add-only native privacy mosaic (FX-12 partial)

`--enable-privacy-mosaic-add-preview` exposes read-only
`preview_privacy_mosaic_add`. `--approve-privacy-mosaic-add-copy SOURCE_ID
CLIP_ID TRACK_ID LEFT TOP WIDTH HEIGHT SIZE REVISION` additionally exposes
one exact `apply_approved_privacy_mosaic_add_copy`. All five percentages
are explicit integers. Left/top are 0–95%, width/height 5–100%, and block
size 3–50% of the smaller clip-plane dimension; the rectangle must remain
wholly in that plane. This operation adds one enabled effect to a plain
still image in a new private project. Existing effects (even a disabled
mosaic), transforms, retimes, masks, complex compositions, known HDR, and
video are refused. There is no MCP remove, disable, move, shrink, unmask,
or edit-existing operation in this mode. The existing project/source
remain unmodified, and it does not read or export media.

Targeted official SDK tests cover out-of-frame rectangles, strict types,
attempted disabling, existing effect refusal, stale revision, wrong IDs or
values, and single-use approval. Real isolated Mac Chrome on a generated
720p checkerboard compared actual inspector and the official SDK copy
after reopening. The decoded PNG and ProRes 4444 matched byte-for-byte
within the two workflows per format; adjacent different checker cells
inside a block became equal and sampled exterior points stayed unchanged.
PNG showed 126,748 pixels with red-channel changes of at least 12 codes
within the requested ROI and zero such changes outside. This proves a
pixelation edit, not guaranteed anonymization, tracking, or confidential
export. Review exported coverage before sharing, and do not share the
editable project or original when you intend to distribute only a
pixelated render.
