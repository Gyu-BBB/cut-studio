# MSK-03: add a native static polygon compositing mask through local MCP

`--enable-polygon-mask-add-preview` exposes read-only
`preview_polygon_mask_add`. Use
`--approve-polygon-mask-add-copy SOURCE_ID CLIP_ID TRACK_ID POINTS_JSON REVISION`
to also permit one exact `apply_approved_polygon_mask_add_copy` in a
separate private project. Points are three to six ordered
`[xPercent,yPercent]` pairs with explicit integers 1–99. A polygon must
be simple, have unique vertices, no consecutive collinear triplets, and
an area of at least 0.5% of the clip plane. Simple concave polygons are
allowed. Both winding directions preserve order as supplied. This is
a non-inverted, zero-feather static mask addition; it never changes or
removes an existing mask. Existing effects, transformations, privacy
masks, nonordinary/linked/retimed clips, known HDR and video are refused.
It does not read media, render an output, or alter the original project.

Official SDK tests check exact vertices and approval, wrong arguments,
invalid shapes, stale revisions, and one-shot private copy publication.
In Mac Chrome, actual native vertex clicks authored a synthetic concave
five-point mask on a three-frame 720p still project. After save/reopen
the native and MCP paths match byte-for-byte within decoded PNG and within
ProRes 4444, separately. An independent point test verifies opaque
interior, transparent exterior and concave notch; analytic area is
221,829.12 pixels, measured alpha coverage is 221,633 PNG pixels and
221,672 MOV pixels. Original and media bytes remain identical. No
privacy guarantee, tracking, host parity or protected-content claim.
