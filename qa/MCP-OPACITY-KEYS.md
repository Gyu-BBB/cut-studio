# MOT-06 partial MCP: isolated still opacity endpoints

In the opt-in mode, preview accepts two distinct, whole-percent opacity
endpoints (0–100%) and the saved project revision and exact clip/track IDs.
The separate operator-approved mode changes only those two native
transformKeys.opacity entries in a new private copy. Interpolation is linear;
the two keys are at normalized times zero and one. The end is exclusive
when rendering timeline frames. No source pixels are read by this tool.

The project must have exactly one clip: an ordinary PNG still within the
size and 2–60 frame limits, initially at ordinary full base opacity, without
prior motion, effects, masks, retiming, fades or a transition. In particular,
a privacy mosaic or a cover over another clip cannot be altered. This tool
does not configure general masks or change opacity animation already present.

Run qa.test_mcp_approved_opacity_keys_copy for the exact SDK boundary.
qa/test_mcp_opacity_keys_browser.cjs reopens both a manually adjusted Mac
Chrome project and the approved copy, checks three live preview opacity
positions and exact hashes of all 18 decoded RGBA64 frames of transparent
720p30 ProRes. It also independently measures the 16-bit alpha of each
frame's center against the chosen linear 20% to 80% profile. Use
CUT_STUDIO_QA_LOOPBACK_ONLY=1 and CUT_STUDIO_MCP_PYTHON.
