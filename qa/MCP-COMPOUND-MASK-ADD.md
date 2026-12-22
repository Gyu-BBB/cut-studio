# MSK-09 partial MCP: add a native Bézier intersection

The opt-in read-only preview accepts project/revision/clip/track IDs and exactly
two closed cubic contours, each with three to six rows of six whole percentages:
anchor X/Y, incoming handle X/Y and outgoing handle X/Y. The separate one-use
approval pins both full contours and creates only one private copy. The operation
is fixed to native intersection. Union, subtract, path scripts and editing an
existing mask are not exposed by this mode.

The approved model requires one neutral ordinary PNG still in isolation. It
rejects any already present mask/path/invert/feather/track/animation, privacy
mosaic, other effect or layer, nonneutral transform, or HDR metadata. Both
contours must pass native normalization and a bounded nondegenerate,
non-self-intersecting check at native curve sampling. The resulting intersection
can only reduce that unmasked still's visible area and multiplies its original
alpha. No media are read by the tool; the original project and file are untouched.

Run qa.test_mcp_approved_compound_mask_add_copy for targeted official SDK tests.
qa/test_mcp_compound_mask_browser.cjs enters both actual cubic paths into the Mac
Chrome inspector and compares one native 720 × 720 transparent PNG against the
approved SDK copy. It checks exact decoded RGBA equality, both projects reopened
with matching previews, and independent alpha samples outside each contour,
where the curves overlap and where native partial source alpha must survive.
Use CUT_STUDIO_QA_LOOPBACK_ONLY=1 and CUT_STUDIO_MCP_PYTHON.
