# MSK-02: precision control of existing rectangle/ellipse masks via MCP

`--enable-mask-geometry-preview` enables read-only `preview_mask_geometry`.
One `--approve-mask-geometry-copy SOURCE_ID CLIP_ID TRACK_ID CENTER_X
CENTER_Y WIDTH HEIGHT REVISION` authorizes exactly one
`apply_approved_mask_geometry_copy` into a separate private project.
All four arguments are required integer percentages. Center coordinates
range from 0–100, widths/heights from 5–100. These are native clip-plane
coordinates; existing shape, inversion, feather, unrelated metadata and
original project/media stay unchanged. Only existing ordinary static
non-inverted still-image rectangle or ellipse masks are supported.
Tracked/compound/complex or effect-bearing clips are refused, and no
mask is created, removed, inverted or applied to a privacy effect.

Tested via official SDK with stale/wrong authorization and unsupported
mode rejection. Real Mac Chrome on generated RGBA still fixtures matched
native inspector and approved MCP save/reopen pixel-for-pixel within
decoded PNG and within ProRes 4444 for both shapes. The mask center
(50%,50%) moved to (65%,45%) and the width increased 40%→50% while
height stayed 50% and feather stayed 8px. On a fixed scan line the left
edge moved from x=384 (rectangle) / x=389 (ellipse) to x=512 in both
formats for both shapes, with deliberately sampled alpha gain/loss on
the corresponding sides. Changed PNG alpha pixels ≥4 levels: 178,738
rectangle and 151,866 ellipse. No video-mask, external-host, or
PNG-vs-MOV byte identity claim.
