# MOT-02 partial MCP: adjust one position segment's easing

The opt-in preview and one-use private copy change only the easing of the
first key in an existing two-key native position path. The operator pins the
saved project revision, exact clip and track IDs, and one native mode:
linear, easeIn, easeOut, smooth or hold. Endpoints, timeline time, background,
audio, source media, and original project remain unchanged.

Only a short neutral ordinary still with an existing canonical, uninterrupted
start/end position pair is eligible. Existing Bézier handles, partial curves
from split segments, additional keys, other visual layers, linked media,
effects, or transformed media are not silently reset. This is a position
easing command, not general easing for scale or other keyframe channels.

The official SDK targeted test is qa.test_mcp_approved_position_ease_copy.
qa/test_mcp_position_ease_browser.cjs compares a real Mac Chrome manual ease-in
versus an approved copy, reopening both projects, sampling preview positions,
comparing all 18 decoded 720p30 RGB frame hashes, and verifying that every
picture centroid follows the independently expected quadratic X/Y path. The
other named modes are exact native metadata options tested at the model level.
Use CUT_STUDIO_QA_LOOPBACK_ONLY=1 and CUT_STUDIO_MCP_PYTHON for browser QA.
