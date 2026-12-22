# MSK-11 partial MCP: add alpha coverage from an already hidden PNG

The optional read-only preview and separate one-use private copy accept the
exact saved project revision and both target and matte clip/track IDs.
The only operation is adding the native alpha track matte; channel
selection, luma, changing an existing matte, or removing a mask are not
exposed by this mode.

The project must contain exactly two neutral PNG still clips on separate
visual tracks with a matching 2–60 frame interval and stage aspect ratio.
The matte-source track must already be muted. Consuming this source does not
hide a previously visible picture, and alpha coverage can only reduce the
target's existing visibility. Both clips must be free of existing masks,
effects, privacy overlays, motion, fades, retiming or other composites; no
other clips may be present. New copies retain both assets and track states.
The tool validates metadata and does not read or disclose media.

Use qa.test_mcp_approved_track_alpha_add_copy in the official SDK environment.
qa/test_mcp_track_alpha_browser.cjs exercises the actual Mac Chrome native
matte inspector and a separately approved local SDK copy. It reopens both
projects, verifies preview and compares every decoded RGBA byte of three
720 × 720 PNG sequence frames. The fixture uses differing target opacity
and matte alpha with unrelated matte RGB; the independently expected four
quadrants each report 255, 64, 96 and 0 alpha in every frame. The source
PNGs and source project remain byte-identical. Set CUT_STUDIO_QA_LOOPBACK_ONLY
and CUT_STUDIO_MCP_PYTHON for the isolated browser test.
