# MSK-07 — Clip mask feather and inversion

- Rectangle, ellipse and polygon masks on video and image clips support 0–120 feather pixels and inversion. 0px/default and non-inverted retain the original hard-mask filter; inversion swaps inside and outside without reviving pixels already removed by crop or chroma key. Smooth coverage multiplies existing source alpha. Feather width uses the fitted clip plane before animated scaling; rotate, opacity and transform animation then affect the masked layer. Position tracking continues for rectangle/ellipse. Polygon tracking remains unsupported.
- Preview and transparent PNG use a bounded, cached/interpolated matte. Still-image export bakes the soft matte once and loops frames before timed transforms. Video export evaluates feather per frame. Ellipse distance is a first-order contour approximation. Browser interpolation and ProRes quantization can differ slightly at edges; high-resolution real-time throughput and exact out-of-range effect combinations are not claimed.
- Actual isolated macOS Chrome in the editor: selected a rectangle via the inspector, 0px omitted/explicit PNGs decoded identically, set 20px, inspected live preview center edge red=69, PNG alpha across edge [0,17,69,117,128], original input alpha 128. Inversion swapped regions and the border alpha complements added to 128 within ±2. Saved settings round-tripped. Real alpha MOV verified rectangle, ellipse, and polygon, with rectangle normal/inverted edge alphas 70/60 (ProRes quantization).
- Reproduce render regressions with `PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 python3 qa/mask_refinement_check.py`. Combined crop + green-screen removal + transform opacity + inverted feather alpha samples [0,0,0,65]; moving rectangle/ellipse feature uses the pre-existing tracking keyframe API. Tested a feathered ellipse on a moving center in real exported video [255,0,0,255] at two positions/times.

## Local MCP: rectangular still-image mask feather (partial)

`--enable-mask-feather-preview` exposes `preview_mask_feather` without writes.
`--approve-mask-feather-copy SOURCE_ID CLIP_ID TRACK_ID FEATHER_PX REVISION`
authorizes one `apply_approved_mask_feather_copy` to create a separate private
project. Both receive the exact project revision and integer 0–120 px setting.
No original media is read or modified by these tools. Only existing,
non-inverted, static rectangle masks on ordinary still-image clips are
supported; mask shape, center, size, inversion, source, color properties and
other fields are left unchanged. Tracked/combined masks, nonempty effect
stacks, known HDR, video and other shapes are refused rather than flattened.
This tool does not remove masks or change their boundary.

The official SDK checks one-shot approval, stale revisions and failures
without path disclosure. Isolated Mac Chrome on generated RGBA media
compared the actual inspector and approved MCP save/reopen: 8→28 px feather
changed alpha by at least four levels at 48,000 edge pixels, while interior
and distant exterior stayed unchanged. Native/MCP outputs were byte-identical
after decoding within PNG and within ProRes 4444, respectively (not
PNG-vs-ProRes equality). See `qa/test_mcp_mask_feather.py` and
`qa/test_mcp_mask_feather_browser.cjs`.
